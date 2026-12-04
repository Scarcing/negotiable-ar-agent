"""Extract user-supplied reference cards and construct verified seven-piece targets."""
import json
import math
from pathlib import Path
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1] / "server"
REFERENCE = ROOT / "references"
SOURCE = "user-supplied MEGI tangram-card poster"
ONLINE = ["https://nrich.maths.org/problems/tangrams?tab=help", "https://nrich.maths.org/interactive-environments/tangram-browser"]


def main():
    poster = Image.open(REFERENCE / "user-tangram-cards.png").convert("RGB")
    rows = [
        ["Cat", "Sleepy Cat", "Camel", "Rabbit", "Chicken"],
        ["Duck", "Fish", "Swan", "Shark", "Turtle"],
        ["Chicken Standing", "Butterfly", "Horse", "Cow", "Bear"],
        ["Shoe", "Plane", "Shirt", "Rocket", "Key"],
        ["Sailboat", "Candle", "House", "Triangle", "Sailboat Wide"],
    ]
    catalog = []
    for row, names in enumerate(rows):
        for col, name in enumerate(names):
            identifier = name.lower().replace(" ", "_")
            # The first five rows have complete, unobscured cards. Exclude captions,
            # card borders and the overlapping/incomplete cards on the bottom row.
            left = [45, 181, 317, 453, 589][col]
            top = [96, 285, 474, 663, 852][row]
            card = poster.crop((left, top, left + 109, top + 148))
            card.save(REFERENCE / (identifier + ".jpg"), quality=95)
            aliases = [name.lower()]
            if name == "Sailboat": aliases += ["boat", "sail boat"]
            if name == "Plane": aliases += ["airplane", "aeroplane"]
            catalog.append({"id": identifier, "name": name, "aliases": aliases, "image": identifier + ".jpg", "source": SOURCE,
                            "guidance": "Use the pictured outline and piece arrangement. Start with the large body pieces, then add smaller features. Match size and shape; physical piece colors may differ."})

    square = [
        ("large triangle 1", [(0, 0), (4, 0), (2, 2)]),
        ("large triangle 2", [(0, 0), (2, 2), (0, 4)]),
        ("medium triangle", [(4, 2), (4, 4), (2, 4)]),
        ("small triangle 1", [(2, 2), (3, 1), (3, 3)]),
        ("small triangle 2", [(0, 4), (1, 3), (2, 4)]),
        ("square", [(1, 3), (2, 2), (3, 3), (2, 4)]),
        ("parallelogram", [(3, 1), (4, 0), (4, 2), (3, 3)]),
    ]
    render_target("square", "Square", square, catalog)
    from tangram_geometry import solve
    for identifier, name, outline in [
        ("rectangle", "Rectangle", [(0, 0), (4, 0), (4, 2), (0, 2)]),
        ("right_triangle", "Right Triangle", [(0, 0), (4, 0), (0, 4)]),
        ("parallelogram", "Parallelogram", [(0, 0), (4, 0), (6, 2), (2, 2)]),
    ]:
        render_target(identifier, name, solve(outline), catalog)
    (ROOT / "tangram_catalog.json").write_text(json.dumps({"sources": ONLINE, "targets": catalog}, indent=2), encoding="utf-8")
    print(f"Prepared {len(catalog)} targets. No model weights were changed.")


def render_target(identifier, name, pieces, catalog):
    colors = ["#168c52", "#ee851d", "#218ed1", "#df2243", "#9f347d", "#f2d928", "#129e9b"]
    vertices = [p for _, polygon in pieces for p in polygon]
    xmin, xmax = min(x for x, y in vertices), max(x for x, y in vertices)
    ymin, ymax = min(y for x, y in vertices), max(y for x, y in vertices)
    scale = 270 / max(xmax - xmin, ymax - ymin)
    image = Image.new("RGB", (320, 320), "white")
    draw = ImageDraw.Draw(image)
    total_area = 0
    for index, (_, polygon) in enumerate(pieces):
        total_area += abs(sum(polygon[i][0] * polygon[(i + 1) % len(polygon)][1] - polygon[(i + 1) % len(polygon)][0] * polygon[i][1] for i in range(len(polygon)))) / 2
        points = [(25 + (x - xmin) * scale, 25 + (y - ymin) * scale) for x, y in polygon]
        draw.polygon(points, fill=colors[index], outline="white", width=2)
    assert len(pieces) == 7 and min(abs(total_area - 16), abs(total_area - 8)) < 1e-8
    image.save(REFERENCE / (identifier + ".jpg"), quality=95)
    aliases = [name.lower()] + (["classic square"] if identifier == "square" else [])
    catalog.append({"id": identifier, "name": name, "aliases": aliases, "image": identifier + ".jpg",
                    "source": ONLINE[0], "guidance": "Reassemble all seven pieces into the selected geometric outline. Compare the verified seven-piece reference for each placement.",
                    "layout": [{"piece": label, "vertices": polygon} for label, polygon in pieces]})


if __name__ == "__main__": main()
