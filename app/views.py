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


def overview(engine, user_id, role):
    """Claim counts the asker may see, through the same role-scoped views that guard every model-written query."""
    role = role if role in ("customer",) + STAFF else "customer"
    rows, err = db.run_scoped(user_id or "", role, "select status, count(*) as n from claims group by status order by n desc limit 20")
    by_status = {r["status"]: r["n"] for r in (rows or [])}
    total = sum(by_status.values())
    return {"scope": "All claims in the database" if role in STAFF else "Your own claims only", "total": total, "by_status": by_status,
            "open": total - by_status.get("settled", 0) - by_status.get("rejected", 0), "awaiting_manager": by_status.get("referred", 0),
            "scenario_date": fmt_date(config.TODAY), "error": err}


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
                 "intimation_limit": w.f1_text, "consumables_cap": w.consumables_cap, "current": w is R.current_wording()}
                for w in sorted(R.wordings.values(), key=lambda w: w.effective_from)]
    circulars = []
    for key, rec in R.circulars.items():
        c0 = rec["chunks"][0]
        circulars.append({"number": rec["number"] or c0.title, "date": fmt_date(rec["date"]), "sort": str(rec["date"] or ""), "subject": rec["subject"],
                          "type": SHORT.get(rec["doc_type"], rec["doc_type"]), "file": rec["file"], "in_force": rec["status"] == "in_force",
                          "status_note": c0.status_note, "scanned": c0.modality == "scan_pdf"})
    circulars.sort(key=lambda r: r["sort"], reverse=True)
    endorsements = [{"no": c.extra["endorsement"], "amends": c.extra.get("amends", ""), "change": c.extra.get("change", ""),
                     "effective": fmt_date(c.effective_from), "stated_status": c.extra.get("status_text", ""), "in_force": c.status == "in_force",
                     "status_note": c.status_note} for c in engine.chunks if c.extra.get("endorsement")]
    garages = [{"garage": e["garage"], "date": fmt_date(e["date"]), "sort": str(e["date"]), "cashless": e["cashless"], "source": e["chunk"].file,
                "corrected": bool(e.get("corrected_by"))} for e in R.garage_events]
    garages.sort(key=lambda r: r["sort"], reverse=True)
    return {"as_of": fmt_date(config.TODAY), "documents": docs, "wordings": wordings, "circulars": circulars, "endorsements": endorsements,
            "garage_changes": garages, "garage_register_as_of": fmt_date(R.garage_asof), "garages_listed": len(R.garages)}
