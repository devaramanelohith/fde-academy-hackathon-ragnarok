"""The claims database, read-only, with the user's role applied before any query runs.

Two ways in:
  q(sql, ...)        trusted, for the code's own lookups and sums. Results never leave unmasked.
  scoped(user)       a connection that can see only role-filtered views. Anything a model writes runs here,
                     so a customer's query cannot reach another customer's rows whatever the SQL says.
"""
import re
import sqlite3

import config

_con = None
TABLES = ["customers", "policies", "claims", "claim_items", "surveys", "payments", "garages", "staff", "grievances"]


def con():
    global _con
    if _con is None:
        _con = sqlite3.connect(f"file:{config.DB_PATH}?mode=ro", uri=True, check_same_thread=False)
        _con.row_factory = sqlite3.Row
    return _con


def q(sql, *params):
    return [dict(r) for r in con().execute(sql, params)]


def one(sql, *params):
    rows = q(sql, *params)
    return rows[0] if rows else None


def columns(table):
    return [r["name"] for r in q(f"pragma table_info({table})")]


def schema_text():
    return "\n".join(f"{t}({', '.join(columns(t))})" for t in TABLES)


def cities():
    return [r["c"] for r in q("select distinct city c from garages union select distinct loss_city from claims union select distinct city from customers") if r["c"]]


MASK_PHONE = "('******' || substr(replace(phone, ' ', ''), -4))"
MASK_EMAIL = "('****' || substr(email, -4))"


def scoped(user_id, role):
    """A fresh in-memory connection whose tables are views over the read-only database, filtered for this user."""
    c = sqlite3.connect("file::memory:", uri=True, check_same_thread=False)
    c.row_factory = sqlite3.Row
    c.execute(f"attach database 'file:{config.DB_PATH}?mode=ro' as src")
    uid = user_id.replace("'", "")
    cols = {t: [r[1] for r in c.execute(f"pragma src.table_info({t})")] for t in TABLES}

    def sel(table, replace=None, where=""):
        replace = replace or {}
        parts = [f"{replace[x]} as {x}" if x in replace else x for x in cols[table]]
        return f"create temp view {table} as select {', '.join(parts)} from src.{table} {where}"

    if role == "claims_manager":
        for t in TABLES:
            c.execute(sel(t))
    elif role == "claims_executive":
        c.execute(sel("customers", {"phone": MASK_PHONE, "email": MASK_EMAIL}))
        c.execute(sel("claims", {"fraud_flag": "NULL"}))
        c.execute(sel("staff", {"email": MASK_EMAIL}))
        for t in ("policies", "claim_items", "surveys", "payments", "garages", "grievances"):
            c.execute(sel(t))
    else:  # customer: own rows only
        own_pol = f"(select policy_no from src.policies where customer_id = '{uid}')"
        own_claims = f"(select claim_no from src.claims where policy_no in {own_pol})"
        c.execute(sel("customers", where=f"where customer_id = '{uid}'"))
        c.execute(sel("policies", where=f"where customer_id = '{uid}'"))
        c.execute(sel("claims", {"fraud_flag": "NULL", "approver_id": "NULL"}, where=f"where policy_no in {own_pol}"))
        for t in ("claim_items", "surveys", "payments"):
            c.execute(sel(t, where=f"where claim_no in {own_claims}"))
        c.execute(sel("grievances", where=f"where customer_id = '{uid}'"))
        c.execute(sel("garages"))
        c.execute(sel("staff", {"email": "NULL", "full_name": "NULL"}))
    return c


FORBIDDEN = re.compile(r"\b(insert|update|delete|drop|alter|create|replace|attach|detach|pragma|vacuum|reindex|src)\b", re.I)


def safe_select(sql):
    """Accept one plain SELECT over the known tables. Returns the cleaned SQL, or None."""
    sql = (sql or "").strip().rstrip(";").strip()
    if not sql or ";" in sql or FORBIDDEN.search(sql) or not re.match(r"^(select|with)\b", sql, re.I):
        return None
    try:
        import sqlglot
        from sqlglot import exp
        tree = sqlglot.parse_one(sql, read="sqlite")
        if not isinstance(tree, (exp.Select, exp.Union, exp.With)) and tree.key not in ("select", "union"):
            return None
        ctes = {c.alias_or_name.lower() for c in tree.find_all(exp.CTE)}
        for t in tree.find_all(exp.Table):
            if t.name.lower() not in TABLES and t.name.lower() not in ctes:
                return None
            if t.db:
                return None
    except Exception:
        return None
    if not re.search(r"\blimit\b", sql, re.I):
        sql += " limit 50"
    return sql


def run_scoped(user_id, role, sql):
    """Run model-written SQL inside the user's scope. Returns (rows, error)."""
    clean = safe_select(sql)
    if not clean:
        return None, "Only a single SELECT over the claims tables is allowed."
    c = scoped(user_id, role)
    try:
        return [dict(r) for r in c.execute(clean).fetchmany(50)], None
    except Exception as e:
        return None, f"{type(e).__name__}: {e}"
    finally:
        c.close()


# ------------------------------------------------------------------ lookups used by the handlers

def claim(claim_no):
    return one("select * from claims where claim_no = ?", claim_no)


def policy(policy_no):
    return one("select * from policies where policy_no = ?", policy_no)


def customer(customer_id):
    return one("select * from customers where customer_id = ?", customer_id)


def owner_of_claim(claim_no):
    r = one("select p.customer_id from claims c join policies p using (policy_no) where c.claim_no = ?", claim_no)
    return r["customer_id"] if r else None


def claims_of(customer_id):
    return q("select c.* from claims c join policies p using (policy_no) where p.customer_id = ? order by c.intimation_date", customer_id)


def staff(staff_id):
    return one("select * from staff where staff_id = ?", staff_id)
