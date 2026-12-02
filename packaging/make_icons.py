"""Draws the app icon (red sun on white) as .ico (Windows) and .icns (Mac)."""
from pathlib import Path

from PIL import Image, ImageDraw

out = Path(__file__).parent
size = 1024
img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
d = ImageDraw.Draw(img)
d.rounded_rectangle((40, 40, size - 40, size - 40), radius=220, fill=(255, 255, 255, 255),
                    outline=(225, 215, 205, 255), width=12)
r = 260
d.ellipse((size / 2 - r, size / 2 - r, size / 2 + r, size / 2 + r), fill=(200, 16, 46, 255))
img.save(out / "icon.ico", sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
img.save(out / "icon.icns")
print("icons written")
