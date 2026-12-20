# Use cases and acceptance criteria

| Scenario | Input | Expected result | Review action |
| --- | --- | --- | --- |
| Clean close | Approved progress matches ledger | No rule finding | Sample as control |
| Over-recognition | Ledger exceeds allocation × progress | OVER, high priority | Verify progress and posting |
| Duplicate ingestion | Repeated source reference on current postings | DUPLICATE | Check ERP source document |
| Period cutoff | Posting dated after reporting date | CUTOFF, excluded from current total | Confirm intended period |
| Settlement mismatch | Settled invoice differs from matching-currency receipts | CASH | Investigate bank feed |
| Unusual pattern | Feature vector falls below model threshold | ML | Inspect evidence and rules |
| Invalid source | Unknown obligation or duplicate entity ID | HTTP 422 | Correct source batch |
| Large batch | Submit to job queue with worker running | Job progresses to done or failed | Retrieve run by ID |
| Review | Valid case, decision and reason | Append review event | Inspect history |
| Unauthorized API | Missing configured key | HTTP 401 | Supply authorized key |

A finding can have multiple codes. A future posting can be valid for the next period. A cash mismatch does not by itself imply a revenue misstatement.
