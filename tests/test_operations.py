import json
import os
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from app import store
from app.main import app
from app.security import BoundaryMiddleware

class OperationsTests(unittest.TestCase):
    def test_legacy_migration_preserves_cases_and_reviews(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {"WORKBENCH_DB":directory+"/db"}):
            db = sqlite3.connect(directory+"/db")
            db.executescript("""CREATE TABLE runs(id TEXT PRIMARY KEY,payload TEXT NOT NULL,result TEXT NOT NULL);
            CREATE TABLE reviews(seq INTEGER PRIMARY KEY AUTOINCREMENT,run_id TEXT REFERENCES runs(id),
              case_id TEXT,decision TEXT,note TEXT,created TEXT);""")
            case = {"id":"C:o","priority":"review","codes":["OVER"]}
            db.execute("INSERT INTO runs VALUES (?,?,?)", ("old","{}",json.dumps({"id":"old","cases":[case]})))
            db.execute("INSERT INTO reviews(run_id,case_id,decision,note,created) VALUES (?,?,?,?,?)",
                       ("old","C:o","investigate","check","2026-01-01"))
            db.commit(); db.close()
            self.assertEqual(store.get_case("old","C:o"), case)
            self.assertEqual(store.get_run("old")["reviews"][0]["note"], "check")
            self.assertEqual(store.page_cases("old",0,1,True)["total"], 1)

    def test_auth_and_body_limit(self):
        with patch.dict(os.environ, {"WORKBENCH_API_KEY":"a"*32, "WORKBENCH_MAX_BODY_BYTES":"32"}):
            # Middleware reads configuration when the app starts.
            isolated = FastAPI()
            isolated.add_middleware(BoundaryMiddleware)
            client = TestClient(isolated)
            self.assertEqual(client.post("/api/scenarios/clean").status_code, 401)
            response = client.post("/api/runs", content=b"x"*33, headers={"X-API-Key":"a"*32})
            self.assertEqual(response.status_code, 413)
            self.assertEqual(client.get("/open").status_code, 404)

    def test_production_requires_key(self):
        with patch.dict(os.environ, {"WORKBENCH_ENV":"production","WORKBENCH_API_KEY":""}):
            with self.assertRaises(RuntimeError): BoundaryMiddleware(app)

    def test_review_rejects_blank_note(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {"WORKBENCH_DB":directory+"/db"}):
            client = TestClient(app)
            run = client.post("/api/scenarios/clean").json()
            response = client.post("/api/runs/"+run["id"]+"/reviews",
                json={"case_id":"C-000:service","decision":"dismissed","note":"   "})
            self.assertEqual(response.status_code, 422)

    def test_queue_idempotence_and_worker(self):
        from app.demo import scenario
        from app.worker import process_one
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {"WORKBENCH_DB":directory+"/db"}):
            client = TestClient(app)
            batch = scenario("mixed").model_dump(mode="json")
            job = client.post("/api/jobs", json=batch).json()
            self.assertEqual(client.post("/api/jobs", json=batch).json()["id"], job["id"])
            self.assertTrue(process_one())
            status = client.get("/api/jobs/"+job["id"]).json()
            self.assertEqual(status["state"], "done")
            self.assertIsNotNone(status["run_id"])
            self.assertFalse(process_one())

    def test_stale_worker_cannot_complete_new_lease(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {"WORKBENCH_DB":directory+"/db"}):
            store.enqueue("job", "{}")
            first = store.claim_job(lease_seconds=-1)
            second = store.claim_job()
            self.assertNotEqual(first["token"], second["token"])
            self.assertFalse(store.finish_job("job", first["token"]))
            self.assertTrue(store.finish_job("job", second["token"]))
