"""Legacy import compatibility; implementation: shared.lazy_attachments."""
import importlib as _importlib
import sys as _sys
_sys.modules[__name__] = _importlib.import_module("shared.lazy_attachments")
