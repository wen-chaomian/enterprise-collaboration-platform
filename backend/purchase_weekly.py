"""Legacy import compatibility; implementation: modules.work.purchase_weekly."""
import importlib as _importlib
import sys as _sys
_sys.modules[__name__] = _importlib.import_module("modules.work.purchase_weekly")
