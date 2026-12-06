"""Lambda handler for In-App Notifications and Super Admin Announcements."""

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List

from backend.models.schemas import (
    RECORD_TYPE_ANNOUNCEMENT,
    RECORD_TYPE_NOTIFICATION,
    ROLE_SUPER_ADMIN,
    STATUS_ACTIVE,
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
from backend.services.stepfunctions_service import handle_step_function_task


def lambda_handler(event: Dict[str, Any], context: Any = None) -> Dict[str, Any]:
    # Direct AWS Step Functions Task invocation
    if isinstance(event, dict) and "step" in event and "requestContext" not in event:
        return handle_step_function_task(event)

    method, path = get_method_and_path(event)
    if method == "OPTIONS":
        return json_response(200, {"ok": True})

    actor, err = authenticate_request(event)
    if err:
        return err

    body = parse_body(event)
    parts = [p for p in path.strip("/").split("/") if p]

    try:
        # Announcements routes (/api/announcements...)
        if "announcements" in parts:
            idx = parts.index("announcements")
            tail = parts[idx + 1 :]

            if method == "GET" and not tail:
                items = db.list_announcements()
                return json_response(200, {"items": items, "total": len(items)})

            if method == "POST" and not tail:
                role_err = require_roles(actor, [ROLE_SUPER_ADMIN])
                if role_err:
                    return role_err
                title = (body.get("title") or "").strip()
                message = (body.get("message") or "").strip()
                priority = (body.get("priority") or "NORMAL").strip().upper()
                if len(title) < 3 or len(message) < 5:
                    return json_response(
                        400, {"error": "Announcement title and message are required."}
                    )

                now = datetime.now(timezone.utc).isoformat()
                ann_id = f"ANN-{uuid.uuid4().hex[:10].upper()}"
                ann_item = {
                    "event_id": ann_id,
                    "record_type": RECORD_TYPE_ANNOUNCEMENT,
                    "title": title,
                    "message": message,
                    "priority": priority if priority in {"NORMAL", "HIGH"} else "NORMAL",
                    "created_by": actor["user_id"],
                    "created_by_name": actor.get("full_name", "Super Admin"),
                    "created_at": now,
                }
                db.put_event_item(ann_item)

                # Broadcast in-app notification to all active users
                active_users = [u for u in db.list_users() if u.get("status") == STATUS_ACTIVE]
                notifs: List[Dict[str, Any]] = []
                for u in active_users:
                    notifs.append(
                        {
                            "event_id": f"NOTIF-{uuid.uuid4().hex[:12].upper()}",
                            "record_type": RECORD_TYPE_NOTIFICATION,
                            "recipient_id": u["user_id"],
                            "source_event_id": ann_id,
                            "wing_id": u.get("wing_id", ""),
                            "wing_name": "Organization-wide",
                            "visibility": "ALL_WINGS",
                            "title": f"Announcement: {title}",
                            "message": message,
                            "is_read": False,
                            "created_at": now,
                        }
                    )
                if notifs:
                    db.batch_put_event_items(notifs)

                log_event(
                    "INFO",
                    "notifications_lambda",
                    "CREATE_ANNOUNCEMENT",
                    f"Published announcement {ann_id} to {len(notifs)} active users",
                    actor_id=actor["user_id"],
                )
                return json_response(
                    201,
                    {
                        "message": "Organizational announcement published.",
                        "announcement": ann_item,
                        "notifications_sent": len(notifs),
                    },
                )

            if method == "DELETE" and len(tail) == 1:
                role_err = require_roles(actor, [ROLE_SUPER_ADMIN])
                if role_err:
                    return role_err
                deleted = db.delete_event_item(tail[0])
                if not deleted:
                    return json_response(404, {"error": "Announcement not found."})
                return json_response(200, {"message": "Announcement deleted."})

            return json_response(404, {"error": f"Announcements route not found: {method} {path}"})

        # Notifications routes (/api/notifications...)
        if "notifications" in parts:
            idx = parts.index("notifications")
            tail = parts[idx + 1 :]

            if method == "GET" and not tail:
                notifs = db.list_notifications(recipient_id=actor["user_id"])
                unread_count = sum(1 for n in notifs if not n.get("is_read"))
                return json_response(
                    200,
                    {
                        "items": notifs,
                        "total": len(notifs),
                        "unread_count": unread_count,
                    },
                )

            if method == "POST" and tail == ["read-all"]:
                notifs = db.list_notifications(recipient_id=actor["user_id"])
                updated_count = 0
                for n in notifs:
                    if not n.get("is_read"):
                        db.update_event_item(n["event_id"], {"is_read": True})
                        updated_count += 1
                return json_response(
                    200, {"message": "All notifications marked as read.", "updated": updated_count}
                )

            if method == "POST" and len(tail) == 2 and tail[1] == "read":
                notif_id = tail[0]
                notif = db.get_event_item(notif_id)
                if not notif or notif.get("record_type") != RECORD_TYPE_NOTIFICATION:
                    return json_response(404, {"error": "Notification not found."})
                if notif.get("recipient_id") != actor["user_id"]:
                    return json_response(403, {"error": "Cannot modify another user's notification."})
                updated = db.update_event_item(notif_id, {"is_read": True})
                return json_response(200, {"notification": updated})

        return json_response(404, {"error": f"Notifications route not found: {method} {path}"})
    except Exception as exc:
        log_event(
            "ERROR",
            "notifications_lambda",
            "UNHANDLED_ERROR",
            str(exc),
            actor_id=actor.get("user_id"),
        )
        return json_response(500, {"error": "Internal notifications service error."})
