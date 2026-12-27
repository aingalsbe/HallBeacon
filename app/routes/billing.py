from flask import Blueprint, jsonify

from app.billing import count_rooms, serialize_billing_summary, get_request_tenant
from app.db import get_db
from app.routes.auth import require_billing_access


billing_bp = Blueprint("billing", __name__)


@billing_bp.route("/api/billing", methods=["GET"])
@require_billing_access
def billing_summary():
    tenant = get_request_tenant()
    if tenant is None:
        return jsonify({"error": "Organization context is required."}), 404
    current_rooms = count_rooms(get_db())
    return jsonify(serialize_billing_summary(tenant, current_rooms))
