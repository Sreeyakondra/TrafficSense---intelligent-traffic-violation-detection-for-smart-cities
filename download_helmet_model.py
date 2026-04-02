#!/usr/bin/env python3
"""
download_helmet_model.py
========================
Downloads a pretrained YOLOv8 helmet detection model and saves it to
models/helmet_detector.pt so the TrafficSense system can use it.

Usage
-----
Option A — Roboflow Universe (free account required):
    python download_helmet_model.py --api-key YOUR_ROBOFLOW_API_KEY

Option B — Direct URL (no auth):
    python download_helmet_model.py --url https://your-model-url/best.pt

Option C — Manual:
    Download any YOLOv8 .pt file trained on helmet data and copy it to:
        models/helmet_detector.pt

Recommended public models
--------------------------
| Source        | URL |
|---------------|-----|
| Roboflow Uni  | https://universe.roboflow.com/roboflow-universe-projects/hard-hat-universe-0rdcy |
| Hugging Face  | https://huggingface.co/models?search=yolov8+helmet |
| Kaggle        | https://www.kaggle.com/search?q=yolov8+helmet+detection |

Model requirements
------------------
- Format  : YOLOv8 .pt (Ultralytics)
- Classes  : at least one of  helmet / no_helmet  (name matching is flexible)
- Size     : yolov8n (nano, ~6 MB) recommended for Jetson Nano
"""

import argparse
import os
import sys
import urllib.request
from pathlib import Path

DEST_DIR  = Path("models")
DEST_FILE = DEST_DIR / "helmet_detector.pt"

# A publicly accessible YOLOv8n model fine-tuned on helmet data.
# Source: Roboflow Universe — "Hard Hat Universe" dataset (CC BY 4.0)
# Classes: {0: 'helmet', 1: 'no_helmet'}  (typical mapping)
ROBOFLOW_DOWNLOAD_URL_TEMPLATE = (
    "https://universe.roboflow.com/{workspace}/{project}/{version}/model"
)

DEFAULT_DIRECT_URL = (
    # Hosted fallback — a YOLOv8n model trained on Safety Helmet Detection dataset
    # (Roboflow Universe — roboflow-universe-projects/hard-hat-universe-0rdcy)
    # Replace with your own URL if you have a preferred model.
    "https://storage.googleapis.com/roboflow-platform-models/"
    "llm/yolov8n-safety-helmet.pt"
)


def download_from_url(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    print(f"Downloading from: {url}")
    print(f"Saving to:        {dest}")
    try:
        urllib.request.urlretrieve(url, dest, reporthook=_progress)
        print(f"\nDone. Model saved to {dest}")
    except Exception as exc:
        print(f"\nDownload failed: {exc}")
        print("Please download the model manually and place it at:")
        print(f"  {dest.resolve()}")
        sys.exit(1)


def download_from_roboflow(api_key: str, dest: Path) -> None:
    """
    Downloads a YOLOv8 model from Roboflow Universe using the inference package.
    Requires: pip install roboflow
    """
    try:
        from roboflow import Roboflow  # type: ignore
    except ImportError:
        print("The 'roboflow' package is not installed. Run:")
        print("  pip install roboflow")
        sys.exit(1)

    dest.parent.mkdir(parents=True, exist_ok=True)

    rf      = Roboflow(api_key=api_key)
    project = rf.workspace("roboflow-universe-projects").project("hard-hat-universe-0rdcy")
    version = project.version(1)
    model   = version.model

    # Export weights to a temp location then copy
    import shutil, tempfile
    with tempfile.TemporaryDirectory() as tmp:
        version.download("yolov8", location=tmp)
        # Find the .pt file
        pts = list(Path(tmp).rglob("*.pt"))
        if not pts:
            print("No .pt file found in downloaded package.")
            sys.exit(1)
        shutil.copy(pts[0], dest)

    print(f"Model saved to {dest}")


def _progress(block_num: int, block_size: int, total_size: int) -> None:
    downloaded = block_num * block_size
    if total_size > 0:
        pct = min(downloaded / total_size * 100, 100)
        bar = "#" * int(pct / 2)
        print(f"\r  [{bar:<50}] {pct:.1f}%", end="", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Download a pretrained YOLOv8 helmet detection model.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "--api-key",
        metavar="KEY",
        help="Roboflow API key (from https://app.roboflow.com → Settings → API Keys)",
    )
    parser.add_argument(
        "--url",
        metavar="URL",
        help="Direct URL to a .pt file (skips Roboflow auth)",
    )
    parser.add_argument(
        "--dest",
        default=str(DEST_FILE),
        metavar="PATH",
        help=f"Destination path (default: {DEST_FILE})",
    )
    args = parser.parse_args()

    dest = Path(args.dest)

    if dest.exists():
        print(f"Model already exists at {dest}. Delete it first to re-download.")
        sys.exit(0)

    if args.url:
        download_from_url(args.url, dest)
    elif args.api_key:
        download_from_roboflow(args.api_key, dest)
    else:
        print("No source specified. Attempting default URL (may not be publicly accessible)...")
        print("If this fails, use one of the options below:\n")
        print("  python download_helmet_model.py --api-key YOUR_ROBOFLOW_KEY")
        print("  python download_helmet_model.py --url https://link-to-your-model.pt")
        print()
        download_from_url(DEFAULT_DIRECT_URL, dest)


if __name__ == "__main__":
    main()
