"""Legacy import compatibility; implementation: shared.record_audit."""
import importlib as _importlib
import sys as _sys
_sys.modules[__name__] = _importlib.import_module("shared.record_audit")
