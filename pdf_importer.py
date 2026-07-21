"""Fresh PDF import module for the currently running Streamlit server."""

import importlib.util
import sys
from pathlib import Path

_spec = importlib.util.spec_from_file_location("_fresh_statement_parser", Path(__file__).with_name("statement_parser.py"))
if _spec is None or _spec.loader is None:  # pragma: no cover
    raise ImportError("Could not load the PDF parser.")
_module = importlib.util.module_from_spec(_spec)
# dataclasses resolves forward annotations through sys.modules while the
# module body executes, so the temporary module must be registered first.
sys.modules[_spec.name] = _module
_spec.loader.exec_module(_module)

StatementParseError = _module.StatementParseError
parse_csv = _module.parse_csv
parse_pdf = _module.parse_pdf

__all__ = ["StatementParseError", "parse_csv", "parse_pdf"]
