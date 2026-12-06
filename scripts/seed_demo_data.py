"""Seed script generating 14 Bengaluru wings, 1 Super Admin, 14 Wing Admins, 100 members, events, announcements, and notifications."""

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from backend.config import settings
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
from backend.services.auth_service import auth_service
from backend.services.db_service import db

DEMO_PASSWORD = "AvlgiDemo@2026"

WINGS_DATA = [
    ("WING-01", "Jayanagar", "South Bengaluru", "4th Block Community Hall, Jayanagar", 8),
    ("WING-02", "JP Nagar", "South Bengaluru", "Phase 2 Civic Centre, JP Nagar", 7),
    ("WING-03", "Indiranagar", "East Bengaluru", "100 Feet Road Empowerment Hub, Indiranagar", 7),
    ("WING-04", "Koramangala", "South-East Bengaluru", "4th Block Women's Collective, Koramangala", 8),
    ("WING-05", "Basavanagudi", "South Bengaluru", "Gandhi Bazaar Cultural Annex, Basavanagudi", 7),
    ("WING-06", "Rajajinagar", "West Bengaluru", "3rd Block Mahila Kendra, Rajajinagar", 7),
    ("WING-07", "Malleshwaram", "North-West Bengaluru", "8th Cross Heritage Hall, Malleshwaram", 7),
    ("WING-08", "Vijayanagar", "West Bengaluru", "RPC Layout Community Center, Vijayanagar", 7),
    ("WING-09", "Banashankari", "South Bengaluru", "Stage 2 Seva Sadan, Banashankari", 7),
    ("WING-10", "BTM Layout", "South Bengaluru", "2nd Stage Civic Pavilion, BTM Layout", 7),
    ("WING-11", "Whitefield", "East Bengaluru", "ITPL Main Road Outreach Studio, Whitefield", 7),
    ("WING-12", "Hebbal", "North Bengaluru", "Kempapura Lakefront Hall, Hebbal", 7),
    ("WING-13", "Yelahanka", "North Bengaluru", "New Town Sector A Forum, Yelahanka", 7),
    ("WING-14", "Electronic City", "South-East Bengaluru", "Phase 1 Tech Park Annex, Electronic City", 7),
]

FIRST_NAMES = [
    "Ananya", "Bhavana", "Chaitra", "Deepika", "Eesha", "Falguni", "Gayatri", "Harini",
    "Ishita", "Janaki", "Kavya", "Lakshmi", "Meera", "Nandini", "Ojaswi", "Pallavi",
    "Radhika", "Sahana", "Tanvi", "Usha", "Vaishnavi", "Yamini", "Zoya", "Aditi",
    "Brinda", "Charulatha", "Divya", "Gowri", "Hamsa", "Indira", "Jagruthi", "Keerthi",
    "Lavanya", "Madhuri", "Nethra", "Prathibha", "Rashmi", "Shreya", "Tejaswini", "Vidya",
]

LAST_NAMES = [
    "Rao", "Kulkarni", "Deshpande", "Murthy", "Nair", "Iyer", "Shetty", "Gowda",
    "Hegde", "Sharma", "Menon", "Bhat", "Joshi", "Patil", "Krishnan", "Subramanian",
    "Raghavan", "Kamath", "Pai", "Srinivasan", "Narayanan", "Reddy", "Prasad", "Verma",
]

OCCUPATIONS = [
    "Software Engineer", "School Educator", "Pediatrician", "Chartered Accountant",
    "Textile Entrepreneur", "Nutritionist", "Architect", "Legal Advisor",
    "Social Worker", "Pharmacist", "UX Designer", "Small Business Owner",
    "Bank Officer", "Clinical Psychologist", "Interior Designer", "Biotech Researcher",
    "Classical Dance Teacher", "Journalist", "Sustainability Consultant", "HR Specialist",
]

WING_ADMIN_NAMES = [
    "Meenakshi Kulkarni", "Vasudha Rao", "Sumathi Nair", "Rukmini Shetty",
    "Padmavati Hegde", "Nirmala Deshpande", "Sujatha Murthy", "Kalpana Gowda",
    "Anasuya Bhat", "Revathi Krishnan", "Savithri Iyer", "Shobha Patil",
    "Hemalatha Kamath", "Jayashree Menon",
]


def seed_all(reset: bool = True) -> dict:
    if reset and not settings.is_aws:
        for fname in [
            f"{settings.DYNAMODB_USERS_TABLE}.json",
            f"{settings.DYNAMODB_WINGS_TABLE}.json",
            f"{settings.DYNAMODB_EVENTS_TABLE}.json",
            "local_auth_users.json",
        ]:
            target = settings.DATA_DIR / fname
            if target.exists():
                target.unlink()

    now = datetime.now(timezone.utc).isoformat()
    super_admin_id = "USR-SA-0001"
    super_admin_email = "superadmin@avlgi-demo.org"

    users = []
    wings = []

    # 1. Super Admin
    auth_service.sign_up(
        email=super_admin_email, password=DEMO_PASSWORD, user_id=super_admin_id, auto_verify=True
    )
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
            "created_at": now,
            "updated_at": now,
        }
    )

    # 2. 14 Wings + 14 Wing Admins
    for idx, (wing_id, name, zone, location, member_target) in enumerate(WINGS_DATA):
        wa_num = idx + 1
        wa_user_id = f"USR-WA-{wa_num:04d}"
        wa_name = WING_ADMIN_NAMES[idx]
        slug = name.lower().replace(" ", "")
        wa_email = f"admin.{slug}@avlgi-demo.org"

        auth_service.sign_up(
            email=wa_email, password=DEMO_PASSWORD, user_id=wa_user_id, auto_verify=True
        )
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
                "description": f"AVLGI {name} community wing supporting women's literacy, entrepreneurship, and wellness initiatives in {zone}.",
                "target_member_count": member_target,
                "wing_admin_id": wa_user_id,
                "wing_admin_name": wa_name,
                "wing_admin_email": wa_email,
                "status": "ACTIVE",
                "created_at": now,
                "updated_at": now,
            }
        )

    # 3. Exactly 100 synthetic members: 2 wings with 8 members, 12 wings with 7 members
    member_counter = 0
    pending_indices = {15, 37, 68, 92}  # 4 pending approvals out of 100 members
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
            phone = f"+91-90001-{10000 + member_counter:05d}"[-15:]
            # Format clean +91-90001-XXXXX
            phone = f"+91-90001-{member_counter:05d}"
            is_pending = member_counter in pending_indices
            status = STATUS_PENDING_APPROVAL if is_pending else STATUS_ACTIVE

            auth_service.sign_up(
                email=email, password=DEMO_PASSWORD, user_id=user_id, auto_verify=True
            )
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
                    "created_at": now,
                    "updated_at": now,
                }
            )

    assert member_counter == 100, f"Expected 100 members, generated {member_counter}"

    db.batch_put_wings(wings)
    db.batch_put_users(users)

    # 4. Sample Events across wings (Dec 2026 - Jan 2027)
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

    event_items = []
    for (
        eid,
        title,
        desc,
        edate,
        stime,
        etime,
        venue,
        vis,
        wid,
        wname,
        cby,
        cname,
    ) in sample_events:
        event_items.append(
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
        )

    # 5. Organizational Announcements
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

    # 6. Initial notifications for active users
    notifications = []
    notif_seq = 0
    active_users = [u for u in users if u["status"] == STATUS_ACTIVE]
    for ev in event_items[:3]:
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

    db.batch_put_event_items(event_items + announcements + notifications)

    summary = {
        "wings": len(wings),
        "super_admins": sum(1 for u in users if u["role"] == ROLE_SUPER_ADMIN),
        "wing_admins": sum(1 for u in users if u["role"] == ROLE_WING_ADMIN),
        "members": sum(1 for u in users if u["role"] == ROLE_MEMBER),
        "events": len(event_items),
        "announcements": len(announcements),
        "notifications": len(notifications),
    }
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Seed AVLGI demonstration dataset.")
    parser.add_argument("--no-reset", action="store_true", help="Do not clear existing local data files before seeding.")
    args = parser.parse_args()
    result = seed_all(reset=not args.no_reset)
    print("AVLGI seed completed:", result)
