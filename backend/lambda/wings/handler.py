"""Lambda handler for Wings management and Role-Based Dashboard statistics."""

import json
from datetime import datetime, timezone
from typing import Any, Dict, List

from backend.config import settings
from backend.models.schemas import (
    EVENT_STATUS_PUBLISHED,
    ROLE_MEMBER,
    ROLE_SUPER_ADMIN,
    ROLE_WING_ADMIN,
    STATUS_ACTIVE,
    STATUS_PENDING_APPROVAL,
    VISIBILITY_ALL_WINGS,
    serialize_user,
)
from backend.services.db_service import db
from backend.services.http_utils import (
    authenticate_request,
    get_method_and_path,
    json_response,
    parse_body,
    require_roles,
)
from backend.services.logger import log_event


def _read_recent_activities(limit: int = 12) -> List[Dict[str, Any]]:
    if settings.is_aws:
        return []
    log_file = settings.DATA_DIR / "local_logs.jsonl"
    if not log_file.exists():
        return []
    lines = log_file.read_text(encoding="utf-8").splitlines()[-50:]
    activities: List[Dict[str, Any]] = []
    for raw in reversed(lines):
        try:
            entry = json.loads(raw)
            if entry.get("action") in {
                "REGISTER",
                "APPROVE_MEMBER",
                "REJECT_MEMBER",
                "CREATE_WING_ADMIN",
                "4_SaveEventToDynamoDB",
                "CREATE_ANNOUNCEMENT",
                "UPDATE_STATUS",
            }:
                activities.append(entry)
            if len(activities) >= limit:
                break
        except json.JSONDecodeError:
            continue
    return activities


def _enrich_wings(wings: List[Dict[str, Any]], users: List[Dict[str, Any]], events: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    enriched = []
    for w in wings:
        wid = w["wing_id"]
        wing_members = [u for u in users if u.get("wing_id") == wid and u.get("role") == ROLE_MEMBER]
        active_members = [u for u in wing_members if u.get("status") == STATUS_ACTIVE]
        pending_members = [u for u in wing_members if u.get("status") == STATUS_PENDING_APPROVAL]
        wing_admin = next(
            (u for u in users if u.get("wing_id") == wid and u.get("role") == ROLE_WING_ADMIN and u.get("status") == STATUS_ACTIVE),
            None,
        )
        wing_events = [e for e in events if e.get("wing_id") == wid and e.get("status") == EVENT_STATUS_PUBLISHED]
        enriched.append(
            {
                **w,
                "active_member_count": len(active_members),
                "pending_member_count": len(pending_members),
                "event_count": len(wing_events),
                "wing_admin_id": wing_admin["user_id"] if wing_admin else w.get("wing_admin_id", ""),
                "wing_admin_name": wing_admin["full_name"] if wing_admin else w.get("wing_admin_name", "Unassigned"),
                "wing_admin_email": wing_admin["email"] if wing_admin else w.get("wing_admin_email", ""),
            }
        )
    return enriched


def lambda_handler(event: Dict[str, Any], context: Any = None) -> Dict[str, Any]:
    method, path = get_method_and_path(event)
    if method == "OPTIONS":
        return json_response(200, {"ok": True})

    parts = [p for p in path.strip("/").split("/") if p]
    tail = parts[parts.index("wings") + 1 :] if "wings" in parts else []
    sub = tail[0] if tail else ""

    # GET /api/wings (also usable on registration screen without auth)
    if method == "GET" and not sub:
        wings = db.list_wings()
        users = db.list_users()
        events = db.list_events()
        enriched = _enrich_wings(wings, users, events)
        return json_response(200, {"items": enriched, "total": len(enriched)})

    # All other endpoints require authentication
    actor, err = authenticate_request(event)
    if err:
        return err

    body = parse_body(event)

    try:
        # GET /api/wings/dashboard
        if method == "GET" and sub == "dashboard":
            wings = db.list_wings()
            users = db.list_users()
            events = db.list_events()
            today_str = datetime.now().strftime("%Y-%m-%d")

            enriched_wings = _enrich_wings(wings, users, events)
            all_members = [u for u in users if u.get("role") == ROLE_MEMBER]
            active_members = [u for u in all_members if u.get("status") == STATUS_ACTIVE]
            pending_members = [u for u in all_members if u.get("status") == STATUS_PENDING_APPROVAL]

            visible_events = []
            for ev in events:
                if actor["role"] == ROLE_SUPER_ADMIN:
                    visible_events.append(ev)
                elif ev.get("visibility") == VISIBILITY_ALL_WINGS or ev.get("wing_id") == actor.get("wing_id"):
                    visible_events.append(ev)

            upcoming_events = sorted(
                [
                    e
                    for e in visible_events
                    if e.get("status") == EVENT_STATUS_PUBLISHED and e.get("event_date", "") >= today_str
                ],
                key=lambda e: (e.get("event_date", ""), e.get("start_time", "")),
            )

            notifications = db.list_notifications(recipient_id=actor["user_id"])
            unread_count = sum(1 for n in notifications if not n.get("is_read"))
            announcements = db.list_announcements()

            if actor["role"] == ROLE_SUPER_ADMIN:
                wing_admins = [u for u in users if u.get("role") == ROLE_WING_ADMIN and u.get("status") == STATUS_ACTIVE]
                return json_response(
                    200,
                    {
                        "role": ROLE_SUPER_ADMIN,
                        "stats": {
                            "total_members": len(active_members),
                            "total_wings": len(wings),
                            "total_wing_admins": len(wing_admins),
                            "total_events": len(events),
                            "upcoming_events_count": len(upcoming_events),
                            "pending_registrations": len(pending_members),
                            "unread_notifications": unread_count,
                        },
                        "wing_distribution": [
                            {
                                "wing_id": w["wing_id"],
                                "name": w["name"],
                                "area": w.get("area", w["name"]),
                                "active_members": w["active_member_count"],
                                "pending_members": w["pending_member_count"],
                                "wing_admin_name": w["wing_admin_name"],
                                "events": w["event_count"],
                            }
                            for w in enriched_wings
                        ],
                        "upcoming_events": upcoming_events[:6],
                        "recent_activities": _read_recent_activities(10),
                        "announcements": announcements[:4],
                    },
                )

            if actor["role"] == ROLE_WING_ADMIN:
                my_wing_id = actor.get("wing_id", "")
                my_wing = next((w for w in enriched_wings if w["wing_id"] == my_wing_id), {})
                my_members = [u for u in all_members if u.get("wing_id") == my_wing_id]
                my_active = [u for u in my_members if u.get("status") == STATUS_ACTIVE]
                my_pending = sorted(
                    [u for u in my_members if u.get("status") == STATUS_PENDING_APPROVAL],
                    key=lambda u: u.get("created_at", ""),
                    reverse=True,
                )
                recent_regs = sorted(
                    my_members, key=lambda u: u.get("created_at", ""), reverse=True
                )[:5]
                my_upcoming = [e for e in upcoming_events if e.get("wing_id") == my_wing_id]
                return json_response(
                    200,
                    {
                        "role": ROLE_WING_ADMIN,
                        "wing": my_wing,
                        "stats": {
                            "wing_member_count": len(my_active),
                            "pending_approvals": len(my_pending),
                            "upcoming_wing_events": len(my_upcoming),
                            "total_visible_upcoming": len(upcoming_events),
                            "unread_notifications": unread_count,
                        },
                        "pending_members": [serialize_user(u, viewer=actor) for u in my_pending[:6]],
                        "recent_registrations": [serialize_user(u, viewer=actor) for u in recent_regs],
                        "upcoming_events": upcoming_events[:6],
                        "announcements": announcements[:3],
                    },
                )

            # Member Dashboard
            my_wing_id = actor.get("wing_id", "")
            my_wing = next((w for w in enriched_wings if w["wing_id"] == my_wing_id), {})
            return json_response(
                200,
                {
                    "role": ROLE_MEMBER,
                    "wing": my_wing,
                    "stats": {
                        "total_members": len(active_members),
                        "total_wings": len(wings),
                        "upcoming_events_count": len(upcoming_events),
                        "unread_notifications": unread_count,
                    },
                    "upcoming_events": upcoming_events[:6],
                    "recent_notifications": notifications[:5],
                    "announcements": announcements[:3],
                },
            )

        # PUT /api/wings/{id} (Super Admin ONLY)
        if method == "PUT" and sub:
            role_err = require_roles(actor, [ROLE_SUPER_ADMIN])
            if role_err:
                return role_err
            wing = db.get_wing(sub)
            if not wing:
                return json_response(404, {"error": "Wing not found."})
            updates: Dict[str, Any] = {}
            for field in ["name", "area", "description", "meeting_location", "status"]:
                if field in body and body[field] is not None:
                    updates[field] = str(body[field]).strip()
            updates["updated_at"] = datetime.now(timezone.utc).isoformat()
            updated = db.update_wing(sub, updates)
            log_event(
                "INFO",
                "wings_lambda",
                "UPDATE_WING",
                f"Updated wing {sub}",
                actor_id=actor["user_id"],
            )
            return json_response(200, {"message": "Wing updated.", "wing": updated})

        return json_response(404, {"error": f"Wings route not found: {method} {path}"})
    except Exception as exc:
        log_event("ERROR", "wings_lambda", "UNHANDLED_ERROR", str(exc), actor_id=actor.get("user_id"))
        return json_response(500, {"error": "Internal wings service error."})
