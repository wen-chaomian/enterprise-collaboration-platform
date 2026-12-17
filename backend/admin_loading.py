"""Legacy import compatibility; implementation: modules.admin.admin_loading."""
import importlib as _importlib
import sys as _sys
_sys.modules[__name__] = _importlib.import_module("modules.admin.admin_loading")
