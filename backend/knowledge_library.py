"""Legacy import compatibility; implementation: modules.knowledge.knowledge_library."""
import importlib as _importlib
import sys as _sys
_sys.modules[__name__] = _importlib.import_module("modules.knowledge.knowledge_library")
