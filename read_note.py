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


def groups(indices):
    runs = []
    for x in indices:
        if not runs or x > runs[-1][-1] + 1:
            runs.append([])
        runs[-1].append(x)
    return [round(sum(run) / len(run)) for run in runs]


def ruled_grid(image):
    """Find four columns and regularly spaced ruled rows from the pixels alone."""
    gray = image.convert("L")
    scale = min(1.0, 700 / max(gray.size))
    gray = gray.resize((max(1, round(gray.width * scale)), max(1, round(gray.height * scale))))
    bw = gray.point(lambda val: 0 if val < 152 else 255)
    width, height = bw.size
    pixels = bw.tobytes()
    bands = groups(y for y in range(height)
                   if pixels[y*width:(y+1)*width].count(0) > 0.54 * width)
    # Never infer the row count from the order: missing merchandise must remain visible.
    for start in range(len(bands) - 2):
        selected = bands[start:start+2]
        spacing = selected[1] - selected[0]
        if spacing < 10:
            continue
        for boundary in bands[start+2:]:
            if not spacing * 0.6 <= boundary - selected[-1] <= spacing * 1.55:
                break
            selected.append(boundary)
        # A cropped prefix of a taller table could hide an extra item. Require all
        # detected full-width rules to belong to this single table.
        if len(selected) < 3 or selected != bands:
            continue
        top, bottom = selected[0], selected[-1]
        cols = groups(x for x in range(width)
                      if pixels[top*width+x:(bottom+1)*width+x:width].count(0) > 0.80 * (bottom-top))
        if len(cols) == 5:
            return ([round(x / scale) for x in cols], [round(y / scale) for y in selected])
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
    pattern = rf"{prefix}-[A-Z0-9]+(?:-[A-Z0-9]+)*" if prefix else r"[A-Z0-9]+(?:-[A-Z0-9]+)+"
    return value if re.fullmatch(pattern, value) else None


def qty_value(raw):
    value = normalized(raw)
    return int(value) if re.fullmatch(r"(?:0|[1-9]\d{0,5})", value, re.ASCII) else None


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


def read_items(ocr, view, grid, trace):
    columns, bounds = grid
    left, right = columns[0], columns[-1]
    header = view.crop((left, bounds[0], right + 1, bounds[1] + 1))
    items = []
    for idx, (top, bottom) in enumerate(zip(bounds[1:-1], bounds[2:]), 1):
        line = view.crop((left, top, right + 1, bottom + 1))
        fields = key_fields(ocr, join_rows(header, line), ("商品编码", "单位", "实送数量"),
                            "read_line", trace, idx)
        sku = code_value(fields.get("商品编码"))
        unit = normalized(fields.get("单位"))
        quantity = qty_value(fields.get("实送数量"))
        cell = view.crop((columns[-2]+5, top+5, right-5, bottom-5)).convert("L")
        histogram = cell.histogram()
        dark_fraction = sum(histogram[:110]) / (cell.width * cell.height)
        ink_present = (ImageStat.Stat(cell).median[0] >= 170 and 0.001 < dark_fraction < 0.4)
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
                      "qty": verified, "first_qty": quantity, "box": [left, top, right, bottom]})
    return items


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
            result["read_error"] = "layout"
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
        result["items"] = read_items(ocr, view, grid, result["trace"])
    except (OSError, ValueError, KeyError, IndexError, URLError) as exc:
        result["read_error"] = "service" if isinstance(exc, (URLError, TimeoutError, ConnectionError)) else "input"
        result["trace"].append({"step": "read_failed", "reason": type(exc).__name__})
    return result
