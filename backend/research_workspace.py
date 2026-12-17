"""Legacy import compatibility; implementation: modules.research.research_workspace."""
import importlib as _importlib
import sys as _sys
_sys.modules[__name__] = _importlib.import_module("modules.research.research_workspace")
