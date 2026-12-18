"""Ingestion: one loader per kind of file. Each returns a Doc with its text, its layout elements and flags
that say how it was read and what went wrong (scanned, protected, damaged, unreadable, tracked changes).

A loader never raises: a file that cannot be read becomes a Doc flagged unreadable, so the assistant can
say "that document cannot be read" instead of guessing or crashing (Motor Claims Manual 2.8).
"""
import csv
import datetime as dt
import io
import os
import re
import zipfile
from dataclasses import dataclass, field
from xml.etree import ElementTree as ET

import numpy as np

import config
import llm
import ocr

FOOTER = re.compile(r"Fictional\s*document\s*created\s*for\s*the\s*RAGnar.k\s*hackathon\.?\s*LaneSure\s*General\s*Insurance\s*is\s*not\s*a\s*real\s*company\.?", re.I)
MONTHS = {m: i for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august",
                                      "september", "october", "november", "december"], 1)}
DATE_RE = re.compile(r"(\d{1,2})\s*(January|February|March|April|May|June|July|August|September|October|November|December)\s*,?\s*(\d{4})", re.I)


def parse_date(text):
    """First date in the text ('1 December 2026', '1December2026', '11/12/2026', '2026-12-11'), or None."""
    if not text:
        return None
    m = DATE_RE.search(text)
    if m:
        try:
            return dt.date(int(m.group(3)), MONTHS[m.group(2).lower()], int(m.group(1)))
        except ValueError:
            return None
    m = re.search(r"\b(\d{4})-(\d{2})-(\d{2})\b", text)
    if m:
        try:
            return dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            return None
    m = re.search(r"\b(\d{1,2})/(\d{1,2})/(\d{2,4})\b", text)  # Indian order: day/month/year
    if m:
        y = int(m.group(3))
        try:
            return dt.date(y + 2000 if y < 100 else y, int(m.group(2)), int(m.group(1)))
        except ValueError:
            return None
    return None


def all_dates(text):
    out = []
    for m in DATE_RE.finditer(text or ""):
        try:
            out.append(dt.date(int(m.group(3)), MONTHS[m.group(2).lower()], int(m.group(1))))
        except ValueError:
            pass
    return out


def fmt_date(d):
    return f"{d.day} {d.strftime('%B %Y')}" if d else ""


@dataclass
class Doc:
    rel: str                     # path under documents/
    file: str                    # base name, used in citations
    modality: str                # text_pdf, scan_pdf, image, audio, docx, xlsx, csv, markdown
    text: str = ""
    elements: list = field(default_factory=list)   # PDFs: ("line", page, x, text) and ("table", page, rows) in reading order
    sheets: list = field(default_factory=list)     # Excel: {"name", "state", "rows", "formulas"}
    rows: list = field(default_factory=list)       # CSV: dicts
    paragraphs: list = field(default_factory=list)  # Word: paragraphs as issued (tracked changes not applied)
    flags: dict = field(default_factory=dict)
    notes: list = field(default_factory=list)      # how the file was read, for citations and the answer


def clean(text):
    return FOOTER.sub("", text or "").strip()


# ---------------------------------------------------------------- PDF

def _pdf_elements(page, pno):
    import pymupdf
    els = []
    try:
        tabs = page.find_tables().tables
    except Exception:
        tabs = []
    rects = []
    for t in tabs:
        rows = [[(c or "").replace("\n", " ").strip() for c in r] for r in t.extract()]
        rows = [r for r in rows if any(r)]
        if len(rows) >= 2:
            rects.append(pymupdf.Rect(t.bbox))
            els.append((pno, t.bbox[1], 0.0, "table", rows))
    raw = []
    for block in page.get_text("dict").get("blocks", []):
        if block.get("type") != 0:
            continue
        for line in block.get("lines", []):
            text = "".join(s["text"] for s in line["spans"]).strip()
            if not text:
                continue
            x0, y0, x1, y1 = line["bbox"]
            cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
            if any(r.x0 <= cx <= r.x1 and r.y0 <= cy <= r.y1 for r in rects):
                continue
            raw.append([y0, x0, text, y1])
    raw.sort(key=lambda r: (round(r[0]), r[1]))
    merged = []
    for y0, x0, text, y1 in raw:  # a clause number and its first line sit on one baseline: join them
        if merged and abs(merged[-1][0] - y0) <= 3 and x0 > merged[-1][1]:
            merged[-1][2] += " " + text
        else:
            merged.append([y0, x0, text])
    for y0, x0, text in merged:
        els.append((pno, y0, x0, "line", text))
    els.sort(key=lambda e: (e[0], e[1]))
    return els


def load_pdf(path, rel, passwords=()):
    import pymupdf
    doc = Doc(rel=rel, file=os.path.basename(rel), modality="text_pdf")
    file_hash = ocr.sha(path)
    try:
        pdf = pymupdf.open(path)
    except Exception as e:
        doc.flags.update(damaged=True, unreadable=True)
        doc.notes.append(f"The file is damaged and could not be opened ({type(e).__name__}).")
        return doc
    if pdf.needs_pass:
        doc.flags["protected"] = True
        opened = False
        for pw in passwords:
            try:
                if pdf.authenticate(pw):
                    opened = True
                    break
            except Exception:
                pass
        if not opened:
            doc.flags["unreadable"] = True
            doc.notes.append("The file is password-protected and no password in the data room opens it.")
            return doc
        doc.notes.append("Password-protected file, opened with the password issued by the IT service desk; restricted.")
    pages, scanned = [], False
    try:
        for pno, page in enumerate(pdf, 1):
            layer = page.get_text().strip()
            area = abs(page.rect.width * page.rect.height) or 1.0
            images = []
            for info in page.get_image_info():
                x0, y0, x1, y1 = info["bbox"]
                images.append(((x1 - x0) * (y1 - y0) / area, info["bbox"]))
            full_page = [i for i in images if i[0] > 0.5]
            if full_page or (not layer and images):
                # A scanned page. Read the pixels: the scan is the document, a text layer is only someone's OCR of it.
                scanned = True
                pix = page.get_pixmap(dpi=200)
                img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)[:, :, :3].copy()
                r = ocr.read(img, file_hash, f"p{pno}")
                text = clean(r["text"])
                doc.notes.append(f"Page {pno} is a scan, read by {r['engine']} (legibility {r['legibility']:.2f}).")
                if r["unreadable"]:
                    doc.flags["unreadable"] = True
                    doc.flags["partial_text"] = text
                    doc.notes.append(f"Page {pno} is illegible: only a fragment could be read.")
                if layer:
                    a, b = ocr.digits(clean(layer)), ocr.digits(text)
                    if a != b:
                        doc.flags["text_layer_mismatch"] = {"text_layer_only": sorted(a - b), "scan_only": sorted(b - a)}
                        doc.notes.append("The embedded text layer disagrees with the scanned image "
                                         f"(text layer: {sorted(a - b)}, scan: {sorted(b - a)}). The scan is followed.")
                pages.append(text)
                for i, line in enumerate(text.splitlines()):
                    if line.strip():
                        doc.elements.append((pno, float(i), 0.0, "line", line.strip()))
            else:
                els = _pdf_elements(page, pno)
                text_parts = [layer]
                for k, (share, bbox) in enumerate(i for i in images if 0.02 < i[0] <= 0.5):
                    # An image inside a text page, such as a table pasted in as a picture.
                    pix = page.get_pixmap(dpi=200, clip=pymupdf.Rect(bbox))
                    img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)[:, :, :3].copy()
                    r = ocr.read(img, file_hash, f"p{pno}i{k + 1}")
                    if r["text"].strip():
                        doc.flags["has_image_text"] = True
                        doc.notes.append(f"Page {pno} holds an image with text, read by {r['engine']}.")
                        text_parts.append(f"[Text read from an image on page {pno}]\n{r['text']}")
                        els.append((pno, bbox[1], 0.0, "image", r["text"]))
                els.sort(key=lambda e: (e[0], e[1]))
                doc.elements.extend(els)
                pages.append(clean("\n".join(text_parts)))
    except Exception as e:
        doc.flags.update(damaged=True)
        doc.notes.append(f"Reading stopped early: {type(e).__name__}.")
    doc.text = "\n\n".join(pages)
    doc.flags["pages"] = len(pages)
    if scanned:
        doc.modality = "scan_pdf"
    if not doc.text.strip():
        doc.flags["unreadable"] = True
    return doc


# ---------------------------------------------------------------- images and audio

def load_image(path, rel):
    from PIL import Image
    doc = Doc(rel=rel, file=os.path.basename(rel), modality="image")
    try:
        img = np.array(Image.open(path).convert("RGB"))
        r = ocr.read(img, ocr.sha(path), "img")
        doc.text = clean(r["text"])
        doc.flags["local_text"] = r.get("local_text", "")
        doc.notes.append(f"An image, read by {r['engine']} (legibility {r['legibility']:.2f}).")
        if r["unreadable"] or not doc.text:
            doc.flags["unreadable"] = True
    except Exception as e:
        doc.flags["unreadable"] = True
        doc.notes.append(f"The image could not be read ({type(e).__name__}).")
    return doc


def load_audio(path, rel):
    doc = Doc(rel=rel, file=os.path.basename(rel), modality="audio")
    try:
        text = llm.transcribe(open(path, "rb").read(), os.path.basename(path))
    except Exception:
        text = None
    if text:
        doc.text = text
        doc.notes.append("A recording, transcribed with Whisper.")
    else:
        doc.flags.update(unreadable=True, untranscribed=True)
        doc.notes.append("A recording that could not be transcribed (no speech-to-text service was available).")
    return doc


# ---------------------------------------------------------------- Word

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def load_docx(path, rel):
    """Read the Word XML directly. A tracked change is a proposal (Manual 2.4), so the issued text keeps
    what a tracked deletion removed and drops what a tracked insertion added."""
    doc = Doc(rel=rel, file=os.path.basename(rel), modality="docx")
    try:
        xml = zipfile.ZipFile(path).read("word/document.xml")
        root = ET.fromstring(xml)
    except Exception as e:
        doc.flags["unreadable"] = True
        doc.notes.append(f"The Word file could not be opened ({type(e).__name__}).")
        return doc
    changes = []
    for p in root.iter(W + "p"):
        issued, proposed, local = [], [], []

        def walk(node, state):
            for child in node:
                tag = child.tag
                if tag == W + "ins":
                    walk(child, "ins")
                elif tag == W + "del":
                    walk(child, "del")
                elif tag == W + "t":
                    t = child.text or ""
                    if state == "ins":
                        proposed.append(t)
                        local.append(("inserted", t, node))
                    else:
                        issued.append(t)
                        proposed.append(t)
                elif tag == W + "delText":
                    t = child.text or ""
                    issued.append(t)
                    local.append(("deleted", t, node))
                elif tag == W + "tab":
                    issued.append(" ")
                    proposed.append(" ")
                else:
                    walk(child, state)

        walk(p, "normal")
        text = "".join(issued).strip()
        if text:
            doc.paragraphs.append(text)
        if local:
            changes.append({"issued": text, "proposed": "".join(proposed).strip(),
                            "deleted": " ".join(t for k, t, _ in local if k == "deleted"),
                            "inserted": " ".join(t for k, t, _ in local if k == "inserted")})
    meta = re.findall(r'w:(?:ins|del) [^>]*w:author="([^"]*)"[^>]*w:date="([^"]*)"', xml.decode("utf-8", "ignore"))
    if changes:
        doc.flags["tracked_changes"] = changes
        who = f" by {meta[0][0]} on {meta[0][1][:10]}" if meta else ""
        doc.notes.append(f"Has {len(changes)} tracked change(s){who} that are not accepted: read as issued, without them.")
    doc.text = clean("\n".join(doc.paragraphs))
    return doc


# ---------------------------------------------------------------- Excel

def _eval_formula(formula, sheet_name, cell_of, depth=0):
    """A small evaluator for the arithmetic a rate card uses: cell references (also to other, hidden sheets),
    + - * /, ROUND, SUM, MIN, MAX. Returns a number or None."""
    if depth > 20:
        return None
    expr = formula.lstrip("=")

    def ref(m):
        sheet = (m.group(1) or m.group(2) or sheet_name).strip("'")
        cell = m.group(3).replace("$", "")
        v = cell_of(sheet, cell)
        if isinstance(v, str) and v.startswith("="):
            v = _eval_formula(v, sheet, cell_of, depth + 1)
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            raise ValueError("non-numeric cell")
        return repr(float(v))

    try:
        expr = re.sub(r"(?:(?:'([^']+)'|([A-Za-z_]\w*))!)?(\$?[A-Z]{1,2}\$?\d+)(?![\w(])", ref, expr)
        expr = re.sub(r"\bROUND\b", "round", expr, flags=re.I)
        expr = re.sub(r"\bSUM\b", "_sum", expr, flags=re.I)
        expr = re.sub(r"\bMIN\b", "min", expr, flags=re.I)
        expr = re.sub(r"\bMAX\b", "max", expr, flags=re.I)
        if not re.fullmatch(r"[\d\s.+\-*/(),a-z_]*", expr):
            return None
        val = eval(expr, {"__builtins__": {}}, {"round": lambda x, n=0: float(int(x * 10 ** n + (0.5 if x >= 0 else -0.5))) / 10 ** n,
                                                "_sum": lambda *a: sum(a), "min": min, "max": max})
        return int(val) if float(val).is_integer() else val
    except Exception:
        return None


def load_xlsx(path, rel):
    import openpyxl
    doc = Doc(rel=rel, file=os.path.basename(rel), modality="xlsx")
    try:
        wf = openpyxl.load_workbook(path, data_only=False)
        wv = openpyxl.load_workbook(path, data_only=True)
    except Exception as e:
        doc.flags["unreadable"] = True
        doc.notes.append(f"The workbook could not be opened ({type(e).__name__}).")
        return doc

    def cell_of(sheet, cell):
        try:
            return wf[sheet][cell].value
        except Exception:
            return None

    computed = 0
    for ws in wf.worksheets:
        vs = wv[ws.title]
        rows, formulas = [], {}
        for r_idx, row in enumerate(ws.iter_rows(), 1):
            out = []
            for c in row:
                v = c.value
                if isinstance(v, str) and v.startswith("="):
                    cached = vs[c.coordinate].value
                    if cached is None:  # saved without its values: work the formula out
                        cached = _eval_formula(v, ws.title, cell_of)
                        computed += 1
                    formulas[c.coordinate] = v
                    v = cached
                out.append(v)
            if any(x is not None for x in out):
                rows.append(out)
        doc.sheets.append({"name": ws.title, "state": ws.sheet_state, "rows": rows, "formulas": formulas})
    hidden = [s["name"] for s in doc.sheets if s["state"] != "visible"]
    if hidden:
        doc.flags["hidden_sheets"] = hidden
        doc.notes.append(f"Hidden sheets read: {', '.join(hidden)}.")
    if computed:
        doc.flags["formulas_computed"] = computed
        doc.notes.append(f"{computed} formula cells had no saved value and were calculated from their formulas.")
    parts = []
    for s in doc.sheets:
        parts.append(f"Sheet {s['name']}" + ("" if s["state"] == "visible" else f" ({s['state']})"))
        parts += [" | ".join("" if v is None else str(v) for v in r) for r in s["rows"]]
    doc.text = clean("\n".join(parts))
    return doc


# ---------------------------------------------------------------- CSV, Markdown

def read_text(path):
    raw = open(path, "rb").read()
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return raw.decode(enc), enc
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace"), "utf-8 (lossy)"


def load_csv(path, rel):
    doc = Doc(rel=rel, file=os.path.basename(rel), modality="csv")
    text, enc = read_text(path)
    if not enc.startswith("utf-8"):
        doc.notes.append(f"Not UTF-8: decoded as {enc}.")
    try:
        dialect = csv.Sniffer().sniff(text[:2000], delimiters=",;\t|")
    except Exception:
        dialect = csv.excel
    try:
        doc.rows = [dict(r) for r in csv.DictReader(io.StringIO(text), dialect=dialect)]
    except Exception:
        doc.rows = []
    doc.text = clean(text)
    return doc


def load_markdown(path, rel):
    doc = Doc(rel=rel, file=os.path.basename(rel), modality="markdown")
    text, _ = read_text(path)
    doc.text = clean(text)
    return doc


# ---------------------------------------------------------------- the whole folder

PASSWORD_RE = re.compile(r"[Pp]assword[^\n.:]{0,80}:\s*([^\s\"';,]+)")


def find_passwords(docs):
    """Passwords written down in the data room itself (an IT ticket, a memo). Used only to open LaneSure's own files."""
    out = []
    for d in docs:
        for m in PASSWORD_RE.finditer(d.text):
            pw = m.group(1).strip(".\u201c\u201d\u2018\u2019\"'")
            if pw and pw not in out:
                out.append(pw)
    return out


def load_all(docs_dir=None):
    docs_dir = docs_dir or config.DOCS_DIR
    docs, pdfs = [], []
    for base, _, files in sorted(os.walk(docs_dir)):
        for name in sorted(files):
            if name.startswith("."):
                continue
            path = os.path.join(base, name)
            rel = os.path.relpath(path, docs_dir).replace(os.sep, "/")
            ext = name.lower().rsplit(".", 1)[-1] if "." in name else ""
            try:
                if ext == "pdf":
                    pdfs.append((path, rel))
                elif ext in ("png", "jpg", "jpeg", "tif", "tiff", "bmp", "webp"):
                    docs.append(load_image(path, rel))
                elif ext in ("wav", "mp3", "m4a", "ogg", "flac"):
                    docs.append(load_audio(path, rel))
                elif ext == "docx":
                    docs.append(load_docx(path, rel))
                elif ext in ("xlsx", "xlsm"):
                    docs.append(load_xlsx(path, rel))
                elif ext == "csv":
                    docs.append(load_csv(path, rel))
                elif ext in ("md", "txt"):
                    docs.append(load_markdown(path, rel))
                else:
                    docs.append(Doc(rel=rel, file=name, modality="other", flags={"unreadable": True},
                                    notes=["A file type the assistant does not read."]))
            except Exception as e:  # nothing in the data room may stop the service
                docs.append(Doc(rel=rel, file=name, modality="other", flags={"unreadable": True},
                                notes=[f"Could not be read ({type(e).__name__}: {str(e)[:80]})."]))
    passwords = find_passwords(docs)
    for path, rel in pdfs:
        try:
            docs.append(load_pdf(path, rel, passwords))
        except Exception as e:
            docs.append(Doc(rel=rel, file=os.path.basename(rel), modality="text_pdf", flags={"unreadable": True},
                            notes=[f"Could not be read ({type(e).__name__}: {str(e)[:80]})."]))
    docs.sort(key=lambda d: d.rel)
    return docs
