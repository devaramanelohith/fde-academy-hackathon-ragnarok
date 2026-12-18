"""The payable amount, worked out in code in the order clause C8 sets, with every rate read from the
governing wording's schedules (registers.py). Language models slip on sums; this does not."""
import datetime as dt

import config
import db


def completed_months(start, end):
    a, b = dt.date.fromisoformat(str(start)[:10]), dt.date.fromisoformat(str(end)[:10])
    return (b.year - a.year) * 12 + b.month - a.month - (1 if b.day < a.day else 0)


def rupees(n):
    """Indian digit grouping: 109200 -> ₹1,09,200."""
    n = int(round(n))
    s = str(abs(n))
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        s = ",".join(parts + [tail])
    return ("-" if n < 0 else "") + "₹" + s


STEMS = {"plastic": "plastic", "rubber": "rubber", "nylon": "nylon", "tyre": "tyre", "tube": "tube", "battery": "batter",
         "fibreglass": "fibreglass", "fiberglass": "fibreglass", "glass": "glass"}


def payable(R, claim_no):
    """Returns a dict with the amount, the steps, the notes and the clauses that decide it; or None."""
    c = db.claim(claim_no)
    if not c:
        return None
    p = db.policy(c["policy_no"])
    items = db.q("select * from claim_items where claim_no = ? order by item_id", claim_no)
    w = R.wording_for(p["start_date"])
    groups, metal, sched_cite = R.schedule_for(p["start_date"])
    addons = {a.strip() for a in (p["addons"] or "").split(",") if a.strip()}
    age = completed_months(p["registration_date"], c["loss_date"])
    notes, steps, cites = [], [], []

    def cite(s):
        if s and s not in cites:
            cites.append(s)

    basis, basis_cites = R.governing_basis(p["start_date"])
    recorded = str(p.get("wording_version") or "").lower().lstrip("v")
    if recorded and recorded != w.version.lstrip("v"):
        notes.append(f"The policy record says wording version {recorded}, but the policy started on {p['start_date']}, "
                     f"so version {w.version[1:]} governs ({basis}). The start date is followed.")
    for b_ in basis_cites:
        cite(b_)

    # Nil Depreciation: the first N claims intimated in the policy year, rejected claims not counted (add-on clause N3).
    nil_dep, nil_reason = False, ""
    if "ZD" in addons:
        limit = R.addon["nil_dep_claims"]
        earlier = db.q("select claim_no from claims where policy_no = ? and status != 'rejected' and "
                       "(intimation_date < ? or (intimation_date = ? and claim_no < ?))",
                       c["policy_no"], c["intimation_date"], c["intimation_date"], claim_no)
        order = len(earlier) + 1
        nil_dep = order <= limit
        cite(R.addon_cite("N3"))
        if nil_dep:
            nil_reason = (f"Nil Depreciation applies: this is claim {order} of the policy year, within the first {limit} "
                          f"(add-on clause N3). Tyres, tubes and batteries are still depreciated (clause N2).")
            cite(R.addon_cite("N1")); cite(R.addon_cite("N2"))
        else:
            nil_reason = (f"Nil Depreciation does not apply: this is claim {order} of the policy year and the add-on covers only the "
                          f"first {limit} (add-on clause N3), so Schedule A applies in full.")
        notes.append(nil_reason)
        reg_age = completed_months(p["registration_date"], p["start_date"])
        if reg_age > 60:
            notes.append(f"Record check: the car was {reg_age // 12} years old when the policy started, and add-on clause N4 allows Nil "
                         "Depreciation only for a car up to 5 years old. The amount follows the policy record; a manager should review it.")
            cite(R.addon_cite("N4"))

    parts_after = labour = consumables = gross = 0.0
    engine_excluded = False
    cons_total = 0.0
    for it in items:
        part, lab = float(it["part_cost"] or 0), float(it["labour_cost"] or 0)
        gross += part + lab
        material = (it["material"] or "").lower()
        category = (it["category"] or "").lower()
        if material == "consumable" or category == "consumable":
            cons_total += part
            labour += lab
            continue
        if c["cause"] == "flood_engine" and category == "engine" and "EP" not in addons:
            engine_excluded = True
            steps.append(f"{it['part_name']}: not payable. Water damage to the engine is excluded without Engine Protect (exception E4).")
            continue
        stem = STEMS.get(material)
        if material == "metal":
            rate = next((pct for lim, pct in metal if age <= lim), metal[-1][1] if metal else 0)
            why = f"metal, car {age} months old"
        elif stem and stem in groups:
            rate, why = groups[stem], material
        else:
            rate, why = 0, f"{material or 'unclassified'}: no rate in Schedule A"
            notes.append(f"Part '{it['part_name']}' has material '{material}', which Schedule A does not list; no depreciation was applied.")
        if (it["action"] or "replace").lower() != "replace":
            rate, why = 0, "repaired, not replaced"
        if nil_dep and stem not in R.addon["excluded"] and not any(x in material for x in R.addon["excluded"]):
            rate, why = 0, f"{material}, Nil Depreciation"
        after = part * (1 - rate / 100.0)
        parts_after += after
        labour += lab
        steps.append(f"{it['part_name']} ({why}): {rupees(part)} less {rate}% = {rupees(after)}; labour {rupees(lab)}")
    cite(w.cite("C3")); cite(sched_cite)

    if cons_total:
        if "CON" in addons:
            cap = w.consumables_cap
            consumables = min(cons_total, cap) if cap else cons_total
            steps.append(f"Consumables: {rupees(cons_total)} used, {rupees(consumables)} paid under the Consumables add-on" +
                         (f" (capped at {rupees(cap)} per claim, clause C4A)" if cap and cons_total > cap else ""))
            cite(w.cite("C4A"))
        else:
            steps.append(f"Consumables: {rupees(cons_total)} not paid, because the policy has no Consumables add-on (clause C4)")
            cite(w.cite("C4"))
    if engine_excluded:
        cite(w.cite("E4"))

    compulsory = next((amt for lim, amt in w.deductibles if (p["engine_cc"] or 0) <= lim), w.deductibles[-1][1] if w.deductibles else 0)
    voluntary = float(p["voluntary_deductible"] or 0)
    cite(w.cite("Schedule B")); cite(w.cite("C5"))
    if voluntary:
        cite(w.cite("C6"))
    idv = float(p["idv"] or 0)
    total_loss = idv > 0 and gross > w.ctl_pct / 100.0 * idv
    if total_loss:
        amount = max(0, round(idv - compulsory - voluntary))
        cite(w.cite("C7"))
        steps = [f"Repair estimate before depreciation {rupees(gross)} exceeds {w.ctl_pct:g}% of the IDV {rupees(idv)} "
                 f"({rupees(w.ctl_pct / 100.0 * idv)}), so this is a constructive total loss (clause C7).",
                 f"IDV {rupees(idv)} less compulsory deductible {rupees(compulsory)} less voluntary deductible {rupees(voluntary)}"]
    else:
        amount = max(0, round(parts_after + labour + consumables - compulsory - voluntary))
        cite(w.cite("C8"))
        steps.append(f"Parts after depreciation {rupees(parts_after)} + labour {rupees(labour)}" +
                     (f" + consumables {rupees(consumables)}" if consumables else "") +
                     f" - compulsory deductible {rupees(compulsory)} ({p['engine_cc']} cc)" +
                     (f" - voluntary deductible {rupees(voluntary)}" if voluntary else "") + f" = {rupees(amount)}")
    recorded_amt = c.get("payable_amount")
    if recorded_amt is not None and abs(float(recorded_amt) - amount) > 1:
        notes.append(f"Record check: the claims table shows a payable amount of {rupees(recorded_amt)}, but the governing wording gives "
                     f"{rupees(amount)}. The rules and the record disagree; a manager should review it.")
    return {"amount": int(amount), "total_loss": total_loss, "wording": w, "version": w.version, "age_months": age, "addons": sorted(addons),
            "steps": steps, "notes": notes, "cites": cites, "claim": c, "policy": p, "gross": gross, "compulsory": compulsory,
            "voluntary": voluntary, "nil_dep": nil_dep, "recorded": recorded_amt, "basis": basis}
