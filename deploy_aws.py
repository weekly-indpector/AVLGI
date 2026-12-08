"""Central AWS Deployment Orchestrator & Beginner-Friendly Wizard for AVLGI.

Safety guarantees:
- Uses AWS CLI's existing credential system (AWS_PROFILE, named profiles, SSO).
- Never accepts, asks for, or stores AWS access keys, secret keys, MFA codes, or passwords.
- Never silently falls back to another AWS profile or account.
- Displays full AWS account, region, resource list, and cost warnings before creating anything.
- Requires explicit confirmation (--confirm-deploy or typing DEPLOY in the wizard).
- Supports repeatable/idempotent deployment and safe partial-failure recovery via deployment_manifest.json.
"""

import argparse
import io
import json
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from backend.services.aws_deployment_utils import (
    COST_WARNING_LINES,
    DEFAULT_CONFIG_PATH,
    DEFAULT_MANIFEST_PATH,
    apply_template_vars,
    build_resource_plan,
    check_aws_cli,
    check_service_readiness,
    create_boto3_session,
    load_deploy_config,
    resolve_profile_and_region,
    save_deploy_config,
    save_manifest,
    utc_now_iso,
    validate_prefix,
    validate_region,
    verify_aws_identity,
    write_local_aws_env,
)
from backend.services.storage_service import validate_s3_bucket_name


def zip_lambda_package(handler_subpath: str) -> bytes:
    """Create a self-contained deployment zip for an AVLGI Lambda handler."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for folder in ["backend/models", "backend/services"]:
            for file_path in sorted((BASE_DIR / folder).rglob("*.py")):
                zf.write(file_path, file_path.relative_to(BASE_DIR))
        zf.write(BASE_DIR / "backend/__init__.py", "backend/__init__.py")
        zf.write(BASE_DIR / "backend/config.py", "backend/config.py")
        handler_file = BASE_DIR / handler_subpath
        if not handler_file.exists():
            raise FileNotFoundError(f"Missing Lambda handler file: {handler_file}")
        zf.write(handler_file, "handler.py")
    buf.seek(0)
    return buf.read()


def _retry_iam_propagation(fn: Callable[[], Any], label: str, max_attempts: int = 8) -> Any:
    """Retry AWS Lambda/StepFunctions calls that fail briefly due to IAM eventual consistency."""
    from botocore.exceptions import ClientError

    delay = 2.0
    for attempt in range(1, max_attempts + 1):
        try:
            return fn()
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code", "")
            msg = exc.response.get("Error", {}).get("Message", "")
            transient = (
                code in {"InvalidParameterValueException", "AccessDeniedException", "ResourceConflictException"}
                and (
                    "cannot be assumed" in msg.lower()
                    or "is not authorized" in msg.lower()
                    or "inprogress" in msg.lower()
                    or "role" in msg.lower()
                )
            )
            if transient and attempt < max_attempts:
                print(f"    Waiting {delay:.0f}s for AWS IAM/resource propagation ({label})...")
                time.sleep(delay)
                delay = min(delay * 1.5, 10.0)
                continue
            raise


def print_deployment_summary(
    identity: Dict[str, str],
    plan: Dict[str, Any],
    readiness: Optional[Dict[str, Any]] = None,
) -> None:
    tables = list(plan["dynamodb_tables"].values())
    lambdas = list(plan["lambda_functions"].values())
    roles = list(plan["iam_roles"].values())

    print("\n========================================================================")
    print("AVLGI AWS DEPLOYMENT REVIEW")
    print("========================================================================")
    print(f"AWS Profile       : {identity['profile']}")
    print(f"AWS Account ID    : {identity['account_id']}")
    print(f"Caller ARN        : {identity['arn']}")
    print(f"Target Region     : {plan['region']}")
    print(f"Environment       : {plan['environment']}")
    print(f"Resource Prefix   : {plan['resource_prefix']}")
    print("")
    print("AWS Resources Scoped Exclusively to AVLGI (no EC2/RDS/NAT/Docker):")
    print(f"  - DynamoDB Tables (PAY_PER_REQUEST) : {', '.join(tables)}")
    print(f"  - Private S3 Bucket (BlockPublic)   : {plan['s3_bucket']}")
    print(f"  - Cognito User Pool & Client        : {plan['cognito_user_pool_name']} / {plan['cognito_app_client_name']}")
    print(f"  - IAM Least-Privilege Roles (6)     : {', '.join(roles)}")
    print(f"  - Lambda Functions + URLs (5)       : {', '.join(lambdas)}")
    print(f"  - Step Functions State Machine      : {plan['state_machine_name']} (EXPRESS)")
    print(f"  - CloudWatch Log Groups (retention {plan['log_retention_days']}d): {len(plan['cloudwatch_log_groups'])} log groups")
    print(f"  - Tags Applied                      : Project=AVLGI, Environment={plan['env_tag']}")
    if readiness and readiness.get("warnings"):
        print("\nService/Quota Notices:")
        for w in readiness["warnings"]:
            print(f"  * {w}")
    print("")
    for line in COST_WARNING_LINES:
        print(line)
    print("========================================================================")


def build_sample_manifest(identity: Dict[str, str], plan: Dict[str, Any]) -> Dict[str, Any]:
    """Generate a dry-run preview manifest structure without creating AWS resources."""
    region = plan["region"]
    acct = identity["account_id"]
    return {
        "schema_version": "1.0",
        "project": "AVLGI",
        "dry_run_preview": True,
        "deployed_at": utc_now_iso(),
        "aws_profile": identity["profile"],
        "account_id": acct,
        "deployer_arn": identity["arn"],
        "region": region,
        "environment": plan["environment"],
        "resource_prefix": plan["resource_prefix"],
        "tags": plan["tags"],
        "s3_bucket": plan["s3_bucket"],
        "cognito_user_pool_id": f"{region}_PREVIEW",
        "cognito_app_client_id": "PREVIEW_CLIENT_ID",
        "dynamodb_tables": plan["dynamodb_tables"],
        "lambda_functions": plan["lambda_functions"],
        "lambda_function_urls": {
            k: f"https://<id>.lambda-url.{region}.on.aws/" for k in plan["lambda_functions"]
        },
        "iam_roles": plan["iam_roles"],
        "state_machine_name": plan["state_machine_name"],
        "state_machine_arn": f"arn:aws:states:{region}:{acct}:stateMachine:{plan['state_machine_name']}",
        "cloudwatch_log_groups": plan["cloudwatch_log_groups"],
    }


def _ensure_dynamodb_tables(session: Any, plan: Dict[str, Any]) -> None:
    from botocore.exceptions import ClientError

    ddb = session.client("dynamodb", region_name=plan["region"])
    specs = json.loads((BASE_DIR / "infrastructure/dynamodb_tables.json").read_text(encoding="utf-8"))["tables"]
    table_name_map = {
        "AVLGI_Users": plan["dynamodb_tables"]["users"],
        "AVLGI_Wings": plan["dynamodb_tables"]["wings"],
        "AVLGI_Events": plan["dynamodb_tables"]["events"],
    }
    tags = [{"Key": k, "Value": v} for k, v in plan["tags"].items()]

    for raw_spec in specs:
        spec = dict(raw_spec)
        tname = table_name_map.get(spec["TableName"], spec["TableName"])
        spec["TableName"] = tname
        spec["Tags"] = tags
        try:
            ddb.describe_table(TableName=tname)
            print(f"  [OK] DynamoDB table {tname} already exists.")
        except ClientError as exc:
            if exc.response["Error"]["Code"] == "ResourceNotFoundException":
                ddb.create_table(**spec)
                print(f"  [CREATING] DynamoDB table {tname} (waiting for ACTIVE)...")
            else:
                raise
        ddb.get_waiter("table_exists").wait(TableName=tname)
        print(f"  [READY] DynamoDB table {tname} is ACTIVE.")


def _ensure_private_s3_bucket(session: Any, plan: Dict[str, Any]) -> None:
    from botocore.exceptions import ClientError

    region = plan["region"]
    bucket_name = plan["s3_bucket"]
    s3 = session.client("s3", region_name=region)

    exists = False
    try:
        s3.head_bucket(Bucket=bucket_name)
        exists = True
        print(f"  [OK] S3 bucket {bucket_name} already exists.")
    except ClientError as exc:
        code = exc.response.get("Error", {}).get("Code", "")
        if code in {"403", "AccessDenied"}:
            raise RuntimeError(
                f"S3 bucket name '{bucket_name}' already exists in another AWS account or is inaccessible. "
                "Specify a unique --prefix or --bucket."
            ) from exc

    if not exists:
        create_kwargs: Dict[str, Any] = {"Bucket": bucket_name}
        if region != "us-east-1":
            create_kwargs["CreateBucketConfiguration"] = {"LocationConstraint": region}
        s3.create_bucket(**create_kwargs)
        s3.get_waiter("bucket_exists").wait(Bucket=bucket_name)
        print(f"  [CREATED] S3 bucket {bucket_name}")

    # Enforce Block Public Access, default encryption, CORS for presigned uploads, and tags
    s3.put_public_access_block(
        Bucket=bucket_name,
        PublicAccessBlockConfiguration={
            "BlockPublicAcls": True,
            "IgnorePublicAcls": True,
            "BlockPublicPolicy": True,
            "RestrictPublicBuckets": True,
        },
    )
    s3.put_bucket_encryption(
        Bucket=bucket_name,
        ServerSideEncryptionConfiguration={
            "Rules": [{"ApplyServerSideEncryptionByDefault": {"SSEAlgorithm": "AES256"}}]
        },
    )
    s3.put_bucket_cors(
        Bucket=bucket_name,
        CORSConfiguration={
            "CORSRules": [
                {
                    "AllowedHeaders": ["*"],
                    "AllowedMethods": ["GET", "PUT", "HEAD"],
                    "AllowedOrigins": plan["cors_allowed_origins"],
                    "ExposeHeaders": ["ETag"],
                    "MaxAgeSeconds": 3000,
                }
            ]
        },
    )
    s3.put_bucket_tagging(
        Bucket=bucket_name,
        Tagging={"TagSet": [{"Key": k, "Value": v} for k, v in plan["tags"].items()]},
    )
    print(f"  [READY] S3 bucket {bucket_name} secured (BlockPublicAccess=ALL TRUE, AES256, CORS, tagged).")


def _ensure_cognito(session: Any, plan: Dict[str, Any]) -> Tuple[str, str]:
    cognito = session.client("cognito-idp", region_name=plan["region"])
    cog_spec = json.loads((BASE_DIR / "infrastructure/cognito_config.json").read_text(encoding="utf-8"))
    pool_name = plan["cognito_user_pool_name"]
    client_name = plan["cognito_app_client_name"]

    pools = []
    paginator = cognito.get_paginator("list_user_pools")
    for page in paginator.paginate(MaxResults=60):
        pools.extend(page.get("UserPools", []))

    existing_pool = next((p for p in pools if p["Name"] == pool_name), None)
    if existing_pool:
        pool_id = existing_pool["Id"]
        print(f"  [OK] Cognito User Pool {pool_name} already exists ({pool_id}).")
    else:
        pool_resp = cognito.create_user_pool(
            PoolName=pool_name,
            UsernameAttributes=cog_spec["UsernameAttributes"],
            AutoVerifiedAttributes=cog_spec["AutoVerifiedAttributes"],
            Policies={"PasswordPolicy": cog_spec["Policies"]["PasswordPolicy"]},
            Schema=cog_spec["Schema"],
            AccountRecoverySetting=cog_spec["AccountRecoverySetting"],
            UserPoolTags=plan["tags"],
        )
        pool_id = pool_resp["UserPool"]["Id"]
        print(f"  [CREATED] Cognito User Pool {pool_name} ({pool_id}).")

    clients = cognito.list_user_pool_clients(UserPoolId=pool_id, MaxResults=60).get("UserPoolClients", [])
    existing_client = next((c for c in clients if c["ClientName"] == client_name), None)
    if existing_client:
        client_id = existing_client["ClientId"]
        print(f"  [OK] Cognito App Client {client_name} already exists ({client_id}).")
    else:
        client_resp = cognito.create_user_pool_client(
            UserPoolId=pool_id,
            ClientName=client_name,
            GenerateSecret=cog_spec["AppClient"]["GenerateSecret"],
            ExplicitAuthFlows=cog_spec["AppClient"]["ExplicitAuthFlows"],
        )
        client_id = client_resp["UserPoolClient"]["ClientId"]
        print(f"  [CREATED] Cognito App Client {client_name} ({client_id}).")

    return pool_id, client_id


def _ensure_log_groups(session: Any, plan: Dict[str, Any]) -> None:
    from botocore.exceptions import ClientError

    logs = session.client("logs", region_name=plan["region"])
    retention = plan["log_retention_days"]
    for lg in plan["cloudwatch_log_groups"]:
        try:
            logs.create_log_group(logGroupName=lg, tags=plan["tags"])
            print(f"  [CREATED] CloudWatch Log Group: {lg}")
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") == "ResourceAlreadyExistsException":
                print(f"  [OK] CloudWatch Log Group exists: {lg}")
            else:
                raise
        logs.put_retention_policy(logGroupName=lg, retentionInDays=retention)


def _ensure_iam_roles(session: Any, plan: Dict[str, Any], pool_id: str) -> Dict[str, str]:
    from botocore.exceptions import ClientError

    iam = session.client("iam", region_name=plan["region"])
    iam_spec = json.loads((BASE_DIR / "infrastructure/iam_policies.json").read_text(encoding="utf-8"))
    lambda_assume = json.dumps(iam_spec["lambda_assume_role_policy"])
    sfn_assume = json.dumps(iam_spec["stepfunctions_assume_role_policy"])
    tags = [{"Key": k, "Value": v} for k, v in plan["tags"].items()]

    replacements = {
        "AWS_REGION": plan["region"],
        "AWS_ACCOUNT_ID": plan["account_id"],
        "COGNITO_USER_POOL_ID": pool_id,
        "S3_BUCKET_NAME": plan["s3_bucket"],
        "LAMBDA_PREFIX": plan["resource_prefix"],
        "DYNAMODB_USERS_TABLE": plan["dynamodb_tables"]["users"],
        "DYNAMODB_WINGS_TABLE": plan["dynamodb_tables"]["wings"],
        "DYNAMODB_EVENTS_TABLE": plan["dynamodb_tables"]["events"],
        "STATE_MACHINE_NAME": plan["state_machine_name"],
    }

    role_arns: Dict[str, str] = {}
    created_any = False
    for template_key, actual_role_name in plan["iam_roles"].items():
        assume_doc = sfn_assume if "stepfunctions" in template_key else lambda_assume
        policy_raw = json.dumps(iam_spec["roles"][template_key])
        policy_doc = apply_template_vars(policy_raw, replacements)

        try:
            role_arn = iam.get_role(RoleName=actual_role_name)["Role"]["Arn"]
            print(f"  [OK] IAM role {actual_role_name} already exists.")
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") != "NoSuchEntity":
                raise
            role_arn = iam.create_role(
                RoleName=actual_role_name,
                AssumeRolePolicyDocument=assume_doc,
                Tags=tags,
            )["Role"]["Arn"]
            created_any = True
            print(f"  [CREATED] IAM role {actual_role_name}")

        iam.put_role_policy(
            RoleName=actual_role_name,
            PolicyName=f"{actual_role_name}-policy",
            PolicyDocument=policy_doc,
        )
        role_arns[template_key] = role_arn

    if created_any:
        print("  Waiting 8s for new IAM roles to propagate across AWS...")
        time.sleep(8)
    return role_arns


def _ensure_function_url_public(lam: Any, fn_name: str, cors_origins: List[str]) -> str:
    from botocore.exceptions import ClientError

    cors_cfg = {
        "AllowOrigins": cors_origins,
        "AllowMethods": ["GET", "POST", "PUT", "PATCH", "DELETE"],
        "AllowHeaders": ["content-type", "authorization"],
        "MaxAge": 3600,
    }
    try:
        url_resp = lam.get_function_url_config(FunctionName=fn_name)
        lam.update_function_url_config(FunctionName=fn_name, AuthType="NONE", Cors=cors_cfg)
        fn_url = url_resp["FunctionUrl"]
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") != "ResourceNotFoundException":
            raise
        url_resp = lam.create_function_url_config(FunctionName=fn_name, AuthType="NONE", Cors=cors_cfg)
        fn_url = url_resp["FunctionUrl"]

    # Statement 1: lambda:InvokeFunctionUrl
    try:
        lam.add_permission(
            FunctionName=fn_name,
            StatementId="FunctionUrlAllowPublicAccess",
            Action="lambda:InvokeFunctionUrl",
            Principal="*",
            FunctionUrlAuthType="NONE",
        )
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") != "ResourceConflictException":
            raise

    # Statement 2: lambda:InvokeFunction with InvokedViaFunctionUrl=True
    try:
        lam.add_permission(
            FunctionName=fn_name,
            StatementId="FunctionUrlAllowPublicInvoke",
            Action="lambda:InvokeFunction",
            Principal="*",
            InvokedViaFunctionUrl=True,
        )
    except TypeError:
        # Older botocore fallback if InvokedViaFunctionUrl arg unavailable
        pass
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") != "ResourceConflictException":
            raise

    return fn_url


def _ensure_lambdas(
    session: Any,
    plan: Dict[str, Any],
    role_arns: Dict[str, str],
    pool_id: str,
    client_id: str,
    step_function_arn: str = "",
) -> Tuple[Dict[str, str], Dict[str, str]]:
    from botocore.exceptions import ClientError

    lam = session.client("lambda", region_name=plan["region"])
    # NOTE: Never set reserved AWS_REGION in Lambda Environment Variables; AWS injects it automatically.
    base_env = {
        "APP_MODE": "AWS",
        "COGNITO_USER_POOL_ID": pool_id,
        "COGNITO_APP_CLIENT_ID": client_id,
        "DYNAMODB_USERS_TABLE": plan["dynamodb_tables"]["users"],
        "DYNAMODB_WINGS_TABLE": plan["dynamodb_tables"]["wings"],
        "DYNAMODB_EVENTS_TABLE": plan["dynamodb_tables"]["events"],
        "S3_BUCKET_NAME": plan["s3_bucket"],
        "STEP_FUNCTION_ARN": step_function_arn,
        "CORS_ALLOWED_ORIGIN": plan["cors_allowed_origins"][0] if plan["cors_allowed_origins"] else "*",
    }

    targets = [
        ("auth", "avlgi-auth-lambda-role", "backend/lambda/auth/handler.py"),
        ("members", "avlgi-members-lambda-role", "backend/lambda/members/handler.py"),
        ("wings", "avlgi-wings-lambda-role", "backend/lambda/wings/handler.py"),
        ("events", "avlgi-events-lambda-role", "backend/lambda/events/handler.py"),
        ("notifications", "avlgi-notifications-lambda-role", "backend/lambda/notifications/handler.py"),
    ]

    fn_arns: Dict[str, str] = {}
    fn_urls: Dict[str, str] = {}

    for key, role_tpl, handler_rel in targets:
        fn_name = plan["lambda_functions"][key]
        role_arn = role_arns[role_tpl]
        zip_bytes = zip_lambda_package(handler_rel)

        try:
            lam.get_function(FunctionName=fn_name)
            lam.get_waiter("function_active_v2").wait(FunctionName=fn_name)
            upd = lam.update_function_code(FunctionName=fn_name, ZipFile=zip_bytes)
            lam.get_waiter("function_updated_v2").wait(FunctionName=fn_name)
            _retry_iam_propagation(
                lambda: lam.update_function_configuration(
                    FunctionName=fn_name,
                    Role=role_arn,
                    Timeout=20,
                    MemorySize=256,
                    Environment={"Variables": base_env},
                ),
                label=f"update {fn_name}",
            )
            lam.get_waiter("function_updated_v2").wait(FunctionName=fn_name)
            fn_arns[key] = upd["FunctionArn"]
            print(f"  [UPDATED] Lambda {fn_name}")
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") != "ResourceNotFoundException":
                raise
            created = _retry_iam_propagation(
                lambda: lam.create_function(
                    FunctionName=fn_name,
                    Runtime="python3.12",
                    Role=role_arn,
                    Handler="handler.lambda_handler",
                    Code={"ZipFile": zip_bytes},
                    Timeout=20,
                    MemorySize=256,
                    Environment={"Variables": base_env},
                    Tags=plan["tags"],
                ),
                label=f"create {fn_name}",
            )
            lam.get_waiter("function_active_v2").wait(FunctionName=fn_name)
            fn_arns[key] = created["FunctionArn"]
            print(f"  [CREATED] Lambda {fn_name}")

        fn_url = _ensure_function_url_public(lam, fn_name, plan["cors_allowed_origins"])
        fn_urls[key] = fn_url
        print(f"  [READY] Function URL ({key}): {fn_url}")

    return fn_arns, fn_urls


def _ensure_step_function(session: Any, plan: Dict[str, Any], role_arns: Dict[str, str]) -> str:
    sfn = session.client("stepfunctions", region_name=plan["region"])
    raw_asl = (BASE_DIR / "infrastructure/step_function_event_pub.json").read_text(encoding="utf-8")
    asl_def = apply_template_vars(
        raw_asl,
        {
            "AWS_REGION": plan["region"],
            "AWS_ACCOUNT_ID": plan["account_id"],
            "LAMBDA_PREFIX": plan["resource_prefix"],
        },
    )
    sm_name = plan["state_machine_name"]
    sfn_role_arn = role_arns["avlgi-stepfunctions-role"]
    vended_lg = f"/aws/vendedlogs/states/{sm_name}"
    lg_arn = f"arn:aws:logs:{plan['region']}:{plan['account_id']}:log-group:{vended_lg}:*"
    logging_cfg = {
        "level": "ALL",
        "includeExecutionData": True,
        "destinations": [{"cloudWatchLogsLogGroup": {"logGroupArn": lg_arn}}],
    }

    existing_sm = None
    paginator = sfn.get_paginator("list_state_machines")
    for page in paginator.paginate():
        for sm in page.get("stateMachines", []):
            if sm["name"] == sm_name:
                existing_sm = sm
                break
        if existing_sm:
            break

    if existing_sm:
        sm_arn = existing_sm["stateMachineArn"]
        _retry_iam_propagation(
            lambda: sfn.update_state_machine(
                stateMachineArn=sm_arn,
                definition=asl_def,
                roleArn=sfn_role_arn,
                loggingConfiguration=logging_cfg,
            ),
            label=f"update state machine {sm_name}",
        )
        print(f"  [UPDATED] Step Functions EXPRESS state machine: {sm_arn}")
    else:
        resp = _retry_iam_propagation(
            lambda: sfn.create_state_machine(
                name=sm_name,
                definition=asl_def,
                roleArn=sfn_role_arn,
                type="EXPRESS",
                loggingConfiguration=logging_cfg,
                tags=[{"key": k, "value": v} for k, v in plan["tags"].items()],
            ),
            label=f"create state machine {sm_name}",
        )
        sm_arn = resp["stateMachineArn"]
        print(f"  [CREATED] Step Functions EXPRESS state machine: {sm_arn}")

    return sm_arn


def _update_events_lambda_sfn_arn(
    session: Any,
    plan: Dict[str, Any],
    pool_id: str,
    client_id: str,
    sm_arn: str,
) -> None:
    lam = session.client("lambda", region_name=plan["region"])
    fn_name = plan["lambda_functions"]["events"]
    env_vars = {
        "APP_MODE": "AWS",
        "COGNITO_USER_POOL_ID": pool_id,
        "COGNITO_APP_CLIENT_ID": client_id,
        "DYNAMODB_USERS_TABLE": plan["dynamodb_tables"]["users"],
        "DYNAMODB_WINGS_TABLE": plan["dynamodb_tables"]["wings"],
        "DYNAMODB_EVENTS_TABLE": plan["dynamodb_tables"]["events"],
        "S3_BUCKET_NAME": plan["s3_bucket"],
        "STEP_FUNCTION_ARN": sm_arn,
        "CORS_ALLOWED_ORIGIN": plan["cors_allowed_origins"][0] if plan["cors_allowed_origins"] else "*",
    }
    lam.get_waiter("function_active_v2").wait(FunctionName=fn_name)
    lam.update_function_configuration(FunctionName=fn_name, Environment={"Variables": env_vars})
    lam.get_waiter("function_updated_v2").wait(FunctionName=fn_name)
    print(f"  [READY] Wired STEP_FUNCTION_ARN into {fn_name}.")


def build_frontend_production() -> None:
    fe_dir = BASE_DIR / "frontend"
    npm_cmd = shutil.which("npm") or "npm"
    if not (fe_dir / "node_modules").exists():
        print("  Installing frontend npm dependencies...")
        subprocess.run([npm_cmd, "install"], cwd=fe_dir, check=True)
    print("  Building frontend production bundle with AWS endpoints...")
    subprocess.run([npm_cmd, "run", "build"], cwd=fe_dir, check=True)
    print("  [READY] Frontend production build completed (frontend/dist).")


def deploy(
    profile: Optional[str] = None,
    region: Optional[str] = None,
    prefix: Optional[str] = None,
    environment: Optional[str] = None,
    bucket: Optional[str] = None,
    config_path: Optional[Path] = None,
    manifest_path: Path = DEFAULT_MANIFEST_PATH,
    dry_run: bool = True,
    interactive: bool = False,
    skip_seed: bool = False,
    skip_frontend: bool = False,
    skip_verify: bool = False,
    cognito_scope: Optional[str] = None,
    non_interactive_seed: bool = False,
) -> Dict[str, Any]:
    cli_ok, cli_ver, cli_major, cli_msg = check_aws_cli()
    print(cli_msg)
    if not cli_ok:
        raise RuntimeError(cli_msg)

    cfg = load_deploy_config(config_path)
    eff_profile, eff_region = resolve_profile_and_region(profile, region, cfg)
    eff_prefix = (prefix or cfg.get("resource_prefix") or "avlgi-demo").strip()
    eff_env = (environment or cfg.get("environment") or "demo").strip()
    eff_scope = (cognito_scope or cfg.get("cognito_seed_scope") or "all").strip()

    if interactive:
        print("\n--- AVLGI AWS Deployment Wizard ---")
        print("Note: This wizard uses your AWS CLI profile (never asks for AWS passwords, MFA codes, or keys).")
        entered_profile = input(f"AWS CLI profile name [{eff_profile}]: ").strip()
        if entered_profile:
            eff_profile = entered_profile
        entered_region = input(f"AWS region [{eff_region}]: ").strip()
        if entered_region:
            eff_region = entered_region
        entered_prefix = input(f"Resource prefix [{eff_prefix}]: ").strip()
        if entered_prefix:
            eff_prefix = entered_prefix
        entered_env = input(f"Environment tag [{eff_env}]: ").strip()
        if entered_env:
            eff_env = entered_env

    ok_p, err_p = validate_prefix(eff_prefix)
    if not ok_p:
        raise ValueError(err_p)
    ok_r, err_r = validate_region(eff_region)
    if not ok_r:
        raise ValueError(err_r)
    if bucket:
        ok_b, err_b = validate_s3_bucket_name(bucket)
        if not ok_b:
            raise ValueError(err_b)

    print(f"\nVerifying AWS identity for profile '{eff_profile}' in '{eff_region}'...")
    identity = verify_aws_identity(eff_profile, eff_region)
    print(f"  Authenticated Account ID : {identity['account_id']}")
    print(f"  Principal ARN            : {identity['arn']}")

    if interactive:
        acct_ok = input(
            f"\nConfirm this is the correct AWS account ({identity['account_id']}) and region ({eff_region})? [y/N]: "
        ).strip().lower()
        if acct_ok not in {"y", "yes"}:
            print("Deployment aborted because AWS account was not confirmed.")
            return {"dry_run": True, "cancelled": True}

    session = create_boto3_session(eff_profile, eff_region)
    readiness = check_service_readiness(session, eff_region)
    if not readiness["all_services_available"]:
        raise RuntimeError("Required AWS services are not available in this region: " + str(readiness["services"]))

    plan = build_resource_plan(
        account_id=identity["account_id"],
        region=eff_region,
        prefix=eff_prefix,
        environment=eff_env,
        config=cfg,
        bucket_override=bucket,
    )
    print_deployment_summary(identity, plan, readiness)

    if dry_run:
        sample = build_sample_manifest(identity, plan)
        print("\n[DRY RUN] No AWS resources were created or modified.")
        print("Pass --confirm-deploy (or run wizard and confirm DEPLOY) to execute.")
        return {"dry_run": True, "identity": identity, "plan": plan, "sample_manifest": sample}

    if interactive:
        confirm = input("\nType DEPLOY to create/update the AVLGI AWS resources listed above: ").strip()
        if confirm != "DEPLOY":
            print("Deployment cancelled by user. No AWS resources were created.")
            return {"dry_run": True, "cancelled": True}

    # Persist sanitized deployment_config.json (no secrets)
    updated_cfg = dict(cfg)
    updated_cfg.update(
        {
            "aws_profile": eff_profile,
            "region": eff_region,
            "environment": eff_env,
            "resource_prefix": eff_prefix,
            "s3_bucket_name": plan["s3_bucket"],
            "cognito_seed_scope": eff_scope,
        }
    )
    save_deploy_config(updated_cfg, DEFAULT_CONFIG_PATH)

    manifest: Dict[str, Any] = {
        "schema_version": "1.0",
        "project": "AVLGI",
        "deployed_at": utc_now_iso(),
        "aws_profile": eff_profile,
        "account_id": identity["account_id"],
        "deployer_arn": identity["arn"],
        "region": eff_region,
        "environment": eff_env,
        "resource_prefix": eff_prefix,
        "tags": plan["tags"],
        "s3_bucket": plan["s3_bucket"],
        "cognito_user_pool_id": "",
        "cognito_app_client_id": "",
        "dynamodb_tables": plan["dynamodb_tables"],
        "lambda_functions": plan["lambda_functions"],
        "lambda_function_urls": {},
        "iam_roles": plan["iam_roles"],
        "state_machine_name": plan["state_machine_name"],
        "state_machine_arn": "",
        "cloudwatch_log_groups": plan["cloudwatch_log_groups"],
        "status": "IN_PROGRESS",
    }
    save_manifest(manifest, manifest_path)

    try:
        print("\n[1/9] Provisioning DynamoDB tables...")
        _ensure_dynamodb_tables(session, plan)

        print("\n[2/9] Provisioning private S3 bucket...")
        _ensure_private_s3_bucket(session, plan)

        print("\n[3/9] Provisioning Cognito User Pool & App Client...")
        pool_id, client_id = _ensure_cognito(session, plan)
        manifest["cognito_user_pool_id"] = pool_id
        manifest["cognito_app_client_id"] = client_id
        save_manifest(manifest, manifest_path)

        print("\n[4/9] Provisioning CloudWatch Log Groups...")
        _ensure_log_groups(session, plan)

        print("\n[5/9] Provisioning least-privilege IAM roles...")
        role_arns = _ensure_iam_roles(session, plan, pool_id)

        print("\n[6/9] Deploying Lambda functions & Function URLs...")
        _, fn_urls = _ensure_lambdas(session, plan, role_arns, pool_id, client_id)
        manifest["lambda_function_urls"] = fn_urls
        save_manifest(manifest, manifest_path)

        print("\n[7/9] Deploying Step Functions Express state machine & wiring Events Lambda...")
        sm_arn = _ensure_step_function(session, plan, role_arns)
        manifest["state_machine_arn"] = sm_arn
        _update_events_lambda_sfn_arn(session, plan, pool_id, client_id, sm_arn)
        manifest["status"] = "DEPLOYED"
        manifest["deployed_at"] = utc_now_iso()
        save_manifest(manifest, manifest_path)

        print("\n[8/9] Writing local AWS endpoint configuration & building frontend...")
        root_env, fe_envs = write_local_aws_env(manifest, BASE_DIR)
        print(f"  [OK] Updated {root_env.name} and {', '.join(str(p.relative_to(BASE_DIR)) for p in fe_envs)}")
        if not skip_frontend:
            build_frontend_production()

        if not skip_seed:
            print("\n[9/9] Seeding synthetic AVLGI demo data into DynamoDB & Cognito...")
            from seed_aws_data import seed_aws

            seed_aws(
                profile=eff_profile,
                region=eff_region,
                manifest_path=manifest_path,
                scope=eff_scope,
                non_interactive=non_interactive_seed or (not interactive),
            )
        else:
            print("\n[9/9] Skipping demo seed (--skip-seed).")

        verified = True
        if not skip_verify:
            print("\nRunning post-deployment AWS verification...")
            from verify_aws import verify_aws_deployment

            verified = verify_aws_deployment(
                manifest_path=manifest_path,
                profile=eff_profile,
                region=eff_region,
                check_seed=not skip_seed,
                check_http=True,
            )

        print("\n========================================================================")
        print("AVLGI AWS DEPLOYMENT COMPLETE" + ("" if verified else " (WITH VERIFICATION WARNINGS)"))
        print("========================================================================")
        print(f"Manifest saved   : {manifest_path}")
        print("Live Lambda URLs :")
        for k, u in fn_urls.items():
            print(f"  - {k:14s}: {u}")
        print("\nTo open the AVLGI web app connected to your live AWS backend:")
        print("  ./start_aws_frontend.sh")
        print("  (Then open http://127.0.0.1:4173 in your browser)")
        if not skip_seed:
            print("\nDemo account emails (password saved ONLY in .avlgi_aws_demo_credentials.txt):")
            print("  - Super Admin : superadmin@avlgi-demo.org")
            print("  - Wing Admin  : admin.jayanagar@avlgi-demo.org")
            print("  - Member      : harini.murthy.1@avlgi-demo.org")
        print("\nWhen finished demonstrating, run cleanup to avoid ongoing AWS charges:")
        print("  python3 cleanup_aws.py")
        print("========================================================================")
        return {"dry_run": False, "manifest": manifest, "verified": verified}
    except Exception as exc:
        manifest["status"] = "PARTIAL_FAILURE"
        manifest["last_error"] = str(exc)
        save_manifest(manifest, manifest_path)
        print(f"\n[ERROR] Deployment interrupted: {exc}", file=sys.stderr)
        print(
            f"Partial resources were recorded in {manifest_path}. "
            "You can safely re-run deployment to resume or run 'python3 cleanup_aws.py' to clean up.",
            file=sys.stderr,
        )
        raise


def main() -> None:
    parser = argparse.ArgumentParser(description="AVLGI AWS Deployment Orchestrator & Interactive Wizard")
    parser.add_argument("command", nargs="?", choices=["wizard", "deploy"], default="deploy")
    parser.add_argument("--profile", default=None, help="AWS CLI profile (default: AWS_PROFILE or 'avlgi')")
    parser.add_argument("--region", default=None, help="AWS region (default: ap-south-1)")
    parser.add_argument("--prefix", default=None, help="Resource prefix (default: avlgi-demo)")
    parser.add_argument("--env", default=None, help="Environment tag (default: demo)")
    parser.add_argument("--bucket", default=None, help="Optional custom globally-unique S3 bucket name")
    parser.add_argument("--config", default=None, help="Path to deployment_config.json")
    parser.add_argument("--manifest", default=str(DEFAULT_MANIFEST_PATH), help="Path to deployment_manifest.json")
    parser.add_argument("--dry-run", action="store_true", help="Preview plan without creating AWS resources")
    parser.add_argument("--confirm-deploy", action="store_true", help="Create/update AWS resources")
    parser.add_argument("--skip-seed", action="store_true", help="Skip seeding synthetic demo data")
    parser.add_argument("--skip-frontend", action="store_true", help="Skip building frontend bundle")
    parser.add_argument("--skip-verify", action="store_true", help="Skip post-deploy verification")
    parser.add_argument("--cognito-scope", choices=["all", "showcase"], default=None)
    parser.add_argument("--non-interactive-seed", action="store_true", help="Auto-generate demo password without prompt")
    args = parser.parse_args()

    is_wizard = args.command == "wizard"
    effective_dry_run = args.dry_run or (not is_wizard and not args.confirm_deploy)

    deploy(
        profile=args.profile,
        region=args.region,
        prefix=args.prefix,
        environment=args.env,
        bucket=args.bucket,
        config_path=Path(args.config) if args.config else None,
        manifest_path=Path(args.manifest),
        dry_run=effective_dry_run,
        interactive=is_wizard and not args.dry_run,
        skip_seed=args.skip_seed,
        skip_frontend=args.skip_frontend,
        skip_verify=args.skip_verify,
        cognito_scope=args.cognito_scope,
        non_interactive_seed=args.non_interactive_seed,
    )


if __name__ == "__main__":
    main()
