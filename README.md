# Revenue Recognition & Anomaly Detection Workbench

A production-oriented reference application for financial control teams. Import approved contract and ledger data, detect recognition exceptions, review evidence and record accountant decisions. The application includes a browser dashboard, API, durable worker, ML scoring and optional local AI summaries.

![Architecture](docs/architecture.svg)

## Quick start

Python 3.12 is recommended.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000 for the dashboard and /docs for the API. Choose Mixed anomalies, inspect a case and save a review. Upload [examples/mixed.json](examples/mixed.json) to try your own copy of the sample.

For the background queue, start a second terminal with the same environment and database path.

```bash
python -m app.worker
```

Or run both services in containers.

```bash
docker compose up --build
```

The compose configuration binds the UI to loopback and shares a named SQLite volume. Stop with `docker compose down`. Removing the volume also removes stored data.

## Architecture

The HTTP boundary enforces request limits and optional API-key authentication. Typed validation checks references before the control engine allocates fixed prices and evaluates postings. The engine scores cases with a versioned Isolation Forest and retrieves local policy guidance. Runs, indexed cases, reviews and leased jobs are persisted in SQLite. An optional local LLM summarizes evidence on explicit request.

The [editable architecture diagram](docs/architecture.mmd) describes the synchronous and worker paths. The worker uses leases and bounded retries. Content hashes deduplicate identical batches within an engine version. Individual case reads and paginated lists avoid loading entire runs for routine review.

## Business use cases

| Use case | Control | Outcome |
| --- | --- | --- |
| Over-recognition | Compare cumulative ledger amount with allocated price × progress | High-priority case |
| Duplicate ingestion | Detect repeated source references on current postings | High-priority case |
| Period cutoff | Exclude future-dated postings from current totals | Review candidate |
| Cash reconciliation | Compare settled invoices with same-currency receipts | Settlement exception |
| Unusual pattern | Score recognition and control features | ML review signal |
| Accountant review | Record decision and reason | Persistent review history |

See [acceptance criteria](docs/use-cases.md) and [operations guide](docs/operations.md).

## API examples

Run synchronously and page flagged cases.

```bash
curl -X POST http://127.0.0.1:8000/api/runs \
  -H 'Content-Type: application/json' --data-binary @examples/mixed.json
curl 'http://127.0.0.1:8000/api/runs/RUN_ID/cases?flagged=true&limit=50&offset=0'
curl 'http://127.0.0.1:8000/api/runs/RUN_ID/cases/C-003:service/evidence'
curl -X POST http://127.0.0.1:8000/api/runs/RUN_ID/reviews \
  -H 'Content-Type: application/json' \
  -d '{"case_id":"C-003:service","decision":"investigate","note":"Verify approved progress"}'
```

For asynchronous processing, submit the same payload to `POST /api/jobs`. Poll `GET /api/jobs/JOB_ID` until done or failed. The completed response contains `run_id`. With an API key configured, send `X-API-Key` on every /api request.

## Repository structure

| Component | Responsibility |
| --- | --- |
| app/domain.py | Input schemas, reference validation and allocation |
| app/controls.py | Recognition, cutoff, duplicate and cash controls |
| app/scoring.py | Synthetic baseline and ML scoring |
| app/policies.py | Cached policy retrieval |
| app/engine.py | Analysis orchestration |
| app/store.py | Indexed persistence, migrations and job leases |
| app/worker.py | Background processing |
| app/security.py | HTTP boundary controls |
| app/assistant.py | Optional local evidence summarization |
| app/main.py | HTTP endpoints |
| app/static/ | Review dashboard |
| tests/ | Automated regression and operations tests |
| docs/ | Architecture, use cases and operations |

## Accounting scope

The allocation approach is inspired by [IFRS 15](https://www.ifrs.org/issued-standards/list-of-standards/ifrs-15-revenue-from-contracts-with-customers/). Inputs must contain approved fixed prices, identified obligations and cumulative progress. Allocation uses relative standalone selling prices with cent rounding. Differences greater than one cent are flagged.

The application does not determine contract eligibility, recognition method, variable consideration, modifications, tax, foreign exchange or full accounting compliance. A future posting may be legitimate in the next period. Cash settlement is independent of revenue recognition. Partial payments, credit notes and FX require additional controls. Cash exceptions are attached to each obligation for visibility, with up to 20 invoice examples per case.

## ML and AI

The [Isolation Forest](https://scikit-learn.org/stable/modules/generated/sklearn.ensemble.IsolationForest.html) uses a reproducible synthetic baseline. Features include normalized recognition deviation, duplicate count, future posting count and a cash exception indicator. Negative decision scores flag unusual cases. The score is not a probability or evidence of fraud. Rule findings remain available independently of ML.

The synthetic evaluation checks contract-level precision and recall on constructed scenarios. Validate on time-separated, accountant-labelled historical data before relying on the model. Monitor drift and false positives by contract type.

Policy retrieval uses a small approved local corpus with TF-IDF. To enable optional AI summaries, configure a separately running OpenAI-compatible local server.

```bash
export LOCAL_LLM_URL=http://127.0.0.1:1234/v1
export LOCAL_LLM_MODEL=your-local-model
```

Only loopback HTTP endpoints are accepted. The summarizer receives evidence values and policies, validates returned policy codes and cannot post ledger entries or save decisions. AI output requires human verification.

## Testing

```bash
python -m unittest discover -s tests -v
python -m app.evaluate
node --check app/static/app.js
```

CI runs the Python tests and synthetic evaluation on pushes and pull requests. Tests cover allocation, validation, recognition, persistence, migration, access controls, request limits, review decisions, worker leases and AI response validation.

## Deployment boundaries

This is a single-host reference implementation. Set `WORKBENCH_ENV=production` and a strong `WORKBENCH_API_KEY` of at least 32 characters to require service-level authentication. Keep secrets outside the repository. The UI accepts the key in memory.

For real financial data, add individual identity, role and tenant isolation, TLS, rate limiting, encryption at rest, immutable audit storage, backups, metrics, load tests and accountant-approved policies. Use managed transactional storage and a distributed queue for multi-host deployments. SQLite and a shared API key alone are insufficient for a multi-tenant production service. Never upload confidential data to an unapproved deployment.
