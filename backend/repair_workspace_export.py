"""Legacy import compatibility; implementation: shared.repair_workspace_export."""
import importlib as _importlib
import sys as _sys
_sys.modules[__name__] = _importlib.import_module("shared.repair_workspace_export")
