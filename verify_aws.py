"""Comprehensive post-deployment verification for AVLGI AWS resources (read-only)."""

import argparse
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from backend.models.schemas import (
    RECORD_TYPE_ANNOUNCEMENT,
    RECORD_TYPE_EVENT,
    RECORD_TYPE_NOTIFICATION,
    ROLE_MEMBER,
    ROLE_SUPER_ADMIN,
    ROLE_WING_ADMIN,
)
from backend.services.aws_deployment_utils import (
    DEFAULT_MANIFEST_PATH,
    create_boto3_session,
    load_manifest,
    verify_aws_identity,
)


def _scan_all(table) -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    resp = table.scan()
    items.extend(resp.get("Items", []))
    while "LastEvaluatedKey" in resp:
        resp = table.scan(ExclusiveStartKey=resp["LastEvaluatedKey"])
        items.extend(resp.get("Items", []))
    return items


def _http_get_json(url: str, timeout: int = 12) -> tuple[int, Dict[str, Any]]:
    req = urllib.request.Request(url, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8")
            return resp.status, json.loads(body) if body else {}
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        try:
            parsed = json.loads(body) if body else {}
        except json.JSONDecodeError:
            parsed = {"raw": body}
        return exc.code, parsed


def verify_aws_deployment(
    manifest_path: Path = DEFAULT_MANIFEST_PATH,
    profile: Optional[str] = None,
    region: Optional[str] = None,
    check_seed: bool = True,
    check_http: bool = True,
) -> bool:
    manifest = load_manifest(manifest_path)
    eff_profile = profile or manifest.get("aws_profile", "avlgi")
    eff_region = region or manifest.get("region", "ap-south-1")

    failures: List[str] = []

    def ok(msg: str) -> None:
        print(f"  [PASS] {msg}")

    def fail(msg: str) -> None:
        print(f"  [FAIL] {msg}")
        failures.append(msg)

    print(f"Verifying AVLGI AWS Deployment (Profile: {eff_profile}, Region: {eff_region})...")

    # 1. STS Identity
    try:
        ident = verify_aws_identity(eff_profile, eff_region)
        if ident["account_id"] != manifest["account_id"]:
            fail(f"Account ID mismatch: manifest={manifest['account_id']}, current={ident['account_id']}")
        else:
            ok(f"AWS Identity verified: Account {ident['account_id']} ({ident['arn']})")
    except Exception as exc:
        fail(f"AWS authentication failed: {exc}")
        return False

    session = create_boto3_session(eff_profile, eff_region)
    from botocore.exceptions import ClientError

    # 2. Cognito User Pool & Client
    cognito = session.client("cognito-idp", region_name=eff_region)
    pool_id = manifest.get("cognito_user_pool_id", "")
    client_id = manifest.get("cognito_app_client_id", "")
    try:
        pool_info = cognito.describe_user_pool(UserPoolId=pool_id)["UserPool"]
        ok(f"Cognito User Pool: {pool_info['Name']} ({pool_id})")
        client_info = cognito.describe_user_pool_client(UserPoolId=pool_id, ClientId=client_id)["UserPoolClient"]
        ok(f"Cognito App Client: {client_info['ClientName']} ({client_id})")
    except ClientError as exc:
        fail(f"Cognito verification failed: {exc}")

    # 3. DynamoDB Tables & Seed Integrity
    ddb_client = session.client("dynamodb", region_name=eff_region)
    ddb_res = session.resource("dynamodb", region_name=eff_region)
    tables = manifest.get("dynamodb_tables", {})
    for key, tname in tables.items():
        try:
            t_info = ddb_client.describe_table(TableName=tname)["Table"]
            status = t_info.get("TableStatus")
            if status == "ACTIVE":
                ok(f"DynamoDB Table ({key}): {tname} [ACTIVE]")
            else:
                fail(f"DynamoDB Table ({key}): {tname} status is {status}")
        except ClientError as exc:
            fail(f"DynamoDB Table ({key}) {tname} missing: {exc}")

    if check_seed and not failures:
        try:
            wings_items = _scan_all(ddb_res.Table(tables["wings"]))
            users_items = _scan_all(ddb_res.Table(tables["users"]))
            events_all = _scan_all(ddb_res.Table(tables["events"]))

            sa_count = sum(1 for u in users_items if u.get("role") == ROLE_SUPER_ADMIN)
            wa_count = sum(1 for u in users_items if u.get("role") == ROLE_WING_ADMIN)
            mem_count = sum(1 for u in users_items if u.get("role") == ROLE_MEMBER)
            pw_leak = any("password" in k.lower() for u in users_items for k in u.keys())

            ev_count = sum(1 for e in events_all if e.get("record_type") == RECORD_TYPE_EVENT)
            ann_count = sum(1 for e in events_all if e.get("record_type") == RECORD_TYPE_ANNOUNCEMENT)
            notif_count = sum(1 for e in events_all if e.get("record_type") == RECORD_TYPE_NOTIFICATION)

            if len(wings_items) == 14:
                ok(f"Seeded Wings: {len(wings_items)}/14")
            else:
                fail(f"Expected 14 wings in {tables['wings']}, found {len(wings_items)}")

            if sa_count >= 1 and wa_count >= 14 and mem_count >= 100 and not pw_leak:
                ok(
                    f"Seeded Users: SuperAdmin={sa_count}, WingAdmins={wa_count}, Members={mem_count}, PasswordLeak=None"
                )
            else:
                fail(
                    f"Users check failed: SA={sa_count}, WA={wa_count}, Members={mem_count}, PasswordLeak={pw_leak}"
                )

            if ev_count >= 7 and ann_count >= 2 and notif_count >= 232:
                ok(
                    f"Seeded Events Table: Events={ev_count}, Announcements={ann_count}, Notifications={notif_count}"
                )
            else:
                fail(
                    f"Events table counts below expected: Events={ev_count}, Announcements={ann_count}, Notifications={notif_count}"
                )
        except Exception as exc:
            fail(f"Seed verification scan failed: {exc}")

    # 4. Private S3 Bucket & Block Public Access
    s3 = session.client("s3", region_name=eff_region)
    bucket_name = manifest.get("s3_bucket", "")
    try:
        s3.head_bucket(Bucket=bucket_name)
        pab = s3.get_public_access_block(Bucket=bucket_name)["PublicAccessBlockConfiguration"]
        if all(
            pab.get(k) is True
            for k in ["BlockPublicAcls", "IgnorePublicAcls", "BlockPublicPolicy", "RestrictPublicBuckets"]
        ):
            ok(f"S3 Bucket: {bucket_name} (BlockPublicAccess=ALL TRUE)")
        else:
            fail(f"S3 Bucket {bucket_name} does not have all BlockPublicAccess flags enabled: {pab}")
    except ClientError as exc:
        fail(f"S3 Bucket verification failed ({bucket_name}): {exc}")

    # 5. Lambda Functions + Function URLs
    lam = session.client("lambda", region_name=eff_region)
    urls = manifest.get("lambda_function_urls", {})
    for role_key, fn_name in manifest.get("lambda_functions", {}).items():
        try:
            cfg = lam.get_function_configuration(FunctionName=fn_name)
            state = cfg.get("State")
            if state == "Active":
                ok(f"Lambda {fn_name}: {cfg.get('Runtime')} [Active]")
            else:
                fail(f"Lambda {fn_name} state is {state}")
            url_cfg = lam.get_function_url_config(FunctionName=fn_name)
            live_url = url_cfg.get("FunctionUrl", "")
            if live_url:
                ok(f"Lambda Function URL ({role_key}): {live_url}")
            else:
                fail(f"Missing Function URL for {fn_name}")
        except ClientError as exc:
            fail(f"Lambda verification failed ({fn_name}): {exc}")

    # 6. Live HTTP endpoint checks (public wings & RBAC guard on members)
    if check_http and urls.get("wings") and urls.get("members"):
        try:
            wings_endpoint = urls["wings"].rstrip("/") + "/api/wings"
            code, payload = _http_get_json(wings_endpoint)
            if code == 200 and isinstance(payload.get("items"), list) and len(payload["items"]) == 14:
                ok(f"Live HTTP Check GET /api/wings -> 200 OK (14 wings returned)")
            else:
                fail(f"Live HTTP Check GET /api/wings returned {code}: {payload}")
        except Exception as exc:
            fail(f"Live HTTP Check GET /api/wings failed: {exc}")

        try:
            members_endpoint = urls["members"].rstrip("/") + "/api/members"
            code, _ = _http_get_json(members_endpoint)
            if code == 401:
                ok("Live RBAC Guard Check GET /api/members (unauthenticated) -> 401 Unauthorized")
            else:
                fail(f"Expected 401 on unauthenticated GET /api/members, got {code}")
        except Exception as exc:
            fail(f"Live RBAC Guard Check failed: {exc}")

    # 7. Step Functions State Machine
    sfn = session.client("stepfunctions", region_name=eff_region)
    sm_arn = manifest.get("state_machine_arn", "")
    try:
        sm = sfn.describe_state_machine(stateMachineArn=sm_arn)
        if sm.get("status") == "ACTIVE":
            ok(f"Step Functions ({sm.get('type')}): {sm.get('name')} [ACTIVE]")
        else:
            fail(f"Step Functions {sm.get('name')} status is {sm.get('status')}")
    except ClientError as exc:
        fail(f"Step Functions verification failed ({sm_arn}): {exc}")

    # 8. IAM Roles
    iam = session.client("iam", region_name=eff_region)
    for rname in manifest.get("iam_roles", {}).values():
        try:
            iam.get_role(RoleName=rname)
            ok(f"IAM Role: {rname}")
        except ClientError as exc:
            fail(f"IAM Role missing ({rname}): {exc}")

    # 9. CloudWatch Log Groups
    logs = session.client("logs", region_name=eff_region)
    for lg in manifest.get("cloudwatch_log_groups", []):
        try:
            resp = logs.describe_log_groups(logGroupNamePrefix=lg)
            found = any(item.get("logGroupName") == lg for item in resp.get("logGroups", []))
            if found:
                ok(f"CloudWatch Log Group: {lg}")
            else:
                fail(f"CloudWatch Log Group missing: {lg}")
        except ClientError as exc:
            fail(f"CloudWatch Log Group check failed ({lg}): {exc}")

    print("\nVerification Summary:", "PASS (All checks passed)" if not failures else f"FAIL ({len(failures)} issue(s))")
    return len(failures) == 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify deployed AVLGI AWS resources.")
    parser.add_argument("--manifest", default=str(DEFAULT_MANIFEST_PATH), help="Path to deployment_manifest.json")
    parser.add_argument("--profile", default=None, help="AWS CLI profile override")
    parser.add_argument("--region", default=None, help="AWS region override")
    parser.add_argument("--skip-seed-check", action="store_true", help="Skip checking seeded DynamoDB item counts")
    parser.add_argument("--skip-http", action="store_true", help="Skip live HTTP Lambda Function URL checks")
    args = parser.parse_args()

    passed = verify_aws_deployment(
        manifest_path=Path(args.manifest),
        profile=args.profile,
        region=args.region,
        check_seed=not args.skip_seed_check,
        check_http=not args.skip_http,
    )
    sys.exit(0 if passed else 1)


if __name__ == "__main__":
    main()
