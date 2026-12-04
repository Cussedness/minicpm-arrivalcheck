"""Render a self-contained, offline review of model outputs and their source images."""
import base64
import io
import json
from pathlib import Path

from PIL import Image, ImageOps


HERE = Path(__file__).resolve().parent


def thumbnail(path, orientation):
    with Image.open(path) as image:
        view = ImageOps.exif_transpose(image).convert("RGB")
    quarter, tilt = orientation
    view = view.rotate(quarter, expand=True)
    if tilt:
        view = view.rotate(tilt, Image.Resampling.BICUBIC, fillcolor="white")
    size = view.size
    view.thumbnail((1080, 860))
    stream = io.BytesIO()
    view.save(stream, format="JPEG", quality=86)
    data = base64.b64encode(stream.getvalue()).decode("ascii")
    return list(size), "data:image/jpeg;base64," + data


def render(documents, orders, photos, run_info):
    cards = []
    for doc in documents:
        try:
            size, image = thumbnail(photos / doc["file"], doc.get("orientation", [0, 0]))
        except OSError:
            size, image = [1, 1], None
        ref = {r["sku"]: r for r in orders.get(doc["po"], [])}
        cards.append(dict(doc, reference=ref, image=image, image_size=size))
    data = json.dumps({"docs": cards, "run": run_info}, ensure_ascii=False, separators=(",", ":"))
    data = data.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    return (HERE / "report_template.html").read_text(encoding="utf-8").replace("<!--RUN_DATA-->", data)
