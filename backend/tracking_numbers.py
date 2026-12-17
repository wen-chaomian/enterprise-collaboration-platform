"""Legacy import compatibility; implementation: core.tracking_numbers."""
import importlib as _importlib
import sys as _sys
_sys.modules[__name__] = _importlib.import_module("core.tracking_numbers")
