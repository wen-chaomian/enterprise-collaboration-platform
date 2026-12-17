#!/usr/bin/env python3
"""Deployment entry point. Existing imports forward to the composition root."""
import sys
from core import runtime


def main():
    import os
    import uvicorn
    from asgi import create_app
    os.chdir(runtime.FRONTEND_ROOT)
    print(f'统一登录：http://127.0.0.1:{runtime.PORT}/work', flush=True)
    uvicorn.run(create_app(runtime), host=runtime.HOST, port=runtime.PORT,
                workers=1, timeout_keep_alive=5, timeout_graceful_shutdown=15)


if __name__ == '__main__':
    main()
else:
    # Preserve deployment/test scripts that configure app.DB_PATH before initialization.
    sys.modules[__name__] = runtime
