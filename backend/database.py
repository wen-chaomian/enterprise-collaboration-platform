"""Legacy import compatibility; implementation: core.database."""
import importlib as _importlib
import sys as _sys
_sys.modules[__name__] = _importlib.import_module("core.database")
