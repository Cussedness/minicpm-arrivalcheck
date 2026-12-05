"""Locate ruled item tables within a larger upright page, using only its pixels."""
import re

from PIL import Image, ImageChops, ImageFilter


def groups(indices, max_thickness=None):
    runs = []
    for x in indices:
        if not runs or x > runs[-1][-1] + 1:
            runs.append([])
        runs[-1].append(x)
    return [round(sum(run) / len(run)) for run in runs if max_thickness is None or len(run) <= max_thickness]


def horizontal_spans(pixels, width, height):
    # Long rules give approximate left and right table edges. The shorter
    # breaks come from JPEG compression and antialiasing in printed screenshots.
    min_span = max(48, round(width * 0.20))
    long_rule = re.compile(b"\x00{" + str(min_span).encode("ascii") + b",}")
    gaps = re.compile(b"(?<=\x00)\xff{1,3}(?=\x00)")
    spans = {}
    for y in range(height):
        row = pixels[y * width:(y + 1) * width]
        if row.count(0) < min_span:
            continue
        row = gaps.sub(lambda match: b"\x00" * len(match[0]), row)
        for mark in long_rule.finditer(row):
            left, right = mark.start(), mark.end() - 1
            shared = next((span for span in spans
                           if abs(span[0] - left) <= 4 and abs(span[1] - right) <= 4), (left, right))
            spans.setdefault(shared, []).append(y)
    return [span for span, ys in spans.items() if len(groups(ys, 7)) >= 2]


def band_columns(pixels, width, left, right, top, bottom):
    if bottom - top < 7:
        return []
    edges = groups((x for x in range(max(0, left - 7), min(width, right + 8))
                    if pixels[(top + 1) * width + x:bottom * width + x:width].count(0)
                    >= 0.79 * (bottom - top - 1)), 7)
    if len(edges) < 4:
        return []
    first = min(edges, key=lambda x: abs(x - left))
    last = min(edges, key=lambda x: abs(x - right))
    if abs(first - left) > 7 or abs(last - right) > 7:
        return []
    return [x for x in edges if first <= x <= last]


def edges_present(expected, observed):
    return all(any(abs(x - other) <= 2 for other in observed) for x in expected)


def page_grids(image):
    gray = image.convert("L")
    scale = min(1, 1500 / max(gray.size))
    gray = gray.resize((max(1, round(gray.width * scale)), max(1, round(gray.height * scale))),
                       Image.Resampling.LANCZOS)
    width, height = gray.size
    # Local contrast preserves light gray table rules on tinted backgrounds.
    contrast = ImageChops.subtract(gray.filter(ImageFilter.BoxBlur(4)), gray)
    pixels = contrast.point(lambda value: 0 if value >= 5 else 255).tobytes()
    found = []
    for left, right in horizontal_spans(pixels, width, height):
        rows = groups((y for y in range(height)
                       if pixels[y * width + left:y * width + right + 1].count(0) >= 0.80 * (right-left+1)), 7)
        bands = [band_columns(pixels, width, left, right, a, b) for a, b in zip(rows, rows[1:])]
        for i in range(len(bands) - 1):
            # A glyph may run the height of a short caption. A real divider
            # also crosses the adjacent item row in the same position.
            columns = [x for x in bands[i + 1] if any(abs(x - h) <= 2 for h in bands[i])]
            if len(columns) < 4 or abs(columns[0] - left) > 7 or abs(right - columns[-1]) > 7:
                continue
            if min(b - a for a, b in zip(columns, columns[1:])) < 7:
                continue
            start, end = i, i + 2
            while start > 0 and edges_present(columns, bands[start - 1]):
                start -= 1
            while end < len(bands) and edges_present(columns, bands[end]):
                end += 1
            bounds = rows[start:end + 1]
            if any(len(old_cols) == len(columns) and edges_present(columns, old_cols)
                   and len(old_rows) == len(bounds) and edges_present(bounds, old_rows)
                   for old_cols, old_rows in found):
                continue
            found.append((columns, bounds))
    return [([round(x / scale) for x in cols], [round(y / scale) for y in rows]) for cols, rows in found]
