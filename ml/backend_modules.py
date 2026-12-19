"""Load the backend's pure-Python email modules by file path, so the ML code evaluates the *same files* the product runs and importing them does not
pull in the web application (settings, database). Only stdlib-only modules are allowed here."""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

SERVICES = Path(__file__).resolve().parents[1] / "backend" / "app" / "services"
ALLOWED = {"email_rules", "email_classifier", "redflags"}


def load(name: str) -> ModuleType:
    if name not in ALLOWED:
        raise ValueError(f"{name} is not a stdlib-only backend module")
    qualified = f"_backend_{name}"
    if qualified in sys.modules:
        return sys.modules[qualified]
    spec = importlib.util.spec_from_file_location(qualified, SERVICES / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[qualified] = module
    spec.loader.exec_module(module)
    return module
