"""Legacy import compatibility; implementation: modules.repair.repair_unit_types."""
import importlib as _importlib
import sys as _sys
_sys.modules[__name__] = _importlib.import_module("modules.repair.repair_unit_types")
