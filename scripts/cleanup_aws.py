"""Safely export AVLGI demonstration data and delete ONLY AVLGI-owned AWS resources."""

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from backend.config import settings

AVLGI_TABLES = ["AVLGI_Users", "AVLGI_Wings", "AVLGI_Events"]
AVLGI_LAMBDAS = [
    "avlgi-auth",
    "avlgi-members",
    "avlgi-wings",
    "avlgi-events",
    "avlgi-notifications",
]
AVLGI_ROLES = [
    "avlgi-auth-lambda-role",
    "avlgi-members-lambda-role",
    "avlgi-wings-lambda-role",
    "avlgi-events-lambda-role",
    "avlgi-notifications-lambda-role",
    "avlgi-stepfunctions-role",
]


def export_dynamodb_tables(ddb_resource, export_dir: Path) -> None:
    export_dir.mkdir(parents=True, exist_ok=True)
    for table_name in AVLGI_TABLES:
        try:
            table = ddb_resource.Table(table_name)
            items = []
            resp = table.scan()
            items.extend(resp.get("Items", []))
            while "LastEvaluatedKey" in resp:
                resp = table.scan(ExclusiveStartKey=resp["LastEvaluatedKey"])
                items.extend(resp.get("Items", []))
            out_file = export_dir / f"{table_name}.json"
            out_file.write_text(json.dumps(items, indent=2, default=str), encoding="utf-8")
            print(f"Exported {len(items)} items from {table_name} -> {out_file}")
        except Exception as exc:
            print(f"Skipped export for {table_name}: {exc}")


def cleanup(region: str, bucket_name: str, dry_run: bool) -> None:
    print(f"AVLGI AWS Cleanup Plan (Region: {region}, Dry Run: {dry_run})")
    print("Only explicitly named AVLGI resources will be targeted:")
    print(f" - DynamoDB Tables: {', '.join(AVLGI_TABLES)}")
    print(f" - S3 Bucket (objects deleted before bucket): {bucket_name}")
    print(f" - Lambda Functions: {', '.join(AVLGI_LAMBDAS)}")
    print(f" - IAM Roles: {', '.join(AVLGI_ROLES)}")
    print(" - Cognito User Pool: AVLGI-Users-Pool")
    print(" - Step Functions State Machine: avlgi-event-publication")

    if dry_run:
        print("\n[DRY RUN] No AWS resources were deleted. Pass --confirm-cleanup to execute.")
        return

    import boto3
    from botocore.exceptions import ClientError

    export_dir = BASE_DIR / "exports" / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    ddb_res = boto3.resource("dynamodb", region_name=region)
    ddb_client = boto3.client("dynamodb", region_name=region)
    export_dynamodb_tables(ddb_res, export_dir)

    # 1. Empty & Delete S3 Bucket
    s3 = boto3.resource("s3", region_name=region)
    s3_client = boto3.client("s3", region_name=region)
    try:
        s3_client.head_bucket(Bucket=bucket_name)
        bucket = s3.Bucket(bucket_name)
        bucket.objects.all().delete()
        bucket.object_versions.all().delete()
        s3_client.delete_bucket(Bucket=bucket_name)
        print(f"Deleted S3 bucket {bucket_name} and all its objects.")
    except ClientError as exc:
        print(f"S3 cleanup note ({bucket_name}): {exc.response['Error']['Code']}")

    # 2. Delete Step Functions State Machine named avlgi-event-publication
    sfn = boto3.client("stepfunctions", region_name=region)
    for sm in sfn.list_state_machines().get("stateMachines", []):
        if sm["name"] == "avlgi-event-publication":
            sfn.delete_state_machine(stateMachineArn=sm["stateMachineArn"])
            print(f"Deleted Step Functions state machine {sm['name']}.")

    # 3. Delete Lambda Functions & Function URLs
    lam = boto3.client("lambda", region_name=region)
    for fn in AVLGI_LAMBDAS:
        try:
            lam.delete_function_url_config(FunctionName=fn)
        except ClientError:
            pass
        try:
            lam.delete_function(FunctionName=fn)
            print(f"Deleted Lambda function {fn}.")
        except ClientError:
            pass

    # 4. Delete AVLGI IAM Roles (inline policies first)
    iam = boto3.client("iam", region_name=region)
    for role_name in AVLGI_ROLES:
        try:
            policies = iam.list_role_policies(RoleName=role_name).get("PolicyNames", [])
            for pol in policies:
                iam.delete_role_policy(RoleName=role_name, PolicyName=pol)
            iam.delete_role(RoleName=role_name)
            print(f"Deleted IAM role {role_name}.")
        except ClientError:
            pass

    # 5. Delete Cognito User Pool named AVLGI-Users-Pool
    cognito = boto3.client("cognito-idp", region_name=region)
    for pool in cognito.list_user_pools(MaxResults=60).get("UserPools", []):
        if pool["Name"] == "AVLGI-Users-Pool":
            cognito.delete_user_pool(UserPoolId=pool["Id"])
            print(f"Deleted Cognito User Pool {pool['Id']}.")

    # 6. Delete AVLGI DynamoDB Tables
    for tname in AVLGI_TABLES:
        try:
            ddb_client.delete_table(TableName=tname)
            print(f"Deleted DynamoDB table {tname}.")
        except ClientError:
            pass

    print(f"\nAVLGI cleanup completed. Exported data saved in {export_dir}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Clean up ONLY AVLGI AWS resources.")
    parser.add_argument("--region", default=settings.AWS_REGION)
    parser.add_argument("--bucket", default=settings.S3_BUCKET_NAME)
    parser.add_argument(
        "--confirm-cleanup",
        action="store_true",
        help="Required to actually delete AVLGI AWS resources.",
    )
    args = parser.parse_args()
    cleanup(region=args.region, bucket_name=args.bucket, dry_run=not args.confirm_cleanup)
