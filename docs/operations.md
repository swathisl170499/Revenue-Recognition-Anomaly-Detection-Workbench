# Operations

## Configuration

| Variable | Default | Purpose |
| --- | --- | --- |
| WORKBENCH_DB | workbench.sqlite | SQLite database path |
| WORKBENCH_ENV | unset | Set production to require a 32-character API key |
| WORKBENCH_API_KEY | unset | Shared API key sent in X-API-Key |
| WORKBENCH_MAX_BODY_BYTES | 8388608 | Maximum HTTP request body |
| LOCAL_LLM_URL | unset | Loopback HTTP OpenAI-compatible base URL |
| LOCAL_LLM_MODEL | unset | Local model identifier |

A shared key is a service-level control. It does not identify individual users or isolate tenants. Use an identity-aware gateway with TLS, per-user authorization, rate limits and audit identity before exposing the service. The UI holds the key in memory only. Do not put secrets in source control.

## Queue

Start the API and worker against the same database file. Submit a batch to POST /api/jobs, then poll GET /api/jobs/{id}. A completed job includes run_id. Fetch GET /api/runs/{run_id}?include_cases=false and page GET /api/runs/{run_id}/cases?limit=50&offset=0. A worker leases a job for 300 seconds, retries up to three times, and fences stale completions. Repeated identical submissions reuse the same job. Failed jobs require operator investigation. A long-running job may be reclaimed after lease expiry. Processing is idempotent by content hash.

## Recovery and observability

Back up SQLite using its online backup API or stop writers before copying the database. Test restores and migrations on a copy. The API logs request IDs, status and duration when INFO logging is enabled. Workers log job failures. Monitor queue age, failure rate, disk usage and model drift externally. Protect database files because they contain source financial data and review notes.

## Production rollout

This implementation is a single-host reference deployment. Add managed storage and a distributed queue for multi-host operation, individual identity and tenant isolation, immutable audit retention, centralized metrics and tracing, TLS, secret rotation, load testing and disaster recovery. Validate accounting policies and model thresholds with qualified accountants. Never treat the model output as an accounting decision.
