"""Read photographed, ruled delivery notes with a local MiniCPM-OCR server."""
import base64
import io
import json
import re
import time
import unicodedata
from urllib.error import URLError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from PIL import Image, ImageOps, ImageStat
from table_grid import camera_grids, groups, page_grids


SKU_HEADERS = {"商品编码", "商品编号", "商品货号", "物料编码", "物料编号", "物料代码",
               "产品编码", "产品编号", "货品编码", "货号", "料号", "SKU"}
UNIT_HEADERS = {"单位", "计量单位", "送货单位"}
DELIVERY_HEADERS = {"实送数量", "实送数", "送货数量", "本次送货数量", "交货数量",
                    "本次交货数量", "交付数量", "实交数量", "实发数量", "发货数量",
                    "本次发货数量", "发货数", "实收数量", "本次实收数量", "实际入库数量"}
# An unqualified 数量 can stand for delivery quantity only when every other
# caption has a known, non-competing meaning. An unfamiliar count stays in review.
GENERIC_QTY_CONTEXT = SKU_HEADERS | UNIT_HEADERS | {
    "数量", "物料名称", "商品名称", "货品名称", "品名", "名称", "规格", "规格型号",
    "商品名称/规格", "名称/规格", "序号", "订单行号", "批号", "批次", "备注",
    "品牌", "单价", "金额", "单价(元)", "金额(元)", "含税单价", "含税金额",
}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class LocalOCR:
    def __init__(self, port):
        self.base = f"http://127.0.0.1:{port}"
        self.http = build_opener(ProxyHandler({}), NoRedirect())
        with self.http.open(self.base + "/v1/models", timeout=10) as response:
            models = json.load(response)["data"]
        if "minicpm-ocr" not in {model["id"] for model in models}:
            raise ValueError("Start MiniCPM-OCR 1.0 with alias minicpm-ocr.")

    def read(self, image, prompt, step, trace, row=None):
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
        payload = {
            "model": "minicpm-ocr", "temperature": 0, "seed": 17, "max_tokens": 240,
            "messages": [{"role": "user", "content": [
                {"type": "image_url", "image_url": {"url": "data:image/png;base64," + encoded}},
                {"type": "text", "text": prompt},
            ]}],
        }
        request = Request(self.base + "/v1/chat/completions", json.dumps(payload).encode(),
                          {"Content-Type": "application/json"})
        started = time.perf_counter()
        with self.http.open(request, timeout=150) as response:
            result = json.load(response)
        choice = result["choices"][0]
        value = choice["message"].get("content") or ""
        elapsed = round(time.perf_counter() - started, 3)
        trace.append({"step": step, "row": row, "prompt": prompt, "raw": value,
                      "seconds": elapsed, "view": list(image.size), "stop": choice.get("finish_reason")})
        return value if choice.get("finish_reason") == "stop" else ""


def ruled_grid(image):
    """Locate a single ruled table, including thin gray rules and wrapped line items."""
    gray = image.convert("L")
    scale = min(1.0, 700 / max(gray.size))
    gray = gray.resize((max(1, round(gray.width * scale)), max(1, round(gray.height * scale))))
    width, height = gray.size
    best = None
    thickness = max(4, round(min(width, height) * 0.012))
    for cutoff in (152, 205):
        pixels = gray.point(lambda val: 0 if val < cutoff else 255).tobytes()
        bands = groups((y for y in range(height)
                        if pixels[y*width:(y+1)*width].count(0) > 0.54*width), thickness)
        if len(bands) < 3 or min(b - a for a, b in zip(bands, bands[1:])) < 7:
            continue
        top, bottom = bands[0], bands[-1]
        cols = groups((x for x in range(width)
                       if pixels[top*width+x:(bottom+1)*width+x:width].count(0) > 0.80*(bottom-top)), thickness)
        if len(cols) < 4 or min(b - a for a, b in zip(cols, cols[1:])) < 7:
            continue
        # A footer underline is not a data row. Require the column rules to cross
        # every row interval; keep all intervals, including unusually tall ones.
        continuous = all(max(pixels[a*width+i:(b+1)*width+i:width].count(0)
                             for i in range(max(0, x-1), min(width, x+2))) >= 0.70*(b-a)
                         for a, b in zip(bands, bands[1:]) for x in cols)
        if continuous and (best is None or (len(bands), len(cols)) > (len(best[1]), len(best[0]))):
            best = cols, bands
    if best is not None:
        return tuple([round(v / scale) for v in edges] for edges in best)
    return None


def align(image):
    for orientation in (0, -90, 90, 180):
        base = image.rotate(orientation, expand=True)
        for tilt in (0, -1.5, 1.5, -3, 3):
            view = base if not tilt else base.rotate(tilt, Image.Resampling.BICUBIC, fillcolor="white")
            grid = ruled_grid(view)
            if grid:
                return view, grid, (orientation, tilt)
    return image, None, (0, 0)


def normalized(value):
    if not isinstance(value, (str, int)) or isinstance(value, bool):
        return ""
    return unicodedata.normalize("NFKC", str(value)).strip()


def code_value(raw, prefix=None):
    value = normalized(raw).upper()
    value = re.sub(r"\s*[-‐‑–]\s*", "-", value)
    pattern = rf"{prefix}-[A-Z0-9]+(?:-[A-Z0-9]+)*" if prefix else r"[A-Z0-9]+(?:-[A-Z0-9]+)*"
    return value if re.fullmatch(pattern, value) else None


def qty_value(raw):
    value = normalized(raw)
    return int(value) if re.fullmatch(r"(?:0|[1-9]\d{0,5})", value, re.ASCII) else None


def sku_value(raw):
    value = normalized(raw)
    # A long printed SKU can wrap mid-token. Join a short alphanumeric suffix
    # on its own line, never two complete codes or an inline list.
    wrapped = re.fullmatch(r"([A-Za-z0-9]+(?:-[A-Za-z0-9]+)+)\r?\n\s*([A-Za-z0-9]{1,3})", value)
    return code_value("".join(wrapped.groups()) if wrapped else value)


def key_fields(ocr, image, keys, step, trace, row=None):
    names = ", ".join('"' + name + '"' for name in keys)
    prompt = f'Extract the {names}. Format the output as a JSON object with keys: {names}. If an item is not in the image, use "###".'
    reply = ocr.read(image, prompt, step, trace, row)
    try:
        match = re.search(r"\{.*\}", reply, re.DOTALL)
        obj = json.loads(match.group()) if match else {}
        return obj if isinstance(obj, dict) else {}
    except ValueError:
        return {}


def read_header(ocr, view, top, trace):
    header = view.crop((0, 0, view.width, max(top, 1)))
    fields = key_fields(ocr, header, ("送货单号", "采购单号"), "read_header", trace)
    dn = code_value(fields.get("送货单号"), "DN")
    po = code_value(fields.get("采购单号"), "PO")
    if not dn or not po:
        text = normalized(ocr.read(header, "Text Recognition:", "reread_header", trace)).upper()
        for prefix in ("DN", "PO"):
            found = set(re.findall(r"\b" + prefix + r"-[A-Z0-9]+(?:-[A-Z0-9]+)*", text, re.ASCII))
            if len(found) == 1:
                candidate = found.pop()
                if prefix == "DN" and not dn:
                    dn = candidate
                if prefix == "PO" and not po:
                    po = candidate
    return dn, po


def join_rows(header, row):
    result = Image.new("RGB", (header.width, header.height + row.height), "white")
    result.paste(header, (0, 0))
    result.paste(row, (0, header.height))
    return result


def inner_cell(view, left, top, right, bottom):
    dx, dy = min(5, (right-left)//8), min(5, (bottom-top)//8)
    return view.crop((left+dx, top+dy, right-dx, bottom-dy)).convert("L")


def has_contrast(cell):
    dark, light = cell.getextrema()
    return light - dark >= 30


def ink_box(cell, background):
    mask = cell.point(lambda value: 255 if value < background - 35 else 0)
    box = mask.getbbox()
    if box and box[2] - box[0] >= 2 and box[3] - box[1] >= 5 and mask.histogram()[255] >= 8:
        return box
    return None


def caption_text(raw):
    value = re.sub(r"\s+", "", normalized(raw)).upper()
    return value if any(char.isalnum() for char in value) else ""


def caption_polarity(cell):
    gray = cell.convert("L")
    if ImageStat.Stat(gray).median[0] < 145:
        return ImageOps.autocontrast(ImageOps.invert(gray))
    return cell


def read_captions(ocr, view, grid, trace):
    columns, bounds = grid
    top, bottom = bounds[:2]
    headers = []
    for position, (left, right) in enumerate(zip(columns, columns[1:]), 1):
        cell = caption_polarity(inner_cell(view, left, top, right, bottom))
        caption = ""
        if has_contrast(cell):
            if cell.height < 32:
                factor = min(4, max(2, round(48/cell.height)))
                cell = ImageOps.expand(cell.resize((cell.width*factor, cell.height*factor),
                                                   Image.Resampling.LANCZOS), border=4, fill="white")
            raw = ocr.read(cell, "Text Recognition:", "read_column", trace)
            caption = caption_text(raw)
        else:
            trace.append({"step": "read_column", "reason": "no discernible ink in column caption"})
        trace[-1]["column"] = position
        headers.append({"label": caption, "box": [left, top, right, bottom]})
    return headers


def recover_small_caption(ocr, view, headers, trace):
    labels = [h["label"] for h in headers]
    missing = [role for role in (SKU_HEADERS, UNIT_HEADERS) if not role.intersection(labels)]
    if (len(missing) != 1 or not all(labels)
            or not (DELIVERY_HEADERS | {"数量"}).intersection(labels)):
        return
    known = GENERIC_QTY_CONTEXT | DELIVERY_HEADERS
    for position, header in enumerate(headers, 1):
        if header["label"] in known:
            continue
        left, top, right, bottom = header["box"]
        if bottom - top > 32:
            continue
        cell = inner_cell(view, left, top, right, bottom)
        box = ink_box(cell, ImageStat.Stat(cell).median[0])
        if not box:
            continue
        physical = view.crop((left + 1, top + 1, right, bottom))
        tight = cell.crop(box)
        enlarged = tight.resize((tight.width * 6, tight.height * 6), Image.Resampling.NEAREST)
        readings = []
        for image in (physical, enlarged):
            raw = ocr.read(ImageOps.expand(image, border=18, fill="white"), "Text Recognition:",
                           "reread_column", trace)
            trace[-1]["column"] = position
            readings.append(caption_text(raw))
        # An unrecognized caption acquires a field meaning only when both new
        # views independently give the same exact name for the missing field.
        if readings[0] == readings[1] and readings[0] in missing[0]:
            header["label"] = readings[0]


def resolve_columns(labels, allow_missing_unit=False):
    """Resolve one-based positions. Only a review can omit the unit column."""
    if any(label in ("", "###") for label in labels):
        return None
    choices = {role: [i for i, label in enumerate(labels, 1) if label in accepted]
               for role, accepted in (("sku", SKU_HEADERS), ("unit", UNIT_HEADERS), ("qty", DELIVERY_HEADERS))}
    if allow_missing_unit and not choices["unit"] and len(choices["qty"]) == len(choices["sku"]) == 1:
        return {"sku": choices["sku"][0], "unit": None, "qty": choices["qty"][0]}
    if not choices["qty"] and set(labels) <= GENERIC_QTY_CONTEXT:
        choices["qty"] = [i for i, label in enumerate(labels, 1) if label == "数量"]
    if any(len(matches) != 1 for matches in choices.values()):
        return None
    return {role: matches[0] for role, matches in choices.items()}


def selected_cells(view, intervals, top, bottom):
    cells = [view.crop((left, top, right + 1, bottom + 1)) for left, right in intervals]
    strip = Image.new("RGB", (sum(cell.width for cell in cells), cells[0].height), "white")
    offset = 0
    for cell in cells:
        strip.paste(cell, (offset, 0))
        offset += cell.width
    return strip


def read_items(ocr, view, grid, headers, mapping, trace, camera=False):
    columns, bounds = grid
    left, right = columns[0], columns[-1]
    roles = [role for role in ("sku", "unit", "qty") if mapping[role] is not None]
    positions = [mapping[role] - 1 for role in roles]
    intervals = [(columns[i], columns[i+1]) for i in positions]
    keys = [headers[i]["label"] for i in positions]
    header = caption_polarity(selected_cells(view, intervals, bounds[0], bounds[1]))
    qty_left, qty_right = intervals[-1]
    items = []
    for idx, (top, bottom) in enumerate(zip(bounds[1:-1], bounds[2:]), 1):
        # Ordered quantities, box counts, prices and numeric remarks never enter the row prompt.
        line = selected_cells(view, intervals, top, bottom)
        fields = key_fields(ocr, join_rows(header, line), keys, "read_line", trace, idx)
        sku_left, sku_right = intervals[0]
        sku = sku_value(fields.get(keys[0])) if has_contrast(inner_cell(view, sku_left, top, sku_right, bottom)) else None
        unit = None
        if "unit" in roles:
            unit_left, unit_right = intervals[1]
            if has_contrast(inner_cell(view, unit_left, top, unit_right, bottom)):
                unit = normalized(fields.get(keys[1]))
        quantity = qty_value(fields.get(keys[-1]))
        cell = inner_cell(view, qty_left, top, qty_right, bottom)
        if camera and 125 < ImageStat.Stat(cell).median[0] < 190:
            # Dim paper carries a lower background value. Require an actual
            # darker glyph before lifting contrast in this review-only view.
            bg = ImageStat.Stat(cell).median[0]
            if ink_box(cell, bg):
                cell = cell.point(lambda value: min(255, round(value * 245 / bg)))
        histogram = cell.histogram()
        dark_fraction = sum(histogram[:110]) / (cell.width * cell.height)
        background = ImageStat.Stat(cell).median[0]
        ink_present = (background >= 170 and 0.001 < dark_fraction < 0.4)
        if background >= 170 and dark_fraction <= 0.001:
            # A single small digit in a tall, mostly empty cell can occupy
            # less than 0.1% of the area. A uniformly blank cell has no glyph.
            box = ink_box(cell, background)
            if box and (box[2] - box[0]) * (box[3] - box[1]) < 0.15 * cell.width * cell.height:
                glyph = cell.crop(box)
                cell = glyph.resize((glyph.width * 6, glyph.height * 6), Image.Resampling.NEAREST)
                ink_present = True
        if ink_present:
            # A second view has neither the order quantity nor the model's first answer.
            cell.thumbnail((640, 256))
            cell = ImageOps.expand(cell, border=12, fill="white")
            confirm = qty_value(ocr.read(cell, "Text Recognition:", "verify_qty", trace, idx))
            if confirm != quantity or confirm is None:
                strong = ImageOps.autocontrast(cell).resize((cell.width*2, cell.height*2), Image.Resampling.LANCZOS)
                last = qty_value(ocr.read(strong, "Text Recognition:", "retry_qty", trace, idx))
                # Never choose between two contradictory numeric readings.
                observed = {v for v in (quantity, confirm, last) if v is not None}
                agreed = [v for v in (quantity, confirm, last) if v is not None]
                verified = last if len(observed) == 1 and len(agreed) >= 2 else None
            else:
                verified = confirm
        else:
            verified = None
            trace.append({"step": "request_clear_photo", "row": idx, "reason": "quantity cell has insufficient contrast or ink"})
        items.append({"row": idx, "sku": sku, "unit": unit if unit not in ("", "###") else None,
                      "qty": verified, "first_qty": quantity, "box": [left, top, right, bottom],
                      "quantity_box": [qty_left, top, qty_right, bottom]})
    return items


def recover_page_table(ocr, view, result):
    """Prefill a review from a page containing a table, UI panels or a merged footer."""
    grids = page_grids(view)
    result["read_error"] = "layout"
    camera = False
    if not grids:
        for angle in (0, -0.75, 0.75, -1.5, 1.5, -2.25, 2.25, -3, 3):
            aligned = view if not angle else view.rotate(angle, Image.Resampling.BICUBIC, fillcolor="white")
            grids = camera_grids(aligned)
            if grids:
                view, camera = aligned, True
                result["orientation"] = [0, angle]
                break
    if len(grids) > 12:
        result["read_error"] = "multiple_tables"
        return
    candidates = []
    for grid in grids:
        trace = result["trace"]
        start = len(trace)
        headers = read_captions(ocr, view, grid, trace)
        recover_small_caption(ocr, view, headers, trace)
        table_box = [grid[0][0], grid[1][0], grid[0][-1], grid[1][-1]]
        for step in trace[start:]:
            step["table_box"] = table_box
        labels = [header["label"] for header in headers]
        mapping = resolve_columns(labels, allow_missing_unit=True)
        if (all(label and label != "###" for label in labels)
                and SKU_HEADERS.intersection(labels) and (UNIT_HEADERS.intersection(labels) or mapping)):
            candidates.append((grid, headers, mapping))
    if len(candidates) > 1:
        result["read_error"] = "multiple_tables"
        return
    if candidates:
        grid, headers, mapping = candidates[0]
        result["columns"] = headers
        result["column_map"] = mapping
        if mapping is None:
            result["read_error"] = "columns"
            return
        result["items"] = read_items(ocr, view, grid, headers, mapping, result["trace"], camera=camera)
        items = result["items"]
        if (len(items) > 1 and 1 not in mapping.values()
                and all(items[-1][key] is None for key in ("sku", "qty", "unit", "first_qty"))):
            cols, rows = grid
            label = inner_cell(view, cols[0], rows[-2], cols[1], rows[-1])
            text = ocr.read(label, "Text Recognition:", "read_footer_label", result["trace"], items[-1]["row"])
            if re.fullmatch(r"(?:入库|验收|送货|物料|商品)?(?:金额|数量|货款)?(?:合计|小计|总计)", caption_text(text)):
                items.pop()
        # Only the item table has been identified. A table embedded in a guide
        # or screenshot does not establish a complete, independently matched note.
        result["read_error"] = "embedded"


def recognize(ocr, path):
    import hashlib
    result = {"file": path.name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
              "dn": None, "po": None, "items": [], "trace": [], "read_error": None}
    try:
        with Image.open(path) as source:
            original = ImageOps.exif_transpose(source).convert("RGB")
        view, grid, orientation = align(original)
        result["orientation"] = list(orientation)
        if grid is None:
            recover_page_table(ocr, original, result)
            return result
        result["dn"], result["po"] = read_header(ocr, view, grid[1][0], result["trace"])
        if not result["dn"] or not result["po"]:
            # A ruled form rotated by 180 degrees still has a plausible grid.
            flipped = view.rotate(180, expand=True)
            other = ruled_grid(flipped)
            if other:
                dn, po = read_header(ocr, flipped, other[1][0], result["trace"])
                if dn and po:
                    view, grid = flipped, other
                    result.update(dn=dn, po=po, orientation=[orientation[0] + 180, orientation[1]])
        if not result["dn"] or not result["po"]:
            result["read_error"] = "header"
            return result
        headers = read_captions(ocr, view, grid, result["trace"])
        result["columns"] = headers
        mapping = resolve_columns([h["label"] for h in headers])
        result["column_map"] = mapping
        if mapping is None:
            result["read_error"] = "columns"
            return result
        result["items"] = read_items(ocr, view, grid, headers, mapping, result["trace"])
    except (OSError, ValueError, KeyError, IndexError, URLError) as exc:
        result["read_error"] = "service" if isinstance(exc, (URLError, TimeoutError, ConnectionError)) else "input"
        result["trace"].append({"step": "read_failed", "reason": type(exc).__name__})
    return result
