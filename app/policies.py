"""Retrieve approved local control guidance for detected findings."""
from functools import lru_cache
from sklearn.feature_extraction.text import TfidfVectorizer

POLICIES = {
    "OVER": "Compare cumulative recognized revenue with approved obligation allocation times measured progress.",
    "UNDER": "Investigate shortfalls against approved cumulative progress at the reporting date.",
    "CUTOFF": "Exclude postings after the reporting date and inspect their period assignment.",
    "DUPLICATE": "Repeated source references can indicate duplicate ledger ingestion.",
    "CASH": "Reconcile settled invoices to receipts in the same currency. Cash is independent of revenue.",
    "ML": "An unusual combination of features warrants review. The model score is not proof of misstatement.",
}

@lru_cache(maxsize=1)
def index():
    vectorizer = TfidfVectorizer()
    matrix = vectorizer.fit_transform(list(POLICIES.values()))
    return vectorizer, matrix

@lru_cache(maxsize=64)
def retrieve(codes):
    if not codes:
        return []
    keys = list(POLICIES)
    vectorizer, matrix = index()
    query = vectorizer.transform([" ".join(POLICIES[c] for c in codes)])
    scores = (matrix @ query.T).toarray().ravel()
    matches = sorted((i for i, key in enumerate(keys) if key in codes), key=lambda i: -scores[i])
    return [{"code": keys[i], "policy": POLICIES[keys[i]]} for i in matches]
