"""Legacy import compatibility; implementation: modules.guides.job_guides."""
import importlib as _importlib
import sys as _sys
_sys.modules[__name__] = _importlib.import_module("modules.guides.job_guides")
