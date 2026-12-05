"""Locate ruled item tables within a larger upright page, using only its pixels."""
import re
from statistics import median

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


def shaded_header_top(gray, columns, bounds):
    """Find an adjoining dark caption band even when its internal rules are invisible."""
    top = bounds[0]
    left, right = columns[0] + 2, columns[-1] - 2
    limit = max(12, min(160, round(1.6 * (bounds[1] - top))))
    start = top
    for y in range(top - 1, max(-1, top - limit - 1), -1):
        histogram = gray.crop((left, y, right, y + 1)).histogram()
        if sum(histogram[:145]) < 0.64 * (right - left):
            if top - y <= 3:
                continue
            break
        start = y
    if not 8 <= top - start < limit:
        return None
    # A single section banner may also touch a grid. Require light glyphs
    # in separate column interiors before treating the band as a caption row.
    occupied = 0
    for a, b in zip(columns, columns[1:]):
        inset = max(2, (b - a) // 12)
        cell = gray.crop((a + inset, start + 2, b - inset, top - 2))
        bright = sum(cell.histogram()[185:])
        if 5 <= bright < 0.35 * cell.width * cell.height:
            occupied += 1
    return start if occupied >= 3 else None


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
    output = []
    for cols, rows in found:
        colored = shaded_header_top(gray, cols, rows)
        if colored is not None:
            rows = [colored, *rows]
        output.append(([round(x / scale) for x in cols], [round(y / scale) for y in rows]))
    return output


def photo_rulings(horizontal, width, height):
    """Group nearly level, interrupted rules by row and approximate table width."""
    minimum = max(48, round(width * 0.20))
    long_rule = re.compile(b"\x00{" + str(minimum).encode("ascii") + b",}")
    gaps = re.compile(b"(?<=\x00)\xff{1,11}(?=\x00)")
    spans = []
    for y in range(height):
        row = horizontal[y * width:(y + 1) * width]
        if row.count(0) < minimum // 2:
            continue
        row = gaps.sub(lambda match: b"\x00" * len(match[0]), row)
        for mark in long_rule.finditer(row):
            left, right = mark.start(), mark.end() - 1
            neighbors = next((line for line in reversed(spans)
                              if y - line[-1][0] <= 1 and min(right, line[-1][2]) - max(left, line[-1][1])
                              > 0.75 * min(right - left, line[-1][2] - line[-1][1])), None)
            if neighbors is None:
                spans.append([(y, left, right)])
            else:
                neighbors.append((y, left, right))
    regions = []
    for line in spans:
        if line[-1][0] - line[0][0] > 9:
            continue
        _, left, right = max(line, key=lambda segment: segment[2] - segment[1])
        row = round((line[0][0] + line[-1][0]) / 2)
        tolerance = max(8, min(22, round((right - left) * 0.04)))
        region = next((other for other in regions
                       if abs(median(s[1] for s in other) - left) <= tolerance
                       and abs(median(s[2] for s in other) - right) <= tolerance), None)
        if region is None:
            regions.append([(row, left, right)])
        else:
            region.append((row, left, right))
    return [region for region in regions if len(region) >= 3]


def camera_grids(view):
    """Use narrow pixel corridors to follow faded or slightly converging rules."""
    gray = view.convert("L")
    scale = min(1, 1500 / max(gray.size))
    gray = gray.resize((max(1, round(gray.width * scale)), max(1, round(gray.height * scale))),
                       Image.Resampling.LANCZOS)
    width, height = gray.size
    contrast = ImageChops.subtract(gray.filter(ImageFilter.BoxBlur(4)), gray)
    hmask = contrast.point(lambda value: 0 if value >= 8 else 255)
    vmask = contrast.point(lambda value: 0 if value >= 4 else 255)
    horizontal, vertical = hmask, vmask
    for offset in (-2, -1, 1, 2):
        horizontal = ImageChops.darker(horizontal, ImageChops.offset(hmask, 0, offset))
        vertical = ImageChops.darker(vertical, ImageChops.offset(vmask, offset, 0))
    pixels = vertical.tobytes()
    found = []
    for region in photo_rulings(horizontal.tobytes(), width, height):
        rows = sorted({s[0] for s in region})
        left, right = round(median(s[1] for s in region)), round(median(s[2] for s in region))
        pad = max(8, min(22, round((right - left) * 0.04)))
        bands = []
        for a, b in zip(rows, rows[1:]):
            edges = []
            if 8 <= b - a <= 0.2 * height:
                edges = groups((x for x in range(max(0, left-pad), min(width, right+pad+1))
                                if pixels[(a+3)*width+x:(b-2)*width+x:width].count(0) >= 0.78*(b-a-5)), 12)
            if edges:
                first, last = min(edges, key=lambda x: abs(x-left)), min(edges, key=lambda x: abs(x-right))
                edges = [x for x in edges if first <= x <= last] if abs(first-left) <= pad and abs(last-right) <= pad else []
            bands.append(edges)
        for i, (head, body) in enumerate(zip(bands, bands[1:])):
            cols = [x for x in body if any(abs(x - h) <= 4 for h in head)]
            if (len(cols) < 4 or abs(cols[0] - left) > pad or abs(cols[-1] - right) > pad
                    or min(b - a for a, b in zip(cols, cols[1:])) < 8):
                continue
            start, end = i, i + 2
            while start and all(any(abs(x-c) <= 4 for c in bands[start-1]) for x in cols):
                start -= 1
            while end < len(bands) and all(any(abs(x-c) <= 4 for c in bands[end]) for x in cols):
                end += 1
            found.append((cols, rows[start:end+1]))
    # A merged total can form a smaller grid overlapping the last item row.
    # Keep the richer grid for that same physical region; preserve disjoint tables.
    complete = []
    for cols, rows in sorted(found, key=lambda grid: (len(grid[0]), len(grid[1])), reverse=True):
        if any(abs(cols[0] - old[0]) <= 8 and abs(cols[-1] - old[-1]) <= 8
               and min(rows[-1], ys[-1]) > max(rows[0], ys[0]) for old, ys in complete):
            continue
        complete.append((cols, rows))
    return [([round(x / scale) for x in cols], [round(y / scale) for y in rows]) for cols, rows in complete]
