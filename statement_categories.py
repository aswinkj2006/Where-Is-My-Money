"""Fresh categorisation module for the Streamlit hot-reload server."""

import importlib.util
from pathlib import Path

_spec = importlib.util.spec_from_file_location("_fresh_statement_categories", Path(__file__).with_name("categorizer.py"))
if _spec is None or _spec.loader is None:  # pragma: no cover
    raise ImportError("Could not load categorisation rules.")
_module = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_module)

categorise_transactions = _module.categorise_transactions
categories = _module.categories
load_custom_rules = _module.load_custom_rules
save_custom_rules = _module.save_custom_rules

__all__ = ["categorise_transactions", "categories", "load_custom_rules", "save_custom_rules"]
