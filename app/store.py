import sqlite3
import json
import os
from contextlib import contextmanager
from datetime import datetime, timezone

@contextmanager
def connection():
    path = os.environ.get("WORKBENCH_DB", "workbench.sqlite")
    db = sqlite3.connect(path, timeout=15)
    db.execute("PRAGMA foreign_keys=ON")
    db.executescript("""
    CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY, payload TEXT NOT NULL, result TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS reviews(seq INTEGER PRIMARY KEY AUTOINCREMENT,
      run_id TEXT NOT NULL REFERENCES runs(id), case_id TEXT NOT NULL,
      decision TEXT NOT NULL, note TEXT NOT NULL, created TEXT NOT NULL);
    """)
    try:
        yield db
        db.commit()
    finally:
        db.close()

def save_run(run_id, payload, result):
    with connection() as db:
        db.execute("INSERT OR IGNORE INTO runs VALUES (?,?,?)", (run_id, payload, json.dumps(result)))

def get_run(run_id):
    with connection() as db:
        row = db.execute("SELECT result FROM runs WHERE id=?", (run_id,)).fetchone()
        if not row: return None
        result = json.loads(row[0])
        reviews = db.execute("SELECT case_id,decision,note,created FROM reviews WHERE run_id=? ORDER BY seq",
                             (run_id,)).fetchall()
        result["reviews"] = [dict(zip(("case_id","decision","note","created"), r)) for r in reviews]
        return result

def add_review(run_id, case_id, decision, note):
    with connection() as db:
        db.execute("INSERT INTO reviews(run_id,case_id,decision,note,created) VALUES (?,?,?,?,?)",
                   (run_id, case_id, decision, note, datetime.now(timezone.utc).isoformat()))
