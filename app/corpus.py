"""Chunking and metadata. Every document is classified from its own text, then cut into the units a claims
desk cites: a clause, a manual section, an endorsement row, a circular paragraph, a bulletin line, a sheet.

Each chunk carries what decides whether it may be used as a rule:
  doc_type, authority, issuer, status (+ a plain-words note), wording version, effective dates,
  restricted audience, the claim numbers it belongs to, and how the file was read.
"""
import datetime as dt
import re
from dataclasses import dataclass, field

import config
from ingest import Doc, all_dates, clean, fmt_date, parse_date

CLAIM_RE = re.compile(r"CL[-\s]*(\d{2})[-\s]*(\d{7})(?!\d)")  # no word boundary: OCR text runs words together ("claimCL-26-...")
GARAGE_RE = re.compile(r"\bG-\d{3}\b")
POLICY_RE = re.compile(r"LS-PC-\d{2}-\d{6}")
CIRC_RE = re.compile(r"LS[/-]CL[/-](\d{4})[/-](\d{1,3})")

# How much a kind of document counts when two disagree (Motor Claims Manual, section 2).
AUTHORITY = {"wording": 100, "addon_wording": 100, "rate_addendum": 95, "circular": 90, "grievance_policy": 85,
             "manual": 80, "sop": 78, "guideline": 70, "labour_rate_card": 70, "garage_register": 70,
             "rate_table": 60, "regional_memo": 60, "bulletin": 55, "claim_file": 45, "siu": 45,
             "faq": 20, "brochure": 20, "transcript": 15, "email": 15, "it_export": 10, "notice": 5, "other": 5}

TYPE_LABEL = {"wording": "policy wording (the contract; prevails over everything else)",
              "addon_wording": "add-on covers wording (part of the contract)",
              "rate_addendum": "rate card addendum (applies only to the policies it names)",
              "circular": "circular from the Head of Claims", "grievance_policy": "grievance redressal policy",
              "manual": "Motor Claims Manual (internal; the wording prevails over it)",
              "sop": "claims desk SOP (internal; the wording prevails over it)",
              "guideline": "surveyor guidelines", "labour_rate_card": "labour rate card",
              "garage_register": "network garage register", "rate_table": "rate tables workbook (a summary of the wordings)",
              "regional_memo": "regional memo (applies only in its own region)",
              "bulletin": "weekly desk bulletin (reports changes; the record of garage suspension dates)",
              "claim_file": "document on a claim file (evidence, not a rule)", "siu": "SIU case summary (Claims Managers only)",
              "faq": "customer FAQ page (simplified; the wording prevails)", "brochure": "marketing brochure (simplified; the wording prevails)",
              "transcript": "sample helpline transcripts (training examples, not rules)", "email": "approval emails (records, not rules)",
              "it_export": "IT service desk export (not a claims rule)", "notice": "office notice (not a claims rule)", "other": "other"}


@dataclass
class Chunk:
    id: int
    file: str
    rel: str
    locator: str
    text: str
    doc_type: str
    title: str = ""
    key: str = ""               # F1, 7.3, E-07, Schedule A, paragraph 2 ...
    heading: str = ""
    authority: int = 5
    issuer: str = "LaneSure"
    status: str = "in_force"    # in_force, or no_effect (draft, proposed, withdrawn, superseded, lapsed, other insurer, unreadable)
    status_note: str = ""
    version: str = ""
    effective_from: dt.date = None
    effective_to: dt.date = None
    restricted: bool = False
    claim_nos: tuple = ()
    modality: str = ""
    read_note: str = ""
    refs: tuple = ()
    extra: dict = field(default_factory=dict)

    @property
    def source(self):
        return f"{self.file}, {self.locator}" if self.locator else self.file


@dataclass
class DocInfo:
    doc: Doc
    doc_type: str = "other"
    title: str = ""
    issuer: str = "LaneSure"
    status: str = "in_force"
    status_note: str = ""
    version: str = ""
    number: str = ""
    date: dt.date = None
    effective_from: dt.date = None
    restricted: bool = False
    claim_nos: tuple = ()
    garage_ids: tuple = ()


def squash(text):
    return re.sub(r"\s+", "", text or "").lower()


def find_claims(text):
    return tuple(dict.fromkeys(f"CL-{a}-{b}" for a, b in CLAIM_RE.findall((text or "").replace("\n", " "))))


def classify(doc):
    """Decide what a document is from what it says, not from where it sits."""
    info = DocInfo(doc=doc)
    text = doc.text or doc.flags.get("partial_text", "")
    head = text[:900]
    sq = squash(head)
    name = doc.file.lower()
    info.claim_nos = find_claims(text + " " + doc.file)
    info.garage_ids = tuple(dict.fromkeys(GARAGE_RE.findall(text[:400] + " " + doc.file)))

    insurers = re.findall(r"([A-Z][A-Za-z]+)\s+(?:General|Health|Life)\s+Insurance\s+(?:Limited|Ltd|Company)", head)
    others = [i for i in insurers if i.lower() != "lanesure"]
    if others and (not insurers or insurers[0].lower() != "lanesure"):
        info.issuer = others[0]

    def kind(t, title=""):
        info.doc_type = t
        info.title = title or info.title

    m = re.search(r"Version\s*(\d+)", head)
    top = sq[:230]
    if "motorclaimsmanual" in sq[:60]:
        kind("manual", "Motor Claims Manual 2026")
    elif doc.modality == "csv":
        cols = " ".join((doc.rows[0].keys() if doc.rows else [])).lower()
        if "claim_no" in cols and ("subject" in cols or "body" in cols):
            kind("email", "Approval emails")
        elif "ticket" in cols:
            kind("it_export", "IT service desk export")
        else:
            kind("other", doc.file)
    elif "ratecardaddendum" in top:
        kind("rate_addendum", "Rate Card Addendum")
    elif "policywording" in top and ("privatecar" in top or "ls-pc-w" in top):
        kind("wording", "Private Car Package Policy wording")
        v = re.search(r"LS-PC-W\s*V?\s*(\d+)", head) or re.search(r"Version\s*(\d+)", head)
        info.version = f"v{v.group(1)}" if v else ""
        e = re.search(r"Effective\s*(?:date:?)?\s*(\d{1,2}\s*[A-Za-z]+\s*\d{4})", head)
        info.effective_from = parse_date(e.group(1)) if e else None
        info.title = f"Policy wording version {info.version[1:]}" if info.version else info.title
    elif "add-onwording" in top or "add-oncovers" in top:
        kind("addon_wording", "Add-on covers wording")
    elif "standardoperatingprocedure" in sq:
        kind("sop", "Claims Desk SOP")
        info.version = m.group(0) if m else ""
    elif re.search(r"circularls/cl/\d{4}/\d+", sq[:300]) and "subject:" in sq and "weeklybulletin" not in top:
        kind("circular")
        c = CIRC_RE.search(head)
        info.number = f"LS/CL/{c.group(1)}/{int(c.group(2)):02d}" if c else ""
        info.title = f"Circular {info.number}"
    elif "weeklybulletin" in sq:
        kind("bulletin", "Weekly desk bulletin")
    elif re.search(r"\bmemo\b", head, re.I) and "region" in sq:
        kind("regional_memo")
        n = re.search(r"Memo\s+([A-Z]{2}-\d[\w/-]*)", head)
        info.number = n.group(1) if n else ""
        info.title = f"Regional memo {info.number}".strip()
    elif "frequentlyaskedquestions" in sq:
        kind("faq", "Customer FAQ page")
    elif "brochure" in sq:
        kind("brochure", "Product brochure")
    elif "surveyorguidelines" in sq:
        kind("guideline", "Surveyor Guidelines")
    elif "grievanceredressalpolicy" in sq:
        kind("grievance_policy", "Grievance Redressal Policy")
    elif "siu" in sq[:300] or "specialinvestigation" in sq or "siu" in name:
        kind("siu", "SIU case summaries")
    elif "helplinecalltranscripts" in sq or ("transcript" in name and doc.modality == "markdown"):
        kind("transcript", "Helpline call transcripts (samples)")
    elif doc.modality == "xlsx":
        names = " ".join(s["name"].lower() for s in doc.sheets)
        if "multiplier" in names or "labour" in name:
            kind("labour_rate_card", "Labour Rate Card")
        elif "garage_id" in squash(doc.text[:300]) or "network" in names:
            kind("garage_register", "Network garage register")
        else:
            kind("rate_table", "Rate tables")
    elif "facilitiesnotice" in sq:
        kind("notice", "Facilities notice")
    elif doc.modality == "audio" or info.claim_nos:
        kind("claim_file")
    else:
        kind("other", doc.file)

    if doc.modality in ("audio",) or (info.claim_nos and info.doc_type in ("other",)):
        info.doc_type = "claim_file"
    if info.doc_type == "claim_file":
        what = ("surveyor's field note" if "fieldnote" in sq or "field_note" in name else
                "written authorisation letter" if "authoris" in sq or "authoris" in name else
                "fax" if sq.startswith("fax") or "fax" in name else
                "customer chat screenshot" if "chat" in sq[:80] or "chat" in name else
                "recorded helpline call" if doc.modality == "audio" else "claim-file document")
        info.title = what
    if not info.title:
        info.title = doc.file

    d = re.search(r"Date:\s*(\d{1,2}\s*[A-Za-z]+\s*\d{4})", head)
    info.date = parse_date(d.group(1)) if d else (parse_date(head) if info.doc_type in ("bulletin", "claim_file") else None)
    if info.doc_type == "bulletin":
        info.date = parse_date(doc.file) or info.date

    # Status: what may never be used as a rule (Manual 2.4, 2.5, 2.7, 2.8).
    if info.issuer != "LaneSure" and info.doc_type != "claim_file":
        info.status, info.status_note = "no_effect", (f"A document of another insurer ({info.issuer}). It is never a source of "
                                                      "LaneSure's rules (Motor Claims Manual 2.7).")
        info.doc_type = "other_insurer"
    elif "/_archive/" in "/" + doc.rel or doc.rel.startswith("_archive") or re.search(r"\bDRAFT\b", head) or "draft" in name:
        info.status = "no_effect"
        why = "marked DRAFT" if re.search(r"\bDRAFT\b", head) or "draft" in name else "held in the archive folder"
        info.status_note = f"This document is {why}: it has no effect on any claim (Motor Claims Manual 2.5)."
    elif doc.flags.get("tracked_changes") or "underreview" in sq:
        info.status = "no_effect"
        info.status_note = ("A revision under review with tracked changes that are not accepted. Tracked changes are "
                            "proposals with no effect; the issued version applies (Motor Claims Manual 2.4).")
    if doc.flags.get("unreadable"):
        info.status = "no_effect"
        info.status_note = " ".join(doc.notes) or "The document cannot be read."
    if doc.flags.get("protected") or info.doc_type == "siu":
        info.restricted = True
    return info


# ---------------------------------------------------------------- chunkers

class Builder:
    def __init__(self):
        self.chunks = []

    def add(self, info, locator, text, key="", heading="", **over):
        text = clean(text)
        if len(text) < 3:
            return None
        doc = info.doc
        c = Chunk(id=len(self.chunks), file=doc.file, rel=doc.rel, locator=locator, text=text, doc_type=info.doc_type,
                  title=info.title, key=key, heading=heading, authority=AUTHORITY.get(info.doc_type, 5), issuer=info.issuer,
                  status=info.status, status_note=info.status_note, version=info.version, effective_from=info.effective_from,
                  restricted=info.restricted, claim_nos=tuple(find_claims(text)) or info.claim_nos, modality=doc.modality,
                  read_note=" ".join(doc.notes))
        for k, v in over.items():
            setattr(c, k, v)
        self.chunks.append(c)
        return c


def table_text(rows):
    if not rows:
        return ""
    head = rows[0]
    out = []
    for r in rows[1:]:
        cells = [f"{h}: {v}" if h else v for h, v in zip(head, r) if v]
        out.append("; ".join(cells))
    return "\n".join(out)


CLAUSE_LETTER = re.compile(r"^([A-Z]{1,2}\d{1,2}[A-Z]?)(?:\s+(.*))?$")
CLAUSE_NUM = re.compile(r"^(\d{1,2})\.(\d{1,2})(?:\s+(.*))?$")
SECTION = re.compile(r"^(\d{1,2})\.\s+([A-Z][^.]{2,80})$")


def chunk_clauses(b, info):
    """Wordings, the add-on wording, the grievance policy, the guidelines: lettered clauses and schedules."""
    doc = info.doc
    lines = [e for e in doc.elements if e[3] == "line"]
    idx = [round(e[2]) for e in lines if CLAUSE_LETTER.match(e[4].strip())]
    id_x = max(set(idx), key=idx.count) if idx else 0  # the column the clause numbers sit in
    cur = None  # [locator, key, heading, parts]
    heading = ""
    intro = []

    def flush():
        nonlocal cur
        if cur:
            body = "\n".join(cur[3]) if cur[1].startswith("Schedule") else " ".join(cur[3])
            b.add(info, cur[0], body, key=cur[1], heading=cur[2])
        cur = None

    for e in doc.elements:
        pno, _, x, kind, val = e
        if kind == "table":
            t = table_text(val)
            if cur:
                cur[3].append(("\n" if cur[1].startswith("Schedule") else " ") + t)
            else:
                intro.append(t)
            continue
        if kind == "image":
            flush()
            b.add(info, f"table image on page {pno}", f"{heading}\n[Read from an image of a table]\n{val}", key="table image", heading=heading)
            continue
        line = val.strip()
        if re.match(r"^(LaneSure General Insurance Limited|Page \d+ of \d+|Policy wording LS-PC-W V\d+|Add-on wording LS-PC-AO \d+|Policy LS-GR \d+|Guideline LS-SV-G \d+)$", line):
            continue
        m = re.match(r"^Schedule ([A-Z]):?\s*(.*)$", line)
        if m:
            flush()
            cur = [f"Schedule {m.group(1)}", f"Schedule {m.group(1)}", line, [line]]
            continue
        if re.match(r"^Part [A-Z]\.", line) or SECTION.match(line) or re.search(r"add-on \(code [A-Z]+\)$", line):
            flush()
            heading = line
            continue
        m = CLAUSE_LETTER.match(line)
        if m and abs(round(x) - id_x) <= 2:
            flush()
            cur = [f"clause {m.group(1)}", m.group(1), heading, [m.group(2) or ""]]
            continue
        if cur:
            cur[3].append(line)
        else:
            intro.append(line)
    flush()
    if intro:
        b.add(info, "title page", "\n".join(intro), key="title")


def chunk_manual(b, info):
    doc = info.doc
    sec_no, sec_title, last_minor = 0, "", 0
    cur, annex, sub = None, None, None
    footnotes = {}
    endorsements = []

    def flush():
        nonlocal cur
        if cur:
            b.add(info, cur[0], " ".join(cur[3]), key=cur[1], heading=cur[2])
        cur = None

    def flush_sub():
        nonlocal sub
        if sub:
            b.add(info, sub[0], " ".join(sub[2]), key=sub[1], heading=annex[1] if annex else "")
        sub = None

    seen_rows = set()
    for e in doc.elements:
        pno, _, x, kind, val = e
        if kind == "table":
            head = [h.lower() for h in val[0]]
            if annex and "amends" in head:
                for r in val[1:]:
                    row = dict(zip(head, r))
                    endorsements.append(row)
            elif annex:
                for r in val[1:]:
                    cells = [f"{h}: {v}" if h else v for h, v in zip(val[0], r) if v]
                    t = "; ".join(cells)
                    if t in seen_rows or [c.lower() for c in r] == head:
                        continue
                    seen_rows.add(t)
                    first = (r[0] or "").strip()
                    b.add(info, f"Annexure {annex[0]}" + (f", {first}" if first else ""), f"{annex[1]}. {t}",
                          key=f"Annexure {annex[0]}", heading=annex[1])
            elif cur:
                cur[3].append(table_text(val))
            continue
        if kind != "line":
            continue
        line = val.strip()
        if re.match(r"^LaneSure General Insurance Limited · LS-MCM", line):
            continue
        m = re.match(r"^Annexure ([A-Z]):\s*(.+)$", line)
        if m:
            flush(); flush_sub()
            annex = [m.group(1), line]
            sub = [f"Annexure {m.group(1)}", f"Annexure {m.group(1)}", [line]]
            continue
        m = SECTION.match(line)
        if m and int(m.group(1)) == sec_no + 1:
            flush(); flush_sub()
            annex = None
            sec_no, sec_title, last_minor = int(m.group(1)), line, 0
            continue
        if annex:
            if re.match(r"^Situation [A-Z]$", line):
                flush_sub()
                sub = [f"Annexure {annex[0]}, {line}", f"Annexure {annex[0]}", [line + "."]]
            elif line.startswith("Q. "):
                flush_sub()
                sub = [f"Annexure {annex[0]}, desk question", f"Annexure {annex[0]}", [line]]
            elif sub:
                sub[2].append(line)
            continue
        m = CLAUSE_NUM.match(line)
        if m and int(m.group(1)) == sec_no and int(m.group(2)) == last_minor + 1:
            flush()
            last_minor = int(m.group(2))
            key = f"{m.group(1)}.{m.group(2)}"
            cur = [f"section {key}", key, sec_title, [m.group(3) or ""]]
            continue
        if line.startswith("†"):
            footnotes.setdefault(sec_no, []).append(line)
            continue
        if cur:
            cur[3].append(line)
        elif sec_no == 0:
            pass  # title page and contents list
    flush(); flush_sub()

    # A footnote belongs to the clause that carries its mark.
    for c in b.chunks:
        if c.file == doc.file and "†" in c.text and c.key and c.key.split(".")[0].isdigit():
            for f in footnotes.get(int(c.key.split(".")[0]), []):
                c.text += " Footnote: " + f
                c.extra["footnote"] = f
    # Endorsements: one chunk each, with the status that says whether it is in force.
    for row in endorsements:
        no = re.sub(r"\s+", "", row.get("no.", ""))
        amends = row.get("amends", "").strip()
        eff = parse_date(row.get("effective", ""))
        status_txt = row.get("status", "").strip()
        st, note = "in_force", f"Approved endorsement, in force from {fmt_date(eff)}."
        low = status_txt.lower()
        if "withdrawn" in low:
            st, note = "no_effect", f"WITHDRAWN endorsement ({status_txt}). It has no effect today."
        elif "proposed" in low or "not approved" in low or "approved" not in low:
            st, note = "no_effect", f"PROPOSED endorsement, not approved ({status_txt}). A proposed endorsement has no effect (Manual 2.4, Annexure C)."
        elif eff and eff > config.TODAY:
            st, note = "no_effect", f"Approved, but only effective from {fmt_date(eff)}: not yet in force on {fmt_date(config.TODAY)}."
        target = f"section {amends}" if re.match(r"^\d", amends) else amends
        text = (f"Endorsement {no} to the Motor Claims Manual, amending {target}. Change: {row.get('change', '')} "
                f"Effective: {row.get('effective', '')}. Status: {status_txt}.")
        b.add(info, f"Annexure C, endorsement {no} (amends {target})", text, key=no, heading="Annexure C: Register of endorsements",
              status=st, status_note=note, effective_from=eff,
              extra={"endorsement": no, "amends": re.sub(r"\s+", " ", amends), "change": row.get("change", ""), "status_text": status_txt})


def chunk_sop(b, info):
    doc = info.doc
    cur, intro = None, []
    for p in doc.paragraphs:
        m = SECTION.match(p.strip())
        if m:
            if cur:
                b.add(info, cur[0], " ".join(cur[2]), key=cur[1], heading=cur[3])
            cur = [f"section {m.group(1)} ({m.group(2).strip()})", f"section {m.group(1)}", [], p.strip()]
        elif cur:
            cur[2].append(p)
        else:
            intro.append(p)
    if cur:
        b.add(info, cur[0], " ".join(cur[2]), key=cur[1], heading=cur[3])
    if intro:
        b.add(info, "title", " ".join(intro), key="title")
    for ch in doc.flags.get("tracked_changes", []):
        b.add(info, "tracked change (a proposal, not accepted)",
              f"PROPOSED tracked change, not accepted and with no effect: replace '{ch['deleted']}' with '{ch['inserted']}'. "
              f"Issued text stays: \"{ch['issued']}\" Proposed text: \"{ch['proposed']}\"", key="tracked change")


def chunk_circular(b, info):
    """A circular or a regional memo: a header and numbered paragraphs. Works on OCR text too."""
    text = info.doc.text
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    header, paras, cur = [], [], None
    for l in lines:
        m = re.match(r"^(\d{1,2})\s*\.\s*(\S.*)$", l)
        if m and (int(m.group(1)) == len(paras) + 1):
            cur = [int(m.group(1)), [m.group(2)]]
            paras.append(cur)
        elif re.match(r"^(Head\s*of\s*Claims|Regional\s*Claims\s*Head)", l, re.I):
            cur = None
        elif cur:
            cur[1].append(l)
        elif not paras:
            header.append(l)
    subj = ""
    for i, l in enumerate(header):
        if re.match(r"^Subject\s*:", l, re.I):
            subj = " ".join([re.sub(r"^Subject\s*:\s*", "", l, flags=re.I)] + header[i + 1:])
    to = next((re.sub(r"^To\s*:\s*", "", l, flags=re.I) for l in header if re.match(r"^To\s*:", l, re.I)), "")
    info.title = f"{info.title}: {subj}".strip(": ")
    head = f"{info.title}. Date: {fmt_date(info.date)}. To: {to}."
    out = []
    for n, parts in paras:
        c = b.add(info, f"paragraph {n}", f"{head} Paragraph {n}: {' '.join(parts)}", key=f"paragraph {n}", heading=info.title)
        if c:
            c.extra.update(number=info.number, date=info.date, subject=subj, to=to, para=n, body=" ".join(parts))
            out.append(c)
    if not paras:
        c = b.add(info, "", f"{head} {' '.join(lines)}", key="", heading=info.title)
        if c:
            c.extra.update(number=info.number, date=info.date, subject=subj, to=to, para=0, body=" ".join(lines))
    return out


def chunk_bulletin(b, info):
    title = ""
    for l in info.doc.text.splitlines():
        l = l.strip()
        if l.startswith("#"):
            title = l.lstrip("# ").strip()
            info.title = title
        elif l.startswith("- "):
            c = b.add(info, f"week of {fmt_date(info.date)}" if info.date else "", f"{title}. {l[2:]}", key="item", heading=title)
            if c:
                c.extra.update(date=info.date, body=l[2:])


def chunk_markdown_sections(b, info):
    text = info.doc.text
    if info.doc_type == "faq":
        for m in re.finditer(r"\*\*(.+?)\*\*\s*\n(.+?)(?=\n\s*\n|\Z)", text, flags=re.S):
            b.add(info, f"question \"{m.group(1).strip()}\"", f"FAQ. Q: {m.group(1).strip()} A: {m.group(2).strip()}", key="faq")
        return
    parts = re.split(r"\n(?=## )", text)
    for p in parts:
        head = p.strip().splitlines()[0].lstrip("# ").strip() if p.strip() else ""
        b.add(info, head[:60], p.strip(), key=head[:60], heading=head)


def chunk_xlsx(b, info):
    for s in info.doc.sheets:
        rows = s["rows"]
        hidden = s["state"] != "visible"
        body = "\n".join(" | ".join("" if v is None else str(v) for v in r) for r in rows)
        low = (s["name"] + " " + body[-300:]).lower()
        over = {}
        if "superseded" in low:
            when = parse_date(body[-300:])
            over = {"status": "no_effect", "status_note": f"A superseded sheet ({s['name']}" + (f", superseded on {fmt_date(when)}" if when else "") + "). It no longer applies."}
        if info.doc_type == "garage_register" and len(rows) > 30:
            b.add(info, f"sheet {s['name']}", f"Network garage register. {rows[0][0] if rows and rows[0] else ''}. {len(rows) - 2} garages listed with garage_id, name, city, cashless (Yes/No), network_since. Later weekly bulletins change this list.",
                  key=f"sheet {s['name']}", **over)
            continue
        note = " (hidden sheet)" if hidden else ""
        b.add(info, f"sheet {s['name']}{note}", f"{info.title}, sheet {s['name']}{note}:\n{body}", key=f"sheet {s['name']}", **over)


def chunk_csv(b, info):
    for i, r in enumerate(info.doc.rows, 1):
        text = "; ".join(f"{k}: {v}" for k, v in r.items() if v)
        cn = r.get("claim_no") or ""
        b.add(info, f"row {i}" + (f" ({cn})" if cn else ""), f"{info.title}. {text}", key=f"row {i}")


def chunk_whole(b, info):
    doc = info.doc
    if doc.flags.get("unreadable"):
        partial = doc.flags.get("partial_text", "")
        body = ("THIS DOCUMENT CANNOT BE READ. " + " ".join(doc.notes) +
                (f" Only this fragment is legible: {partial}" if partial else "") +
                " What it says is unknown and must not be guessed (Motor Claims Manual 2.8).")
        b.add(info, "", f"{info.title} ({doc.file}). {body}", key="unreadable", extra={"unreadable": True})
        return
    text = doc.text
    pieces = [text] if len(text) < 2600 else re.split(r"\n\s*\n", text)
    buf, n = "", 0
    for p in pieces:
        if len(buf) + len(p) > 2400 and buf:
            n += 1
            b.add(info, f"part {n}", f"{info.title} ({doc.file}).\n{buf}", key=f"part {n}")
            buf = ""
        buf += ("\n\n" if buf else "") + p
    if buf.strip():
        b.add(info, f"part {n + 1}" if n else "", f"{info.title} ({doc.file}).\n{buf}", key="")


def build(docs):
    """Classify and chunk every document. Returns (infos, chunks)."""
    b = Builder()
    infos = []
    for doc in docs:
        info = classify(doc)
        infos.append(info)
        try:
            if doc.flags.get("unreadable"):
                chunk_whole(b, info)
            elif info.doc_type == "manual":
                chunk_manual(b, info)
            elif info.doc_type in ("wording", "addon_wording", "grievance_policy", "guideline", "rate_addendum") and doc.elements:
                chunk_clauses(b, info)
            elif info.doc_type == "sop" and doc.paragraphs:
                chunk_sop(b, info)
            elif info.doc_type in ("circular", "regional_memo"):
                chunk_circular(b, info)
            elif info.doc_type == "bulletin":
                chunk_bulletin(b, info)
            elif doc.modality == "markdown":
                chunk_markdown_sections(b, info)
            elif doc.modality == "xlsx":
                chunk_xlsx(b, info)
            elif doc.modality == "csv" and doc.rows:
                chunk_csv(b, info)
            elif info.doc_type == "other_insurer" and doc.elements:
                chunk_clauses(b, info)
            else:
                chunk_whole(b, info)
        except Exception as e:  # a parsing surprise must not lose the document: fall back to plain pieces
            print(f"[corpus] {doc.rel}: {type(e).__name__}: {e}; indexed as plain text")
            chunk_whole(b, info)
    for c in b.chunks:
        c.refs = find_refs(c.text)
    return infos, b.chunks


def find_refs(text):
    """Cross-references inside a chunk: sections, clauses, annexures, circulars, endorsements."""
    refs = []
    for m in re.finditer(r"(?:section|sections|definition|Manual|\()\s*(\d{1,2}\.\d{1,2})(?:\s*and\s*(\d{1,2}\.\d{1,2}))?", text):
        refs += [("manual", g) for g in m.groups() if g]
    for m in re.finditer(r"SOP section (\d{1,2})", text):
        refs.append(("sop", f"section {m.group(1)}"))
    for m in re.finditer(r"(?:clause|exception|Clause|Exception)\s+([A-Z]\d{1,2}[A-Z]?)", text):
        refs.append(("clause", m.group(1)))
    for m in re.finditer(r"Schedule ([A-Z])\b", text):
        refs.append(("clause", f"Schedule {m.group(1)}"))
    for m in re.finditer(r"Annexure\s+([A-Z])\b", text):
        refs.append(("annexure", f"Annexure {m.group(1)}"))
    for m in CIRC_RE.finditer(text):
        refs.append(("circular", f"LS/CL/{m.group(1)}/{int(m.group(2)):02d}"))
    return tuple(dict.fromkeys(refs))
