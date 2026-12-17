"""Existing JSON value compatibility rules."""
import json

def json_load(value, fallback):
    try:
        return json.loads(value) if value else fallback
    except Exception:
        return fallback
