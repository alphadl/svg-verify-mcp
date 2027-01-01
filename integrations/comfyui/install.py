"""Copy the packaged custom node into an existing ComfyUI installation."""
import argparse
from pathlib import Path
import shutil


def install(custom_nodes):
    base = Path(custom_nodes).expanduser().resolve(strict=True)
    if not base.is_dir() or base.name != "custom_nodes":
        raise ValueError("Provide the existing ComfyUI/custom_nodes directory.")
    src = Path(__file__).resolve().parent
    destination = base / "ComfyUI-SVG-Verify"
    names = ("__init__.py", "requirements.txt", "README.md", "probe-demo.json", "baidu-api.json")
    for name in names:
        if not (src / name).is_file():
            raise FileNotFoundError(f"Missing packaged file: {name}")
    destination.mkdir(exist_ok=False)
    for name in names:
        shutil.copyfile(src / name, destination / name)
    return destination


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--custom-nodes", required=True, type=Path)
    args = parser.parse_args()
    try:
        target = install(args.custom_nodes)
    except (OSError, ValueError) as exc:
        parser.error(f"{exc}. Existing installations are never overwritten.")
    print(f"Installed to {target}. Restart ComfyUI with this Python environment.")


if __name__ == "__main__":
    main()
