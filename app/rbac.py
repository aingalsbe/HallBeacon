"""Role helpers for owner, admin, and billing-contact access."""

OWNER_ROLES = frozenset({"owner", "super_admin"})
SCHEDULE_ROLES = frozenset({"owner", "super_admin", "admin"})
BILLING_ROLES = frozenset({"owner", "super_admin", "billing_contact"})
VALID_ROLES = ("owner", "admin", "billing_contact")
ROLE_ALIASES = {"super_admin": "owner"}


def canonical_role(role: str | None) -> str:
    raw = str(role or "").strip().lower()
    return ROLE_ALIASES.get(raw, raw)


def is_owner_role(role: str | None) -> bool:
    return canonical_role(role) == "owner" or str(role or "") in OWNER_ROLES


def can_manage_schedule(role: str | None) -> bool:
    return canonical_role(role) in {"owner", "admin"} or str(role or "") in SCHEDULE_ROLES


def user_is_billing_contact(user) -> bool:
    if user is None:
        return False
    keys = user.keys() if hasattr(user, "keys") else ()
    if "is_billing_contact" in keys and int(user["is_billing_contact"] or 0) == 1:
        return True
    return canonical_role(user["role"] if "role" in keys else None) == "billing_contact"


def can_view_billing(user) -> bool:
    if user is None:
        return False
    if is_owner_role(user["role"]):
        return True
    return user_is_billing_contact(user)


def normalize_assignable_role(role: str | None) -> str | None:
    canonical = canonical_role(role)
    if canonical in VALID_ROLES:
        return canonical
    return None
