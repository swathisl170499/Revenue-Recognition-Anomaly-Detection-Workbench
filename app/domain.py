"""Approved fixed-price obligations and independent cash reconciliation."""
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator

CENT = Decimal("0.01")

class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

class Obligation(StrictModel):
    id: str = Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_.-]+$")
    standalone_price: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    progress: Decimal = Field(ge=0, le=1, max_digits=7, decimal_places=6)

class Contract(StrictModel):
    id: str = Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_.-]+$")
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    transaction_price: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    obligations: list[Obligation] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def unique_obligations(self):
        if len({o.id for o in self.obligations}) != len(self.obligations):
            raise ValueError("Duplicate obligation ID")
        return self

class Posting(StrictModel):
    id: str = Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_.-]+$")
    contract_id: str
    obligation_id: str
    date: date
    amount: Decimal = Field(max_digits=14, decimal_places=2)
    source_ref: str = Field(min_length=1, max_length=100)

class Invoice(StrictModel):
    id: str = Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_.-]+$")
    contract_id: str
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    settlement: Literal["open", "settled"]

class BankReceipt(StrictModel):
    id: str
    invoice_id: str
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    currency: str = Field(pattern=r"^[A-Z]{3}$")

class Batch(StrictModel):
    as_of: date
    contracts: list[Contract] = Field(min_length=1, max_length=5000)
    postings: list[Posting] = Field(max_length=20000)
    invoices: list[Invoice] = Field(default_factory=list, max_length=20000)
    receipts: list[BankReceipt] = Field(default_factory=list, max_length=20000)

    @model_validator(mode="after")
    def references(self):
        for records in (self.contracts, self.postings, self.invoices, self.receipts):
            if len({r.id for r in records}) != len(records):
                raise ValueError("Duplicate record ID within entity")
        if sum(len(c.obligations) for c in self.contracts) > 10000:
            raise ValueError("A batch may contain at most 10000 obligations")
        contracts = {c.id: c for c in self.contracts}
        obligation_ids = {c.id: {o.id for o in c.obligations} for c in self.contracts}
        for p in self.postings:
            if p.contract_id not in contracts or p.obligation_id not in obligation_ids[p.contract_id]:
                raise ValueError(f"Unknown posting reference: {p.id}")
        if any(i.contract_id not in contracts for i in self.invoices):
            raise ValueError("Unknown invoice contract")
        invoices = {i.id for i in self.invoices}
        if any(r.invoice_id not in invoices for r in self.receipts):
            raise ValueError("Unknown receipt invoice")
        return self

def allocate(contract: Contract) -> dict[str, Decimal]:
    """Relative standalone selling price, with final line absorbing rounding."""
    total = sum(o.standalone_price for o in contract.obligations)
    result = {}
    remaining = contract.transaction_price
    for index, o in enumerate(contract.obligations):
        amount = remaining if index == len(contract.obligations)-1 else min(
            remaining, (contract.transaction_price * o.standalone_price / total).quantize(CENT, rounding=ROUND_HALF_UP)
        )
        result[o.id] = amount
        remaining -= amount
    return result
