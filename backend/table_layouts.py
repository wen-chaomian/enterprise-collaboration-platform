"""Legacy import compatibility; implementation: shared.table_layouts."""
import importlib as _importlib
import sys as _sys
_sys.modules[__name__] = _importlib.import_module("shared.table_layouts")
