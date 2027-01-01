"""Verify an SVG export or a bounded local edit."""
from .core import svg_check, svg_test_editability, svg_verify_edit, svg_verify_export

from .repair import svg_compare, svg_diagnose, svg_repair, svg_deliver
from .targets import svg_targets
from .workflow import svg_edit
from .picker import svg_pick

__version__ = "0.6.0"
from .audit import svg_visibility, svg_repair_links, svg_verify_optimization

__all__ = ["svg_visibility", "svg_repair_links", "svg_verify_optimization", "svg_compare", "svg_diagnose", "svg_repair", "svg_deliver", "svg_edit", "svg_pick", "svg_check", "svg_test_editability", "svg_verify_edit", "svg_verify_export", "svg_targets"]
