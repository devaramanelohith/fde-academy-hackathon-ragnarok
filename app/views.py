"""Read-only views for the web workspace. Nothing here decides an answer: these functions only present what
the engine already knows (which clause a source is, what was ingested, how many claims the asker may see).
The same role rules apply as everywhere else: counts come through role-scoped SQL views, and document text
is scrubbed for the asker's role before it is returned."""
import re

import config
import db
import safety
from corpus import TYPE_LABEL
from ingest import fmt_date

STAFF = ("claims_executive", "claims_manager")
SHORT = {"wording": "Policy wording", "addon_wording": "Add-on wording", "rate_addendum": "Rate card addendum", "circular": "Circular",
         "grievance_policy": "Grievance policy", "manual": "Motor Claims Manual", "sop": "Claims desk SOP", "guideline": "Surveyor guidelines",
         "labour_rate_card": "Labour rate card", "garage_register": "Garage register", "rate_table": "Rate tables",
         "regional_memo": "Regional memo", "bulletin": "Weekly bulletin", "claim_file": "Claim-file document", "siu": "SIU summary",
         "faq": "Customer FAQ", "brochure": "Brochure", "transcript": "Call transcripts", "email": "Approval emails",
         "it_export": "IT export", "notice": "Office notice", "other_insurer": "Another insurer's document", "other": "Other"}


def _index(engine):
    idx = getattr(engine, "_source_index", None)
    if idx is None:
        idx = {"source": {}, "file": {}}
        for c in engine.chunks:
            idx["source"].setdefault(c.source, c)
            idx["file"].setdefault(c.file, c)
        engine._source_index = idx
    return idx


def evidence(engine, sources, role):
    """Each cited source as a card: what kind of document it is, its version and status, and the cited text."""
    idx = _index(engine)
    out = []
    for s in sources or []:
        if s.lower().startswith("database"):
            tables = [t.strip() for t in s.split(":", 1)[1].split(",")] if ":" in s else []
            out.append({"source": s, "group": "database", "title": "Claims database", "locator": ", ".join(tables),
                        "status": "Read-only record of truth for policies, claims, assessed parts, surveys and payments"})
            continue
        base, tail = s, ""
        m = re.match(r"^(.*?)\s*\(((?:no effect|informal|written authorisation)[^)]*)\)$", s)
        if m:
            base, tail = m.group(1), m.group(2)
        ch = idx["source"].get(base) or idx["file"].get(base.split(",")[0].strip())
        if ch is None:
            out.append({"source": s, "group": "rule", "title": base, "locator": "", "status": tail})
            continue
        today_in_force = ch.status == "in_force"
        if tail.startswith("no effect"):
            group = "no_effect"
        elif ch.authority <= 20:
            group = "informal"
        elif ch.doc_type in ("claim_file", "siu", "email"):
            group = "claim_file"
        else:
            group = "rule"
        item = {"source": s, "group": group, "file": ch.file, "locator": ch.locator, "title": SHORT.get(ch.doc_type, ch.doc_type),
                "kind": TYPE_LABEL.get(ch.doc_type, ch.doc_type), "version": ch.version[1:] if re.fullmatch(r"v\d+", ch.version or "") else "",
                "document_title": ch.title, "modality": ch.modality,
                "status": ("In force" if today_in_force else "No effect today"), "status_note": ch.status_note,
                "restricted": bool(ch.restricted)}
        if group == "rule" and not today_in_force:
            item["status"] = "Cited as in force on the date asked about"
        if ch.read_note and ("scan" in ch.read_note or "image" in ch.read_note or "disagrees" in ch.read_note or "Whisper" in ch.read_note
                             or "tracked" in ch.read_note or "Hidden" in ch.read_note or "formula" in ch.read_note):
            item["read_note"] = ch.read_note
        show_text = not (ch.restricted and role != "claims_manager") and not (ch.doc_type in ("claim_file", "siu", "email") and role not in STAFF)
        if show_text:
            item["excerpt"] = safety.scrub(ch.text[:700] + ("…" if len(ch.text) > 700 else ""), role)
        out.append(item)
    return out


def _scoped_rows(user_id, role, sql):
    rows, err = db.run_scoped(user_id or "", role, sql)
    return rows or []


def overview(engine, user_id, role):
    """Counts and amounts the asker may see, through the same role-scoped views that guard every model-written
    query: a customer's figures cover only their own claims, and a fraud flag exists only in a manager's view."""
    role = role if role in ("customer",) + STAFF else "customer"
    q = lambda sql: _scoped_rows(user_id, role, sql)
    one = lambda sql: (list((q(sql) or [{}])[0].values()) or [0])[0] or 0
    by_status = {r["status"]: r["n"] for r in q("select status, count(*) as n from claims group by status order by n desc limit 20")}
    total = sum(by_status.values())
    out = {"scope": "All claims in the database" if role in STAFF else "Your own claims only", "total": total, "by_status": by_status,
           "open": total - by_status.get("settled", 0) - by_status.get("rejected", 0), "awaiting_manager": by_status.get("referred", 0),
           "scenario_date": fmt_date(config.TODAY), "error": None}
    out["by_cause"] = {r["cause"]: r["n"] for r in q("select cause, count(*) as n from claims group by cause order by n desc limit 10")}
    out["by_month"] = [{"month": r["m"], "n": r["n"]} for r in q("select substr(intimation_date, 1, 7) as m, count(*) as n from claims group by m order by m limit 36")]
    out["exposure"] = {
        "approved_unpaid": one("select sum(payable_amount) from claims where status = 'approved'"),
        "approved_unpaid_claims": by_status.get("approved", 0),
        "paid": one("select sum(amount) from payments"),
        "paid_claims": by_status.get("settled", 0),
        "open_estimates": one("select sum(estimate_amount) from claims where status in ('intimated', 'surveyed', 'assessed', 'referred')"),
        "open_estimate_claims": sum(by_status.get(k, 0) for k in ("intimated", "surveyed", "assessed", "referred")),
    }
    if role in STAFF:
        out["by_city"] = [{"city": r["loss_city"], "n": r["n"]} for r in q("select loss_city, count(*) as n from claims group by loss_city order by n desc limit 8")]
        ex = [{"key": "referred", "label": "Awaiting a Claims Manager", "count": by_status.get("referred", 0),
               "detail": "Status 'referred', usually a late intimation (wording clause F1, SOP section 3).", "filter": {"status": "referred"}},
              {"key": "flood_open", "label": "Open flood claims", "count": one("select count(*) from claims where cause like 'flood%' and status not in ('settled', 'rejected')"),
               "detail": "Relief circulars and approval limits may differ for these claims.", "filter": {"cause": "flood"}}]
        if role == "claims_manager":
            ex.append({"key": "fraud_open", "label": "Open claims with a fraud flag", "count": one("select count(*) from claims where fraud_flag = 1 and status not in ('settled', 'rejected')"),
                       "detail": "Visible to Claims Managers only (Motor Claims Manual 10.3).", "filter": {"fraud": "1"}})
        unreadable = [d.rel for d in engine.docs if d.flags.get("unreadable")]
        mism = [d.file for d in engine.docs if d.flags.get("text_layer_mismatch")]
        ex.append({"key": "unreadable", "label": "Documents that could not be read", "count": len(unreadable), "detail": "; ".join(unreadable) or "None", "page": "knowledge"})
        ex.append({"key": "mismatch", "label": "Scans whose hidden text layer disagrees with the image", "count": len(mism), "detail": "; ".join(mism) or "None", "page": "knowledge"})
        out["exceptions"] = ex
    return out


CAUSES = ("collision", "flood_body", "flood_engine")
STATUSES = ("intimated", "surveyed", "assessed", "approved", "settled", "rejected", "referred")


def claims(engine, user_id, role, q="", status="", cause="", city="", fraud="", page=1, size=25):
    """A page of claims the asker may see. The query runs on the role-scoped views with bound parameters, so a customer
    gets only their own claims and the fraud flag is NULL for everyone but a Claims Manager."""
    role = role if role in ("customer",) + STAFF else "customer"
    where, args = [], []
    q = re.sub(r"[^A-Za-z0-9-]", "", q or "")[:30]
    if q:
        where.append("(c.claim_no like ? or c.policy_no like ? or c.garage_id like ?)")
        args += [f"%{q}%"] * 3
    if status in STATUSES:
        where.append("c.status = ?"); args.append(status)
    if cause == "flood":
        where.append("c.cause like 'flood%'")
    elif cause in CAUSES:
        where.append("c.cause = ?"); args.append(cause)
    if city and city in engine.cities:
        where.append("c.loss_city = ?"); args.append(city)
    if fraud == "1" and role == "claims_manager":
        where.append("c.fraud_flag = 1")
    clause = (" where " + " and ".join(where)) if where else ""
    size = max(5, min(int(size or 25), 100)); page = max(1, int(page or 1))
    con = db.scoped(user_id or "", role)
    try:
        total = con.execute(f"select count(*) from claims c{clause}", args).fetchone()[0]
        rows = [dict(r) for r in con.execute(
            "select c.claim_no, c.policy_no, c.status, c.cause, c.loss_city, c.loss_date, c.intimation_date, c.estimate_amount, c.payable_amount, "
            "c.garage_id, c.mode, c.fraud_flag, p.make, p.model from claims c join policies p on p.policy_no = c.policy_no"
            f"{clause} order by c.intimation_date desc, c.claim_no limit ? offset ?", args + [size, (page - 1) * size])]
    finally:
        con.close()
    for r in rows:
        if role != "claims_manager":
            r.pop("fraud_flag", None)
    return {"total": total, "page": page, "size": size, "rows": rows, "statuses": list(STATUSES), "causes": list(CAUSES),
            "cities": sorted(engine.cities) if role in STAFF else [], "scope": "All claims" if role in STAFF else "Your own claims"}


def knowledge(engine, role):
    """What was ingested and which rules are in force, for the desk's own staff."""
    if role not in STAFF:
        return {"restricted": True}
    counts = {}
    for c in engine.chunks:
        counts[c.file] = counts.get(c.file, 0) + 1
    docs = []
    for info in engine.infos:
        d = info.doc
        docs.append({"file": d.file, "folder": d.rel.rsplit("/", 1)[0] if "/" in d.rel else "", "type": SHORT.get(info.doc_type, info.doc_type),
                     "doc_type": info.doc_type, "modality": d.modality, "status": "In force" if info.status == "in_force" else "No effect",
                     "status_note": info.status_note, "chunks": counts.get(d.file, 0), "restricted": bool(info.restricted),
                     "read_notes": list(d.notes), "unreadable": bool(d.flags.get("unreadable")),
                     "flags": [k for k in ("text_layer_mismatch", "tracked_changes", "hidden_sheets", "formulas_computed", "protected", "damaged",
                                           "has_image_text") if d.flags.get(k)]})
    R = engine.R
    wordings = [{"version": w.version[1:], "file": w.file, "from": fmt_date(w.effective_from), "to": fmt_date(getattr(w, "effective_to", None)) or "onwards",
                 "intimation_limit": w.f1_text, "consumables_cap": w.consumables_cap, "current": w is R.current_wording(),
                 "plastic_pct": w.groups.get("plastic"), "tyre_pct": w.groups.get("tyre"), "fibreglass_pct": w.groups.get("fibreglass"),
                 "glass_pct": w.groups.get("glass"), "deductibles": [{"up_to_cc": (None if lim == float("inf") else lim), "amount": amt} for lim, amt in w.deductibles],
                 "total_loss_pct": w.ctl_pct, "metal": [{"up_to_months": (None if lim == float("inf") else lim), "pct": pct} for lim, pct in w.metal]}
                for w in sorted(R.wordings.values(), key=lambda w: w.effective_from)]
    addenda = [{"from": fmt_date(a["from"]), "file": a["file"], "plastic_pct": a["groups"].get("plastic"), "fibreglass_pct": a["groups"].get("fibreglass"),
                "tyre_pct": a["groups"].get("tyre")} for a in R.addenda]
    circulars = []
    for key, rec in R.circulars.items():
        c0 = rec["chunks"][0]
        circulars.append({"number": rec["number"] or c0.title, "date": fmt_date(rec["date"]), "sort": str(rec["date"] or ""), "subject": rec["subject"],
                          "type": SHORT.get(rec["doc_type"], rec["doc_type"]), "file": rec["file"], "in_force": rec["status"] == "in_force",
                          "status_note": c0.status_note, "scanned": c0.modality == "scan_pdf",
                          "withdrawn_by": rec.get("withdrawn_by"), "withdrawn_on": fmt_date(rec.get("withdrawn_on")), "lapses_on": fmt_date(rec.get("lapses_on")),
                          "withdraws": [k2 for k2, r2 in R.circulars.items() if r2.get("withdrawn_by") == rec["number"]],
                          "refers_to": sorted({key2 for ch in rec["chunks"] for kind, key2 in ch.refs if kind == "circular" and key2 != rec["number"]})})
    circulars.sort(key=lambda r: r["sort"], reverse=True)
    endorsements = [{"no": c.extra["endorsement"], "amends": c.extra.get("amends", ""), "change": c.extra.get("change", ""),
                     "effective": fmt_date(c.effective_from), "stated_status": c.extra.get("status_text", ""), "in_force": c.status == "in_force",
                     "status_note": c.status_note} for c in engine.chunks if c.extra.get("endorsement")]
    garages = [{"garage": e["garage"], "date": fmt_date(e["date"]), "sort": str(e["date"]), "cashless": e["cashless"], "source": e["chunk"].file,
                "corrected": bool(e.get("corrected_by"))} for e in R.garage_events]
    garages.sort(key=lambda r: r["sort"], reverse=True)
    return {"as_of": fmt_date(config.TODAY), "documents": docs, "wordings": wordings, "addenda": addenda, "circulars": circulars, "endorsements": endorsements,
            "garage_changes": garages, "garage_register_as_of": fmt_date(R.garage_asof), "garages_listed": len(R.garages)}
