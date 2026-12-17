"""Legacy import compatibility; implementation: modules.boss.boss_workspace."""
import importlib as _importlib
import sys as _sys
_sys.modules[__name__] = _importlib.import_module("modules.boss.boss_workspace")
