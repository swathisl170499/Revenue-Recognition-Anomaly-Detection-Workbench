import hashlib
import json
from pathlib import Path
from typing import Literal
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from .domain import Batch
from .demo import scenario
from .engine import analyze
from . import store

app = FastAPI(title="Revenue Anomaly Workbench", version="1.0.0")
STATIC = Path(__file__).parent / "static"
app.mount("/static", StaticFiles(directory=STATIC), name="static")

@app.get("/")
def home():
    return FileResponse(STATIC / "index.html")

@app.get("/health")
def health():
    return {"status": "ok"}

def run_batch(batch: Batch):
    payload = json.dumps(batch.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
    run_id = hashlib.sha256(("engine-v1:" + payload).encode()).hexdigest()[:24]
    existing = store.get_run(run_id)
    if existing: return existing
    cases = analyze(batch)
    result = {"id": run_id, "as_of": str(batch.as_of), "cases": cases,
              "summary": {"obligations": len(cases), "flagged": sum(bool(c["codes"]) for c in cases),
                          "high": sum(c["priority"] == "high" for c in cases)}}
    store.save_run(run_id, payload, result)
    return store.get_run(run_id)

@app.post("/api/runs")
def upload(batch: Batch):
    return run_batch(batch)

@app.post("/api/scenarios/{kind}")
def demo(kind: Literal["clean", "mixed", "cutoff"]):
    return run_batch(scenario(kind))

@app.get("/api/runs/{run_id}")
def read_run(run_id: str):
    result = store.get_run(run_id)
    if result is None: raise HTTPException(404, "Run not found")
    return result

class Review(BaseModel):
    case_id: str = Field(min_length=1, max_length=170)
    decision: Literal["investigate", "confirmed", "dismissed"]
    note: str = Field(min_length=1, max_length=2000)

@app.post("/api/runs/{run_id}/reviews")
def review(run_id: str, body: Review):
    result = read_run(run_id)
    if body.case_id not in {c["id"] for c in result["cases"]}:
        raise HTTPException(404, "Case not found")
    store.add_review(run_id, body.case_id, body.decision, body.note)
    return store.get_run(run_id)

@app.get("/api/runs/{run_id}/cases/{case_id}/evidence")
def evidence(run_id: str, case_id: str):
    result = read_run(run_id)
    case = next((c for c in result["cases"] if c["id"] == case_id), None)
    if case is None: raise HTTPException(404, "Case not found")
    e = case["evidence"]
    return {"case_id": case_id, "explanation":
        f"Expected {e['expected']} {case['currency']}; recognized {e['recognized']} "
        f"{case['currency']}. Difference {e['difference']}.",
        "policies": case["policies"], "evidence": e,
        "trace": ["Load validated case", "Retrieve relevant control policies", "Assemble evidence for human review"]}

from . import assistant
import httpx

@app.get("/api/capabilities")
def capabilities():
    return {"local_assistant": assistant.configured()}

@app.post("/api/runs/{run_id}/cases/{case_id}/summary")
def summarize_case(run_id: str, case_id: str):
    if not assistant.configured(): raise HTTPException(503, "Local assistant is not configured")
    result = read_run(run_id)
    case = next((c for c in result["cases"] if c["id"] == case_id), None)
    if case is None: raise HTTPException(404, "Case not found")
    try:
        return assistant.summarize(case)
    except (ValueError, KeyError, IndexError, TypeError, httpx.HTTPError):
        raise HTTPException(502, "Local model unavailable or response invalid")
