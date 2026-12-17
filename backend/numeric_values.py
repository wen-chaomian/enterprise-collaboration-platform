"""Legacy import compatibility; implementation: core.numeric_values."""
import importlib as _importlib
import sys as _sys
_sys.modules[__name__] = _importlib.import_module("core.numeric_values")
