import os
import tempfile
import unittest
from decimal import Decimal
from unittest.mock import patch
from fastapi.testclient import TestClient
from pydantic import ValidationError
from app.demo import scenario
from app.domain import Batch, Contract, Obligation, allocate
from app.engine import analyze
from app.main import app

class WorkbenchTests(unittest.TestCase):
    def test_allocation_preserves_cents(self):
        c = Contract(id="C", currency="EUR", transaction_price="10.00", obligations=[
            Obligation(id=str(i), standalone_price="1", progress="1") for i in range(3)])
        self.assertEqual(list(allocate(c).values()), [Decimal("3.33"), Decimal("3.33"), Decimal("3.34")])

    def test_clean_and_mixed(self):
        self.assertTrue(all(not c["codes"] for c in analyze(scenario("clean"))))
        codes = {code for c in analyze(scenario("mixed")) for code in c["codes"]}
        self.assertTrue({"OVER", "UNDER", "DUPLICATE", "CUTOFF", "CASH", "ML"} <= codes)

    def test_cutoff(self):
        c = next(c for c in analyze(scenario("cutoff")) if c["id"] == "C-005:service")
        self.assertEqual(c["evidence"]["recognized"], "0")
        self.assertIn("CUTOFF", c["codes"])

    def test_invalid_references_and_duplicates(self):
        data = scenario().model_dump(mode="json")
        data["postings"][0]["contract_id"] = "missing"
        with self.assertRaises(ValidationError): Batch.model_validate(data)
        data = scenario().model_dump(mode="json")
        data["contracts"].append(data["contracts"][0])
        with self.assertRaises(ValidationError): Batch.model_validate(data)

    def test_api_persistence_and_review(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {"WORKBENCH_DB":tmp+"/test.sqlite"}):
            client = TestClient(app)
            self.assertEqual(client.get("/").status_code, 200)
            self.assertEqual(client.get("/health").json()["status"], "ok")
            run = client.post("/api/scenarios/mixed").json()
            rid = run["id"]
            self.assertEqual(client.post("/api/scenarios/mixed").json()["id"], rid)
            case = client.get(f"/api/runs/{rid}/cases?limit=1").json()["items"][0]["id"]
            self.assertEqual(client.get(f"/api/runs/{rid}/cases/{case}/evidence").status_code, 200)
            result = client.post(f"/api/runs/{rid}/reviews", json={"case_id":case,"decision":"investigate","note":"Check source"})
            self.assertEqual(result.status_code, 201)
            self.assertEqual(client.get(f"/api/runs/{rid}").json()["reviews"][0]["note"], "Check source")
            self.assertEqual(client.get(f"/api/runs/{rid}/cases?limit=2&flagged=true").json()["items"][0]["priority"], "high")
            self.assertEqual(client.get(f"/api/runs/{rid}/cases?limit=201").status_code, 422)
            self.assertEqual(client.post(f"/api/runs/{rid}/reviews", json={"case_id":"missing","decision":"confirmed","note":"x"}).status_code, 404)
            self.assertEqual(client.post("/api/runs", json={}).status_code, 422)
            self.assertEqual(client.get("/api/runs/missing").status_code, 404)

if __name__ == "__main__":
    unittest.main()
