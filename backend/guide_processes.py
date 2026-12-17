"""Legacy import compatibility; implementation: modules.guides.guide_processes."""
import importlib as _importlib
import sys as _sys
_sys.modules[__name__] = _importlib.import_module("modules.guides.guide_processes")
