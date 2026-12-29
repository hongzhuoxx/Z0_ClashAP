#!/usr/bin/env python3
"""Generate the 90x90 APPLaunch icon from the matching Z0_ClashAP store icon design."""
from pathlib import Path
import subprocess
import sys
import tempfile
from PIL import Image

out_path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / "assets" / "clashap.png"
generator = Path(__file__).resolve().parent / "gen_store_icon.py"
with tempfile.TemporaryDirectory() as tmp:
    src = Path(tmp) / "store.png"
    subprocess.run([sys.executable, str(generator), str(src)], check=True)
    with Image.open(src) as im:
        icon = im.convert("RGBA").resize((90, 90), Image.Resampling.LANCZOS)
        icon.save(out_path, optimize=True)
print("Generated icon:", out_path)
