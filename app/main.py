"""HTTP adapter for the revenue control workbench."""
import hashlib
import json
import logging
from pathlib import Path
from typing import Literal

import httpx
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

from . import assistant, store
from .demo import scenario
from .domain import Batch
from .engine import analyze
from .security import BoundaryMiddleware

logger = logging.getLogger(__name__)
ENGINE_VERSION = "controls-v2"
app = FastAPI(title="Revenue Anomaly Workbench", version="2.0.0")
app.add_middleware(BoundaryMiddleware)
STATIC = Path(__file__).parent / "static"
app.mount("/static", StaticFiles(directory=STATIC), name="static")

@app.get("/")
def home():
    return FileResponse(STATIC / "index.html")

@app.get("/health")
def health():
    return {"status": "ok"}

def canonical_batch(batch: Batch) -> str:
    return json.dumps(batch.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))

def content_id(namespace: str, payload: str) -> str:
    return hashlib.sha256((namespace + ":" + payload).encode()).hexdigest()[:24]

def run_batch(batch: Batch):
    payload = canonical_batch(batch)
    run_id = content_id(ENGINE_VERSION, payload)
    existing = store.get_run(run_id, include_cases=False, include_reviews=False)
    if existing:
        return existing
    cases = analyze(batch)
    result = {"id": run_id, "engine_version": ENGINE_VERSION, "as_of": str(batch.as_of),
              "summary": {"obligations": len(cases), "flagged": sum(bool(c["codes"]) for c in cases),
                          "high": sum(c["priority"] == "high" for c in cases)}}
    store.save_run(run_id, payload, result, cases)
    logger.info("analysis completed run=%s obligations=%d", run_id, len(cases))
    return store.get_run(run_id, include_cases=False, include_reviews=False)

def require_run(run_id, include_cases=False):
    result = store.get_run(run_id, include_cases=include_cases, include_reviews=include_cases)
    if result is None:
        raise HTTPException(404, "Run not found")
    return result

def require_case(run_id, case_id):
    case = store.get_case(run_id, case_id)
    if case is None:
        raise HTTPException(404, "Case not found")
    return case

@app.post("/api/runs")
def upload(batch: Batch):
    return run_batch(batch)

@app.post("/api/scenarios/{kind}")
def demo(kind: Literal["clean", "mixed", "cutoff"]):
    return run_batch(scenario(kind))

@app.get("/api/runs/{run_id}")
def read_run(run_id: str, include_cases: bool = True):
    return require_run(run_id, include_cases)

@app.get("/api/runs/{run_id}/cases")
def list_cases(run_id: str, offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=200),
               flagged: bool | None = None):
    require_run(run_id)
    return store.page_cases(run_id, offset, limit, flagged)

class Review(BaseModel):
    case_id: str = Field(min_length=1, max_length=170)
    decision: Literal["investigate", "confirmed", "dismissed"]
    note: str = Field(min_length=1, max_length=2000)

    @field_validator("note")
    @classmethod
    def nonblank_note(cls, value):
        if not value.strip():
            raise ValueError("Review reason is required")
        return value.strip()

@app.post("/api/runs/{run_id}/reviews", status_code=201)
def review(run_id: str, body: Review):
    result = store.add_review(run_id, body.case_id, body.decision, body.note)
    if result is None:
        raise HTTPException(404, "Case not found")
    logger.info("review recorded run=%s case=%s", run_id, body.case_id)
    return result

@app.get("/api/runs/{run_id}/cases/{case_id}/evidence")
def evidence(run_id: str, case_id: str):
    case = require_case(run_id, case_id)
    e = case["evidence"]
    return {"case_id": case_id, "explanation":
        f"Expected {e['expected']} {case['currency']}; recognized {e['recognized']} "
        f"{case['currency']}. Difference {e['difference']}.",
        "policies": case["policies"], "evidence": e, "reviews": store.case_reviews(run_id, case_id),
        "trace": ["Load validated case", "Retrieve relevant control policies", "Assemble evidence for human review"]}

@app.get("/api/capabilities")
def capabilities():
    return {"local_assistant": assistant.configured()}

@app.post("/api/runs/{run_id}/cases/{case_id}/summary")
def summarize_case(run_id: str, case_id: str):
    if not assistant.configured():
        raise HTTPException(503, "Local assistant is not configured")
    case = require_case(run_id, case_id)
    try:
        return assistant.summarize(case)
    except (ValueError, KeyError, IndexError, TypeError, httpx.HTTPError, AttributeError):
        raise HTTPException(502, "Local model unavailable or response invalid")

@app.post("/api/jobs", status_code=202)
def submit_job(batch: Batch):
    payload = canonical_batch(batch)
    job_id = content_id("job:" + ENGINE_VERSION, payload)
    store.enqueue(job_id, payload)
    return store.job_status(job_id)

@app.get("/api/jobs/{job_id}")
def read_job(job_id: str):
    result = store.job_status(job_id)
    if result is None:
        raise HTTPException(404, "Job not found")
    return result
