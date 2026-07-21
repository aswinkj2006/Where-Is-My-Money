"""Fresh Groq classifier module used by the Streamlit hot-reload server."""

import importlib.util
from pathlib import Path

_spec = importlib.util.spec_from_file_location("_fresh_groq_classifier", Path(__file__).with_name("ai_categorizer.py"))
if _spec is None or _spec.loader is None:  # pragma: no cover
    raise ImportError("Could not load the Groq classifier.")
_module = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_module)

DEFAULT_GROQ_MODEL = _module.DEFAULT_GROQ_MODEL
apply_ai_cache = _module.apply_ai_cache
classify_statement_with_groq = _module.classify_statement_with_groq
load_ai_cache = _module.load_ai_cache
save_ai_cache = _module.save_ai_cache

__all__ = [
    "DEFAULT_GROQ_MODEL",
    "apply_ai_cache",
    "classify_statement_with_groq",
    "load_ai_cache",
    "save_ai_cache",
]
