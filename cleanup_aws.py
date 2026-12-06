"""Manifest-driven safe cleanup for AVLGI AWS resources."""

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from backend.services.aws_deployment_utils import (
    DEFAULT_MANIFEST_PATH,
    create_boto3_session,
    load_manifest,
    remove_local_aws_env,
    save_manifest,
    verify_aws_identity,
)


def validate_manifest_ownership(manifest: Dict[str, Any]) -> List[str]:
    """Ensure manifest targets only AVLGI-owned resources before deletion."""
    errors: List[str] = []
    if manifest.get("project") != "AVLGI":
        errors.append("Manifest 'project' is not 'AVLGI'.")
    prefix = manifest.get("resource_prefix", "")
    if not prefix:
        errors.append("Manifest is missing 'resource_prefix'.")
    bucket = manifest.get("s3_bucket", "")
    if bucket and prefix not in bucket and "avlgi" not in bucket:
        errors.append(f"Refusing to delete S3 bucket '{bucket}': does not match AVLGI/prefix '{prefix}'.")
    for fn in manifest.get("lambda_functions", {}).values():
        if not fn.startswith(prefix):
            errors.append(f"Refusing to delete Lambda '{fn}': does not start with '{prefix}'.")
    for role in manifest.get("iam_roles", {}).values():
        if not role.startswith(prefix):
            errors.append(f"Refusing to delete IAM role '{role}': does not start with '{prefix}'.")
    sm_name = manifest.get("state_machine_name", "")
    if sm_name and not sm_name.startswith(prefix):
        errors.append(f"Refusing to delete Step Function '{sm_name}': does not start with '{prefix}'.")
    return errors


def format_cleanup_plan(manifest: Dict[str, Any]) -> List[str]:
    tables = list(manifest.get("dynamodb_tables", {}).values())
    lambdas = list(manifest.get("lambda_functions", {}).values())
    roles = list(manifest.get("iam_roles", {}).values())
    logs = list(manifest.get("cloudwatch_log_groups", []))
    lines = [
        "========================================================================",
        "AVLGI AWS CLEANUP PLAN (ONLY AVLGI-OWNED RESOURCES IN MANIFEST)",
        "========================================================================",
        f"AWS Account ID     : {manifest.get('account_id')}",
        f"AWS Profile        : {manifest.get('aws_profile', 'avlgi')}",
        f"Region             : {manifest.get('region')}",
        f"Resource Prefix    : {manifest.get('resource_prefix')}",
        "",
        "Resources that WILL BE PERMANENTLY DELETED:",
        f"  1. S3 Bucket (all objects & versions) : {manifest.get('s3_bucket')}",
        f"  2. Step Functions State Machine       : {manifest.get('state_machine_name')} ({manifest.get('state_machine_arn')})",
        f"  3. Lambda Functions & Function URLs   : {', '.join(lambdas)}",
        f"  4. DynamoDB Tables                    : {', '.join(tables)}",
        f"  5. Cognito User Pool & App Client     : {manifest.get('cognito_user_pool_id')} / {manifest.get('cognito_app_client_id')}",
        f"  6. IAM Roles & Inline Policies        : {', '.join(roles)}",
        f"  7. CloudWatch Log Groups              : {', '.join(logs)}",
        "  8. Local AWS Config Files             : frontend/.env*.local, .avlgi_aws_demo_credentials.txt, .env reset to LOCAL",
        "",
        "IMPORTANT BILLING NOTICE:",
        "  Deleting these AWS resources stops future ongoing charges for them,",
        "  but it does NOT refund any AWS charges already incurred.",
        "========================================================================",
    ]
    return lines


def export_dynamodb_tables(ddb_resource: Any, tables: List[str], export_dir: Path) -> None:
    export_dir.mkdir(parents=True, exist_ok=True)
    for table_name in tables:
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
            print(f"  [EXPORT] {len(items)} items from {table_name} -> {out_file}")
        except Exception as exc:
            print(f"  [SKIP EXPORT] {table_name}: {exc}")


def _empty_and_delete_s3_bucket(session: Any, region: str, bucket_name: str) -> None:
    from botocore.exceptions import ClientError

    s3_client = session.client("s3", region_name=region)
    s3_res = session.resource("s3", region_name=region)
    try:
        s3_client.head_bucket(Bucket=bucket_name)
    except ClientError as exc:
        code = exc.response.get("Error", {}).get("Code", "")
        if code in {"404", "NoSuchBucket"}:
            print(f"  [OK] S3 bucket {bucket_name} already absent.")
            return
        raise

    bucket = s3_res.Bucket(bucket_name)
    # Delete all object versions & delete markers (works whether versioning is enabled or not)
    paginator = s3_client.get_paginator("list_object_versions")
    for page in paginator.paginate(Bucket=bucket_name):
        to_delete = []
        for v in page.get("Versions", []):
            to_delete.append({"Key": v["Key"], "VersionId": v["VersionId"]})
        for dm in page.get("DeleteMarkers", []):
            to_delete.append({"Key": dm["Key"], "VersionId": dm["VersionId"]})
        if to_delete:
            s3_client.delete_objects(Bucket=bucket_name, Delete={"Objects": to_delete, "Quiet": True})

    bucket.objects.all().delete()
    s3_client.delete_bucket(Bucket=bucket_name)
    print(f"  [DELETED] S3 bucket {bucket_name} (including all objects and versions)")


def cleanup_aws(
    manifest_path: Path = DEFAULT_MANIFEST_PATH,
    profile: Optional[str] = None,
    region: Optional[str] = None,
    dry_run: bool = True,
    interactive: bool = False,
    skip_export: bool = False,
    keep_local_env: bool = False,
) -> Dict[str, Any]:
    manifest = load_manifest(manifest_path)
    ownership_errors = validate_manifest_ownership(manifest)
    if ownership_errors:
        raise ValueError("Ownership validation failed: " + "; ".join(ownership_errors))

    eff_profile = profile or manifest.get("aws_profile", "avlgi")
    eff_region = region or manifest.get("region", "ap-south-1")

    for line in format_cleanup_plan(manifest):
        print(line)

    if dry_run:
        print("\n[DRY RUN] No AWS resources were deleted. Pass --confirm-cleanup to execute.")
        return {"dry_run": True, "errors": [], "deleted": []}

    identity = verify_aws_identity(eff_profile, eff_region)
    if identity["account_id"] != manifest["account_id"]:
        raise RuntimeError(
            f"SAFETY STOP: Manifest belongs to AWS Account {manifest['account_id']}, "
            f"but profile '{eff_profile}' is authenticated as {identity['account_id']}. "
            "No resources were deleted."
        )
    print(f"Verified AWS Identity: Account {identity['account_id']} ({identity['arn']})")

    if interactive:
        answer = input(
            f"\nType DELETE to permanently delete ONLY the AVLGI resources above in account {identity['account_id']}: "
        ).strip()
        if answer != "DELETE":
            print("Cleanup cancelled by user. No resources were deleted.")
            return {"dry_run": True, "cancelled": True, "errors": [], "deleted": []}

    session = create_boto3_session(eff_profile, eff_region)
    from botocore.exceptions import ClientError

    deleted: List[str] = []
    errors: List[str] = []

    # 1. Export DynamoDB data before deleting
    tables = list(manifest.get("dynamodb_tables", {}).values())
    export_dir = BASE_DIR / "exports" / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    if not skip_export and tables:
        print("\nStep 1: Exporting DynamoDB tables locally before deletion...")
        ddb_res = session.resource("dynamodb", region_name=eff_region)
        export_dynamodb_tables(ddb_res, tables, export_dir)

    # 2. S3 Bucket (objects & versions first)
    print("\nStep 2: Deleting AVLGI S3 bucket and objects...")
    bucket_name = manifest.get("s3_bucket", "")
    if bucket_name:
        try:
            _empty_and_delete_s3_bucket(session, eff_region, bucket_name)
            deleted.append(f"s3:{bucket_name}")
        except Exception as exc:
            msg = f"S3 bucket {bucket_name}: {exc}"
            print(f"  [ERROR] {msg}")
            errors.append(msg)

    # 3. Step Functions State Machine
    print("\nStep 3: Deleting AVLGI Step Functions state machine...")
    sfn = session.client("stepfunctions", region_name=eff_region)
    sm_arn = manifest.get("state_machine_arn", "")
    if sm_arn:
        try:
            sfn.delete_state_machine(stateMachineArn=sm_arn)
            print(f"  [DELETED] Step Functions state machine: {sm_arn}")
            deleted.append(f"stepfunctions:{sm_arn}")
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code", "")
            if code == "StateMachineDoesNotExist":
                print(f"  [OK] State machine already absent: {sm_arn}")
            else:
                msg = f"Step Functions {sm_arn}: {exc}"
                print(f"  [ERROR] {msg}")
                errors.append(msg)

    # 4. Lambda Functions, Function URLs & Permissions
    print("\nStep 4: Deleting AVLGI Lambda functions and Function URLs...")
    lam = session.client("lambda", region_name=eff_region)
    for fn_name in manifest.get("lambda_functions", {}).values():
        try:
            try:
                lam.delete_function_url_config(FunctionName=fn_name)
            except ClientError:
                pass
            for stmt_id in ["FunctionUrlAllowPublicAccess", "FunctionUrlAllowPublicInvoke"]:
                try:
                    lam.remove_permission(FunctionName=fn_name, StatementId=stmt_id)
                except ClientError:
                    pass
            lam.delete_function(FunctionName=fn_name)
            print(f"  [DELETED] Lambda function & URL: {fn_name}")
            deleted.append(f"lambda:{fn_name}")
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") == "ResourceNotFoundException":
                print(f"  [OK] Lambda already absent: {fn_name}")
            else:
                msg = f"Lambda {fn_name}: {exc}"
                print(f"  [ERROR] {msg}")
                errors.append(msg)

    # 5. DynamoDB Tables
    print("\nStep 5: Deleting AVLGI DynamoDB tables...")
    ddb = session.client("dynamodb", region_name=eff_region)
    for tname in tables:
        try:
            ddb.delete_table(TableName=tname)
            print(f"  [DELETING] DynamoDB table {tname} (waiting for removal)...")
            ddb.get_waiter("table_not_exists").wait(TableName=tname)
            print(f"  [DELETED] DynamoDB table: {tname}")
            deleted.append(f"dynamodb:{tname}")
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") == "ResourceNotFoundException":
                print(f"  [OK] DynamoDB table already absent: {tname}")
            else:
                msg = f"DynamoDB {tname}: {exc}"
                print(f"  [ERROR] {msg}")
                errors.append(msg)

    # 6. Cognito App Client & User Pool
    print("\nStep 6: Deleting AVLGI Cognito User Pool & App Client...")
    cognito = session.client("cognito-idp", region_name=eff_region)
    pool_id = manifest.get("cognito_user_pool_id", "")
    client_id = manifest.get("cognito_app_client_id", "")
    if pool_id:
        if client_id:
            try:
                cognito.delete_user_pool_client(UserPoolId=pool_id, ClientId=client_id)
                print(f"  [DELETED] Cognito App Client: {client_id}")
            except ClientError:
                pass
        try:
            cognito.delete_user_pool(UserPoolId=pool_id)
            print(f"  [DELETED] Cognito User Pool: {pool_id}")
            deleted.append(f"cognito:{pool_id}")
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") == "ResourceNotFoundException":
                print(f"  [OK] Cognito User Pool already absent: {pool_id}")
            else:
                msg = f"Cognito {pool_id}: {exc}"
                print(f"  [ERROR] {msg}")
                errors.append(msg)

    # 7. IAM Roles & Policies
    print("\nStep 7: Deleting AVLGI IAM roles and inline policies...")
    iam = session.client("iam", region_name=eff_region)
    for role_name in manifest.get("iam_roles", {}).values():
        try:
            for pol in iam.list_role_policies(RoleName=role_name).get("PolicyNames", []):
                iam.delete_role_policy(RoleName=role_name, PolicyName=pol)
            for attached in iam.list_attached_role_policies(RoleName=role_name).get("AttachedPolicies", []):
                iam.detach_role_policy(RoleName=role_name, PolicyArn=attached["PolicyArn"])
            iam.delete_role(RoleName=role_name)
            print(f"  [DELETED] IAM role: {role_name}")
            deleted.append(f"iam:{role_name}")
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") == "NoSuchEntity":
                print(f"  [OK] IAM role already absent: {role_name}")
            else:
                msg = f"IAM role {role_name}: {exc}"
                print(f"  [ERROR] {msg}")
                errors.append(msg)

    # 8. CloudWatch Log Groups
    print("\nStep 8: Deleting AVLGI CloudWatch Log Groups...")
    logs = session.client("logs", region_name=eff_region)
    for lg in manifest.get("cloudwatch_log_groups", []):
        try:
            logs.delete_log_group(logGroupName=lg)
            print(f"  [DELETED] CloudWatch Log Group: {lg}")
            deleted.append(f"logs:{lg}")
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") == "ResourceNotFoundException":
                print(f"  [OK] CloudWatch Log Group already absent: {lg}")
            else:
                msg = f"CloudWatch {lg}: {exc}"
                print(f"  [ERROR] {msg}")
                errors.append(msg)

    # 9. Local AWS env cleanup
    cleaned_local: List[str] = []
    if not keep_local_env and not errors:
        print("\nStep 9: Removing deployment-generated local AWS configuration...")
        cleaned_local = remove_local_aws_env(BASE_DIR)
        for item in cleaned_local:
            print(f"  [CLEANED] {item}")
        if manifest_path.exists():
            archive_path = export_dir / "deployment_manifest.cleaned.json"
            export_dir.mkdir(parents=True, exist_ok=True)
            manifest_path.replace(archive_path)
            print(f"  [ARCHIVED] {manifest_path.name} -> {archive_path}")
    elif errors:
        manifest["last_cleanup_attempt"] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "deleted": deleted,
            "errors": errors,
        }
        save_manifest(manifest, manifest_path)
        print(f"\n[WARNING] Partial cleanup: {len(errors)} error(s). Manifest preserved at {manifest_path} for retry.")

    print("\nCleanup Summary:")
    print(f"  Deleted resource groups : {len(deleted)}")
    print(f"  Errors                  : {len(errors)}")
    print("  Reminder: Deleting resources stops future charges but does NOT refund prior AWS usage.")

    return {
        "dry_run": False,
        "deleted": deleted,
        "errors": errors,
        "cleaned_local": cleaned_local,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Safely delete ONLY AVLGI-owned AWS resources from manifest.")
    parser.add_argument("--manifest", default=str(DEFAULT_MANIFEST_PATH), help="Path to deployment_manifest.json")
    parser.add_argument("--profile", default=None, help="AWS CLI profile override")
    parser.add_argument("--region", default=None, help="AWS region override")
    parser.add_argument("--confirm-cleanup", action="store_true", help="Execute deletion (default is dry-run).")
    parser.add_argument("--yes", action="store_true", help="Skip interactive DELETE prompt when --confirm-cleanup is set.")
    parser.add_argument("--skip-export", action="store_true", help="Skip exporting DynamoDB tables before deletion.")
    parser.add_argument("--keep-local-env", action="store_true", help="Keep local .env and frontend/.env*.local files.")
    args = parser.parse_args()

    res = cleanup_aws(
        manifest_path=Path(args.manifest),
        profile=args.profile,
        region=args.region,
        dry_run=not args.confirm_cleanup,
        interactive=args.confirm_cleanup and not args.yes,
        skip_export=args.skip_export,
        keep_local_env=args.keep_local_env,
    )
    sys.exit(1 if res.get("errors") else 0)


if __name__ == "__main__":
    main()
