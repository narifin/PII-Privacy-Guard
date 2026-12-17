"""
pii_media.py - image, PDF, PowerPoint and email support for pii-privacy-guard.

Images (.png .jpg .jpeg .tif .tiff .bmp .webp .gif):
    OCR (Tesseract) -> find PII/SPII/PHI/PCI with the same detectors as text ->
    draw a box over each value: black box + [PLACEHOLDER] label, or (fake mode) the
    fake value drawn over a background-coloured box. Faces are pixelated when an
    OpenCV face model is available. EXIF/GPS metadata is always stripped.
PDF:
    Text pages: true redaction (PyMuPDF removes the underlying text, not just
    covers it) with a placeholder or fake value written in its place.
    Scanned pages (little or no text layer): rendered, OCR'd and redacted as images.
    Document metadata is cleared.
PowerPoint (.pptx): slide text, tables, and speaker notes.
Email (.eml): headers and text/HTML bodies; attachments are removed and listed.

Images and PDFs are one-way: pixels and removed text cannot be restored. Keep the
original locally. `restore` works on the text deliverables drafted from them.

Optional installs:
    pip install pillow pytesseract pymupdf python-pptx opencv-python-headless
    + the Tesseract program: macOS `brew install tesseract`, Windows: UB Mannheim
      installer, Linux `apt install tesseract-ocr`
"""
import email
import email.policy
import re
from pathlib import Path

IMAGE_EXT = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp", ".gif"}
_OCR_CACHE = {}


# --------------------------------------------------------------------------- spans
def _values(s):
    """(real value, category, placeholder) for everything the scrubber has found."""
    out = [(val, cat, tok) for (cat, _), (tok, val) in s.map.items() if val.strip()]
    return sorted(out, key=lambda x: len(x[0]), reverse=True)


def _label(s, cat, tok, fake_mode):
    if fake_mode:
        f = s.fake_of.get(tok)
        if f is None:
            f = s.finalize(tok)
        if f != tok:
            return f, True
    return tok, False


def find_redactions(s, lines, fake_mode=False):
    """lines: list of lists of (text, (x0, y0, x1, y1)) words in reading order.
    Returns list of dicts {box, label, is_fake, cat} - one box per value per line."""
    vals = _values(s)
    reds = []
    for words in lines:
        if not words:
            continue
        offs, parts, pos = [], [], 0
        for w, _ in words:
            offs.append((pos, pos + len(w)))
            parts.append(w)
            pos += len(w) + 1
        line = " ".join(parts)
        low = line.lower()
        taken = [False] * len(line)
        for val, cat, tok in vals:
            v = re.sub(r"\s+", " ", val.strip()).lower()
            if len(v) < 2:
                continue
            start = 0
            while True:
                i = low.find(v, start)
                if i < 0:
                    break
                j = i + len(v)
                start = j
                if any(taken[i:j]):
                    continue
                for k in range(i, j):
                    taken[k] = True
                idx = [n for n, (a, b) in enumerate(offs) if a < j and b > i]
                if not idx:
                    continue
                boxes = [words[n][1] for n in idx]
                box = (min(b[0] for b in boxes), min(b[1] for b in boxes),
                       max(b[2] for b in boxes), max(b[3] for b in boxes))
                label, is_fake = _label(s, cat, tok, fake_mode)
                reds.append({"box": box, "label": label, "is_fake": is_fake, "cat": cat})
    return reds


# --------------------------------------------------------------------------- OCR
def _ocr(img):
    try:
        import pytesseract
    except ImportError:
        raise SystemExit("Images need OCR: pip install pytesseract pillow, and install the Tesseract program.")
    from PIL import ImageOps
    g = ImageOps.grayscale(img)
    scale = 1
    if max(g.size) < 1600:
        scale = 2
        g = g.resize((g.width * 2, g.height * 2))
    try:
        d = pytesseract.image_to_data(g, output_type=pytesseract.Output.DICT, config="--psm 6")
    except pytesseract.TesseractNotFoundError:
        raise SystemExit("Tesseract OCR program not found. macOS: brew install tesseract | "
                         "Windows: install from UB Mannheim | Linux: apt install tesseract-ocr")
    lines, order, confs = {}, [], []
    for i, txt in enumerate(d["text"]):
        if not txt.strip():
            continue
        key = (d["block_num"][i], d["par_num"][i], d["line_num"][i])
        if key not in lines:
            lines[key] = []
            order.append(key)
        x, y, w, h = (d[k][i] / scale for k in ("left", "top", "width", "height"))
        lines[key].append((txt, (x, y, x + w, y + h)))
        try:
            confs.append(float(d["conf"][i]))
        except (TypeError, ValueError):
            pass
    avg = sum(confs) / len(confs) if confs else 0
    return [lines[k] for k in order], avg


def _font(size):
    from PIL import ImageFont
    for name in ("DejaVuSans.ttf", "Arial.ttf", "arial.ttf", "Helvetica.ttc",
                 "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "C:/Windows/Fonts/arial.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def _bg_color(img, box):
    x0, y0, x1, y1 = [int(v) for v in box]
    px = []
    for x in range(max(0, x0 - 3), min(img.width, x1 + 3), max(1, (x1 - x0) // 10 or 1)):
        for y in (max(0, y0 - 3), min(img.height - 1, y1 + 2)):
            px.append(img.getpixel((x, y)))
    if not px:
        return (255, 255, 255)
    px = [p if isinstance(p, tuple) else (p, p, p) for p in px]
    return tuple(sorted(c[i] for c in px)[len(px) // 2] for i in range(3))


def _blur_faces(img):
    try:
        import cv2
        import numpy as np
    except ImportError:
        return 0
    path = getattr(getattr(cv2, "data", None), "haarcascades", "") + "haarcascade_frontalface_default.xml"
    if not Path(path).exists():
        return 0
    arr = np.array(img)
    gray = cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY)
    faces = cv2.CascadeClassifier(path).detectMultiScale(gray, 1.1, 5, minSize=(40, 40))
    for (x, y, w, h) in faces:
        roi = arr[y:y + h, x:x + w]
        small = cv2.resize(roi, (max(1, w // 16), max(1, h // 16)), interpolation=cv2.INTER_LINEAR)
        arr[y:y + h, x:x + w] = cv2.resize(small, (w, h), interpolation=cv2.INTER_NEAREST)
    if len(faces):
        from PIL import Image
        img.paste(Image.fromarray(arr))
    return len(faces)


def redact_image(img, s, fake_mode=False, ocr_key=None):
    """Return (redacted PIL image, scrubbed OCR text, info dict)."""
    from PIL import Image, ImageDraw
    img = img.convert("RGB")
    clean = Image.new("RGB", img.size)          # drops EXIF / GPS / all metadata
    clean.paste(img)
    if ocr_key is not None and ocr_key in _OCR_CACHE:
        lines, conf = _OCR_CACHE[ocr_key]
    else:
        lines, conf = _ocr(clean)
        if ocr_key is not None:
            _OCR_CACHE[ocr_key] = (lines, conf)
    text = "\n".join(" ".join(w for w, _ in ln) for ln in lines)
    scrubbed = s.scrub_text(text)
    reds = find_redactions(s, lines, fake_mode)
    draw = ImageDraw.Draw(clean)
    for r in reds:
        x0, y0, x1, y1 = r["box"]
        x0, y0, x1, y1 = x0 - 2, y0 - 2, x1 + 2, y1 + 2
        h = max(8, y1 - y0)
        if r["is_fake"]:
            bg = _bg_color(img, r["box"])
            draw.rectangle([x0, y0, x1, y1], fill=bg)
            ink = (20, 20, 20) if (0.299 * bg[0] + 0.587 * bg[1] + 0.114 * bg[2]) > 128 else (245, 245, 245)
            draw.text((x0 + 1, y0 + h * 0.05), r["label"], fill=ink, font=_font(int(h * 0.8)))
        else:
            draw.rectangle([x0, y0, x1, y1], fill=(0, 0, 0))
            size = int(min(h * 0.7, max(8, (x1 - x0) / max(1, len(r["label"])) * 1.7)))
            draw.text((x0 + 2, y0 + (h - size) / 2), r["label"], fill=(255, 255, 255), font=_font(size))
    faces = _blur_faces(clean)
    info = {"ocr_confidence": round(conf, 1), "boxes_redacted": len(reds), "faces_blurred": faces}
    return clean, scrubbed, info


# --------------------------------------------------------------------------- file types
class MediaResult:
    """Wraps a non-text result so pii_scrub.save() / previews can handle it."""
    def __init__(self, kind, obj, text, info):
        self.kind, self.obj, self.text, self.info = kind, obj, text, info

    def save(self, out):
        if self.kind == "image":
            fmt = {".jpg": "JPEG", ".jpeg": "JPEG", ".tif": "TIFF", ".tiff": "TIFF", ".bmp": "BMP",
                   ".webp": "WEBP", ".gif": "GIF"}.get(Path(out).suffix.lower(), "PNG")
            self.obj.save(out, fmt, **({"quality": 92} if fmt == "JPEG" else {}))
        elif self.kind == "pdf":
            self.obj.save(str(out), garbage=4, deflate=True, clean=True)
        elif self.kind in ("pptx",):
            self.obj.save(str(out))
        elif self.kind == "eml":
            Path(out).write_bytes(self.obj.as_bytes())


def process_image(path: Path, s):
    from PIL import Image
    with Image.open(path) as im:
        im.load()
        img = im.copy()
    red, text, info = redact_image(img, s, s.fake_mode, ocr_key=str(path))
    info["note"] = "Image is one-way: keep the original locally; pixels cannot be restored."
    if info["ocr_confidence"] and info["ocr_confidence"] < 60:
        info["warning"] = "Low OCR confidence: check the redacted image by eye before uploading."
    return MediaResult("image", red, text, info)


def process_pdf(path: Path, s):
    try:
        import pymupdf
    except ImportError:
        try:
            import fitz as pymupdf
        except ImportError:
            raise SystemExit("PDFs need PyMuPDF: pip install pymupdf")
    from PIL import Image
    doc = pymupdf.open(str(path))
    texts, info = [], {"pages": len(doc), "text_pages": 0, "scanned_pages": 0, "boxes_redacted": 0}
    scanned = []
    for pno, page in enumerate(doc):
        words = page.get_text("words")
        if len(words) < 5 and page.get_images():
            scanned.append(pno)
            continue
        info["text_pages"] += 1
        groups = {}
        for x0, y0, x1, y1, w, b, l, _ in words:
            groups.setdefault((b, l), []).append((w, (x0, y0, x1, y1)))
        lines = list(groups.values())
        page_text = "\n".join(" ".join(w for w, _ in ln) for ln in lines)
        texts.append(s.scrub_text(page_text))
        todo = []
        for r in find_redactions(s, lines, s.fake_mode):
            rect = pymupdf.Rect(r["box"])
            core = pymupdf.Rect(rect.x0 + 0.5, rect.y0 + rect.height * 0.2, rect.x1 - 0.5, rect.y1 - rect.height * 0.2)
            page.add_redact_annot(core, fill=False)            # remove the underlying text only
            todo.append((rect, r))
            info["boxes_redacted"] += 1
        page.apply_redactions(images=0, graphics=0)
        for rect, r in todo:                                     # then paint our own box + text
            rect = pymupdf.Rect(rect.x0, rect.y0, rect.x1 - 2.2, rect.y1)   # stay clear of the next glyph
            fs = max(4, rect.height * 0.72)
            if r["is_fake"]:
                tw = pymupdf.get_text_length(r["label"], fontsize=fs)
                if tw > rect.width:
                    fs = max(4, fs * rect.width / tw)
                page.insert_text((rect.x0, rect.y1 - rect.height * 0.22), r["label"], fontsize=fs, color=(0, 0, 0))
            else:
                w = pymupdf.get_text_length(r["label"], fontsize=fs * 0.8)
                box = pymupdf.Rect(rect.x0, rect.y0, max(rect.x1, rect.x0 + w + 4), rect.y1)
                fs = fs if box.x1 == rect.x1 else max(4, fs * (rect.width - 4) / max(1, w))
                box = pymupdf.Rect(rect.x0, rect.y0, rect.x1, rect.y1)
                page.draw_rect(box, color=None, fill=(0, 0, 0))
                page.insert_text((box.x0 + 2, box.y1 - rect.height * 0.25), r["label"], fontsize=fs * 0.8, color=(1, 1, 1))
    for pno in scanned:                       # OCR + redact scanned pages as images
        info["scanned_pages"] += 1
        page = doc[pno]
        pix = page.get_pixmap(dpi=200)
        img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        red, text, i2 = redact_image(img, s, s.fake_mode, ocr_key=f"{path}#{pno}")
        texts.append(text)
        info["boxes_redacted"] += i2["boxes_redacted"]
        rect = page.rect
        import io as _io
        buf = _io.BytesIO()
        red.save(buf, "PNG")
        page.add_redact_annot(rect, fill=(1, 1, 1))
        page.apply_redactions(images=2)       # remove the original scan
        page.insert_image(rect, stream=buf.getvalue())
    doc.set_metadata({})
    try:
        doc.del_xml_metadata()
    except Exception:
        pass
    info["note"] = "PDF is one-way: redacted text is removed from the file. Keep the original locally."
    return MediaResult("pdf", doc, "\n\f\n".join(texts), info)


def _pptx_paragraphs(prs):
    for slide in prs.slides:
        shapes = list(slide.shapes)
        if slide.has_notes_slide:
            shapes += list(slide.notes_slide.shapes)
        while shapes:
            sh = shapes.pop(0)
            if getattr(sh, "shape_type", None) == 6:          # group
                shapes.extend(sh.shapes)
            if getattr(sh, "has_text_frame", False) and sh.has_text_frame:
                yield from sh.text_frame.paragraphs
            if getattr(sh, "has_table", False) and sh.has_table:
                for row in sh.table.rows:
                    for c in row.cells:
                        yield from c.text_frame.paragraphs


def process_pptx(path: Path, s):
    try:
        from pptx import Presentation
    except ImportError:
        raise SystemExit("PowerPoint needs: pip install python-pptx")
    prs = Presentation(str(path))
    texts = []
    for p in _pptx_paragraphs(prs):
        t = "".join(r.text for r in p.runs)
        new = s.scrub_text(t)
        texts.append(new)
        if new != t and p.runs:
            p.runs[0].text = new
            for r in p.runs[1:]:
                r.text = ""
    return MediaResult("pptx", prs, "\n".join(x for x in texts if x), {})


def restore_pptx(path: Path, fill, out):
    from pptx import Presentation
    prs = Presentation(str(path))
    for p in _pptx_paragraphs(prs):
        t = "".join(r.text for r in p.runs)
        new = fill(t)
        if new != t and p.runs:
            p.runs[0].text = new
            for r in p.runs[1:]:
                r.text = ""
    prs.save(str(out))


def process_eml(path: Path, s):
    msg = email.message_from_bytes(path.read_bytes(), policy=email.policy.default)
    texts, removed = [], []
    for h in ("From", "To", "Cc", "Bcc", "Reply-To", "Subject"):
        if msg[h]:
            v = s.scrub_text(str(msg[h]))
            del msg[h]
            msg[h] = v
            texts.append(f"{h}: {v}")
    for part in list(msg.walk()):
        if part.is_multipart():
            continue
        if part.get_content_disposition() == "attachment" or part.get_content_maintype() not in ("text",):
            removed.append(part.get_filename() or part.get_content_type())
            part.set_content(f"[attachment removed by pii-privacy-guard: {part.get_filename() or 'unnamed'}. "
                             "Save it and scrub it separately.]")
            continue
        body = part.get_content()
        new = s.scrub_text(body)
        part.set_content(new, subtype=part.get_content_subtype())
        texts.append(new)
    return MediaResult("eml", msg, "\n\n".join(texts), {"attachments_removed": removed})


def process_media(path: Path, s):
    ext = path.suffix.lower()
    if ext in IMAGE_EXT:
        return process_image(path, s)
    if ext == ".pdf":
        return process_pdf(path, s)
    if ext == ".pptx":
        return process_pptx(path, s)
    if ext == ".eml":
        return process_eml(path, s)
    return None
