"""Split the generated atlas into aligned character frames for cursor export."""
from pathlib import Path
from PIL import Image

root = Path(__file__).resolve().parent / "assets"
atlas = Image.open(root / "atlas.png").convert("RGBA")
height = (atlas.height + 1) // 2
for column, role in enumerate(("gpt", "claude", "deepseek", "grok")):
    for row, pose in enumerate(("open", "blink")):
        left = round(column * atlas.width / 4)
        right = round((column + 1) * atlas.width / 4)
        top = round(row * atlas.height / 2)
        bottom = round((row + 1) * atlas.height / 2)
        cell = Image.new("RGBA", (right - left, height))
        cell.paste(atlas.crop((left, top, right, bottom)), (0, 0))
        cell.save(root / f"{role}-{pose}.png")
print("Prepared eight transparent character frames.")
