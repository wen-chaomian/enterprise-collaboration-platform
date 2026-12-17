"""Legacy import compatibility; implementation: shared.attachment_previews."""
import importlib as _importlib
import sys as _sys
_sys.modules[__name__] = _importlib.import_module("shared.attachment_previews")
