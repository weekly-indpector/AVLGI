"""Shared AWS portability, identity validation, resource naming, and manifest utilities."""

import json
import os
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from backend.services.storage_service import validate_s3_bucket_name

BASE_DIR = Path(__file__).resolve().parent.parent.parent
DEFAULT_MANIFEST_PATH = BASE_DIR / "deployment_manifest.json"
DEFAULT_CONFIG_PATH = BASE_DIR / "deployment_config.json"
EXAMPLE_CONFIG_PATH = BASE_DIR / "deployment_config.example.json"
DEMO_CREDENTIALS_FILE = BASE_DIR / ".avlgi_aws_demo_credentials.txt"

PREFIX_RE = re.compile(r"^[a-z][a-z0-9-]{1,18}[a-z0-9]$")
REGION_RE = re.compile(r"^[a-z]{2}(-[a-z]+)+-\d+$")

FORBIDDEN_CONFIG_KEYS = {
    "aws_access_key_id",
    "aws_secret_access_key",
    "aws_session_token",
    "secret_key",
    "access_key",
    "password",
    "mfa_code",
}

DEFAULT_CONFIG: Dict[str, Any] = {
    "aws_profile": "avlgi",
    "region": "ap-south-1",
    "environment": "demo",
    "resource_prefix": "avlgi-demo",
    "s3_bucket_name": "",
    "dynamodb_tables": {
        "users": "AVLGI_Users",
        "wings": "AVLGI_Wings",
        "events": "AVLGI_Events",
    },
    "cors_allowed_origins": ["*"],
    "log_retention_days": 14,
    "seed_demo_data": True,
    "cognito_seed_scope": "all",
}

COST_WARNING_LINES = [
    "IMPORTANT BILLING & COST NOTICE:",
    "- Do NOT assume your AWS account is Free Tier eligible or has AWS credits.",
    "- AWS charges depend on your account eligibility, selected region, API usage, storage, and current AWS pricing.",
    "- Serverless components deployed by AVLGI (pay-per-use; NO EC2, NO RDS, NO NAT Gateways, NO Docker):",
    "  1. Amazon DynamoDB (3 tables, PAY_PER_REQUEST): billed per read/write request & GB stored.",
    "  2. AWS Lambda (5 functions + Function URLs): billed per invocation & GB-second compute.",
    "  3. Amazon S3 (1 private bucket): billed per GB stored, requests, and data transfer.",
    "  4. Amazon Cognito (1 User Pool + App Client): billed by Monthly Active Users (MAUs) beyond tier thresholds.",
    "  5. AWS Step Functions (1 EXPRESS state machine): billed per state transition/execution & duration.",
    "  6. Amazon CloudWatch Logs (14-day retention): billed per GB ingested and archived.",
    "- Remember to run cleanup_aws.py after your demonstration. Deleting resources stops future charges,",
    "  but does NOT refund charges already incurred.",
]


def validate_prefix(prefix: str) -> Tuple[bool, str]:
    p = (prefix or "").strip()
    if not PREFIX_RE.match(p):
        return (
            False,
            "Resource prefix must be 3-20 characters, start with a lowercase letter, "
            "end with a lowercase letter or digit, and contain only lowercase letters, digits, and hyphens (e.g., 'avlgi-demo').",
        )
    if "--" in p:
        return False, "Resource prefix must not contain consecutive hyphens ('--')."
    return True, ""


def validate_region(region: str) -> Tuple[bool, str]:
    r = (region or "").strip()
    if not REGION_RE.match(r):
        return False, f"Invalid AWS region format '{r}' (expected e.g. 'ap-south-1', 'us-east-1')."
    return True, ""


def derive_s3_bucket_name(prefix: str, account_id: str, region: str) -> str:
    clean_prefix = re.sub(r"[^a-z0-9-]", "-", prefix.lower()).strip("-")
    suffix = f"-assets-{account_id}-{region}".lower()
    max_prefix_len = 63 - len(suffix)
    if max_prefix_len < 3:
        candidate = f"avlgi-{account_id}-{region}"[:63].strip("-")
    else:
        candidate = f"{clean_prefix[:max_prefix_len].rstrip('-')}{suffix}"
    ok, err = validate_s3_bucket_name(candidate)
    if not ok:
        raise ValueError(err)
    return candidate


def _assert_no_secrets_in_config(data: Dict[str, Any]) -> None:
    for key, value in data.items():
        if str(key).lower() in FORBIDDEN_CONFIG_KEYS:
            raise ValueError(
                f"Security policy violation: '{key}' must never be stored in deployment_config.json. "
                "Use AWS CLI profiles or IAM Identity Center (SSO) instead."
            )
        if isinstance(value, dict):
            _assert_no_secrets_in_config(value)


def load_deploy_config(config_path: Optional[Path] = None) -> Dict[str, Any]:
    cfg = json.loads(json.dumps(DEFAULT_CONFIG))
    target = config_path or (DEFAULT_CONFIG_PATH if DEFAULT_CONFIG_PATH.exists() else EXAMPLE_CONFIG_PATH)
    if target and target.exists():
        loaded = json.loads(target.read_text(encoding="utf-8"))
        if not isinstance(loaded, dict):
            raise ValueError(f"Configuration file {target} must contain a JSON object.")
        _assert_no_secrets_in_config(loaded)
        for k, v in loaded.items():
            if k == "dynamodb_tables" and isinstance(v, dict):
                cfg["dynamodb_tables"].update(v)
            else:
                cfg[k] = v
    return cfg


def save_deploy_config(config: Dict[str, Any], config_path: Path = DEFAULT_CONFIG_PATH) -> Path:
    _assert_no_secrets_in_config(config)
    config_path.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
    return config_path


def resolve_profile_and_region(
    cli_profile: Optional[str],
    cli_region: Optional[str],
    config: Dict[str, Any],
) -> Tuple[str, str]:
    profile = (
        cli_profile
        if cli_profile is not None and cli_profile.strip()
        else os.getenv("AWS_PROFILE") or config.get("aws_profile") or "avlgi"
    ).strip()
    region = (
        cli_region
        if cli_region is not None and cli_region.strip()
        else os.getenv("AWS_DEFAULT_REGION") or os.getenv("AWS_REGION") or config.get("region") or "ap-south-1"
    ).strip()
    return profile, region


def check_aws_cli() -> Tuple[bool, str, Optional[int], str]:
    """Verify AWS CLI is installed and parse its major version."""
    try:
        proc = subprocess.run(
            ["aws", "--version"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except FileNotFoundError:
        return (
            False,
            "",
            None,
            "AWS CLI ('aws') is not installed or not on PATH. Install AWS CLI v2 first.",
        )
    except Exception as exc:
        return False, "", None, f"Failed to run 'aws --version': {exc}"

    output = (proc.stdout or proc.stderr or "").strip()
    if proc.returncode != 0 or not output:
        return False, output, None, f"AWS CLI returned error (code {proc.returncode}): {output}"

    m = re.search(r"aws-cli/(\d+)\.(\d+)\.(\d+)", output)
    major = int(m.group(1)) if m else None
    if major is not None and major < 2:
        return (
            True,
            output,
            major,
            f"Warning: Detected AWS CLI v{major} ({output}). AWS CLI v2 is strongly recommended for SSO and modern features.",
        )
    return True, output, major, f"AWS CLI detected: {output}"


def create_boto3_session(profile_name: str, region_name: str):
    """Create a Boto3 session strictly bound to the specified AWS profile (no silent fallback)."""
    import boto3
    from botocore.exceptions import ProfileNotFound

    if not profile_name:
        raise ValueError("An explicit AWS profile name (e.g., 'avlgi') is required.")
    try:
        return boto3.Session(profile_name=profile_name, region_name=region_name)
    except ProfileNotFound as exc:
        raise RuntimeError(
            f"AWS CLI profile '{profile_name}' was not found in ~/.aws/config or ~/.aws/credentials.\n"
            f"Configure it first with:\n"
            f"  aws configure sso --profile {profile_name}   (recommended for IAM Identity Center)\n"
            f"  OR\n"
            f"  aws configure --profile {profile_name}       (IAM access key profile)"
        ) from exc


def verify_aws_identity(profile_name: str, region_name: str) -> Dict[str, str]:
    """Strictly verify AWS CLI authentication via STS without falling back to any other profile."""
    from botocore.exceptions import BotoCoreError, ClientError, NoCredentialsError

    ok_region, region_err = validate_region(region_name)
    if not ok_region:
        raise ValueError(region_err)

    session = create_boto3_session(profile_name=profile_name, region_name=region_name)
    try:
        sts = session.client("sts", region_name=region_name)
        ident = sts.get_caller_identity()
        return {
            "account_id": ident["Account"],
            "arn": ident["Arn"],
            "user_id": ident["UserId"],
            "profile": profile_name,
            "region": region_name,
        }
    except NoCredentialsError as exc:
        raise RuntimeError(
            f"No active credentials found for AWS profile '{profile_name}'.\n"
            f"If using IAM Identity Center (SSO), run: aws sso login --profile {profile_name}\n"
            f"If using IAM access keys, run: aws configure --profile {profile_name}"
        ) from exc
    except ClientError as exc:
        code = exc.response.get("Error", {}).get("Code", "ClientError")
        msg = exc.response.get("Error", {}).get("Message", str(exc))
        raise RuntimeError(
            f"AWS STS authentication failed for profile '{profile_name}' ({code}): {msg}\n"
            f"If your SSO or temporary session expired, run: aws sso login --profile {profile_name}"
        ) from exc
    except BotoCoreError as exc:
        raise RuntimeError(
            f"AWS authentication failed for profile '{profile_name}': {exc}\n"
            f"If using SSO, try: aws sso login --profile {profile_name}"
        ) from exc


def check_service_readiness(session: Any, region: str) -> Dict[str, Any]:
    """Check AWS service endpoint availability in region and read non-fatal quota indicators."""
    required_services = ["sts", "dynamodb", "s3", "cognito-idp", "iam", "lambda", "stepfunctions", "logs"]
    services_ok: Dict[str, bool] = {}
    warnings: List[str] = []

    available_regions_ddb = set(session.get_available_regions("dynamodb") or [])
    if available_regions_ddb and region not in available_regions_ddb:
        warnings.append(f"Region '{region}' was not listed in Boto3 DynamoDB endpoint metadata.")

    for svc in required_services:
        try:
            client = session.client(svc, region_name=region)
            services_ok[svc] = bool(client.meta.endpoint_url)
        except Exception as exc:
            services_ok[svc] = False
            warnings.append(f"Service '{svc}' unavailable in {region}: {exc}")

    quotas: Dict[str, Any] = {}
    try:
        sq = session.client("service-quotas", region_name=region)
        lam_q = sq.get_service_quota(ServiceCode="lambda", QuotaCode="L-B99A9384")
        quotas["lambda_concurrent_executions"] = lam_q.get("Quota", {}).get("Value")
    except Exception as exc:
        warnings.append(f"Quota check skipped (non-fatal): {exc}")

    try:
        lam = session.client("lambda", region_name=region)
        acct = lam.get_account_settings()
        quotas["lambda_account_limit"] = acct.get("AccountLimit", {})
        quotas["lambda_account_usage"] = acct.get("AccountUsage", {})
    except Exception as exc:
        warnings.append(f"Lambda account settings check skipped: {exc}")

    return {
        "region": region,
        "services": services_ok,
        "all_services_available": all(services_ok.values()),
        "quotas": quotas,
        "warnings": warnings,
    }


def build_resource_plan(
    account_id: str,
    region: str,
    prefix: str,
    environment: str,
    config: Dict[str, Any],
    bucket_override: Optional[str] = None,
) -> Dict[str, Any]:
    ok_p, err_p = validate_prefix(prefix)
    if not ok_p:
        raise ValueError(err_p)
    ok_r, err_r = validate_region(region)
    if not ok_r:
        raise ValueError(err_r)

    raw_bucket = (bucket_override or config.get("s3_bucket_name") or "").strip()
    if raw_bucket:
        ok_b, err_b = validate_s3_bucket_name(raw_bucket)
        if not ok_b:
            raise ValueError(err_b)
        bucket_name = raw_bucket
    else:
        bucket_name = derive_s3_bucket_name(prefix, account_id, region)

    tables = config.get("dynamodb_tables", DEFAULT_CONFIG["dynamodb_tables"])
    users_table = tables.get("users", "AVLGI_Users")
    wings_table = tables.get("wings", "AVLGI_Wings")
    events_table = tables.get("events", "AVLGI_Events")

    env_tag = (environment or "demo").strip().capitalize()
    lambda_names = {
        "auth": f"{prefix}-auth",
        "members": f"{prefix}-members",
        "wings": f"{prefix}-wings",
        "events": f"{prefix}-events",
        "notifications": f"{prefix}-notifications",
    }
    role_map = {
        "avlgi-auth-lambda-role": f"{prefix}-auth-lambda-role",
        "avlgi-members-lambda-role": f"{prefix}-members-lambda-role",
        "avlgi-wings-lambda-role": f"{prefix}-wings-lambda-role",
        "avlgi-events-lambda-role": f"{prefix}-events-lambda-role",
        "avlgi-notifications-lambda-role": f"{prefix}-notifications-lambda-role",
        "avlgi-stepfunctions-role": f"{prefix}-stepfunctions-role",
    }
    state_machine_name = f"{prefix}-event-publication"
    log_groups = [f"/aws/lambda/{fn}" for fn in lambda_names.values()] + [
        f"/aws/vendedlogs/states/{state_machine_name}"
    ]

    return {
        "project": "AVLGI",
        "environment": environment,
        "env_tag": env_tag,
        "tags": {"Project": "AVLGI", "Environment": env_tag, "ManagedBy": "AVLGI-Deploy"},
        "account_id": account_id,
        "region": region,
        "resource_prefix": prefix,
        "s3_bucket": bucket_name,
        "cognito_user_pool_name": f"{prefix}-users-pool",
        "cognito_app_client_name": f"{prefix}-web-client",
        "dynamodb_tables": {
            "users": users_table,
            "wings": wings_table,
            "events": events_table,
        },
        "lambda_functions": lambda_names,
        "iam_roles": role_map,
        "state_machine_name": state_machine_name,
        "cloudwatch_log_groups": log_groups,
        "log_retention_days": int(config.get("log_retention_days", 14)),
        "cors_allowed_origins": list(config.get("cors_allowed_origins") or ["*"]),
    }


def apply_template_vars(raw_text: str, replacements: Dict[str, str]) -> str:
    out = raw_text
    for key, val in replacements.items():
        out = out.replace(f"${{{key}}}", str(val))
    return out


def save_manifest(manifest: Dict[str, Any], path: Path = DEFAULT_MANIFEST_PATH) -> Path:
    path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return path


def load_manifest(path: Path = DEFAULT_MANIFEST_PATH) -> Dict[str, Any]:
    if not path.exists():
        raise FileNotFoundError(
            f"Deployment manifest not found at {path}. Run deploy_aws.py first or pass --manifest."
        )
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("project") != "AVLGI":
        raise ValueError(f"File {path} is not a valid AVLGI deployment manifest.")
    return data


def write_local_aws_env(manifest: Dict[str, Any], root_dir: Path = BASE_DIR) -> Tuple[Path, List[Path]]:
    """Write non-secret runtime endpoints & IDs to .env and frontend/.env*.local."""
    urls = manifest.get("lambda_function_urls", {})
    tables = manifest.get("dynamodb_tables", {})
    region = manifest["region"]

    root_env_lines = [
        "# AVLGI AWS Configuration (generated by deploy_aws.py — contains NO AWS credentials)",
        "APP_MODE=AWS",
        "API_HOST=127.0.0.1",
        "API_PORT=8000",
        "LOCAL_DATA_DIR=./data",
        "LOCAL_UPLOADS_DIR=./data/uploads",
        f"AWS_REGION={region}",
        f"AWS_PROFILE={manifest.get('aws_profile', 'avlgi')}",
        f"AWS_ACCOUNT_ID={manifest['account_id']}",
        f"COGNITO_USER_POOL_ID={manifest.get('cognito_user_pool_id', '')}",
        f"COGNITO_APP_CLIENT_ID={manifest.get('cognito_app_client_id', '')}",
        f"DYNAMODB_USERS_TABLE={tables.get('users', 'AVLGI_Users')}",
        f"DYNAMODB_WINGS_TABLE={tables.get('wings', 'AVLGI_Wings')}",
        f"DYNAMODB_EVENTS_TABLE={tables.get('events', 'AVLGI_Events')}",
        f"S3_BUCKET_NAME={manifest.get('s3_bucket', '')}",
        f"STEP_FUNCTION_ARN={manifest.get('state_machine_arn', '')}",
        f"CLOUDWATCH_LOG_GROUP=/aws/lambda/{manifest.get('resource_prefix', 'avlgi-demo')}",
        "VITE_APP_MODE=AWS",
        f"VITE_API_AUTH_URL={urls.get('auth', '')}",
        f"VITE_API_MEMBERS_URL={urls.get('members', '')}",
        f"VITE_API_WINGS_URL={urls.get('wings', '')}",
        f"VITE_API_EVENTS_URL={urls.get('events', '')}",
        f"VITE_API_NOTIFICATIONS_URL={urls.get('notifications', '')}",
    ]
    root_env_path = root_dir / ".env"
    root_env_path.write_text("\n".join(root_env_lines) + "\n", encoding="utf-8")

    # Frontend Vite env files (contains ONLY public Lambda URLs & mode, ZERO AWS credentials)
    fe_lines = [
        "# Generated by deploy_aws.py — public API endpoints only, NO AWS credentials",
        "VITE_APP_MODE=AWS",
        f"VITE_API_AUTH_URL={urls.get('auth', '')}",
        f"VITE_API_MEMBERS_URL={urls.get('members', '')}",
        f"VITE_API_WINGS_URL={urls.get('wings', '')}",
        f"VITE_API_EVENTS_URL={urls.get('events', '')}",
        f"VITE_API_NOTIFICATIONS_URL={urls.get('notifications', '')}",
    ]
    fe_paths = [
        root_dir / "frontend" / ".env.local",
        root_dir / "frontend" / ".env.production.local",
    ]
    for fp in fe_paths:
        fp.parent.mkdir(parents=True, exist_ok=True)
        fp.write_text("\n".join(fe_lines) + "\n", encoding="utf-8")

    return root_env_path, fe_paths


def remove_local_aws_env(root_dir: Path = BASE_DIR) -> List[str]:
    """Reset local config back to LOCAL mode and remove generated AWS frontend env files."""
    cleaned: List[str] = []
    for rel in [
        "frontend/.env.local",
        "frontend/.env.production.local",
        ".avlgi_aws_demo_credentials.txt",
    ]:
        target = root_dir / rel
        if target.exists():
            target.unlink()
            cleaned.append(rel)

    example_env = root_dir / ".env.example"
    root_env = root_dir / ".env"
    if example_env.exists() and root_env.exists():
        root_env.write_text(example_env.read_text(encoding="utf-8"), encoding="utf-8")
        cleaned.append(".env (restored to LOCAL defaults from .env.example)")
    return cleaned


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()
