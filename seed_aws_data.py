"""Idempotent AWS seeder for AVLGI (DynamoDB + Amazon Cognito demo users).

Preserves the exact synthetic dataset from scripts/seed_demo_data.py:
- 14 Bengaluru wings
- 1 Super Admin profile
- 14 Wing Admin profiles
- 100 synthetic members (4 pending approval, 96 active)
- 7 sample events
- 2 organizational announcements
- 232 notifications

Security guarantees:
- Never copies passwords from local JSON stores into DynamoDB.
- Never hardcodes or logs temporary/demo passwords.
- Clearly marks seeded users with is_demo_seed=True and account_source='DEMO_SEED'.
- Repeatable/idempotent: uses deterministic keys and checks Cognito before creating.
"""

import argparse
import getpass
import os
import secrets
import string
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from backend.models.schemas import (
    EVENT_STATUS_PUBLISHED,
    RECORD_TYPE_ANNOUNCEMENT,
    RECORD_TYPE_EVENT,
    RECORD_TYPE_NOTIFICATION,
    ROLE_MEMBER,
    ROLE_SUPER_ADMIN,
    ROLE_WING_ADMIN,
    STATUS_ACTIVE,
    STATUS_PENDING_APPROVAL,
    VISIBILITY_ALL_WINGS,
    VISIBILITY_WING_ONLY,
    compute_avatar_color,
    compute_initials,
)
from backend.services.aws_deployment_utils import (
    DEFAULT_MANIFEST_PATH,
    DEMO_CREDENTIALS_FILE,
    load_manifest,
    verify_aws_identity,
    create_boto3_session,
)
from scripts.seed_demo_data import (
    FIRST_NAMES,
    LAST_NAMES,
    OCCUPATIONS,
    WING_ADMIN_NAMES,
    WINGS_DATA,
)


def generate_secure_password(length: int = 14) -> str:
    """Generate a cryptographically random password meeting Cognito complexity policy."""
    upper = string.ascii_uppercase
    lower = string.ascii_lowercase
    digits = string.digits
    symbols = "!@#$%^&*"
    required = [
        secrets.choice(upper),
        secrets.choice(upper),
        secrets.choice(lower),
        secrets.choice(lower),
        secrets.choice(digits),
        secrets.choice(digits),
        secrets.choice(symbols),
    ]
    pool = upper + lower + digits + symbols
    rest = [secrets.choice(pool) for _ in range(max(length - len(required), 5))]
    chars = required + rest
    secrets.SystemRandom().shuffle(chars)
    return "".join(chars)


def validate_cognito_password(pw: str) -> Tuple[bool, str]:
    if len(pw) < 8:
        return False, "Password must be at least 8 characters."
    if not any(c.isupper() for c in pw):
        return False, "Password must include at least one uppercase letter."
    if not any(c.islower() for c in pw):
        return False, "Password must include at least one lowercase letter."
    if not any(c.isdigit() for c in pw):
        return False, "Password must include at least one digit."
    return True, ""


def build_seed_dataset() -> Dict[str, Any]:
    """Generate deterministic AVLGI dataset without any password attributes."""
    now = datetime.now(timezone.utc).isoformat()
    super_admin_id = "USR-SA-0001"
    super_admin_email = "superadmin@avlgi-demo.org"

    users: List[Dict[str, Any]] = []
    wings: List[Dict[str, Any]] = []

    users.append(
        {
            "user_id": super_admin_id,
            "member_id": "AVLGI-SA-01",
            "full_name": "Dr. Arundhati Deshmukh",
            "initials": compute_initials("Dr. Arundhati Deshmukh"),
            "avatar_color": compute_avatar_color(super_admin_id),
            "email": super_admin_email,
            "phone": "+91-90000-00001",
            "instagram_id": "@arundhati.avlgi",
            "facebook_id": "fb.com/arundhati.avlgi",
            "linkedin_id": "linkedin.com/in/arundhati-deshmukh-avlgi",
            "occupation": "NGO Chairperson & Managing Trustee",
            "wing_id": "ALL",
            "wing_name": "Central Headquarters",
            "role": ROLE_SUPER_ADMIN,
            "status": STATUS_ACTIVE,
            "email_verified": True,
            "bio": "Founding Chairperson overseeing all 14 Bengaluru AVLGI community wings.",
            "reports_to": "",
            "is_demo_seed": True,
            "account_source": "DEMO_SEED",
            "created_at": now,
            "updated_at": now,
        }
    )

    for idx, (wing_id, name, zone, location, member_target) in enumerate(WINGS_DATA):
        wa_num = idx + 1
        wa_user_id = f"USR-WA-{wa_num:04d}"
        wa_name = WING_ADMIN_NAMES[idx]
        slug = name.lower().replace(" ", "")
        wa_email = f"admin.{slug}@avlgi-demo.org"

        users.append(
            {
                "user_id": wa_user_id,
                "member_id": f"AVLGI-WA-{wa_num:02d}",
                "full_name": wa_name,
                "initials": compute_initials(wa_name),
                "avatar_color": compute_avatar_color(wa_user_id),
                "email": wa_email,
                "phone": f"+91-90000-10{wa_num:03d}",
                "instagram_id": f"@{slug}.avlgi",
                "facebook_id": f"fb.com/avlgi.{slug}",
                "linkedin_id": f"linkedin.com/in/{slug}-avlgi-admin",
                "occupation": f"{name} Wing Coordinator",
                "wing_id": wing_id,
                "wing_name": name,
                "role": ROLE_WING_ADMIN,
                "status": STATUS_ACTIVE,
                "email_verified": True,
                "bio": f"Designated Wing Admin for {name}, reporting directly to Super Admin.",
                "reports_to": super_admin_id,
                "is_demo_seed": True,
                "account_source": "DEMO_SEED",
                "created_at": now,
                "updated_at": now,
            }
        )

        wings.append(
            {
                "wing_id": wing_id,
                "name": name,
                "area": zone,
                "meeting_location": location,
                "description": (
                    f"AVLGI {name} community wing supporting women's literacy, "
                    f"entrepreneurship, and wellness initiatives in {zone}."
                ),
                "target_member_count": member_target,
                "wing_admin_id": wa_user_id,
                "wing_admin_name": wa_name,
                "wing_admin_email": wa_email,
                "status": "ACTIVE",
                "created_at": now,
                "updated_at": now,
            }
        )

    member_counter = 0
    pending_indices = {15, 37, 68, 92}
    for w_idx, (wing_id, wing_name, _, _, target_count) in enumerate(WINGS_DATA):
        wa_user_id = f"USR-WA-{w_idx + 1:04d}"
        for slot in range(target_count):
            member_counter += 1
            first = FIRST_NAMES[(member_counter * 7 + w_idx) % len(FIRST_NAMES)]
            last = LAST_NAMES[(member_counter * 3 + slot) % len(LAST_NAMES)]
            full_name = f"{first} {last}"
            user_id = f"USR-M-{member_counter:04d}"
            member_id = f"AVLGI-M-{member_counter:03d}"
            handle = f"{first.lower()}.{last.lower()}.{member_counter}"
            email = f"{handle}@avlgi-demo.org"
            phone = f"+91-90001-{member_counter:05d}"
            is_pending = member_counter in pending_indices
            status = STATUS_PENDING_APPROVAL if is_pending else STATUS_ACTIVE

            users.append(
                {
                    "user_id": user_id,
                    "member_id": member_id,
                    "full_name": full_name,
                    "initials": compute_initials(full_name),
                    "avatar_color": compute_avatar_color(user_id),
                    "email": email,
                    "phone": phone,
                    "instagram_id": f"@{handle}" if member_counter % 3 != 0 else "",
                    "facebook_id": f"fb.com/{handle}" if member_counter % 2 == 0 or member_counter % 3 == 0 else "",
                    "linkedin_id": f"linkedin.com/in/{handle}" if member_counter % 2 == 1 else "",
                    "occupation": OCCUPATIONS[(member_counter + w_idx) % len(OCCUPATIONS)],
                    "wing_id": wing_id,
                    "wing_name": wing_name,
                    "role": ROLE_MEMBER,
                    "status": status,
                    "email_verified": True,
                    "bio": f"Active volunteer and community member in {wing_name} Wing.",
                    "reports_to": wa_user_id,
                    "is_demo_seed": True,
                    "account_source": "DEMO_SEED",
                    "created_at": now,
                    "updated_at": now,
                }
            )

    sample_events = [
        (
            "EVT-DEMO-001",
            "Bengaluru Annual Women Entrepreneurs Summit",
            "Keynote panels, micro-enterprise stalls, and mentorship roundtables uniting all 14 Bengaluru wings.",
            "2026-12-08",
            "10:00",
            "16:00",
            "Chowdiah Memorial Hall, Malleshwaram",
            VISIBILITY_ALL_WINGS,
            "WING-07",
            "Malleshwaram",
            "USR-SA-0001",
            "Dr. Arundhati Deshmukh",
        ),
        (
            "EVT-DEMO-002",
            "Digital Financial Literacy Workshop",
            "Hands-on UPI safety, savings planning, and Mudra loan documentation workshop for local artisans.",
            "2026-12-12",
            "14:30",
            "17:00",
            "4th Block Community Hall, Jayanagar",
            VISIBILITY_WING_ONLY,
            "WING-01",
            "Jayanagar",
            "USR-WA-0001",
            "Meenakshi Kulkarni",
        ),
        (
            "EVT-DEMO-003",
            "Preventive Health & Nutrition Camp",
            "Free hemoglobin screening, bone density checkup, and maternal nutrition counseling with partner clinics.",
            "2026-12-16",
            "09:30",
            "13:30",
            "4th Block Women's Collective, Koramangala",
            VISIBILITY_ALL_WINGS,
            "WING-04",
            "Koramangala",
            "USR-WA-0004",
            "Rukmini Shetty",
        ),
        (
            "EVT-DEMO-004",
            "Legal Rights & Workplace Safety Seminar",
            "Interactive session with legal advocates covering POSH awareness and property documentation.",
            "2026-12-20",
            "11:00",
            "13:30",
            "100 Feet Road Empowerment Hub, Indiranagar",
            VISIBILITY_WING_ONLY,
            "WING-03",
            "Indiranagar",
            "USR-WA-0003",
            "Sumathi Nair",
        ),
        (
            "EVT-DEMO-005",
            "Winter Tailoring & Craft Exhibition",
            "Showcase of handmade textiles, eco-friendly bags, and millet snacks produced by self-help groups.",
            "2026-12-24",
            "10:30",
            "18:00",
            "Gandhi Bazaar Cultural Annex, Basavanagudi",
            VISIBILITY_ALL_WINGS,
            "WING-05",
            "Basavanagudi",
            "USR-WA-0005",
            "Padmavati Hegde",
        ),
        (
            "EVT-DEMO-006",
            "New Year Youth Mentorship Kickoff",
            "STEM career mentoring and scholarship guidance for first-generation college students.",
            "2027-01-09",
            "10:00",
            "13:00",
            "ITPL Main Road Outreach Studio, Whitefield",
            VISIBILITY_ALL_WINGS,
            "WING-11",
            "Whitefield",
            "USR-WA-0011",
            "Savithri Iyer",
        ),
        (
            "EVT-DEMO-007",
            "Sustainable Home Composting Drive",
            "Community orientation on kitchen waste segregation and terrace gardening.",
            "2027-01-16",
            "09:00",
            "11:30",
            "Kempapura Lakefront Hall, Hebbal",
            VISIBILITY_WING_ONLY,
            "WING-12",
            "Hebbal",
            "USR-WA-0012",
            "Shobha Patil",
        ),
    ]

    events = [
        {
            "event_id": eid,
            "record_type": RECORD_TYPE_EVENT,
            "title": title,
            "description": desc,
            "event_date": edate,
            "start_time": stime,
            "end_time": etime,
            "venue": venue,
            "visibility": vis,
            "wing_id": wid,
            "wing_name": wname,
            "poster_key": "",
            "poster_url": "",
            "status": EVENT_STATUS_PUBLISHED,
            "created_by": cby,
            "created_by_name": cname,
            "workflow_execution_id": f"seed-{eid.lower()}",
            "created_at": now,
            "updated_at": now,
        }
        for (eid, title, desc, edate, stime, etime, venue, vis, wid, wname, cby, cname) in sample_events
    ]

    announcements = [
        {
            "event_id": "ANN-DEMO-001",
            "record_type": RECORD_TYPE_ANNOUNCEMENT,
            "title": "Q4 Bengaluru Wing Impact Review Scheduled",
            "message": "All 14 Wing Admins are requested to submit quarterly outreach summaries ahead of the December Summit.",
            "priority": "HIGH",
            "created_by": super_admin_id,
            "created_by_name": "Dr. Arundhati Deshmukh",
            "created_at": now,
        },
        {
            "event_id": "ANN-DEMO-002",
            "record_type": RECORD_TYPE_ANNOUNCEMENT,
            "title": "AVLGI Member Directory Privacy Guidelines",
            "message": "Personal phone numbers and email addresses are masked in the public directory; Wing Admins only see full contact info for their assigned wing.",
            "priority": "NORMAL",
            "created_by": super_admin_id,
            "created_by_name": "Dr. Arundhati Deshmukh",
            "created_at": now,
        },
    ]

    notifications: List[Dict[str, Any]] = []
    notif_seq = 0
    active_users = [u for u in users if u["status"] == STATUS_ACTIVE]
    for ev in events[:3]:
        for u in active_users:
            if ev["visibility"] == VISIBILITY_ALL_WINGS or u["wing_id"] == ev["wing_id"] or u["role"] == ROLE_SUPER_ADMIN:
                notif_seq += 1
                notifications.append(
                    {
                        "event_id": f"NOTIF-SEED-{notif_seq:04d}",
                        "record_type": RECORD_TYPE_NOTIFICATION,
                        "recipient_id": u["user_id"],
                        "source_event_id": ev["event_id"],
                        "wing_id": ev["wing_id"],
                        "wing_name": ev["wing_name"],
                        "visibility": ev["visibility"],
                        "title": f"Upcoming Event: {ev['title']}",
                        "message": f"{ev['event_date']} ({ev['start_time']} - {ev['end_time']}) at {ev['venue']}.",
                        "is_read": False,
                        "created_at": now,
                    }
                )

    return {
        "wings": wings,
        "users": users,
        "events": events,
        "announcements": announcements,
        "notifications": notifications,
    }


def _strip_passwords(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [{k: v for k, v in item.items() if "password" not in k.lower()} for item in items]


def _cognito_call_with_retry(fn, *args, **kwargs):
    from botocore.exceptions import ClientError

    delay = 0.25
    for attempt in range(6):
        try:
            return fn(*args, **kwargs)
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code", "")
            if code in {"TooManyRequestsException", "LimitExceededException", "ThrottlingException"} and attempt < 5:
                time.sleep(delay)
                delay = min(delay * 2, 4.0)
                continue
            raise


def _prompt_demo_password(non_interactive: bool) -> Tuple[str, bool]:
    """Obtain demo password without logging or hardcoding it. Returns (password, was_auto_generated)."""
    if non_interactive:
        return generate_secure_password(14), True

    print("\nCognito Demo User Password Setup:")
    print("  Seeded demo accounts need a password in Amazon Cognito for your demonstration.")
    print("  Nothing will be echoed to the screen or saved in DynamoDB/logs.")
    while True:
        entered = getpass.getpass(
            "  Enter a demo password (min 8 chars, upper+lower+number), or press Enter to auto-generate: "
        )
        if not entered:
            return generate_secure_password(14), True
        ok, err = validate_cognito_password(entered)
        if not ok:
            print(f"  Invalid password: {err}")
            continue
        confirm = getpass.getpass("  Confirm demo password: ")
        if entered != confirm:
            print("  Passwords did not match. Please try again.")
            continue
        return entered, False


def _save_local_demo_credentials_file(
    demo_password: str,
    was_auto_generated: bool,
    region: str,
    user_pool_id: str,
    scope: str,
) -> Path:
    lines = [
        "# AVLGI AWS Demo Sign-In Reference (LOCAL ONLY — chmod 600 — DO NOT COMMIT OR SHARE)",
        f"# Region: {region} | Cognito User Pool: {user_pool_id} | Scope: {scope}",
        "",
        "Primary Showcase Accounts:",
        "  Super Admin        : superadmin@avlgi-demo.org",
        "  Wing Admin (WING01): admin.jayanagar@avlgi-demo.org",
        "  Member (WING01)    : harini.murthy.1@avlgi-demo.org",
        "",
        f"Demo Password ({'auto-generated' if was_auto_generated else 'user-provided'}): {demo_password}",
        "",
        "Note: All seeded Cognito demo accounts use this password unless changed via Profile -> Change Password.",
    ]
    DEMO_CREDENTIALS_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")
    try:
        os.chmod(DEMO_CREDENTIALS_FILE, 0o600)
    except OSError:
        pass
    return DEMO_CREDENTIALS_FILE


def seed_aws(
    profile: Optional[str] = None,
    region: Optional[str] = None,
    manifest_path: Path = DEFAULT_MANIFEST_PATH,
    scope: str = "all",
    non_interactive: bool = False,
    dry_run: bool = False,
    reset_passwords: bool = False,
) -> Dict[str, Any]:
    manifest = load_manifest(manifest_path)
    eff_profile = profile or manifest.get("aws_profile", "avlgi")
    eff_region = region or manifest.get("region", "ap-south-1")
    tables = manifest["dynamodb_tables"]
    pool_id = manifest["cognito_user_pool_id"]

    dataset = build_seed_dataset()
    users = _strip_passwords(dataset["users"])
    wings = dataset["wings"]
    event_items = dataset["events"] + dataset["announcements"] + dataset["notifications"]

    if scope == "showcase":
        target_cognito_users = [
            u
            for u in users
            if u["role"] in {ROLE_SUPER_ADMIN, ROLE_WING_ADMIN}
            or u["user_id"] in {f"USR-M-{i:04d}" for i in range(1, 11)}
        ]
    else:
        target_cognito_users = users

    if dry_run:
        return {
            "dry_run": True,
            "profile": eff_profile,
            "region": eff_region,
            "tables": tables,
            "cognito_user_pool_id": pool_id,
            "counts": {
                "wings": len(wings),
                "users": len(users),
                "events": len(dataset["events"]),
                "announcements": len(dataset["announcements"]),
                "notifications": len(dataset["notifications"]),
                "cognito_users_targeted": len(target_cognito_users),
            },
        }

    identity = verify_aws_identity(eff_profile, eff_region)
    if identity["account_id"] != manifest["account_id"]:
        raise RuntimeError(
            f"Account mismatch! Manifest belongs to {manifest['account_id']}, "
            f"but profile '{eff_profile}' authenticated as {identity['account_id']}."
        )

    session = create_boto3_session(eff_profile, eff_region)
    ddb = session.resource("dynamodb", region_name=eff_region)
    cognito = session.client("cognito-idp", region_name=eff_region)

    print(f"Seeding DynamoDB tables in {eff_region} (account {identity['account_id']})...")
    with ddb.Table(tables["wings"]).batch_writer() as batch:
        for w in wings:
            batch.put_item(Item=w)
    print(f"  [OK] Seeded {len(wings)} wings into {tables['wings']}")

    with ddb.Table(tables["users"]).batch_writer() as batch:
        for u in users:
            batch.put_item(Item=u)
    print(f"  [OK] Seeded {len(users)} user profiles into {tables['users']} (0 passwords stored)")

    with ddb.Table(tables["events"]).batch_writer() as batch:
        for item in event_items:
            batch.put_item(Item=item)
    print(
        f"  [OK] Seeded {len(dataset['events'])} events, {len(dataset['announcements'])} announcements, "
        f"{len(dataset['notifications'])} notifications into {tables['events']}"
    )

    demo_password, auto_generated = _prompt_demo_password(non_interactive=non_interactive)

    created_count = 0
    existing_count = 0
    total_cog = len(target_cognito_users)
    print(f"Creating/verifying {total_cog} Cognito demo users in pool {pool_id}...")

    from botocore.exceptions import ClientError

    for idx, u in enumerate(target_cognito_users, start=1):
        email = u["email"]
        user_exists = False
        try:
            _cognito_call_with_retry(
                cognito.admin_get_user, UserPoolId=pool_id, Username=email
            )
            user_exists = True
            existing_count += 1
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") != "UserNotFoundException":
                raise

        if not user_exists:
            temp_pw = generate_secure_password(16)
            _cognito_call_with_retry(
                cognito.admin_create_user,
                UserPoolId=pool_id,
                Username=email,
                TemporaryPassword=temp_pw,
                UserAttributes=[
                    {"Name": "email", "Value": email},
                    {"Name": "email_verified", "Value": "true"},
                    {"Name": "custom:user_id", "Value": u["user_id"]},
                ],
                MessageAction="SUPPRESS",
            )
            _cognito_call_with_retry(
                cognito.admin_set_user_password,
                UserPoolId=pool_id,
                Username=email,
                Password=demo_password,
                Permanent=True,
            )
            created_count += 1
        elif reset_passwords:
            _cognito_call_with_retry(
                cognito.admin_set_user_password,
                UserPoolId=pool_id,
                Username=email,
                Password=demo_password,
                Permanent=True,
            )

        if idx % 20 == 0 or idx == total_cog:
            print(f"  Cognito progress: {idx}/{total_cog} processed (created={created_count}, existing={existing_count})")
        time.sleep(0.08)

    creds_path = _save_local_demo_credentials_file(
        demo_password=demo_password,
        was_auto_generated=auto_generated,
        region=eff_region,
        user_pool_id=pool_id,
        scope=scope,
    )
    print(f"  [OK] Demo sign-in credentials written securely (chmod 600, never logged) to: {creds_path.name}")

    return {
        "dry_run": False,
        "wings": len(wings),
        "users": len(users),
        "events": len(dataset["events"]),
        "announcements": len(dataset["announcements"]),
        "notifications": len(dataset["notifications"]),
        "cognito_created": created_count,
        "cognito_existing": existing_count,
        "credentials_file": str(creds_path),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed AVLGI synthetic dataset into AWS DynamoDB & Cognito.")
    parser.add_argument("--profile", default=None, help="AWS CLI profile name (default from manifest/avlgi)")
    parser.add_argument("--region", default=None, help="AWS region override")
    parser.add_argument("--manifest", default=str(DEFAULT_MANIFEST_PATH), help="Path to deployment_manifest.json")
    parser.add_argument(
        "--scope",
        choices=["all", "showcase"],
        default="all",
        help="Seed all 115 users in Cognito ('all') or Super Admin + 14 Wing Admins + 10 sample members ('showcase').",
    )
    parser.add_argument("--non-interactive", action="store_true", help="Auto-generate demo password without prompting.")
    parser.add_argument("--reset-passwords", action="store_true", help="Reset passwords for existing Cognito demo users.")
    parser.add_argument("--dry-run", action="store_true", help="Preview seed counts without modifying AWS.")
    args = parser.parse_args()

    res = seed_aws(
        profile=args.profile,
        region=args.region,
        manifest_path=Path(args.manifest),
        scope=args.scope,
        non_interactive=args.non_interactive,
        dry_run=args.dry_run,
        reset_passwords=args.reset_passwords,
    )
    if args.dry_run:
        print("AVLGI AWS Seed Dry-Run:", res)
    else:
        print("AVLGI AWS Seed Completed:", {k: v for k, v in res.items() if "password" not in k.lower()})


if __name__ == "__main__":
    main()
