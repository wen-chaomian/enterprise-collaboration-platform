"""Legacy import compatibility; implementation: modules.purchase.purchase_records."""
import importlib as _importlib
import sys as _sys
_sys.modules[__name__] = _importlib.import_module("modules.purchase.purchase_records")
