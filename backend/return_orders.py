"""Legacy import compatibility; implementation: modules.returns.return_orders."""
import importlib as _importlib
import sys as _sys
_sys.modules[__name__] = _importlib.import_module("modules.returns.return_orders")
