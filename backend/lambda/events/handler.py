"""Lambda handler for Event Management, Poster Uploads, and Step Functions Publication."""

from datetime import datetime, timezone
from typing import Any, Dict

from backend.models.schemas import (
    EVENT_STATUS_CANCELLED,
    ROLE_SUPER_ADMIN,
    ROLE_WING_ADMIN,
    VISIBILITY_ALL_WINGS,
    validate_event_payload,
)
from backend.services.db_service import db
from backend.services.http_utils import (
    authenticate_request,
    can_manage_wing,
    get_method_and_path,
    get_query_params,
    json_response,
    parse_body,
    require_roles,
)
from backend.services.logger import log_event
from backend.services.stepfunctions_service import (
    execute_event_publication_workflow,
    handle_step_function_task,
)
from backend.services.storage_service import storage_service


def _extract_event_tail(path: str) -> list[str]:
    parts = [p for p in path.strip("/").split("/") if p]
    if "events" not in parts:
        return []
    return parts[parts.index("events") + 1 :]


def _can_view_event(actor: Dict[str, Any], ev: Dict[str, Any]) -> bool:
    if actor["role"] == ROLE_SUPER_ADMIN:
        return True
    if ev.get("visibility") == VISIBILITY_ALL_WINGS:
        return True
    return ev.get("wing_id") == actor.get("wing_id")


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

    params = get_query_params(event)
    body = parse_body(event)
    tail = _extract_event_tail(path)

    try:
        # POST /api/events/poster/presign
        if method == "POST" and tail == ["poster", "presign"]:
            role_err = require_roles(actor, [ROLE_SUPER_ADMIN, ROLE_WING_ADMIN])
            if role_err:
                return role_err
            filename = (body.get("filename") or "poster.png").strip()
            content_type = (body.get("content_type") or "image/png").strip()
            file_size = body.get("file_size")
            meta = storage_service.create_presigned_upload(
                filename, content_type, file_size=file_size
            )
            return json_response(200, meta)

        # POST /api/events/poster/upload
        if method == "POST" and tail == ["poster", "upload"]:
            role_err = require_roles(actor, [ROLE_SUPER_ADMIN, ROLE_WING_ADMIN])
            if role_err:
                return role_err
            filename = (body.get("filename") or "poster.png").strip()
            content_type = body.get("content_type")
            data_b64 = body.get("data") or ""
            if not data_b64:
                return json_response(400, {"error": "Image data is required."})
            saved = storage_service.save_base64_poster(
                filename, data_b64, content_type=content_type
            )
            return json_response(201, saved)

        # GET /api/events
        if method == "GET" and not tail:
            wing_filter = (params.get("wing_id") or "").strip()
            vis_filter = (params.get("visibility") or "").strip()
            month_filter = (params.get("month") or "").strip()  # YYYY-MM
            status_filter = (params.get("status") or "").strip()
            upcoming_only = (params.get("upcoming") or "").lower() == "true"
            today_str = datetime.now().strftime("%Y-%m-%d")

            events = [ev for ev in db.list_events() if _can_view_event(actor, ev)]
            filtered = []
            for ev in events:
                if wing_filter and ev.get("wing_id") != wing_filter:
                    continue
                if vis_filter and ev.get("visibility") != vis_filter:
                    continue
                if month_filter and not (ev.get("event_date") or "").startswith(month_filter):
                    continue
                if status_filter and ev.get("status") != status_filter:
                    continue
                if upcoming_only and (ev.get("event_date") or "") < today_str:
                    continue
                if ev.get("poster_key"):
                    ev["poster_url"] = storage_service.get_presigned_download_url(ev["poster_key"])
                filtered.append(ev)

            filtered.sort(key=lambda e: (e.get("event_date", ""), e.get("start_time", "")))
            return json_response(200, {"items": filtered, "total": len(filtered)})

        # POST /api/events (runs Step Functions event publication workflow)
        if method == "POST" and not tail:
            role_err = require_roles(actor, [ROLE_SUPER_ADMIN, ROLE_WING_ADMIN])
            if role_err:
                return role_err
            payload = dict(body)
            if actor["role"] == ROLE_WING_ADMIN and not payload.get("wing_id"):
                payload["wing_id"] = actor.get("wing_id", "")

            result = execute_event_publication_workflow(payload, actor)
            if result.get("status") != "SUCCEEDED":
                status_code = result.get("http_status", 400)
                return json_response(
                    status_code,
                    {
                        "error": result.get("error", "Event publication failed."),
                        "execution_id": result.get("execution_id"),
                        "steps": result.get("steps", []),
                    },
                )
            created_event = result["event"]
            if created_event.get("poster_key"):
                created_event["poster_url"] = storage_service.get_presigned_download_url(
                    created_event["poster_key"]
                )
            return json_response(
                201,
                {
                    "message": "Event published via workflow and notifications dispatched.",
                    "event": created_event,
                    "notifications_sent": result.get("notifications_sent", 0),
                    "execution_id": result.get("execution_id"),
                    "steps": result.get("steps", []),
                },
            )

        # Single-event operations: /api/events/{id}
        if not tail:
            return json_response(404, {"error": f"Events route not found: {method} {path}"})

        event_id = tail[0]
        action = tail[1] if len(tail) > 1 else ""
        ev = db.get_event_item(event_id)
        if not ev:
            return json_response(404, {"error": "Event not found."})

        # GET /api/events/{id}
        if method == "GET" and not action:
            if not _can_view_event(actor, ev):
                return json_response(403, {"error": "You cannot view this wing-only event."})
            if ev.get("poster_key"):
                ev["poster_url"] = storage_service.get_presigned_download_url(ev["poster_key"])
            return json_response(200, {"event": ev})

        # PUT /api/events/{id}
        if method == "PUT" and not action:
            if not can_manage_wing(actor, ev.get("wing_id", "")):
                return json_response(
                    403, {"error": "You can only edit events belonging to your assigned wing."}
                )
            merged = {**ev, **body, "wing_id": ev["wing_id"]}
            if actor["role"] == ROLE_SUPER_ADMIN and body.get("wing_id"):
                merged["wing_id"] = body["wing_id"]
            ok, errors = validate_event_payload(merged)
            if not ok:
                return json_response(400, {"error": " ".join(errors), "errors": errors})
            wing = db.get_wing(merged["wing_id"])
            if not wing:
                return json_response(400, {"error": "Invalid wing_id."})

            updates = {
                "title": merged["title"].strip(),
                "description": merged["description"].strip(),
                "event_date": merged["event_date"].strip(),
                "start_time": merged["start_time"].strip(),
                "end_time": merged["end_time"].strip(),
                "venue": merged["venue"].strip(),
                "visibility": merged["visibility"],
                "wing_id": wing["wing_id"],
                "wing_name": wing["name"],
                "poster_key": merged.get("poster_key", ev.get("poster_key", "")),
                "poster_url": merged.get("poster_url", ev.get("poster_url", "")),
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }
            updated = db.update_event_item(event_id, updates)
            log_event(
                "INFO",
                "events_lambda",
                "UPDATE_EVENT",
                f"Updated event {event_id}",
                actor_id=actor["user_id"],
            )
            return json_response(200, {"message": "Event updated.", "event": updated})

        # POST /api/events/{id}/cancel
        if method == "POST" and action == "cancel":
            if not can_manage_wing(actor, ev.get("wing_id", "")):
                return json_response(
                    403, {"error": "You can only cancel events belonging to your assigned wing."}
                )
            updated = db.update_event_item(
                event_id,
                {
                    "status": EVENT_STATUS_CANCELLED,
                    "updated_at": datetime.now(timezone.utc).isoformat(),
                },
            )
            log_event(
                "INFO",
                "events_lambda",
                "CANCEL_EVENT",
                f"Cancelled event {event_id}",
                actor_id=actor["user_id"],
            )
            return json_response(200, {"message": "Event cancelled.", "event": updated})

        # DELETE /api/events/{id}
        if method == "DELETE" and not action:
            if not can_manage_wing(actor, ev.get("wing_id", "")):
                return json_response(
                    403, {"error": "You can only delete events belonging to your assigned wing."}
                )
            db.delete_event_item(event_id)
            log_event(
                "INFO",
                "events_lambda",
                "DELETE_EVENT",
                f"Deleted event {event_id}",
                actor_id=actor["user_id"],
            )
            return json_response(200, {"message": "Event deleted."})

        return json_response(404, {"error": f"Events route not found: {method} {path}"})
    except ValueError as exc:
        return json_response(400, {"error": str(exc)})
    except Exception as exc:
        log_event("ERROR", "events_lambda", "UNHANDLED_ERROR", str(exc), actor_id=actor.get("user_id"))
        return json_response(500, {"error": "Internal events service error."})
