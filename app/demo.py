from datetime import date, timedelta
import random
from .domain import Batch, Contract, Obligation, Posting, Invoice, BankReceipt

def scenario(kind: str = "mixed") -> Batch:
    if kind not in {"clean", "mixed", "cutoff"}:
        raise ValueError("Unknown scenario")
    rng = random.Random(42)
    contracts, postings, invoices, receipts = [], [], [], []
    for n in range(30):
        cid = f"C-{n:03}"
        price = 1000 + rng.randrange(100, 9000)
        contracts.append(Contract(id=cid, currency="EUR", transaction_price=price,
            obligations=[Obligation(id="service", standalone_price=price, progress="0.5")]))
        amount = price / 2
        if kind == "mixed" and n in (3, 9):
            amount *= 1.8
        posting_date = date(2026, 3, 31)
        if kind in ("mixed", "cutoff") and n in (5, 12):
            posting_date = date(2026, 4, 2)
        postings.append(Posting(id=f"P-{n}", contract_id=cid, obligation_id="service",
            date=posting_date, amount=str(round(amount, 2)), source_ref=f"ERP-{n}"))
        if kind == "mixed" and n == 7:
            postings.append(Posting(id="P-duplicate", contract_id=cid, obligation_id="service",
                date=posting_date, amount=str(round(amount, 2)), source_ref=f"ERP-{n}"))
        iid = f"I-{n}"
        invoices.append(Invoice(id=iid, contract_id=cid, amount=price, currency="EUR", settlement="settled"))
        receipts.append(BankReceipt(id=f"B-{n}", invoice_id=iid,
            amount=price-100 if kind == "mixed" and n == 14 else price, currency="EUR"))
    return Batch(as_of=date(2026, 3, 31), contracts=contracts, postings=postings, invoices=invoices, receipts=receipts)
