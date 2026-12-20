# Revenue Anomaly Workbench

An executable financial-control application for reviewing revenue recognition exceptions. It combines deterministic accounting checks, Isolation Forest scoring, evidence retrieval, an optional local LLM, and a human review dashboard.

![Architecture](docs/architecture.svg)

## Run locally

Python 3.12 is recommended.

```bash
python -m venv .venv
source .venv/bin/activate  # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000 . API documentation is at /docs. Select a scenario, inspect a flagged obligation, and record a review. Upload [the example batch](examples/mixed.json) to try the ingestion API.

```bash
python -m unittest discover -s tests -v
python -m app.evaluate
curl -X POST http://127.0.0.1:8000/api/runs -H 'Content-Type: application/json' --data-binary @examples/mixed.json
```

## Business workflow

1. Import contracts, performance obligations, cumulative progress, ledger postings, invoices and receipts at a reporting date.
2. Validate references and amounts. Allocate fixed transaction prices using relative standalone selling prices.
3. Compare cumulative recognized revenue with allocated price multiplied by approved progress. Check duplicate source references and postings beyond the reporting cutoff.
4. Reconcile settled invoices against receipts in the same currency. Cash collection is a separate control from revenue recognition.
5. Rank exceptions using accounting rules and a trained anomaly detector. Retrieve relevant control guidance and display the underlying evidence.
6. An accountant records a decision and reason. Runs and review history persist in SQLite. Reimporting identical content reuses the run.

## Accounting scope

This is a limited implementation inspired by [IFRS 15](https://www.ifrs.org/issued-standards/list-of-standards/ifrs-15-revenue-from-contracts-with-customers/). It assumes approved contracts, identified obligations, fixed prices and independently approved cumulative progress. It does not determine whether a contract qualifies, whether recognition is over time, variable consideration, modifications, principal-versus-agent treatment, taxes, FX or full IFRS/ASC compliance. Amounts use decimal arithmetic and cent rounding. An over/under difference greater than one cent is flagged. Future postings are review candidates, and may be legitimate next-period entries. Cash exceptions are repeated across a contract's obligations for visibility. Partial payments, credit notes and FX need additional controls.

## ML and evaluation

The [Isolation Forest](https://scikit-learn.org/stable/modules/generated/sklearn.ensemble.IsolationForest.html) trains reproducibly on synthetic normal history at startup on first use. Features are normalized recognition deviation, duplicate count, future posting count and a cash exception indicator. Negative decision scores flag unusual observations. The score is not a probability or a determination of fraud. Rule findings remain visible independently of the model.

The included evaluation measures contract-level precision and recall against small, deliberately constructed scenario labels. It is a smoke test, not evidence of real-world accuracy. Before deployment, train and calibrate on approved historical data with time-based holdouts, monitor drift and measure false positives by customer and contract type.

## Evidence and AI

The workflow uses separate validation, control, scoring and evidence retrieval functions. TF-IDF retrieves relevant local control guidance. The evidence endpoint returns a trace of the read-only steps. Optional local LLM summaries are generated only on request and checked for valid policy codes. The model cannot post entries or decide reviews.

To enable an OpenAI-compatible server running on your machine, set these variables before starting the app.

```bash
export LOCAL_LLM_URL=http://127.0.0.1:1234/v1
export LOCAL_LLM_MODEL=your-local-model
```

The URL must be loopback HTTP. The summary receives financial evidence values and policy text. No external model is called by default. Summaries can contain errors and require human verification. The optional integration requires a separately installed compatible model server.

## Container

```bash
docker build -t revenue-workbench .
docker run --rm -p 127.0.0.1:8000:8000 -v revenue-data:/data revenue-workbench
```

## Repository

| Path | Purpose |
| --- | --- |
| app/domain.py | Typed input and allocation |
| app/engine.py | Controls, scoring and retrieval |
| app/assistant.py | Optional local evidence summaries |
| app/store.py | SQLite runs and review history |
| app/main.py | HTTP API |
| app/static/ | Browser dashboard |
| app/demo.py | Reproducible scenarios |
| app/evaluate.py | Synthetic evaluation |
| tests/ | Automated tests |
| examples/ | Upload sample |
| docs/ | Architecture |
| .github/workflows/ | CI checks |

## Deployment boundaries

This is a working reference implementation for local evaluation. It has no authentication, tenant isolation, encryption at rest, immutable audit storage or production monitoring. Do not expose it publicly or upload confidential data. A production rollout needs identity and role-based access, tenant-scoped storage, encrypted transport and storage, request limits, durable audit controls, retention policies, backup and recovery, observability, operational testing and accountant-approved rules. SQLite is appropriate for this local workflow; use a managed transactional database and job queue for concurrent large batches.

## Interview discussion

Demonstrate the mixed scenario, inspect a duplicate or cutoff finding, compare the model signal with the accounting evidence, then record an accountant decision. Explain why an anomaly is a lead for review and how you would evaluate performance on real data. All included data is synthetic.
