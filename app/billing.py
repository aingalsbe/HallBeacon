"""Tenant plan, room-cap, and grace-period helpers. No Stripe SDK calls."""

from datetime import datetime, timedelta, timezone
import sqlite3

from flask import g, has_request_context

from app.db import get_registry_db
from app.tenants import get_tenant


PLAN_TIER_MAX_ROOMS = {
    "starter": 5,
    "standard": 15,
    "campus": 30,
    "multi_site": 60,
    "district": None,
    "comped": None,
    "demo": None,
}
VALID_PLAN_TIERS = tuple(PLAN_TIER_MAX_ROOMS.keys())
VALID_BILLING_STATUSES = ("active", "trialing", "past_due", "canceled", "comped", "demo")
VALID_BILLING_METHODS = ("card", "ach", "invoice_po", "none")

GRACE_PERIOD_DAYS = 30
WARNING_PERIOD_DAYS = 14

DEMO_READ_ONLY_MESSAGE = "The public demo organization is read-only."
GRACE_READ_ONLY_MESSAGE = (
    "This organization is in a billing grace period. Admin changes are paused until billing is updated."
)
DISPLAYS_SUSPENDED_MESSAGE = "This organization's hallway displays are temporarily paused."


class RoomLimitExceeded(Exception):
    def __init__(self, current_rooms: int, max_rooms: int, plan_tier: str | None):
        self.current_rooms = int(current_rooms)
        self.max_rooms = int(max_rooms)
        self.plan_tier = plan_tier
        super().__init__(
            f"This organization is limited to {self.max_rooms} rooms on the {plan_tier or 'current'} plan."
        )

    def as_dict(self) -> dict:
        return {
            "error": str(self),
            "code": "ROOM_LIMIT_EXCEEDED",
            "currentRooms": self.current_rooms,
            "maxRooms": self.max_rooms,
            "planTier": self.plan_tier,
        }


def parse_iso(val: str | None) -> datetime | None:
    if not val:
        return None
    try:
        dt = datetime.fromisoformat(str(val))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def default_max_rooms_for_tier(plan_tier: str | None) -> int | None:
    if not plan_tier:
        return None
    return PLAN_TIER_MAX_ROOMS.get(str(plan_tier), None)


def tenant_field(tenant, key: str, default=None):
    if tenant is None:
        return default
    keys = tenant.keys() if hasattr(tenant, "keys") else ()
    if key not in keys:
        return default
    value = tenant[key]
    return default if value is None and default is not None else value


def is_demo_tenant(tenant) -> bool:
    return str(tenant_field(tenant, "billing_status", "") or "") == "demo"


def count_rooms(conn: sqlite3.Connection) -> int:
    return int(conn.execute("SELECT COUNT(*) FROM rooms").fetchone()[0])


def enforce_room_cap(resulting_count: int, max_rooms: int | None, plan_tier: str | None = None) -> None:
    if max_rooms is None:
        return
    if int(resulting_count) > int(max_rooms):
        raise RoomLimitExceeded(int(resulting_count), int(max_rooms), plan_tier)


def can_change_plan(current_rooms: int, target_max_rooms: int | None) -> dict:
    """Pre-downgrade gate: an org must trim rooms to <= target_max_rooms first."""
    current = int(current_rooms)
    if target_max_rooms is None:
        return {
            "ok": True,
            "currentRooms": current,
            "targetMaxRooms": None,
            "roomsToRemove": 0,
        }
    target = int(target_max_rooms)
    if current <= target:
        return {
            "ok": True,
            "currentRooms": current,
            "targetMaxRooms": target,
            "roomsToRemove": 0,
        }
    return {
        "ok": False,
        "code": "ROOM_LIMIT_EXCEEDED",
        "error": (
            f"Remove {current - target} room(s) before changing to a plan limited to {target} rooms."
        ),
        "currentRooms": current,
        "targetMaxRooms": target,
        "roomsToRemove": current - target,
    }


def _row_to_limits(tenant) -> dict:
    max_rooms = tenant_field(tenant, "max_rooms")
    if max_rooms is not None:
        max_rooms = int(max_rooms)
    return {
        "slug": tenant_field(tenant, "slug"),
        "planTier": tenant_field(tenant, "plan_tier"),
        "maxRooms": max_rooms,
        "billingStatus": tenant_field(tenant, "billing_status"),
        "billingMethod": tenant_field(tenant, "billing_method") or "none",
        "poNumber": tenant_field(tenant, "po_number"),
        "billingEmail": tenant_field(tenant, "billing_email"),
        "trialEndsAt": tenant_field(tenant, "trial_ends_at"),
        "graceUntil": tenant_field(tenant, "grace_until"),
        "currentPeriodEnd": tenant_field(tenant, "current_period_end"),
    }


def get_request_tenant():
    if not has_request_context():
        return None
    cached = g.get("tenant_record")
    if cached is not None:
        return cached
    slug = g.get("tenant_slug")
    if not slug:
        return None
    tenant = get_tenant(get_registry_db(), slug)
    g.tenant_record = tenant
    return tenant


def get_request_room_limits() -> dict:
    tenant = get_request_tenant()
    if tenant is None:
        return {"planTier": None, "maxRooms": None, "billingStatus": None}
    return _row_to_limits(tenant)


def grace_anchor(tenant, now: datetime | None = None) -> datetime | None:
    """Return the UTC instant when the 30-day grace clock started, if it has."""
    now = now or datetime.now(timezone.utc)
    status = str(tenant_field(tenant, "billing_status", "") or "")
    if status in ("active", "comped", "demo"):
        return None

    grace_until = parse_iso(tenant_field(tenant, "grace_until"))
    if grace_until is not None:
        return grace_until - timedelta(days=GRACE_PERIOD_DAYS)

    if status == "past_due":
        return (
            parse_iso(tenant_field(tenant, "current_period_end"))
            or parse_iso(tenant_field(tenant, "trial_ends_at"))
            or now
        )

    if status == "trialing":
        trial_ends = parse_iso(tenant_field(tenant, "trial_ends_at"))
        if trial_ends and now >= trial_ends:
            return trial_ends
        return None

    if status == "canceled":
        period_end = parse_iso(tenant_field(tenant, "current_period_end"))
        if period_end and now >= period_end:
            return period_end
        return None

    return None


def evaluate_billing_access(tenant, now: datetime | None = None) -> dict:
    """Evaluate the confirmed 30-day grace policy for a tenant registry row."""
    now = now or datetime.now(timezone.utc)
    status = str(tenant_field(tenant, "billing_status", "comped") or "comped")
    method = str(tenant_field(tenant, "billing_method", "none") or "none")
    plan_tier = tenant_field(tenant, "plan_tier")

    result = {
        "billingStatus": status,
        "billingMethod": method,
        "planTier": plan_tier,
        "state": "active",
        "writesAllowed": True,
        "billingWritesAllowed": True,
        "displaysLive": True,
        "warning": False,
        "graceDay": None,
        "exempt": False,
        "reason": None,
    }

    if tenant is None or status in ("active", "comped", "demo"):
        if status in ("comped", "demo"):
            result["exempt"] = True
            result["reason"] = status
        return result

    if status == "trialing":
        trial_ends = parse_iso(tenant_field(tenant, "trial_ends_at"))
        if trial_ends is None or now < trial_ends:
            result["state"] = "trialing"
            return result

    if status == "canceled":
        period_end = parse_iso(tenant_field(tenant, "current_period_end"))
        if period_end is None or now < period_end:
            result["state"] = "canceled_in_period"
            return result

    # ACH settlement can take several business days. Until Phase 2 stores a
    # dedicated payment_processing flag, an ACH tenant marked past_due is
    # treated as still processing: displays stay live and admin writes remain.
    if method == "ach" and status == "past_due":
        result["state"] = "ach_processing"
        result["exempt"] = True
        result["reason"] = "ach_processing"
        result["warning"] = True
        return result

    anchor = grace_anchor(tenant, now=now)
    if anchor is None:
        return result

    elapsed = now - anchor
    grace_day = max(1, int(elapsed.total_seconds() // 86400) + 1)
    result["graceDay"] = grace_day

    if elapsed < timedelta(days=WARNING_PERIOD_DAYS):
        result["state"] = "warning"
        result["warning"] = True
        result["reason"] = "grace_warning"
        return result

    if elapsed < timedelta(days=GRACE_PERIOD_DAYS):
        result["state"] = "read_only"
        result["writesAllowed"] = False
        result["warning"] = True
        result["reason"] = "grace_read_only"
        return result

    result["state"] = "suspended"
    result["writesAllowed"] = False
    result["displaysLive"] = False
    result["warning"] = True
    result["reason"] = "grace_suspended"
    return result


def serialize_billing_summary(tenant, current_rooms: int) -> dict:
    limits = _row_to_limits(tenant) if tenant is not None else {
        "planTier": None,
        "maxRooms": None,
        "billingStatus": None,
        "billingMethod": "none",
        "poNumber": None,
        "trialEndsAt": None,
        "graceUntil": None,
        "currentPeriodEnd": None,
    }
    access = evaluate_billing_access(tenant)
    return {
        "planTier": limits["planTier"],
        "maxRooms": limits["maxRooms"],
        "currentRooms": int(current_rooms),
        "billingStatus": limits["billingStatus"],
        "billingMethod": limits["billingMethod"],
        "poNumber": limits["poNumber"],
        "trialEndsAt": limits["trialEndsAt"],
        "graceUntil": limits["graceUntil"],
        "currentPeriodEnd": limits["currentPeriodEnd"],
        "access": {
            "state": access["state"],
            "writesAllowed": access["writesAllowed"],
            "displaysLive": access["displaysLive"],
            "warning": access["warning"],
            "graceDay": access["graceDay"],
        },
    }
