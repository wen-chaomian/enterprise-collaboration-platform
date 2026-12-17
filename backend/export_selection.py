"""Legacy import compatibility; implementation: shared.export_selection."""
import importlib as _importlib
import sys as _sys
_sys.modules[__name__] = _importlib.import_module("shared.export_selection")
