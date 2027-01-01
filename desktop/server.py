"""Claude Desktop entry point, confined to a user-selected SVG folder."""
import os
from pathlib import Path

from svg_verify.server import make_server


if __name__ == "__main__":
    folder = Path(os.environ.get("SVG_VERIFY_WORKSPACE", ""))
    if not folder.is_absolute() or not folder.is_dir() or folder.is_symlink():
        raise SystemExit("Choose an existing, dedicated SVG directory in extension settings.")
    make_server(folder).run(transport="stdio")
