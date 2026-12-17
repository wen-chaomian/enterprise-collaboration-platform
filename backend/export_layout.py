"""Legacy import compatibility; implementation: shared.export_layout."""
import importlib as _importlib
import sys as _sys
_sys.modules[__name__] = _importlib.import_module("shared.export_layout")
