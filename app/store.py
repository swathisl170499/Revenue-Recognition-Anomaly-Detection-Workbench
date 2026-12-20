"""SQLite persistence with atomic run creation and indexed case lookups."""
import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

SCHEMA_VERSION = 2

def encode(value):
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False)

def migrate(db):
    if db.execute("PRAGMA user_version").fetchone()[0] >= SCHEMA_VERSION:
        return
    db.execute("BEGIN IMMEDIATE")
    try:
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version < 1:
            db.execute("CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY, payload TEXT NOT NULL, result TEXT NOT NULL)")
            db.execute("""CREATE TABLE IF NOT EXISTS reviews(seq INTEGER PRIMARY KEY AUTOINCREMENT,
                run_id TEXT NOT NULL REFERENCES runs(id), case_id TEXT NOT NULL,
                decision TEXT NOT NULL, note TEXT NOT NULL, created TEXT NOT NULL)""")
            db.execute("""CREATE TABLE IF NOT EXISTS cases(run_id TEXT NOT NULL REFERENCES runs(id),
                case_id TEXT NOT NULL, position INTEGER NOT NULL, priority TEXT NOT NULL,
                flagged INTEGER NOT NULL, data TEXT NOT NULL, PRIMARY KEY(run_id,case_id))""")
            db.execute("CREATE INDEX IF NOT EXISTS cases_page ON cases(run_id,flagged,position)")
            db.execute("CREATE INDEX IF NOT EXISTS reviews_case ON reviews(run_id,case_id,seq)")
            # Upgrade the original JSON-only schema without losing existing reviews.
            for run_id, raw in db.execute("SELECT id,result FROM runs").fetchall():
                result = json.loads(raw)
                if "cases" in result:
                    for position, case in enumerate(result.pop("cases")):
                        insert_case(db, run_id, position, case)
                    db.execute("UPDATE runs SET result=? WHERE id=?", (encode(result), run_id))
            db.execute("PRAGMA user_version=1")
        if version < 2:
            db.execute("""CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY, payload TEXT NOT NULL,
                state TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0, lease_until REAL,
                run_id TEXT REFERENCES runs(id), error TEXT, created REAL NOT NULL)""")
            db.execute("CREATE INDEX IF NOT EXISTS jobs_queue ON jobs(state,created)")
            db.execute("PRAGMA user_version=2")
        db.commit()
    except Exception:
        db.rollback()
        raise

def insert_case(db, run_id, position, case):
    db.execute("INSERT INTO cases VALUES (?,?,?,?,?,?)", (run_id, case["id"], position,
               case["priority"], int(bool(case["codes"])), encode(case)))

@contextmanager
def connection():
    db = sqlite3.connect(os.environ.get("WORKBENCH_DB", "workbench.sqlite"), timeout=15)
    try:
        db.execute("PRAGMA foreign_keys=ON")
        migrate(db)
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

def save_run(run_id, payload, result, cases):
    with connection() as db:
        cursor = db.execute("INSERT OR IGNORE INTO runs VALUES (?,?,?)", (run_id, payload, encode(result)))
        if cursor.rowcount:
            for position, case in enumerate(cases):
                insert_case(db, run_id, position, case)

def get_run(run_id, include_cases=True, include_reviews=True):
    with connection() as db:
        row = db.execute("SELECT result FROM runs WHERE id=?", (run_id,)).fetchone()
        if not row:
            return None
        result = json.loads(row[0])
        if include_cases:
            result["cases"] = [json.loads(r[0]) for r in db.execute(
                "SELECT data FROM cases WHERE run_id=? ORDER BY position", (run_id,))]
        if include_reviews:
            result["reviews"] = [dict(zip(("case_id","decision","note","created"), r)) for r in db.execute(
                "SELECT case_id,decision,note,created FROM reviews WHERE run_id=? ORDER BY seq", (run_id,))]
        return result

def get_case(run_id, case_id):
    with connection() as db:
        row = db.execute("SELECT data FROM cases WHERE run_id=? AND case_id=?", (run_id, case_id)).fetchone()
        return json.loads(row[0]) if row else None

def page_cases(run_id, offset, limit, flagged=None):
    with connection() as db:
        where, params = "run_id=?", [run_id]
        if flagged is not None:
            where += " AND flagged=?"
            params.append(int(flagged))
        total = db.execute("SELECT COUNT(*) FROM cases WHERE " + where, params).fetchone()[0]
        rows = db.execute("SELECT data FROM cases WHERE " + where + " ORDER BY position LIMIT ? OFFSET ?",
                          [*params, limit, offset])
        return {"items": [json.loads(r[0]) for r in rows], "total": total, "offset": offset, "limit": limit}

def add_review(run_id, case_id, decision, note):
    created = datetime.now(timezone.utc).isoformat()
    with connection() as db:
        cursor = db.execute("""INSERT INTO reviews(run_id,case_id,decision,note,created)
            SELECT run_id,case_id,?,?,? FROM cases WHERE run_id=? AND case_id=?""",
            (decision, note, created, run_id, case_id))
        if not cursor.rowcount:
            return None
    return {"case_id": case_id, "decision": decision, "note": note, "created": created}

def case_reviews(run_id, case_id):
    with connection() as db:
        return [dict(zip(("case_id","decision","note","created"), r)) for r in db.execute(
            "SELECT case_id,decision,note,created FROM reviews WHERE run_id=? AND case_id=? ORDER BY seq",
            (run_id, case_id))]

def enqueue(job_id, payload):
    import time
    with connection() as db:
        db.execute("INSERT OR IGNORE INTO jobs(id,payload,state,created) VALUES (?,?,'queued',?)",
                   (job_id, payload, time.time()))

def job_status(job_id):
    with connection() as db:
        row = db.execute("SELECT id,state,attempts,run_id,CASE WHEN state='failed' THEN error ELSE NULL END FROM jobs WHERE id=?", (job_id,)).fetchone()
        return dict(zip(("id","state","attempts","run_id","error"), row)) if row else None

def claim_job(lease_seconds=300, max_attempts=3):
    import time
    import uuid
    now = time.time()
    token = uuid.uuid4().hex
    with connection() as db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("""UPDATE jobs SET state='failed',error='Worker lease expired'
            WHERE state='running' AND lease_until<=? AND attempts>=?""", (now, max_attempts))
        row = db.execute("""SELECT id,payload FROM jobs WHERE attempts<? AND
            (state='queued' OR (state='running' AND lease_until<=?)) ORDER BY created LIMIT 1""",
            (max_attempts, now)).fetchone()
        if not row:
            return None
        db.execute("UPDATE jobs SET state='running',attempts=attempts+1,lease_until=?,error=? WHERE id=?",
                   (now+lease_seconds, token, row[0]))
        return {"id":row[0], "payload":row[1], "token":token}

def finish_job(job_id, token, run_id=None, max_attempts=3):
    with connection() as db:
        if run_id:
            cursor = db.execute("""UPDATE jobs SET state='done',run_id=?,error=NULL,lease_until=NULL
                WHERE id=? AND state='running' AND error=?""", (run_id, job_id, token))
        else:
            cursor = db.execute("""UPDATE jobs SET state=CASE WHEN attempts>=? THEN 'failed' ELSE 'queued' END,
                error=CASE WHEN attempts>=? THEN 'Processing failed' ELSE NULL END,lease_until=NULL
                WHERE id=? AND state='running' AND error=?""", (max_attempts,max_attempts,job_id,token))
        return bool(cursor.rowcount)
