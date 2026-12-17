"""Legacy import compatibility; implementation: modules.memos.workspace_notes."""
import importlib as _importlib
import sys as _sys
_sys.modules[__name__] = _importlib.import_module("modules.memos.workspace_notes")
