# /// script
# requires-python = ">=3.12,<3.14"
# dependencies = ["resvg-py==0.5.0", "Pillow==11.3.0"]
# ///
"""Export the browser and home-screen icons from the yont.io vector master."""
from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree

from PIL import Image
from resvg_py import svg_to_bytes

public = Path(__file__).resolve().parents[1] / "public"
source = public / "favicon.svg"
background = ElementTree.parse(source).find("{http://www.w3.org/2000/svg}rect").attrib["fill"]
master = Image.open(BytesIO(svg_to_bytes(svg_path=str(source), width=1024, skip_system_fonts=True))).convert("RGBA")
master.save(public / "favicon.ico", sizes=[(16, 16), (32, 32), (48, 48)])

# Launchers supply the outer mask. Inset the Android symbol inside their central safe circle.
square = Image.new("RGB", master.size, background)
square.paste(master, mask=master.getchannel("A"))
for filename, size, scale in (
    ("apple-touch-icon.png", 180, 1),
    ("favicon-192.png", 192, 0.8),
    ("favicon-512.png", 512, 0.8),
):
    side = round(size * scale)
    tile = square.resize((side, side), Image.Resampling.LANCZOS)
    icon = Image.new("RGB", (size, size), background)
    inset = (size - side) // 2
    icon.paste(tile, (inset, inset))
    icon.save(public / filename, optimize=True)
