"""Legacy import compatibility; implementation: modules.offline.offline_orders."""
import importlib as _importlib
import sys as _sys
_sys.modules[__name__] = _importlib.import_module("modules.offline.offline_orders")
