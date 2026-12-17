"""Legacy import compatibility; implementation: modules.repair.service_order_pages."""
import importlib as _importlib
import sys as _sys
_sys.modules[__name__] = _importlib.import_module("modules.repair.service_order_pages")
