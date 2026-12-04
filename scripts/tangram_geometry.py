"""Exact-cover construction on the integer tangram grid; no guessed layouts."""
def inside(point, polygon):
    signs = []
    for i, a in enumerate(polygon):
        b = polygon[(i + 1) % len(polygon)]
        cross = (b[0] - a[0]) * (point[1] - a[1]) - (b[1] - a[1]) * (point[0] - a[0])
        signs.append(cross)
    return all(value > 0 for value in signs) or all(value < 0 for value in signs)


def solve(target):
    width = max(x for x, y in target); height = max(y for x, y in target)
    # One interior sample in each quarter-triangle of every unit square. Integer
    # tangram edges lie on grid lines or diagonals, making this cover exact.
    points = [(x + dx, y + dy) for x in range(width) for y in range(height)
              for dx, dy in ((.2, .3), (.7, .2), (.3, .8), (.8, .7))]
    target_mask = sum(1 << i for i, point in enumerate(points) if inside(point, target))
    shapes = {
        "large triangle": ([(0, 0), (2, 0), (0, 2)], 2),
        "medium triangle": ([(0, 0), (2, 0), (1, 1)], 1),
        "small triangle": ([(0, 0), (1, 0), (0, 1)], 2),
        "square": ([(0, 0), (1, 0), (1, 1), (0, 1)], 1),
        "parallelogram": ([(0, 0), (1, 0), (2, 1), (1, 1)], 1),
    }
    candidates = {}
    remaining = {name: count for name, (_, count) in shapes.items()}
    for name, (polygon, _) in shapes.items():
        variants = set()
        for reflection in (-1, 1):
            rotated = [(x * reflection, y) for x, y in polygon]
            for _ in range(4):
                xmin, ymin = min(x for x, y in rotated), min(y for x, y in rotated)
                variants.add(tuple(sorted((x - xmin, y - ymin) for x, y in rotated)))
                rotated = [(-y, x) for x, y in rotated]
        choices = []
        for variant in sorted(variants):
            # Restore convex boundary order after deduplicating vertex sets.
            import math
            cx = sum(x for x, y in variant) / len(variant); cy = sum(y for x, y in variant) / len(variant)
            ordered = sorted(variant, key=lambda p: math.atan2(p[1] - cy, p[0] - cx))
            for x in range(width - max(p[0] for p in ordered) + 1):
                for y in range(height - max(p[1] for p in ordered) + 1):
                    placed = [(px + x, py + y) for px, py in ordered]
                    mask = sum(1 << i for i, point in enumerate(points) if inside(point, placed))
                    area4 = round(abs(sum(placed[i][0] * placed[(i + 1) % len(placed)][1] - placed[(i + 1) % len(placed)][0] * placed[i][1] for i in range(len(placed)))) * 2)
                    if mask.bit_count() == area4 and mask & target_mask == mask: choices.append((mask, placed))
        candidates[name] = choices
    def search(occupied, placed):
        if occupied == target_mask: return placed if len(placed) == 7 else None
        options = None
        for index in range(len(points)):
            bit = 1 << index
            if not target_mask & bit or occupied & bit: continue
            possible = [(name, mask, polygon) for name, count in remaining.items() if count
                        for mask, polygon in candidates[name] if mask & bit and not mask & occupied]
            if not possible: return None
            if options is None or len(possible) < len(options): options = possible
        for name, mask, polygon in options:
            remaining[name] -= 1
            result = search(occupied | mask, placed + [(name, polygon)])
            remaining[name] += 1
            if result is not None: return result
        return None
    result = search(0, [])
    if result is None: raise ValueError("No exact seven-piece layout found")
    return result
