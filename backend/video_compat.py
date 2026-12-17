"""Legacy import compatibility; implementation: shared.video_compat."""
import importlib as _importlib
import sys as _sys
_sys.modules[__name__] = _importlib.import_module("shared.video_compat")
