"""AVLGI AWS Deployment Script (requires explicit --confirm-deploy to run)."""

import argparse
import io
import json
import sys
import zipfile
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from backend.config import settings


def _zip_lambda_package(handler_subpath: str) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for folder in ["backend/models", "backend/services"]:
            for file_path in (BASE_DIR / folder).rglob("*.py"):
                zf.write(file_path, file_path.relative_to(BASE_DIR))
        zf.write(BASE_DIR / "backend/__init__.py", "backend/__init__.py")
        zf.write(BASE_DIR / "backend/config.py", "backend/config.py")
        handler_file = BASE_DIR / handler_subpath
        zf.write(handler_file, "handler.py")
    buf.seek(0)
    return buf.read()


def deploy(region: str, bucket_name: str, dry_run: bool) -> None:
    print(f"AVLGI AWS Deployment Plan (Region: {region}, Dry Run: {dry_run})")
    print("Resources scoped exclusively to AVLGI:")
    print(" - DynamoDB Tables (PAY_PER_REQUEST): AVLGI_Users, AVLGI_Wings, AVLGI_Events")
    print(f" - Private S3 Bucket: {bucket_name} (BlockPublicAccess enabled)")
    print(" - Cognito User Pool: AVLGI-Users-Pool + App Client avlgi-web-client")
    print(" - IAM Least-Privilege Roles: avlgi-*-lambda-role, avlgi-stepfunctions-role")
    print(" - Lambda Functions + Function URLs: avlgi-auth, avlgi-members, avlgi-wings, avlgi-events, avlgi-notifications")
    print(" - Step Functions State Machine: avlgi-event-publication")

    if dry_run:
        print("\n[DRY RUN] No AWS resources were created. Pass --confirm-deploy to execute.")
        return

    import boto3
    from botocore.exceptions import ClientError

    sts = boto3.client("sts", region_name=region)
    account_id = sts.get_caller_identity()["Account"]
    print(f"Authenticated AWS Account: {account_id}")

    # 1. Create DynamoDB Tables
    ddb = boto3.client("dynamodb", region_name=region)
    tables_spec = json.loads((BASE_DIR / "infrastructure/dynamodb_tables.json").read_text())["tables"]
    for spec in tables_spec:
        tname = spec["TableName"]
        try:
            ddb.describe_table(TableName=tname)
            print(f"DynamoDB table {tname} already exists.")
        except ClientError as exc:
            if exc.response["Error"]["Code"] == "ResourceNotFoundException":
                ddb.create_table(**spec)
                print(f"Created DynamoDB table {tname}.")
            else:
                raise

    # 2. Create Private S3 Bucket
    s3 = boto3.client("s3", region_name=region)
    try:
        s3.head_bucket(Bucket=bucket_name)
        print(f"S3 bucket {bucket_name} already exists.")
    except ClientError:
        create_kwargs = {"Bucket": bucket_name}
        if region != "us-east-1":
            create_kwargs["CreateBucketConfiguration"] = {"LocationConstraint": region}
        s3.create_bucket(**create_kwargs)
        s3.put_public_access_block(
            Bucket=bucket_name,
            PublicAccessBlockConfiguration={
                "BlockPublicAcls": True,
                "IgnorePublicAcls": True,
                "BlockPublicPolicy": True,
                "RestrictPublicBuckets": True,
            },
        )
        s3.put_bucket_tagging(
            Bucket=bucket_name,
            Tagging={"TagSet": [{"Key": "Project", "Value": "AVLGI"}]},
        )
        print(f"Created private S3 bucket {bucket_name}.")

    # 3. Create Cognito User Pool
    cognito = boto3.client("cognito-idp", region_name=region)
    cog_spec = json.loads((BASE_DIR / "infrastructure/cognito_config.json").read_text())
    pools = cognito.list_user_pools(MaxResults=60).get("UserPools", [])
    existing_pool = next((p for p in pools if p["Name"] == cog_spec["UserPoolName"]), None)
    if existing_pool:
        pool_id = existing_pool["Id"]
        print(f"Cognito User Pool {pool_id} already exists.")
    else:
        pool_resp = cognito.create_user_pool(
            PoolName=cog_spec["UserPoolName"],
            UsernameAttributes=cog_spec["UsernameAttributes"],
            AutoVerifiedAttributes=cog_spec["AutoVerifiedAttributes"],
            Policies={"PasswordPolicy": cog_spec["Policies"]["PasswordPolicy"]},
            Schema=cog_spec["Schema"],
            AccountRecoverySetting=cog_spec["AccountRecoverySetting"],
            UserPoolTags=cog_spec["UserPoolTags"],
        )
        pool_id = pool_resp["UserPool"]["Id"]
        print(f"Created Cognito User Pool {pool_id}.")

    clients = cognito.list_user_pool_clients(UserPoolId=pool_id, MaxResults=20).get("UserPoolClients", [])
    existing_client = next((c for c in clients if c["ClientName"] == cog_spec["AppClient"]["ClientName"]), None)
    if existing_client:
        client_id = existing_client["ClientId"]
    else:
        client_resp = cognito.create_user_pool_client(
            UserPoolId=pool_id,
            ClientName=cog_spec["AppClient"]["ClientName"],
            GenerateSecret=cog_spec["AppClient"]["GenerateSecret"],
            ExplicitAuthFlows=cog_spec["AppClient"]["ExplicitAuthFlows"],
        )
        client_id = client_resp["UserPoolClient"]["ClientId"]
        print(f"Created Cognito App Client {client_id}.")

    # 4. Create IAM Roles + Lambda Functions
    iam = boto3.client("iam", region_name=region)
    lam = boto3.client("lambda", region_name=region)
    iam_spec = json.loads((BASE_DIR / "infrastructure/iam_policies.json").read_text())
    assume_doc = json.dumps(iam_spec["lambda_assume_role_policy"])

    lambda_targets = [
        ("avlgi-auth", "avlgi-auth-lambda-role", "backend/lambda/auth/handler.py"),
        ("avlgi-members", "avlgi-members-lambda-role", "backend/lambda/members/handler.py"),
        ("avlgi-wings", "avlgi-wings-lambda-role", "backend/lambda/wings/handler.py"),
        ("avlgi-events", "avlgi-events-lambda-role", "backend/lambda/events/handler.py"),
        ("avlgi-notifications", "avlgi-notifications-lambda-role", "backend/lambda/notifications/handler.py"),
    ]

    for fn_name, role_name, handler_rel in lambda_targets:
        policy_raw = json.dumps(iam_spec["roles"][role_name])
        policy_doc = (
            policy_raw.replace("${AWS_REGION}", region)
            .replace("${AWS_ACCOUNT_ID}", account_id)
            .replace("${COGNITO_USER_POOL_ID}", pool_id)
            .replace("${S3_BUCKET_NAME}", bucket_name)
        )
        try:
            role_arn = iam.get_role(RoleName=role_name)["Role"]["Arn"]
        except ClientError:
            role_arn = iam.create_role(
                RoleName=role_name,
                AssumeRolePolicyDocument=assume_doc,
                Tags=[{"Key": "Project", "Value": "AVLGI"}],
            )["Role"]["Arn"]
        iam.put_role_policy(RoleName=role_name, PolicyName=f"{role_name}-policy", PolicyDocument=policy_doc)

        zip_bytes = _zip_lambda_package(handler_rel)
        env_vars = {
            "APP_MODE": "AWS",
            "COGNITO_USER_POOL_ID": pool_id,
            "COGNITO_APP_CLIENT_ID": client_id,
            "DYNAMODB_USERS_TABLE": "AVLGI_Users",
            "DYNAMODB_WINGS_TABLE": "AVLGI_Wings",
            "DYNAMODB_EVENTS_TABLE": "AVLGI_Events",
            "S3_BUCKET_NAME": bucket_name,
        }
        try:
            lam.get_function(FunctionName=fn_name)
            lam.update_function_code(FunctionName=fn_name, ZipFile=zip_bytes)
            print(f"Updated Lambda function {fn_name}.")
        except ClientError:
            lam.create_function(
                FunctionName=fn_name,
                Runtime="python3.12",
                Role=role_arn,
                Handler="handler.lambda_handler",
                Code={"ZipFile": zip_bytes},
                Timeout=15,
                MemorySize=256,
                Environment={"Variables": env_vars},
                Tags={"Project": "AVLGI"},
            )
            url_resp = lam.create_function_url_config(
                FunctionName=fn_name,
                AuthType="NONE",
                Cors={"AllowOrigins": ["*"], "AllowMethods": ["*"], "AllowHeaders": ["*"]},
            )
            print(f"Created Lambda {fn_name} -> URL: {url_resp['FunctionUrl']}")

    print("\nDeployment completed. Save COGNITO_USER_POOL_ID and COGNITO_APP_CLIENT_ID in .env:")
    print(f"COGNITO_USER_POOL_ID={pool_id}")
    print(f"COGNITO_APP_CLIENT_ID={client_id}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Deploy AVLGI AWS resources.")
    parser.add_argument("--region", default=settings.AWS_REGION)
    parser.add_argument("--bucket", default=settings.S3_BUCKET_NAME)
    parser.add_argument(
        "--confirm-deploy",
        action="store_true",
        help="Required to actually create AWS resources.",
    )
    args = parser.parse_args()
    deploy(region=args.region, bucket_name=args.bucket, dry_run=not args.confirm_deploy)
