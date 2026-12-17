"""Legacy import compatibility; implementation: shared.payment_export."""
import importlib as _importlib
import sys as _sys
_sys.modules[__name__] = _importlib.import_module("shared.payment_export")
