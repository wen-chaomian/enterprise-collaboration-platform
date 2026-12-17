"""One error contract for legacy-compatible routes and the ASGI boundary."""
import logging
import sqlite3

log = logging.getLogger('platform.api')

def error_response(core, error):
    if isinstance(error, core.concurrency.Replayed): return 200, error.response
    if isinstance(error, core.OrderConflict): status = 409
    elif isinstance(error, core.finance_tasks.AccessDenied): status = 403
    elif isinstance(error, PermissionError): status = 401
    elif isinstance(error, ValueError): status = 400
    elif isinstance(error, sqlite3.OperationalError):
        busy = 'locked' in str(error) or 'busy' in str(error)
        return (503, {'ok': False, 'message': '系统繁忙，请稍后重试；当前填写内容已保留'}) if busy else (500, {'ok': False, 'message': '数据库操作失败，请稍后重试'})
    else:
        log.error('Unexpected business error', exc_info=(type(error), error, error.__traceback__))
        return 500, {'ok': False, 'message': '服务暂时不可用，请稍后重试'}
    return status, {'ok': False, 'message': str(error)}

def send_error(handler, error):
    status, payload = error_response(handler.services, error)
    handler.send_json(payload, status)
