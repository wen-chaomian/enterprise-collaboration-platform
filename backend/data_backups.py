"""Legacy import compatibility; implementation: modules.admin.data_backups."""
import importlib as _importlib
import sys as _sys
_sys.modules[__name__] = _importlib.import_module("modules.admin.data_backups")
