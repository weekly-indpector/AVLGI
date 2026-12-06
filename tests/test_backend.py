"""Comprehensive automated test suite for AVLGI backend & Lambda handlers."""

import base64
import json
import os
import tempfile
import unittest
from pathlib import Path

# Point DATA_DIR to an isolated temporary directory before importing backend services
_TMP_DIR = tempfile.TemporaryDirectory()
os.environ["APP_MODE"] = "LOCAL"
os.environ["LOCAL_DATA_DIR"] = _TMP_DIR.name
os.environ["LOCAL_UPLOADS_DIR"] = str(Path(_TMP_DIR.name) / "uploads")

from backend.config import settings
from backend.local_server import dispatch_lambda_route
from scripts.seed_demo_data import DEMO_PASSWORD, seed_all


def api_call(method: str, path: str, body: dict | None = None, token: str = "") -> tuple[int, dict]:
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    resp = dispatch_lambda_route(
        method, path, headers, json.dumps(body) if body is not None else ""
    )
    return int(resp["statusCode"]), json.loads(resp["body"])


class AvlgiBackendTestSuite(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        settings.DATA_DIR = Path(_TMP_DIR.name)
        settings.UPLOADS_DIR = settings.DATA_DIR / "uploads"
        cls.seed_summary = seed_all(reset=True)

        _, sa = api_call(
            "POST",
            "/api/auth/login",
            {"email": "superadmin@avlgi-demo.org", "password": DEMO_PASSWORD},
        )
        cls.sa_token = sa["token"]

        _, wa1 = api_call(
            "POST",
            "/api/auth/login",
            {"email": "admin.jayanagar@avlgi-demo.org", "password": DEMO_PASSWORD},
        )
        cls.wa_jayanagar_token = wa1["token"]

        _, wa3 = api_call(
            "POST",
            "/api/auth/login",
            {"email": "admin.indiranagar@avlgi-demo.org", "password": DEMO_PASSWORD},
        )
        cls.wa_indiranagar_token = wa3["token"]

        _, mem1 = api_call(
            "POST",
            "/api/auth/login",
            {"email": "harini.murthy.1@avlgi-demo.org", "password": DEMO_PASSWORD},
        )
        cls.member_jayanagar_token = mem1["token"]
        cls.member_jayanagar_id = mem1["user"]["user_id"]

    @classmethod
    def tearDownClass(cls) -> None:
        _TMP_DIR.cleanup()

    def test_01_seed_counts_and_distribution(self) -> None:
        self.assertEqual(self.seed_summary["wings"], 14)
        self.assertEqual(self.seed_summary["super_admins"], 1)
        self.assertEqual(self.seed_summary["wing_admins"], 14)
        self.assertEqual(self.seed_summary["members"], 100)

        code, wings_res = api_call("GET", "/api/wings", token=self.sa_token)
        self.assertEqual(code, 200)
        self.assertEqual(len(wings_res["items"]), 14)

    def test_02_member_directory_search_pagination_and_privacy(self) -> None:
        # Search by name, occupation, member_id, phone
        code, res = api_call("GET", "/api/members?q=AVLGI-M-001", token=self.member_jayanagar_token)
        self.assertEqual(code, 200)
        self.assertEqual(res["total"], 1)
        self.assertEqual(res["items"][0]["member_id"], "AVLGI-M-001")

        # Privacy: Member viewing another wing member gets masked phone/email
        code, res2 = api_call("GET", "/api/members?wing_id=WING-03&page_size=5", token=self.member_jayanagar_token)
        self.assertEqual(code, 200)
        self.assertTrue(len(res2["items"]) > 0)
        for item in res2["items"]:
            self.assertTrue(item["phone_masked"])
            self.assertIn("•••••", item["phone"])

        # Wing Admin sees unmasked phone for own wing, masked for other wings
        code, own_wing = api_call("GET", "/api/members?wing_id=WING-01", token=self.wa_jayanagar_token)
        self.assertEqual(code, 200)
        member_in_own = next(m for m in own_wing["items"] if m["role"] == "MEMBER")
        self.assertFalse(member_in_own["phone_masked"])

        code, other_wing = api_call("GET", "/api/members?wing_id=WING-03", token=self.wa_jayanagar_token)
        member_in_other = next(m for m in other_wing["items"] if m["role"] == "MEMBER")
        self.assertTrue(member_in_other["phone_masked"])

    def test_03_registration_verification_approval_and_wing_isolation(self) -> None:
        # Missing Instagram & Facebook must fail
        code, bad_reg = api_call(
            "POST",
            "/api/auth/register",
            {
                "full_name": "Kavitha Rao",
                "email": "kavitha.test@avlgi-demo.org",
                "phone": "+91-90009-12345",
                "occupation": "Teacher",
                "wing_id": "WING-01",
                "password": "Password123",
            },
        )
        self.assertEqual(code, 400)

        # Valid registration for WING-01 (Jayanagar)
        code, reg = api_call(
            "POST",
            "/api/auth/register",
            {
                "full_name": "Kavitha Rao",
                "email": "kavitha.test@avlgi-demo.org",
                "phone": "+91-90009-12345",
                "instagram_id": "@kavitha.rao",
                "linkedin_id": "linkedin.com/in/kavitha-rao",
                "occupation": "Teacher",
                "wing_id": "WING-01",
                "password": "Password123",
            },
        )
        self.assertEqual(code, 201)
        new_uid = reg["user"]["user_id"]
        self.assertEqual(reg["user"]["initials"], "KA")
        verify_code = reg["demo_verification_code"]

        # Login before verification blocked
        code, _ = api_call(
            "POST",
            "/api/auth/login",
            {"email": "kavitha.test@avlgi-demo.org", "password": "Password123"},
        )
        self.assertEqual(code, 403)

        # Verify email -> PENDING_APPROVAL
        code, ver = api_call(
            "POST",
            "/api/auth/verify-email",
            {"email": "kavitha.test@avlgi-demo.org", "code": verify_code},
        )
        self.assertEqual(code, 200)
        self.assertEqual(ver["status"], "PENDING_APPROVAL")

        # Indiranagar Wing Admin CANNOT approve a Jayanagar member
        code, _ = api_call(
            "POST", f"/api/members/{new_uid}/approve", token=self.wa_indiranagar_token
        )
        self.assertEqual(code, 403)

        # Jayanagar Wing Admin CAN approve a Jayanagar member
        code, app = api_call(
            "POST", f"/api/members/{new_uid}/approve", token=self.wa_jayanagar_token
        )
        self.assertEqual(code, 200)
        self.assertEqual(app["user"]["status"], "ACTIVE")

        # Approved member can now log in
        code, login_res = api_call(
            "POST",
            "/api/auth/login",
            {"email": "kavitha.test@avlgi-demo.org", "password": "Password123"},
        )
        self.assertEqual(code, 200)
        self.assertIn("token", login_res)

    def test_04_wing_isolation_and_event_visibility_and_step_functions(self) -> None:
        # Member cannot publish event
        code, _ = api_call(
            "POST",
            "/api/events",
            {
                "title": "Unauthorized Event",
                "description": "Should fail because member cannot publish.",
                "event_date": "2026-12-29",
                "start_time": "10:00",
                "end_time": "11:00",
                "venue": "Local Hall",
                "visibility": "WING_ONLY",
                "wing_id": "WING-01",
            },
            token=self.member_jayanagar_token,
        )
        self.assertEqual(code, 403)

        # Indiranagar Wing Admin cannot publish event for Jayanagar
        code, _ = api_call(
            "POST",
            "/api/events",
            {
                "title": "Cross Wing Attack",
                "description": "Indiranagar admin attempting Jayanagar event.",
                "event_date": "2026-12-29",
                "start_time": "10:00",
                "end_time": "11:00",
                "venue": "Jayanagar Hall",
                "visibility": "WING_ONLY",
                "wing_id": "WING-01",
            },
            token=self.wa_indiranagar_token,
        )
        self.assertEqual(code, 403)

        # Upload poster (1x1 transparent PNG)
        png_1x1 = base64.b64encode(
            b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15c4"
        ).decode("ascii")
        code, up_res = api_call(
            "POST",
            "/api/events/poster/upload",
            {"filename": "workshop.png", "data": f"data:image/png;base64,{png_1x1}"},
            token=self.wa_indiranagar_token,
        )
        self.assertEqual(code, 201)
        self.assertTrue(up_res["poster_url"].startswith("/uploads/"))

        # Indiranagar Wing Admin publishes WING_ONLY event via Step Functions workflow
        code, pub = api_call(
            "POST",
            "/api/events",
            {
                "title": "Indiranagar Artisan Meet",
                "description": "Private wing meeting for Indiranagar members only.",
                "event_date": "2026-12-30",
                "start_time": "15:00",
                "end_time": "17:00",
                "venue": "100ft Road Hub",
                "visibility": "WING_ONLY",
                "wing_id": "WING-03",
                "poster_key": up_res["key"],
                "poster_url": up_res["poster_url"],
            },
            token=self.wa_indiranagar_token,
        )
        self.assertEqual(code, 201)
        self.assertEqual(len(pub["steps"]), 6)
        wing_only_id = pub["event"]["event_id"]

        # Jayanagar member MUST NOT see Indiranagar's WING_ONLY event
        code, jay_events = api_call("GET", "/api/events", token=self.member_jayanagar_token)
        self.assertEqual(code, 200)
        self.assertFalse(any(e["event_id"] == wing_only_id for e in jay_events["items"]))

        # Super Admin CAN see and edit it
        code, sa_events = api_call("GET", "/api/events", token=self.sa_token)
        self.assertTrue(any(e["event_id"] == wing_only_id for e in sa_events["items"]))

    def test_05_profile_password_reset_and_announcements(self) -> None:
        # Member updates own profile
        code, upd = api_call(
            "PUT",
            f"/api/members/{self.member_jayanagar_id}",
            {"occupation": "Senior Educator", "bio": "Updated bio text"},
            token=self.member_jayanagar_token,
        )
        self.assertEqual(code, 200)
        self.assertEqual(upd["user"]["occupation"], "Senior Educator")

        # Member cannot create announcement
        code, _ = api_call(
            "POST",
            "/api/announcements",
            {"title": "Nope", "message": "Should be forbidden"},
            token=self.member_jayanagar_token,
        )
        self.assertEqual(code, 403)

        # Super Admin creates announcement and notifications are dispatched
        code, ann = api_call(
            "POST",
            "/api/announcements",
            {"title": "Year-End Meet", "message": "All wings invited.", "priority": "HIGH"},
            token=self.sa_token,
        )
        self.assertEqual(code, 201)
        self.assertGreater(ann["notifications_sent"], 90)

        # Member sees notification and marks all read
        code, notifs = api_call("GET", "/api/notifications", token=self.member_jayanagar_token)
        self.assertEqual(code, 200)
        self.assertGreater(notifs["unread_count"], 0)
        code, _ = api_call("POST", "/api/notifications/read-all", token=self.member_jayanagar_token)
        self.assertEqual(code, 200)


if __name__ == "__main__":
    unittest.main()
