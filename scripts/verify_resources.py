"""Verify AVLGI local dataset integrity or inspect AVLGI AWS resources (read-only)."""

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from backend.config import settings
from backend.models.schemas import (
    RECORD_TYPE_ANNOUNCEMENT,
    RECORD_TYPE_EVENT,
    RECORD_TYPE_NOTIFICATION,
    ROLE_MEMBER,
    ROLE_SUPER_ADMIN,
    ROLE_WING_ADMIN,
)


def verify_local() -> bool:
    users_file = settings.DATA_DIR / f"{settings.DYNAMODB_USERS_TABLE}.json"
    wings_file = settings.DATA_DIR / f"{settings.DYNAMODB_WINGS_TABLE}.json"
    events_file = settings.DATA_DIR / f"{settings.DYNAMODB_EVENTS_TABLE}.json"

    for f in [users_file, wings_file, events_file]:
        if not f.exists():
            print(f"[FAIL] Missing data file: {f}")
            return False

    users = json.loads(users_file.read_text(encoding="utf-8"))
    wings = json.loads(wings_file.read_text(encoding="utf-8"))
    events_all = json.loads(events_file.read_text(encoding="utf-8"))

    super_admins = [u for u in users if u.get("role") == ROLE_SUPER_ADMIN]
    wing_admins = [u for u in users if u.get("role") == ROLE_WING_ADMIN]
    members = [u for u in users if u.get("role") == ROLE_MEMBER]

    wing_member_counts = Counter(m.get("wing_id") for m in members)
    counts_sorted = sorted(wing_member_counts.values())
    expected_counts = [7] * 12 + [8] * 2

    has_password_leak = any("password" in k.lower() for u in users for k in u.keys())

    events = [e for e in events_all if e.get("record_type") == RECORD_TYPE_EVENT]
    announcements = [e for e in events_all if e.get("record_type") == RECORD_TYPE_ANNOUNCEMENT]
    notifications = [e for e in events_all if e.get("record_type") == RECORD_TYPE_NOTIFICATION]

    print("AVLGI Local Dataset Verification:")
    print(f" - Wings: {len(wings)} (expected 14)")
    print(f" - Super Admins: {len(super_admins)} (expected 1)")
    print(f" - Wing Admins: {len(wing_admins)} (expected 14)")
    print(f" - Members: {len(members)} (expected 100)")
    print(f" - Member distribution across 14 wings: {counts_sorted}")
    print(f" - Passwords in AVLGI_Users: {'YES (ERROR)' if has_password_leak else 'None (OK)'}")
    print(f" - Events: {len(events)}, Announcements: {len(announcements)}, Notifications: {len(notifications)}")

    ok = (
        len(wings) == 14
        and len(super_admins) == 1
        and len(wing_admins) == 14
        and len(members) == 100
        and counts_sorted == expected_counts
        and not has_password_leak
    )
    print("Result:", "PASS" if ok else "FAIL")
    return ok


def verify_aws(region: str, bucket_name: str) -> bool:
    import boto3
    from botocore.exceptions import ClientError

    ddb = boto3.client("dynamodb", region_name=region)
    s3 = boto3.client("s3", region_name=region)
    lam = boto3.client("lambda", region_name=region)

    print(f"Verifying AVLGI AWS resources in {region}...")
    for tname in ["AVLGI_Users", "AVLGI_Wings", "AVLGI_Events"]:
        try:
            info = ddb.describe_table(TableName=tname)["Table"]
            print(f" [OK] DynamoDB {tname}: {info['TableStatus']} ({info['ItemCount']} items)")
        except ClientError as exc:
            print(f" [MISSING] DynamoDB {tname}: {exc.response['Error']['Code']}")

    try:
        s3.head_bucket(Bucket=bucket_name)
        print(f" [OK] S3 Bucket: {bucket_name}")
    except ClientError:
        print(f" [MISSING] S3 Bucket: {bucket_name}")

    for fn in ["avlgi-auth", "avlgi-members", "avlgi-wings", "avlgi-events", "avlgi-notifications"]:
        try:
            conf = lam.get_function_configuration(FunctionName=fn)
            print(f" [OK] Lambda {fn}: {conf['Runtime']} ({conf['State']})")
        except ClientError:
            print(f" [MISSING] Lambda {fn}")
    return True


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Verify AVLGI local or AWS resources.")
    parser.add_argument("--mode", choices=["local", "aws"], default="local")
    parser.add_argument("--region", default=settings.AWS_REGION)
    parser.add_argument("--bucket", default=settings.S3_BUCKET_NAME)
    args = parser.parse_args()
    if args.mode == "local":
        sys.exit(0 if verify_local() else 1)
    else:
        verify_aws(args.region, args.bucket)
