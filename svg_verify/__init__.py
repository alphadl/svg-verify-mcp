"""Verify an SVG export or a bounded local edit."""
from .core import svg_check, svg_test_editability, svg_verify_edit, svg_verify_export

from .targets import svg_targets
from .workflow import svg_edit
from .picker import svg_pick

__version__ = "0.2.0"
__all__ = ["svg_edit", "svg_pick", "svg_check", "svg_test_editability", "svg_verify_edit", "svg_verify_export", "svg_targets"]
