"""Fresh Groq report module used by the Streamlit hot-reload server."""

import importlib.util
from pathlib import Path

_spec = importlib.util.spec_from_file_location("_fresh_groq_coach", Path(__file__).with_name("spending_coach.py"))
if _spec is None or _spec.loader is None:  # pragma: no cover
    raise ImportError("Could not load the Groq coach.")
_module = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_module)

groq_report = _module.groq_report
local_suggestions = _module.local_suggestions

__all__ = ["groq_report", "local_suggestions"]
