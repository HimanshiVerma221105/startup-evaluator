import json, os, sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs(
  run_id TEXT PRIMARY KEY, status TEXT NOT NULL, idea_json TEXT NOT NULL,
  state_json TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS audit_log(
  id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT NOT NULL, action TEXT NOT NULL,
  who TEXT NOT NULL, note TEXT, ts TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS competitors(
  id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT NOT NULL,
  name TEXT, url TEXT, pricing TEXT, positioning TEXT);
"""

def _now() -> str:
    return datetime.now(timezone.utc).isoformat()

@contextmanager
def conn():
    path = Path(os.getenv("DATABASE_URL", "sqlite:///./data/app.db").replace("sqlite:///", "", 1))
    path.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(path, timeout=10)
    c.row_factory = sqlite3.Row
    try:
        yield c
        c.commit()          # an exception skips this, so the transaction rolls back
    finally:
        c.close()

def init():
    with conn() as c:
        c.executescript(SCHEMA)

def create_run(run_id: str, idea) -> None:
    with conn() as c:
        c.execute("INSERT INTO runs(run_id,status,idea_json,created_at,updated_at) VALUES(?,?,?,?,?)",
                  (run_id, "running", idea.model_dump_json(), _now(), _now()))

def save_state(run_id: str, state) -> None:
    """Only updates runs still 'running', so it can't overwrite a stale-recovery or a decision."""
    with conn() as c:
        c.execute("UPDATE runs SET status=?, state_json=?, updated_at=? WHERE run_id=? AND status='running'",
                  (state.status, state.model_dump_json(), _now(), run_id))

def set_failed(run_id: str) -> None:
    with conn() as c:
        c.execute("UPDATE runs SET status='failed', updated_at=? WHERE run_id=? AND status='running'",
                  (_now(), run_id))

def load(run_id: str) -> dict | None:
    with conn() as c:
        row = c.execute("SELECT * FROM runs WHERE run_id=?", (run_id,)).fetchone()
        if not row:
            return None
        audit = [dict(a) for a in c.execute(
            "SELECT action, who, note, ts FROM audit_log WHERE run_id=? ORDER BY id", (run_id,))]
    state = json.loads(row["state_json"]) if row["state_json"] else {}
    state["status"] = row["status"]            # the column is the source of truth
    return {"run_id": run_id, "status": row["status"], "created_at": row["created_at"],
            "state": state, "audit": audit}

def decide(run_id: str, action: str, who: str, note: str = "") -> str | None:
    """Atomic human decision. Returns the new status, or None if the run was not awaiting approval."""
    new = "approved" if action == "approve" else "rejected"
    with conn() as c:
        row = c.execute("SELECT state_json FROM runs WHERE run_id=? AND status='awaiting_approval'",
                        (run_id,)).fetchone()
        cur = c.execute("UPDATE runs SET status=?, updated_at=? WHERE run_id=? AND status='awaiting_approval'",
                        (new, _now(), run_id))
        if cur.rowcount != 1:
            return None
        c.execute("INSERT INTO audit_log(run_id,action,who,note,ts) VALUES(?,?,?,?,?)",
                  (run_id, action, who, note, _now()))
        if new == "approved":                  # the consequential data write
            comps = (json.loads(row["state_json"]).get("competition") or {}).get("competitors") or []
            for k in comps:
                c.execute("INSERT INTO competitors(run_id,name,url,pricing,positioning) VALUES(?,?,?,?,?)",
                          (run_id, k["name"], k["url"], k.get("pricing", ""), k["positioning"]))
    return new

def mark_stale_failed() -> int:
    with conn() as c:
        return c.execute("UPDATE runs SET status='failed' WHERE status='running'").rowcount

def purge_old(days: int = 30) -> int:
    """Retention policy. The audit log keeps no idea text, so it can stay."""
    cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    with conn() as c:
        c.execute("DELETE FROM competitors WHERE run_id IN (SELECT run_id FROM runs WHERE created_at<?)", (cutoff,))
        return c.execute("DELETE FROM runs WHERE created_at<?", (cutoff,)).rowcount
