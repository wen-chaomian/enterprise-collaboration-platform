"""Legacy import compatibility; implementation: modules.payments.payment_workflow."""
import importlib as _importlib
import sys as _sys
_sys.modules[__name__] = _importlib.import_module("modules.payments.payment_workflow")
