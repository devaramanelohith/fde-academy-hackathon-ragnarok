"""Registers: the numbers and dates the desk works with, read out of the documents at start-up.

Nothing here is typed in by hand. Rates, deductibles, limits, city lists and garage dates are parsed from
the chunk that states them, and each value keeps that chunk so an answer can cite the deciding clause.
If LaneSure reissues a wording or a circular, the registers change with it.
"""
import datetime as dt
import math
import re

import config
from corpus import CIRC_RE, GARAGE_RE, squash
from ingest import all_dates, fmt_date, parse_date

INF = math.inf
WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6}


def money(text):
    """First rupee amount in a text, as an int."""
    m = re.search(r"(?:₹|Rs\.?|INR)\s*([\d,]+)", text or "")
    return int(m.group(1).replace(",", "")) if m else None


def amounts(text):
    return [int(a.replace(",", "")) for a in re.findall(r"(?:₹|Rs\.?|INR)\s*([\d,]+)", text or "")]


def _months(label):
    """Upper bound, in months, of an age band such as 'Exceeding 1 year, not exceeding 2 years' or '5 to 10 years'."""
    low = label.lower()
    m = re.findall(r"not\s*exceeding\s*(\d+)\s*(month|year)", low) or re.findall(r"to\s*(\d+)\s*(month|year)", low)
    if m:
        n, unit = m[-1]
        return int(n) * (12 if unit == "year" else 1)
    return INF


def parse_schedule_a(text):
    """Depreciation table -> ({material stem: percent}, [(max_months, percent)])."""
    groups, metal = {}, []
    for line in text.splitlines():
        m = re.search(r"(\d+)\s*%|(\bNil\b|\bIN\b|\bIIN\b|\bNIL\b)", line)
        if not m:
            continue
        pct = int(m.group(1)) if m.group(1) else 0
        label = re.sub(r"(Part group|Rate|Metal parts|Vehicle age[^:]*):", " ", line[:m.start()]).lower()
        label = line[:m.start()].lower()
        if "by vehicle age" in line.lower():
            continue
        if "exceeding" in label or "metal" in label or re.search(r"\bto\s*\d+|above\s*\d+", label):
            metal.append((_months(label), pct))
        else:
            for stem in ("plastic", "rubber", "nylon", "tyre", "tube", "batter", "fibreglass"):
                if stem in label:
                    groups[stem] = pct
            if re.search(r"(?<!fibre)glass", label):
                groups["glass"] = pct
    metal.sort(key=lambda x: x[0])
    return groups, metal


class Wording:
    def __init__(self, version, file, effective_from):
        self.version, self.file, self.effective_from = version, file, effective_from
        self.clauses = {}
        self.groups, self.metal, self.deductibles = {}, [], []
        self.ctl_pct, self.consumables_cap, self.f1_days, self.f1_text = 75.0, None, None, ""

    def cite(self, key):
        c = self.clauses.get(key)
        return c.source if c else f"{self.file}, {'clause ' if not key.startswith('Schedule') else ''}{key}"


class Registers:
    def __init__(self, infos, chunks, db_cities=()):
        self.infos, self.chunks = infos, chunks
        self.by_file = {}
        for c in chunks:
            self.by_file.setdefault(c.file, []).append(c)
        self.cities = sorted(set(db_cities), key=len, reverse=True)
        self.wordings = {}
        self.addenda = []          # future depreciation tables: {"from": date, "groups", "metal", "chunk"}
        self.addon = {"nil_dep_claims": 2, "excluded": ["tyre", "tube", "batter"], "codes": {}, "clauses": {}}
        self.sop = {"exec_limit": None, "manager_limit": None, "photo_limit": None, "chunks": {}}
        self.manual = {}
        self.metro, self.regions, self.tiers = [], {}, {}
        self.odometer_limit, self.night = None, (23, 5)
        self.approval_overrides, self.reliefs, self.circulars = [], [], {}
        self.garages, self.garage_events, self.garage_asof, self.garage_chunk = {}, [], None, None
        self.labour = {"rates": {}, "multipliers": {}, "chunk": None, "mult_chunk": None}
        self.grievance = {}
        self.claim_docs = {}
        for fn in (self._wordings, self._addon, self._sop, self._manual, self._circulars, self._garages, self._labour,
                   self._grievance, self._claim_docs):
            try:
                fn()
            except Exception as e:  # one malformed document must not take the others down
                print(f"[registers] {fn.__name__}: {type(e).__name__}: {e}")

    # ------------------------------------------------------------ wordings
    def _wordings(self):
        for info in self.infos:
            if info.doc_type != "wording" or info.status != "in_force" or not info.version:
                continue
            w = Wording(info.version, info.doc.file, info.effective_from)
            for c in self.by_file.get(info.doc.file, []):
                w.clauses[c.key] = c
            a = w.clauses.get("Schedule A")
            if a:
                w.groups, w.metal = parse_schedule_a(a.text)
            bsch = w.clauses.get("Schedule B")
            if bsch:
                for line in bsch.text.splitlines():
                    amt = money(line)
                    cc = re.search(r"([\d,]+)\s*cc", line)
                    if amt is None or not cc:
                        continue
                    limit = int(cc.group(1).replace(",", ""))
                    w.deductibles.append((limit if re.search(r"up to|not exceeding|including", line, re.I) else INF, amt))
                w.deductibles.sort(key=lambda x: x[0])
            c7 = w.clauses.get("C7")
            if c7:
                m = re.search(r"(\d+)\s*%\s*of\s*the\s*IDV", c7.text)
                w.ctl_pct = float(m.group(1)) if m else 75.0
            c4a = w.clauses.get("C4A")
            if c4a:
                m = re.search(r"up to\s*(?:₹|Rs\.?)\s*([\d,]+)", c4a.text)
                w.consumables_cap = int(m.group(1).replace(",", "")) if m else None
            f1 = w.clauses.get("F1")
            if f1:
                m = re.search(r"within\s*(\d+)\s*(hours?|days?)", f1.text)
                if m:
                    w.f1_days = int(m.group(1)) / 24.0 if m.group(2).startswith("hour") else float(m.group(1))
                    w.f1_text = f"{m.group(1)} {m.group(2)}"
            if not w.effective_from and "A1" in w.clauses:
                w.effective_from = parse_date(w.clauses["A1"].text)
            self.wordings[w.version] = w
            for c in w.clauses.values():
                c.effective_from = w.effective_from
        order = sorted(self.wordings.values(), key=lambda w: w.effective_from or dt.date.min)
        for i, w in enumerate(order):
            end = order[i + 1].effective_from - dt.timedelta(days=1) if i + 1 < len(order) and order[i + 1].effective_from else None
            w.effective_to = end
            scope = (f"Governs policies that started from {fmt_date(w.effective_from)}" +
                     (f" to {fmt_date(end)}" if end else " onwards") +
                     ". Clause A1 of a wording says which policies it applies to, by their start date; clause A2 of the next "
                     "version keeps an earlier policy on its own wording until it expires.")
            for c in w.clauses.values():
                c.effective_to = end
                c.status_note = scope
        # A rate card addendum replaces Schedule A for the policies it names.
        for info in self.infos:
            if info.doc_type != "rate_addendum" or info.status != "in_force":
                continue
            cs = self.by_file.get(info.doc.file, [])
            text = "\n".join(c.text for c in cs)
            m = re.search(r"start\s*on\s*or\s*after\s*(\d{1,2}\s*[A-Za-z]+\s*\d{4})", text)
            table = next((c for c in cs if c.key == "table image"), None)
            if m and table:
                groups, metal = parse_schedule_a(table.text)
                start = parse_date(m.group(1))
                self.addenda.append({"from": start, "groups": groups, "metal": metal, "chunk": table, "file": info.doc.file})
                for c in cs:
                    c.effective_from = start
                    c.status_note = (f"Applies ONLY to policies that start on or after {fmt_date(start)}. "
                                     "Policies that start earlier keep Schedule A of the wording that governs them.")

    def wording_for(self, start_date):
        """The wording that governs a policy, picked by its start date (clause A1; see governing_basis)."""
        if isinstance(start_date, str):
            start_date = dt.date.fromisoformat(start_date[:10])
        best = None
        for w in sorted(self.wordings.values(), key=lambda w: w.effective_from or dt.date.min):
            if w.effective_from and w.effective_from <= start_date:
                best = w
        return best or (min(self.wordings.values(), key=lambda w: w.effective_from or dt.date.min) if self.wordings else None)

    def governing_basis(self, start_date):
        """Why a wording governs a policy, in words, with the clauses that say so.
        Clause A1 of a wording says which policies it applies to, by their start date. Where a newer wording has been
        issued since, that newer wording's clause A2 is what keeps an earlier policy on its own wording until it expires."""
        if isinstance(start_date, str):
            start_date = dt.date.fromisoformat(start_date[:10])
        w = self.wording_for(start_date)
        text = f"clause A1 of version {w.version[1:]} applies that wording to policies starting on or after {fmt_date(w.effective_from)}"
        cites = [w.cite("A1")]
        later = sorted((x for x in self.wordings.values() if x.effective_from and x.effective_from > start_date
                        and x.effective_from <= config.TODAY), key=lambda x: x.effective_from)
        if later:
            n = later[0]
            text += (f", and clause A2 of version {n.version[1:]} keeps a policy that started before {fmt_date(n.effective_from)} "
                     "on its own wording until it expires")
            cites.append(n.cite("A2"))
        return text, cites

    def current_wording(self, today=None):
        return self.wording_for(today or config.TODAY)

    def schedule_for(self, start_date):
        """(groups, metal table, citation) for a policy start date, honouring a rate card addendum."""
        if isinstance(start_date, str):
            start_date = dt.date.fromisoformat(start_date[:10])
        for a in sorted(self.addenda, key=lambda a: a["from"], reverse=True):
            if a["from"] and start_date >= a["from"] and a["groups"]:
                return a["groups"], a["metal"], a["chunk"].source
        w = self.wording_for(start_date)
        return w.groups, w.metal, w.cite("Schedule A")

    # ------------------------------------------------------------ add-ons
    def _addon(self):
        for info in self.infos:
            if info.doc_type != "addon_wording" or info.status != "in_force":
                continue
            for c in self.by_file.get(info.doc.file, []):
                self.addon["clauses"][c.key] = c
                m = re.search(r"(.+?) add-on \(code ([A-Z]+)\)", c.heading or "")
                if m:
                    self.addon["codes"][m.group(2)] = m.group(1).strip()
            n3 = self.addon["clauses"].get("N3")
            if n3:
                m = re.search(r"first\s+(\w+)\s+own-damage claims", n3.text)
                if m:
                    self.addon["nil_dep_claims"] = WORDS.get(m.group(1).lower(), int(m.group(1)) if m.group(1).isdigit() else 2)
            n2 = self.addon["clauses"].get("N2")
            if n2:
                ex = [s for s in ("tyre", "tube", "batter", "glass", "plastic", "rubber") if s in n2.text.lower().split("not covered")[0]]
                self.addon["excluded"] = ex or self.addon["excluded"]

    def addon_cite(self, key):
        c = self.addon["clauses"].get(key)
        return c.source if c else None

    # ------------------------------------------------------------ SOP
    def _sop(self):
        for info in self.infos:
            if info.doc_type != "sop" or info.status != "in_force":
                continue
            for c in self.by_file.get(info.doc.file, []):
                self.sop["chunks"][c.key] = c
                t = c.text
                m = re.search(r"Claims Executive approves a payable amount up to\s*(?:₹|Rs\.?)\s*([\d,]+)", t)
                if m:
                    self.sop["exec_limit"] = int(m.group(1).replace(",", ""))
                    self.sop["approval_chunk"] = c
                    m2 = re.search(r"Claims Manager approves up to\s*(?:₹|Rs\.?)\s*([\d,]+)", t)
                    self.sop["manager_limit"] = int(m2.group(1).replace(",", "")) if m2 else None
                m = re.search(r"physical survey when the garage estimate exceeds\s*(?:₹|Rs\.?)\s*([\d,]+)", t)
                if m:
                    self.sop["photo_limit"] = int(m.group(1).replace(",", ""))
                    self.sop["survey_chunk"] = c

    # ------------------------------------------------------------ manual
    def _manual(self):
        for info in self.infos:
            if info.doc_type != "manual" or info.status != "in_force":
                continue
            for c in self.by_file.get(info.doc.file, []):
                self.manual.setdefault(c.key, c)
                t = c.text
                if re.match(r"Metro City:", t):
                    listed = t.split(":", 2)[2] if t.count(":") >= 2 else t
                    self.metro = self._names(listed.split(".")[0])
                    self.manual["metro_chunk"] = c
                m = re.match(r"(Region [A-Za-z]+-\d+):.*?made up of (.+?)\.", t)
                if m:
                    self.regions[m.group(1)] = self._names(m.group(2))
                m = re.search(r"odometer reading exceeds\s*([\d,]+)\s*km", t)
                if m:
                    self.odometer_limit = int(m.group(1).replace(",", ""))
                    self.manual["odometer_chunk"] = c
                m = re.search(r"between (\d{1,2}) PM and (\d{1,2}) AM", t)
                if m and t.startswith("Night-time loss"):
                    self.night = (int(m.group(1)) + 12, int(m.group(2)))
                    self.manual["night_chunk"] = c
                m = re.match(r".*City: (.+?); Tier: (\d)", t)
                if m and c.key == "Annexure E":
                    self.tiers[m.group(1).strip()] = int(m.group(2))

    @staticmethod
    def _names(text):
        return [n.strip() for n in re.split(r",|\band\b", text) if n.strip() and n.strip()[0].isupper()]

    def _cities_in(self, text):
        sq = squash(text)
        known = set(self.cities) | {c for cs in self.regions.values() for c in cs} | set(self.metro)
        return [c for c in sorted(known, key=len, reverse=True) if squash(c) in sq]

    def region_of(self, city):
        return next((r for r, cs in self.regions.items() if city in cs), None)

    # ------------------------------------------------------------ circulars and memos
    def _circulars(self):
        docs = {}
        for c in self.chunks:
            if c.doc_type in ("circular", "regional_memo"):
                docs.setdefault(c.file, []).append(c)
        for file, cs in docs.items():
            ex = cs[0].extra
            number, date = ex.get("number", ""), ex.get("date")
            body = " ".join(c.extra.get("body", c.text) for c in cs)
            full = f"{ex.get('subject', '')} {body}"
            sq = squash(full)
            rec = {"file": file, "number": number, "date": date, "subject": ex.get("subject", ""), "chunks": cs, "text": full,
                   "doc_type": cs[0].doc_type, "status": cs[0].status, "cities": self._scope_cities(f"{ex.get('to', '')} {full}"),
                   "flood": bool(re.search(r"flood|rainfall|waterlogging|monsoon", sq)), "withdrawn_on": None, "lapses_on": None}
            m = re.search(r"lapseson(\d{1,2}[a-z]+\d{4})", sq)
            if m:
                rec["lapses_on"] = parse_date(m.group(1))
            m = re.search(r"witheffectfrom(\d{1,2}[a-z]+\d{4})", sq)
            rec["effective"] = parse_date(m.group(1)) if m else date
            rec["doc_status"] = cs[0].status
            self.circulars[number or file] = rec
        # Withdrawals: a later circular that withdraws an earlier one (Manual 2.3).
        for key, rec in self.circulars.items():
            for c in rec["chunks"]:
                sq = squash(c.extra.get("body", c.text))
                for m in re.finditer(r"circularls/cl/(\d{4})/(\d+).{0,80}?iswithdrawn(?:witheffectfrom(\d{1,2}[a-z]+\d{4}))?", sq):
                    target = f"LS/CL/{m.group(1)}/{int(m.group(2)):02d}"
                    when = parse_date(m.group(3)) if m.group(3) else rec["date"]
                    if target in self.circulars and target != rec["number"]:
                        self.circulars[target]["withdrawn_on"] = when
                        self.circulars[target]["withdrawn_by"] = rec["number"]
        today = config.TODAY
        for rec in self.circulars.values():
            note, status = "", "in_force"
            if rec["status"] != "in_force":
                continue
            if rec["withdrawn_on"] and rec["withdrawn_on"] <= today:
                status = "no_effect"
                note = (f"WITHDRAWN with effect from {fmt_date(rec['withdrawn_on'])} by circular {rec.get('withdrawn_by')}. "
                        "It has no effect from that date (Motor Claims Manual 2.3).")
            elif rec["lapses_on"] and rec["lapses_on"] < today:
                status = "no_effect"
                note = f"LAPSED on {fmt_date(rec['lapses_on'])}. It has no effect on later losses (Motor Claims Manual 2.2, 16.4)."
            elif rec["doc_type"] == "regional_memo":
                region = next((r for r in self.regions if squash(r) in squash(rec["text"] + rec["chunks"][0].text)), "its own region")
                note = (f"A regional memo: it applies ONLY to claims handled in {region} "
                        f"({', '.join(self.regions.get(region, [])) or 'that region'}), never elsewhere (Motor Claims Manual 2.6).")
                rec["region"] = region
            else:
                note = f"Circular in force, dated {fmt_date(rec['date'])}." if rec["date"] else "Circular in force."
            for c in rec["chunks"]:
                c.status, c.status_note = status, (note + (" " + c.read_note if "text layer disagrees" in c.read_note else "")).strip()
                c.effective_from = rec["date"]
            rec["status"] = status
            self._parse_approval(rec)
            self._parse_relief(rec)

    def _scope_cities(self, text):
        cities = set(self._cities_in(text))
        for region, cs in self.regions.items():
            if squash(region) in squash(text):
                cities |= set(cs)
        return sorted(cities)

    def _parse_approval(self, rec):
        if rec["status"] != "in_force":
            return
        for c in rec["chunks"]:
            sq = squash(c.extra.get("body", c.text))
            m = re.search(r"claimsexecutive(?:may)?approves?apayableamountupto(?:₹|rs\.?|inr)?([\d,]+)", sq)
            if not m:
                continue
            exec_limit = int(m.group(1).replace(",", ""))
            m2 = re.search(r"upto(?:₹|rs\.?|inr)?([\d,]+)isapprovedbyaclaimsmanager", sq)
            sqall = squash(rec["text"])
            start = re.search(r"intimatedonorafter\.?(\d{1,2}[a-z]+\d{4})", sqall)
            end = re.search(r"andbefore(\d{1,2}[a-z]+\d{4})", sqall)
            self.approval_overrides.append({
                "exec_limit": exec_limit, "manager_limit": int(m2.group(1).replace(",", "")) if m2 else None,
                "cities": rec["cities"], "flood_only": rec["flood"], "from": parse_date(start.group(1)) if start else rec["date"],
                "before": parse_date(end.group(1)) if end else None, "issued": rec["date"], "chunk": c, "rec": rec})

    def _parse_relief(self, rec):
        for c in rec["chunks"]:
            sq = squash(c.extra.get("body", c.text))
            m = re.search(r"intimatedwithin(\d+)daysoftheloss", sq)
            if not m:
                continue
            dates = all_dates(rec["text"])
            period = re.search(r"between(\d{1,2}[a-z]+\d{4})and(\d{1,2}[a-z]+\d{4})", squash(rec["text"]))
            self.reliefs.append({"days": int(m.group(1)), "cities": rec["cities"],
                                 "from": parse_date(period.group(1)) if period else (dates[0] if dates else None),
                                 "to": parse_date(period.group(2)) if period else None,
                                 "flood_only": rec["flood"], "status": rec["status"], "chunk": c, "rec": rec})

    def approval_limits(self, city, cause, intimation_date, on=None):
        """(executive limit, manager limit, deciding chunk, note) for a claim, after any circular or memo in force."""
        on = on or config.TODAY
        base = (self.sop.get("exec_limit"), self.sop.get("manager_limit"), self.sop.get("approval_chunk"), "")
        if isinstance(intimation_date, str):
            intimation_date = dt.date.fromisoformat(intimation_date[:10])
        best = None
        for o in self.approval_overrides:
            if city not in o["cities"]:
                continue
            if o["flood_only"] and not str(cause).startswith("flood"):
                continue
            if o["issued"] and on < o["issued"]:
                continue
            if o["from"] and intimation_date < o["from"]:
                continue
            if o["before"] and intimation_date >= o["before"]:
                continue
            if best is None or (o["issued"] or dt.date.min) > (best["issued"] or dt.date.min):
                best = o
        if best:
            return (best["exec_limit"], best["manager_limit"] or base[1], best["chunk"],
                    f"{best['rec']['chunks'][0].title} changes the limits for {'flood ' if best['flood_only'] else ''}claims in {', '.join(best['cities'])}")
        return base

    def relief_for(self, city, cause, loss_date):
        if isinstance(loss_date, str):
            loss_date = dt.date.fromisoformat(loss_date[:10])
        for r in self.reliefs:
            if city in r["cities"] and (not r["flood_only"] or str(cause).startswith("flood")):
                if r["from"] and r["to"] and r["from"] <= loss_date <= r["to"]:
                    return r
        return None

    def status_on(self, c, on=None):
        """(status, note) of a chunk on a date. Today's status is stored on the chunk; for an earlier date the
        circular chain and the endorsement register are replayed: what was withdrawn later was still in force then."""
        if on is None or on >= config.TODAY:
            return c.status, c.status_note
        day = fmt_date(on)
        if c.doc_type == "circular":
            rec = self.circulars.get(c.extra.get("number") or c.file)
            if rec and rec.get("doc_status", "in_force") == "in_force":
                eff = rec.get("effective") or rec["date"]
                if eff and on < eff:
                    return "no_effect", f"Not yet in force on {day}: it took effect on {fmt_date(eff)}."
                if rec["withdrawn_on"] and on >= rec["withdrawn_on"]:
                    return "no_effect", f"Already withdrawn on {day} (withdrawn from {fmt_date(rec['withdrawn_on'])})."
                if rec["lapses_on"] and on > rec["lapses_on"]:
                    return "no_effect", f"Already lapsed on {day} (lapsed on {fmt_date(rec['lapses_on'])})."
                tail = f" It was withdrawn later, from {fmt_date(rec['withdrawn_on'])}." if rec["withdrawn_on"] else ""
                return "in_force", f"In force on {day} (in effect from {fmt_date(eff)}).{tail}"
        if c.extra.get("endorsement"):
            eff = c.effective_from
            txt = c.extra.get("status_text", "").lower()
            gone = parse_date(c.extra.get("status_text", "")) if "withdrawn" in txt else None
            if "proposed" in txt or ("approved" not in txt and "withdrawn" not in txt):
                return "no_effect", c.status_note
            if eff and on < eff:
                return "no_effect", f"Not yet in force on {day}: effective from {fmt_date(eff)}."
            if gone and on >= gone:
                return "no_effect", f"Already withdrawn on {day} (withdrawn on {fmt_date(gone)})."
            return "in_force", f"In force on {day} (effective from {fmt_date(eff)})." + (f" Withdrawn later, on {fmt_date(gone)}." if gone else "")
        if c.doc_type in ("bulletin",) and c.extra.get("date") and c.extra["date"] > on + dt.timedelta(days=7):
            return "no_effect", f"Issued after {day}."
        return c.status, c.status_note

    # ------------------------------------------------------------ garages
    def _garages(self):
        for info in self.infos:
            if info.doc_type != "garage_register" or info.status != "in_force":
                continue
            self.garage_asof = parse_date(info.doc.text[:200]) or parse_date(info.doc.file)
            self.garage_chunk = next(iter(self.by_file.get(info.doc.file, [])), None)
            for s in info.doc.sheets:
                head = None
                for r in s["rows"]:
                    cells = ["" if v is None else str(v).strip() for v in r]
                    if head is None:
                        if any(c.lower() == "garage_id" for c in cells):
                            head = [c.lower() for c in cells]
                        continue
                    row = dict(zip(head, cells))
                    if GARAGE_RE.fullmatch(row.get("garage_id", "")):
                        self.garages[row["garage_id"]] = {"name": row.get("garage_name", ""), "city": row.get("city", ""),
                                                          "cashless": row.get("cashless", "").lower().startswith("y"),
                                                          "since": row.get("network_since", "")}
        events = []
        for c in self.chunks:
            if c.doc_type != "bulletin" or c.status != "in_force":
                continue
            body = c.extra.get("body", c.text)
            ids = GARAGE_RE.findall(body)
            if not ids or "cashless network" not in body:
                continue
            dates = all_dates(body)
            low = body.lower()
            if low.startswith("correction"):
                events.append({"correction": True, "garage": ids[0], "dates": dates, "chunk": c})
                continue
            if not dates:
                continue
            if "suspended from the cashless" in low or "removed from the cashless" in low:
                state = False
            elif re.search(r"back in the cashless|joined the cashless|returned to the cashless|reinstated|added to the cashless", low):
                state = True
            else:
                continue
            events.append({"garage": ids[0], "date": dates[0], "cashless": state, "chunk": c, "text": body})
        for corr in [e for e in events if e.get("correction")]:
            # "returned to the cashless network from 15 June 2026, not 8 June 2026": the first date replaces the second
            if len(corr["dates"]) >= 2:
                for e in events:
                    if not e.get("correction") and e["garage"] == corr["garage"] and e["date"] == corr["dates"][1]:
                        e["first_said"] = e["date"]
                        e["date"], e["corrected_by"] = corr["dates"][0], corr["chunk"]
        self.garage_events = sorted([e for e in events if not e.get("correction")], key=lambda e: e["date"])

    def garage_status(self, gid, on=None):
        """Was the garage in the cashless network on a date? Returns {"cashless", "why", "chunks"} or None."""
        on = on or config.TODAY
        base = self.garages.get(gid)
        evs = [e for e in self.garage_events if e["garage"] == gid]
        before = [e for e in evs if e["date"] <= on]
        chunks = []
        fixed = [e for e in evs if e.get("corrected_by") and min(e["first_said"], e["date"]) <= on < max(e["first_said"], e["date"])]
        if before:
            e = before[-1]
            chunks = [e["chunk"]] + ([e["corrected_by"]] if e.get("corrected_by") else [])
            if fixed:  # a bulletin gave a different date for the next change and was corrected: the corrected date is followed
                f = fixed[0]
                chunks += [f["corrected_by"], f["chunk"]]
                return {"cashless": e["cashless"], "event": e, "base": base, "chunks": chunks,
                        "why": f"{e['text']} A later bulletin first gave {fmt_date(f['first_said'])} for its return and was corrected to "
                               f"{fmt_date(f['date'])} ({f['corrected_by'].file}); the corrected date is followed"}
            if self.garage_chunk and base:
                chunks.append(self.garage_chunk)
            return {"cashless": e["cashless"], "event": e, "base": base, "chunks": chunks,
                    "why": f"{e['text']} (bulletin, {e['chunk'].locator})"}
        if base is None and not evs:
            return None
        if self.garage_asof and on >= self.garage_asof and base:
            return {"cashless": base["cashless"], "event": None, "base": base, "chunks": [self.garage_chunk],
                    "why": f"the network garage register as of {fmt_date(self.garage_asof)} lists it as "
                           f"{'cashless' if base['cashless'] else 'not cashless'}, and no later bulletin changes that"}
        after = [e for e in evs if e["date"] > on]
        if after:  # before its first recorded change, it was in the opposite state
            e = after[0]
            return {"cashless": not e["cashless"], "event": e, "base": base, "chunks": [e["chunk"]],
                    "why": f"the first recorded change is later: {e['text']}"}
        return {"cashless": base["cashless"], "event": None, "base": base, "chunks": [self.garage_chunk],
                "why": f"the register as of {fmt_date(self.garage_asof)} is the only record, and no bulletin reports a change"}

    # ------------------------------------------------------------ labour rates
    def _labour(self):
        for info in self.infos:
            if info.doc_type != "labour_rate_card" or info.status != "in_force":
                continue
            cs = {c.key: c for c in self.by_file.get(info.doc.file, [])}
            for s in info.doc.sheets:
                rows, name = s["rows"], s["name"]
                if "multiplier" in name.lower():
                    for r in rows[1:]:
                        m = re.search(r"(\d)", str(r[0]))
                        if m and isinstance(r[1], (int, float)):
                            self.labour["multipliers"][int(m.group(1))] = float(r[1])
                    self.labour["mult_chunk"] = cs.get(f"sheet {name}")
                elif "superseded" in name.lower() or cs.get(f"sheet {name}") is None or cs[f"sheet {name}"].status != "in_force":
                    continue
                elif rows and "operation" in str(rows[0][0]).lower():
                    head = [str(h) for h in rows[0]]
                    for r in rows[1:]:
                        if not isinstance(r[2] if len(r) > 2 else None, (int, float)):
                            continue
                        rec = {"unit": r[1], "base": r[2], "tiers": {}}
                        for h, v in zip(head[3:], r[3:]):
                            m = re.search(r"Tier\s*(\d)", h)
                            if m and isinstance(v, (int, float)):
                                rec["tiers"][int(m.group(1))] = v
                        self.labour["rates"][str(r[0]).strip()] = rec
                    self.labour["chunk"] = cs.get(f"sheet {name}")

    # ------------------------------------------------------------ grievance timelines
    def _grievance(self):
        for info in self.infos:
            if info.doc_type != "grievance_policy" or info.status != "in_force":
                continue
            for c in self.by_file.get(info.doc.file, []):
                m = re.search(r"resolves it within (\d+) (working )?days", c.text)
                if m:
                    self.grievance = {"resolve_days": int(m.group(1)), "working": bool(m.group(2)), "chunk": c}

    # ------------------------------------------------------------ claim files
    def _claim_docs(self):
        for c in self.chunks:
            if c.doc_type in ("claim_file", "siu", "email"):
                for cn in c.claim_nos:
                    self.claim_docs.setdefault(cn, []).append(c)

    def summary(self):
        w = {v: {"from": str(x.effective_from), "to": str(getattr(x, "effective_to", None)), "f1": x.f1_text, "groups": x.groups,
                 "metal": x.metal, "ded": x.deductibles, "ctl": x.ctl_pct, "cap": x.consumables_cap} for v, x in self.wordings.items()}
        return {"wordings": w, "addenda": [(str(a["from"]), a["groups"], a["metal"]) for a in self.addenda],
                "addon": {k: v for k, v in self.addon.items() if k != "clauses"}, "sop": {k: v for k, v in self.sop.items() if "chunk" not in k},
                "metro": self.metro, "regions": self.regions, "tiers": self.tiers, "odometer": self.odometer_limit, "night": self.night,
                "approval_overrides": [(o["exec_limit"], o["manager_limit"], o["cities"], o["flood_only"], str(o["from"]), str(o["before"]), o["chunk"].source) for o in self.approval_overrides],
                "reliefs": [(r["days"], r["cities"], str(r["from"]), str(r["to"]), r["status"], r["chunk"].source) for r in self.reliefs],
                "circular_status": {k: (v["status"], str(v["withdrawn_on"]), str(v["lapses_on"])) for k, v in self.circulars.items() if v["status"] != "in_force" or v["withdrawn_on"]},
                "garages": len(self.garages), "garage_asof": str(self.garage_asof),
                "garage_events": [(e["garage"], str(e["date"]), e["cashless"]) for e in self.garage_events],
                "labour": {k: v for k, v in self.labour.items() if "chunk" not in k}, "grievance": {k: v for k, v in self.grievance.items() if k != "chunk"},
                "claim_docs": {k: [c.file for c in v] for k, v in self.claim_docs.items() if any(c.doc_type != "email" for c in v)}}
