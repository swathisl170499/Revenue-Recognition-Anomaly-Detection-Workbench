"""Deterministic, accountant-reviewable controls for approved fixed-price contracts."""
from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP

from .domain import Batch, allocate

TOLERANCE = Decimal("0.01")

def evaluate_controls(batch: Batch):
    postings, invoices, receipts = defaultdict(list), defaultdict(list), defaultdict(list)
    for posting in batch.postings:
        postings[posting.contract_id, posting.obligation_id].append(posting)
    for invoice in batch.invoices:
        invoices[invoice.contract_id].append(invoice)
    for receipt in batch.receipts:
        receipts[receipt.invoice_id].append(receipt)

    for contract in batch.contracts:
        allocations = allocate(contract)
        cash_issues = []
        for invoice in invoices[contract.id]:
            if invoice.settlement != "settled":
                continue
            matched = receipts[invoice.id]
            paid = sum((r.amount for r in matched if r.currency == invoice.currency), Decimal(0))
            if paid != invoice.amount or any(r.currency != invoice.currency for r in matched):
                cash_issues.append({"invoice": invoice.id, "expected": str(invoice.amount),
                    "received_same_currency": str(paid), "currency": invoice.currency})

        for obligation in contract.obligations:
            all_posts = postings[contract.id, obligation.id]
            current = [p for p in all_posts if p.date <= batch.as_of]
            actual = sum((p.amount for p in current), Decimal(0))
            expected = (allocations[obligation.id] * obligation.progress).quantize(
                TOLERANCE, rounding=ROUND_HALF_UP)
            delta = actual - expected
            refs = [p.source_ref for p in current]
            duplicates = len(refs) - len(set(refs))
            future = [p.id for p in all_posts if p.date > batch.as_of]
            codes = []
            if delta > TOLERANCE: codes.append("OVER")
            if delta < -TOLERANCE: codes.append("UNDER")
            if duplicates: codes.append("DUPLICATE")
            if future: codes.append("CUTOFF")
            if cash_issues: codes.append("CASH")
            evidence = {"expected": str(expected), "recognized": str(actual), "difference": str(delta),
                "posting_ids": [p.id for p in current], "future_posting_ids": future,
                "duplicate_reference_count": duplicates, "cash_exception_count": len(cash_issues),
                "cash_exceptions": cash_issues[:20], "allocated_price": str(allocations[obligation.id]),
                "unrecognized_allocation": str(allocations[obligation.id] - actual),
                "progress": str(obligation.progress)}
            features = [float(abs(delta) / max(allocations[obligation.id], Decimal(1))),
                        float(duplicates), float(len(future)), float(bool(cash_issues))]
            yield {"id": f"{contract.id}:{obligation.id}", "contract_id": contract.id,
                   "obligation_id": obligation.id, "currency": contract.currency,
                   "codes": codes, "evidence": evidence}, features
