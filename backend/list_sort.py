"""Legacy import compatibility; implementation: shared.list_sort."""
import importlib as _importlib
import sys as _sys
_sys.modules[__name__] = _importlib.import_module("shared.list_sort")
