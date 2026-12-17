"""Assign a repair order and its performance to the customer service agent handling it."""
import json

OWNER_KEYS = ('owner_service', 'owner_service_account', 'owner_service_user_id')
IGNORE = {
    'service_flag', 'urgent', 'urgent_at', 'urgent_by', 'service_private_note',
    'service_private_notes', 'charged_at', 'customer_source_id', 'supplier_received_at',
    'repair_plan_at', 'repair_plan_revision',
}
JSON_FIELDS = {'billing_record', 'fault_images', 'fault_videos', 'charge_proof_images', 'service_messages'}


def owner_fields(user):
    return dict(zip(OWNER_KEYS, (user['name'], user['account'], user['id'])))


def changed(row, fields):
    for key, new in fields.items():
        if key in IGNORE or key in OWNER_KEYS:
            continue
        old = row[key]
        if key in JSON_FIELDS and old != new:
            default = '{}' if key == 'billing_record' else '[]'
            try:
                old, new = json.loads(old or default), json.loads(new or default)
            except (ValueError, TypeError):
                return True  # Replacing malformed legacy JSON is a real edit.
        if old != new:
            return True
    return False


def handle(row, fields, user):
    """Return a durable audit decision while updating the pending write in place."""
    if user['role'] == 'admin' and any(key in fields for key in OWNER_KEYS):
        return 'assigned'
    if user['role'] == 'service' and changed(row, fields):
        fields.update(owner_fields(user))
        return 'handled'
    return 'unchanged'


def audit(user, decision):
    return {'operatorAccount': user['account'], 'operatorId': user['id'],
            'operatorRole': user['role'], 'ownership': decision}
