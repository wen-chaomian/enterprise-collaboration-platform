"""Legacy import compatibility; implementation: modules.work.finance_tasks."""
import importlib as _importlib
import sys as _sys
_sys.modules[__name__] = _importlib.import_module("modules.work.finance_tasks")
