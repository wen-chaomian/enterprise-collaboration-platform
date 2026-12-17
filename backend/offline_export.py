"""Legacy import compatibility; implementation: shared.offline_export."""
import importlib as _importlib
import sys as _sys
_sys.modules[__name__] = _importlib.import_module("shared.offline_export")
