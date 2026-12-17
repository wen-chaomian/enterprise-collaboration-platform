"""Legacy import compatibility; implementation: shared.order_export_fields."""
import importlib as _importlib
import sys as _sys
_sys.modules[__name__] = _importlib.import_module("shared.order_export_fields")
