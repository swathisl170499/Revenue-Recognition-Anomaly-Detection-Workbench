"""Read-only accounting controls, anomaly scoring and evidence retrieval."""
from collections import defaultdict
from decimal import Decimal
from functools import lru_cache
import numpy as np
from sklearn.ensemble import IsolationForest
from sklearn.feature_extraction.text import TfidfVectorizer
from .domain import Batch, allocate

POLICIES = {
    "OVER": "Compare cumulative recognized revenue with approved obligation allocation times measured progress.",
    "UNDER": "Investigate shortfalls against approved cumulative progress at the reporting date.",
    "CUTOFF": "Exclude postings after the reporting date and inspect their period assignment.",
    "DUPLICATE": "Repeated source references can indicate duplicate ledger ingestion.",
    "CASH": "Reconcile settled invoices to receipts in the same currency. Cash is independent of revenue.",
    "ML": "An unusual combination of features warrants review. The model score is not proof of misstatement.",
}

@lru_cache(maxsize=1)
def model():
    # Independent synthetic normal history. No scenario labels enter training.
    rng = np.random.default_rng(72)
    history = np.column_stack([
        np.abs(rng.normal(0, .012, 1200)),
        np.zeros(1200), np.zeros(1200), np.abs(rng.normal(0, .008, 1200))
    ])
    return IsolationForest(n_estimators=120, contamination=.02, random_state=42).fit(history)

@lru_cache(maxsize=128)
def retrieve(codes):
    keys = list(POLICIES)
    if not codes:
        return []
    docs = list(POLICIES.values())
    matrix = TfidfVectorizer().fit_transform(docs)
    query = TfidfVectorizer().fit(docs)  # same vocabulary and ordering
    vector = query.transform([" ".join(POLICIES[c] for c in codes)])
    scores = (matrix @ vector.T).toarray().ravel()
    ranked = sorted(range(len(keys)), key=lambda i: (keys[i] in codes, scores[i]), reverse=True)
    return [{"code": keys[i], "policy": docs[i]} for i in ranked if keys[i] in codes]

def analyze(batch: Batch):
    posts, invoices, receipts = defaultdict(list), defaultdict(list), defaultdict(list)
    for p in batch.postings:
        posts[p.contract_id, p.obligation_id].append(p)
    for i in batch.invoices:
        invoices[i.contract_id].append(i)
    for r in batch.receipts:
        receipts[r.invoice_id].append(r)
    cases, features = [], []
    for c in batch.contracts:
        allocations = allocate(c)
        cash_issues = []
        for inv in invoices[c.id]:
            if inv.settlement != "settled":
                continue
            rs = receipts[inv.id]
            paid = sum((r.amount for r in rs if r.currency == inv.currency), Decimal(0))
            if paid != inv.amount or any(r.currency != inv.currency for r in rs):
                cash_issues.append({"invoice": inv.id, "expected": str(inv.amount),
                    "received_same_currency": str(paid), "currency": inv.currency})
        for o in c.obligations:
            ps = posts[c.id, o.id]
            current = [p for p in ps if p.date <= batch.as_of]
            actual = sum((p.amount for p in current), Decimal(0))
            expected = (allocations[o.id] * o.progress).quantize(Decimal(".01"), rounding="ROUND_HALF_UP")
            delta = actual - expected
            refs = [p.source_ref for p in current]
            duplicates = len(refs) - len(set(refs))
            future = [p.id for p in ps if p.date > batch.as_of]
            codes = []
            if delta > Decimal(".01"): codes.append("OVER")
            if delta < Decimal("-.01"): codes.append("UNDER")
            if duplicates: codes.append("DUPLICATE")
            if future: codes.append("CUTOFF")
            if cash_issues: codes.append("CASH")
            evidence = {"expected": str(expected), "recognized": str(actual), "difference": str(delta),
                "posting_ids": [p.id for p in current], "future_posting_ids": future,
                "duplicate_reference_count": duplicates, "cash_exceptions": cash_issues,
                "allocated_price": str(allocations[o.id]), "unrecognized_allocation": str(allocations[o.id] - actual),
                "progress": str(o.progress)}
            features.append([float(abs(delta) / max(allocations[o.id], Decimal(1))),
                             float(duplicates), float(len(future)), float(bool(cash_issues))])
            cases.append({"id": f"{c.id}:{o.id}", "contract_id": c.id, "obligation_id": o.id,
                          "currency": c.currency, "codes": codes, "evidence": evidence})
    estimator = model()
    scores = estimator.decision_function(np.asarray(features))
    for case, score in zip(cases, scores):
        case["model_score"] = round(float(score), 5)
        case["model_flag"] = bool(score < 0)
        if score < 0:
            case["codes"].append("ML")
        case["policies"] = retrieve(tuple(case["codes"]))
        case["priority"] = "high" if any(x in case["codes"] for x in ("OVER", "DUPLICATE")) else (
            "review" if case["codes"] else "clear")
    return sorted(cases, key=lambda c: (c["priority"] == "high", c["priority"] == "review",
                                        -c["model_score"]), reverse=True)
