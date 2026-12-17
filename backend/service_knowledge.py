"""Legacy import compatibility; implementation: modules.knowledge.service_knowledge."""
import importlib as _importlib
import sys as _sys
_sys.modules[__name__] = _importlib.import_module("modules.knowledge.service_knowledge")
