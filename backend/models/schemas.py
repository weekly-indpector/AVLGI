"""Domain models, validation, privacy controls, and avatar helpers."""

import re
from typing import Any, Dict, List, Optional, Tuple

ROLE_SUPER_ADMIN = "SUPER_ADMIN"
ROLE_WING_ADMIN = "WING_ADMIN"
ROLE_MEMBER = "MEMBER"
VALID_ROLES = {ROLE_SUPER_ADMIN, ROLE_WING_ADMIN, ROLE_MEMBER}

STATUS_PENDING_VERIFICATION = "PENDING_VERIFICATION"
STATUS_PENDING_APPROVAL = "PENDING_APPROVAL"
STATUS_ACTIVE = "ACTIVE"
STATUS_REJECTED = "REJECTED"
STATUS_INACTIVE = "INACTIVE"
VALID_USER_STATUSES = {
    STATUS_PENDING_VERIFICATION,
    STATUS_PENDING_APPROVAL,
    STATUS_ACTIVE,
    STATUS_REJECTED,
    STATUS_INACTIVE,
}

VISIBILITY_WING_ONLY = "WING_ONLY"
VISIBILITY_ALL_WINGS = "ALL_WINGS"
VALID_VISIBILITIES = {VISIBILITY_WING_ONLY, VISIBILITY_ALL_WINGS}

EVENT_STATUS_PUBLISHED = "PUBLISHED"
EVENT_STATUS_CANCELLED = "CANCELLED"
VALID_EVENT_STATUSES = {EVENT_STATUS_PUBLISHED, EVENT_STATUS_CANCELLED}

RECORD_TYPE_EVENT = "EVENT"
RECORD_TYPE_NOTIFICATION = "NOTIFICATION"
RECORD_TYPE_ANNOUNCEMENT = "ANNOUNCEMENT"

AVATAR_PALETTE = [
    "#6B214A",  # Deep Mulberry
    "#4C1D95",  # Deep Plum
    "#0F766E",  # Forest Teal
    "#9A3412",  # Terracotta
    "#1E40AF",  # Royal Indigo
    "#831843",  # Berry Rose
    "#3F6212",  # Olive Sage
    "#7C2D12",  # Warm Sienna
]

EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
PHONE_DIGITS_RE = re.compile(r"\d")


def compute_initials(full_name: str) -> str:
    """Return 2-letter avatar initials from the first two letters of the name."""
    letters = re.sub(r"[^A-Za-z]", "", (full_name or "").strip())
    if len(letters) >= 2:
        return letters[:2].upper()
    if len(letters) == 1:
        return (letters + "A").upper()
    return "AV"


def compute_avatar_color(seed_value: str) -> str:
    total = sum(ord(ch) for ch in (seed_value or "AVLGI"))
    return AVATAR_PALETTE[total % len(AVATAR_PALETTE)]


def mask_phone(phone: str) -> str:
    digits = "".join(PHONE_DIGITS_RE.findall(phone or ""))
    if len(digits) < 4:
        return "••••••"
    return f"+91 ••••• •{digits[-4:]}"


def mask_email(email: str) -> str:
    if not email or "@" not in email:
        return "•••@•••"
    local, domain = email.split("@", 1)
    prefix = local[:2] if len(local) >= 2 else local[:1]
    return f"{prefix}•••@{domain}"


def serialize_user(
    user: Dict[str, Any],
    viewer: Optional[Dict[str, Any]] = None,
    wing_name: Optional[str] = None,
) -> Dict[str, Any]:
    """Serialize user profile while enforcing privacy controls and never exposing secrets."""
    is_self = bool(viewer and viewer.get("user_id") == user.get("user_id"))
    viewer_role = viewer.get("role") if viewer else None
    viewer_wing = viewer.get("wing_id") if viewer else None
    is_super_admin = viewer_role == ROLE_SUPER_ADMIN
    is_same_wing_admin = (
        viewer_role == ROLE_WING_ADMIN and viewer_wing == user.get("wing_id")
    )
    can_view_private = is_self or is_super_admin or is_same_wing_admin

    raw_phone = user.get("phone", "")
    raw_email = user.get("email", "")

    return {
        "user_id": user.get("user_id"),
        "member_id": user.get("member_id"),
        "full_name": user.get("full_name"),
        "initials": user.get("initials") or compute_initials(user.get("full_name", "")),
        "avatar_color": user.get("avatar_color")
        or compute_avatar_color(user.get("user_id", user.get("full_name", ""))),
        "role": user.get("role"),
        "wing_id": user.get("wing_id"),
        "wing_name": wing_name or user.get("wing_name", ""),
        "occupation": user.get("occupation", ""),
        "phone": raw_phone if can_view_private else mask_phone(raw_phone),
        "phone_masked": not can_view_private,
        "email": raw_email if can_view_private else mask_email(raw_email),
        "email_verified": bool(user.get("email_verified", False)),
        "instagram_id": user.get("instagram_id", ""),
        "facebook_id": user.get("facebook_id", ""),
        "linkedin_id": user.get("linkedin_id", ""),
        "status": user.get("status"),
        "bio": user.get("bio", ""),
        "reports_to": user.get("reports_to", ""),
        "created_at": user.get("created_at"),
        "updated_at": user.get("updated_at"),
    }


def validate_registration_payload(payload: Dict[str, Any]) -> Tuple[bool, List[str]]:
    errors: List[str] = []
    full_name = (payload.get("full_name") or "").strip()
    email = (payload.get("email") or "").strip().lower()
    phone = (payload.get("phone") or "").strip()
    instagram_id = (payload.get("instagram_id") or "").strip()
    facebook_id = (payload.get("facebook_id") or "").strip()
    occupation = (payload.get("occupation") or "").strip()
    wing_id = (payload.get("wing_id") or "").strip()
    password = payload.get("password") or ""

    if len(full_name) < 2:
        errors.append("Full name is required (at least 2 characters).")
    if not EMAIL_RE.match(email):
        errors.append("A valid email address is required for Cognito verification.")
    digits = "".join(PHONE_DIGITS_RE.findall(phone))
    if len(digits) < 10:
        errors.append("A valid 10-digit phone number is required.")
    if not instagram_id and not facebook_id:
        errors.append("Please provide either an Instagram ID or a Facebook ID.")
    if len(occupation) < 2:
        errors.append("Occupation is required.")
    if not wing_id:
        errors.append("Assigned wing is required.")
    if len(password) < 8:
        errors.append("Password must be at least 8 characters long.")

    return (len(errors) == 0, errors)


def validate_event_payload(payload: Dict[str, Any]) -> Tuple[bool, List[str]]:
    errors: List[str] = []
    title = (payload.get("title") or "").strip()
    description = (payload.get("description") or "").strip()
    event_date = (payload.get("event_date") or "").strip()
    start_time = (payload.get("start_time") or "").strip()
    end_time = (payload.get("end_time") or "").strip()
    venue = (payload.get("venue") or "").strip()
    visibility = (payload.get("visibility") or "").strip()
    wing_id = (payload.get("wing_id") or "").strip()

    if len(title) < 3:
        errors.append("Event title must be at least 3 characters.")
    if len(description) < 10:
        errors.append("Event description must be at least 10 characters.")
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", event_date):
        errors.append("Event date must be in YYYY-MM-DD format.")
    if not re.match(r"^\d{2}:\d{2}$", start_time):
        errors.append("Start time must be in HH:MM format.")
    if not re.match(r"^\d{2}:\d{2}$", end_time):
        errors.append("End time must be in HH:MM format.")
    if start_time and end_time and end_time <= start_time:
        errors.append("End time must be after start time.")
    if len(venue) < 3:
        errors.append("Venue is required.")
    if visibility not in VALID_VISIBILITIES:
        errors.append("Visibility must be WING_ONLY or ALL_WINGS.")
    if not wing_id:
        errors.append("Target wing is required.")

    return (len(errors) == 0, errors)
