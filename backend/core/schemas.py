"""Shared request boundary. Domain-specific money/date/state checks stay in services."""
import re
from typing import Any
from pydantic import BaseModel, ConfigDict, RootModel, StrictStr, ValidationError

class JsonObject(RootModel[dict[str, Any]]):
    pass

class LoginRequest(BaseModel):
    model_config = ConfigDict(extra='allow')
    account: StrictStr = ''
    password: StrictStr = ''

class TrackingCorrection(BaseModel):
    model_config = ConfigDict(extra='allow')
    returnTracking: StrictStr

class ErrorResponse(BaseModel):
    ok: bool = False
    message: str


def validate_payload(path, data):
    try:
        value = JsonObject.model_validate(data).root
        model = LoginRequest if path == '/api/login' else TrackingCorrection if path.endswith('/supplier-return-tracking') else None
        if model: model.model_validate(value)
        return value
    except ValidationError as exc:
        # Do not echo passwords, personal data or attachment contents in errors.
        fields = ', '.join('.'.join(map(str, item['loc'])) or '请求正文' for item in exc.errors(include_input=False))
        raise ValueError('请求字段格式不正确：' + fields) from None


def body_limit(path):
    if path == '/api/fault-videos' or path.endswith(('/videos', '/deduction-videos')): return 150 * 1024**2
    if re.fullmatch(r'/api/offline-orders(?:/[^/]+)?', path): return 970 * 1024**2
    if re.fullmatch(r'/api/orders/[^/]+/billing', path): return 650 * 1024**2
    if re.fullmatch(r'/api/(?:orders|return-orders|refunds|payment-requests)(?:/[^/]+(?:/[^/]+)?)?', path): return 330 * 1024**2
    if path == '/api/workspace-notes': return 96 * 1024**2
    return 32 * 1024**2
