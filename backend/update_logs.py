"""Legacy import compatibility; implementation: modules.admin.update_logs."""
import importlib as _importlib
import sys as _sys
_sys.modules[__name__] = _importlib.import_module("modules.admin.update_logs")
