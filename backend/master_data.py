"""Legacy import compatibility; implementation: core.master_data."""
import importlib as _importlib
import sys as _sys
_sys.modules[__name__] = _importlib.import_module("core.master_data")
