"""AWS Step Functions event publication workflow (local state machine & AWS Boto3)."""

import json
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List

from backend.config import settings
from backend.models.schemas import (
    EVENT_STATUS_PUBLISHED,
    RECORD_TYPE_EVENT,
    RECORD_TYPE_NOTIFICATION,
    ROLE_SUPER_ADMIN,
    ROLE_WING_ADMIN,
    STATUS_ACTIVE,
    VISIBILITY_ALL_WINGS,
    VISIBILITY_WING_ONLY,
    validate_event_payload,
)
from backend.services.db_service import db
from backend.services.logger import log_event


def validate_event_step(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Step 2: Validate event details and verify target wing exists."""
    is_valid, errors = validate_event_payload(payload)
    if not is_valid:
        raise ValueError("; ".join(errors))
    wing = db.get_wing(payload["wing_id"])
    if not wing:
        raise ValueError(f"Wing '{payload['wing_id']}' does not exist.")
    return {
        "step": "2_ValidateEventDetails",
        "status": "SUCCEEDED",
        "detail": "Event fields and target wing validated.",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "wing": {"wing_id": wing["wing_id"], "name": wing["name"]},
    }


def verify_permissions_step(
    actor: Dict[str, Any], payload: Dict[str, Any], wing: Dict[str, Any]
) -> Dict[str, Any]:
    """Step 3: Verify actor role and wing ownership."""
    actor_role = actor.get("role")
    if actor_role == ROLE_SUPER_ADMIN:
        pass
    elif actor_role == ROLE_WING_ADMIN:
        if actor.get("wing_id") != payload["wing_id"]:
            raise PermissionError(
                "Permission denied: Wing Admins can only publish events for their assigned wing."
            )
    else:
        raise PermissionError("Permission denied: Members cannot publish events.")

    return {
        "step": "3_VerifyPermissions",
        "status": "SUCCEEDED",
        "detail": f"Authorized {actor_role} for wing {wing['name']}.",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


def save_event_step(
    payload: Dict[str, Any],
    actor: Dict[str, Any],
    wing: Dict[str, Any],
    execution_id: str,
) -> Dict[str, Any]:
    """Step 4: Persist published event item into AVLGI_Events."""
    now = datetime.now(timezone.utc).isoformat()
    event_id = f"EVT-{uuid.uuid4().hex[:10].upper()}"
    event_item = {
        "event_id": event_id,
        "record_type": RECORD_TYPE_EVENT,
        "title": payload["title"].strip(),
        "description": payload["description"].strip(),
        "event_date": payload["event_date"].strip(),
        "start_time": payload["start_time"].strip(),
        "end_time": payload["end_time"].strip(),
        "venue": payload["venue"].strip(),
        "visibility": payload["visibility"],
        "wing_id": wing["wing_id"],
        "wing_name": wing["name"],
        "poster_key": payload.get("poster_key", ""),
        "poster_url": payload.get("poster_url", ""),
        "status": EVENT_STATUS_PUBLISHED,
        "created_by": actor["user_id"],
        "created_by_name": actor.get("full_name", ""),
        "workflow_execution_id": execution_id,
        "created_at": now,
        "updated_at": now,
    }
    db.put_event_item(event_item)
    return {
        "step": "4_SaveEventToDynamoDB",
        "status": "SUCCEEDED",
        "detail": f"Saved event {event_id} to {settings.DYNAMODB_EVENTS_TABLE}.",
        "timestamp": now,
        "event": event_item,
    }


def build_notifications_for_event(event: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Create in-app notification items in AVLGI_Events for the event's target audience."""
    now = datetime.now(timezone.utc).isoformat()
    users = db.list_users()
    wing_id = event["wing_id"]
    visibility = event["visibility"]

    recipients = []
    for u in users:
        if u.get("status") != STATUS_ACTIVE:
            continue
        if visibility == VISIBILITY_ALL_WINGS:
            recipients.append(u)
        elif visibility == VISIBILITY_WING_ONLY:
            if u.get("wing_id") == wing_id or u.get("role") == ROLE_SUPER_ADMIN:
                recipients.append(u)

    notifications: List[Dict[str, Any]] = []
    wing_name = event.get("wing_name", wing_id)
    scope_label = "All Wings" if visibility == VISIBILITY_ALL_WINGS else f"{wing_name} Wing"
    for recipient in recipients:
        notif_id = f"NOTIF-{uuid.uuid4().hex[:12].upper()}"
        notifications.append(
            {
                "event_id": notif_id,
                "record_type": RECORD_TYPE_NOTIFICATION,
                "recipient_id": recipient["user_id"],
                "source_event_id": event["event_id"],
                "wing_id": wing_id,
                "wing_name": wing_name,
                "visibility": visibility,
                "title": f"New {scope_label} Event: {event['title']}",
                "message": (
                    f"{event['title']} on {event['event_date']} "
                    f"({event['start_time']} - {event['end_time']}) at {event['venue']}."
                ),
                "is_read": False,
                "created_at": now,
            }
        )
    return notifications


def generate_notifications_step(event_item: Dict[str, Any]) -> Dict[str, Any]:
    """Step 5: Dispatch in-app notifications into AVLGI_Events."""
    notifications = build_notifications_for_event(event_item)
    if notifications:
        db.batch_put_event_items(notifications)
    return {
        "step": "5_GenerateInAppNotifications",
        "status": "SUCCEEDED",
        "detail": f"Dispatched {len(notifications)} in-app notifications ({event_item['visibility']}).",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "notifications_sent": len(notifications),
    }


def handle_step_function_task(task_event: Dict[str, Any]) -> Dict[str, Any]:
    """Execute an individual Step Functions Lambda Task step."""
    step = task_event.get("step")
    payload = task_event.get("payload") or {}
    actor = task_event.get("actor") or {}

    log_event(
        "INFO",
        "step_functions_task",
        str(step),
        f"Executing Step Functions Lambda task {step}",
        actor_id=actor.get("user_id"),
    )

    if step == "VALIDATE_EVENT":
        return validate_event_step(payload)
    if step == "VERIFY_PERMISSIONS":
        wing = task_event.get("wing") or db.get_wing(payload.get("wing_id", "")) or {}
        return verify_permissions_step(actor, payload, wing)
    if step == "SAVE_EVENT":
        wing = task_event.get("wing") or db.get_wing(payload.get("wing_id", "")) or {}
        execution_id = task_event.get("execution_id") or f"exec-{uuid.uuid4().hex[:12]}"
        return save_event_step(payload, actor, wing, execution_id)
    if step == "GENERATE_NOTIFICATIONS":
        ev = task_event.get("event") or {}
        return generate_notifications_step(ev)
    raise ValueError(f"Unknown Step Functions task step: {step}")


def execute_event_publication_workflow(
    payload: Dict[str, Any], actor: Dict[str, Any]
) -> Dict[str, Any]:
    """
    6-step Event Publication Workflow:
    1. Receive event publication request
    2. Validate event details
    3. Verify permissions
    4. Save event in DynamoDB
    5. Generate in-app notifications
    6. Return success or failure
    """
    execution_id = f"exec-{uuid.uuid4().hex[:12]}"
    steps_trace: List[Dict[str, Any]] = []

    def record_step(step_name: str, status: str, detail: str) -> None:
        steps_trace.append(
            {
                "step": step_name,
                "status": status,
                "detail": detail,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
        )
        log_event(
            "ERROR" if status == "FAILED" else "INFO",
            "step_functions",
            step_name,
            detail,
            actor_id=actor.get("user_id"),
            metadata={"execution_id": execution_id},
        )

    # Step 1: Receive request
    record_step("1_ReceiveEventRequest", "SUCCEEDED", "Received event publication payload.")

    # If AWS mode, require and invoke the real AWS Step Functions Express state machine
    if settings.is_aws:
        if not settings.STEP_FUNCTION_ARN:
            raise RuntimeError("STEP_FUNCTION_ARN must be configured in AWS mode.")
        import boto3

        sfn = boto3.client("stepfunctions", region_name=settings.AWS_REGION)
        sfn_input = {
            "payload": payload,
            "actor": {
                "user_id": actor["user_id"],
                "full_name": actor.get("full_name", ""),
                "role": actor["role"],
                "wing_id": actor.get("wing_id", ""),
            },
        }
        resp = sfn.start_sync_execution(
            stateMachineArn=settings.STEP_FUNCTION_ARN,
            name=execution_id,
            input=json.dumps(sfn_input),
        )
        if resp.get("status") != "SUCCEEDED":
            cause = resp.get("cause") or resp.get("error") or "Step Functions execution failed."
            http_status = 403 if "Permission denied" in cause else 400
            return {
                "status": "FAILED",
                "execution_id": execution_id,
                "error": cause,
                "steps": steps_trace,
                "http_status": http_status,
            }
        return json.loads(resp["output"])

    # Local Mode: execute identical 6-stage logic in-process
    try:
        val_res = validate_event_step(payload)
        record_step(val_res["step"], val_res["status"], val_res["detail"])
        wing = val_res["wing"]
    except ValueError as exc:
        record_step("2_ValidateEventDetails", "FAILED", str(exc))
        return {
            "status": "FAILED",
            "execution_id": execution_id,
            "error": str(exc),
            "steps": steps_trace,
        }

    try:
        auth_res = verify_permissions_step(actor, payload, wing)
        record_step(auth_res["step"], auth_res["status"], auth_res["detail"])
    except PermissionError as exc:
        record_step("3_VerifyPermissions", "FAILED", str(exc))
        return {
            "status": "FAILED",
            "execution_id": execution_id,
            "error": str(exc),
            "steps": steps_trace,
            "http_status": 403,
        }

    save_res = save_event_step(payload, actor, wing, execution_id)
    record_step(save_res["step"], save_res["status"], save_res["detail"])
    event_item = save_res["event"]

    notif_res = generate_notifications_step(event_item)
    record_step(notif_res["step"], notif_res["status"], notif_res["detail"])

    record_step("6_ReturnPublicationResult", "SUCCEEDED", "Event publication workflow completed.")
    return {
        "status": "SUCCEEDED",
        "execution_id": execution_id,
        "event": event_item,
        "notifications_sent": notif_res["notifications_sent"],
        "steps": steps_trace,
    }
