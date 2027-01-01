"""Verify an SVG export or a bounded local edit."""
from .core import svg_check, svg_test_editability, svg_verify_edit, svg_verify_export

from .targets import svg_targets
__version__ = "0.1.1"
__all__ = ["svg_check", "svg_test_editability", "svg_verify_edit", "svg_verify_export", "svg_targets"]
