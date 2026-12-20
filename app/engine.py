"""Coordinate controls, ML triage and evidence retrieval."""
from .controls import evaluate_controls
from .domain import Batch
from .policies import retrieve
from .scoring import MODEL_VERSION, score

def analyze(batch: Batch):
    cases, features = [], []
    for case, feature in evaluate_controls(batch):
        cases.append(case)
        features.append(feature)
    for case, value in zip(cases, score(features)):
        case["model_score"] = round(float(value), 5)
        case["model_version"] = MODEL_VERSION
        case["model_flag"] = bool(value < 0)
        if case["model_flag"]:
            case["codes"].append("ML")
        case["policies"] = retrieve(tuple(case["codes"]))
        case["priority"] = ("high" if any(c in case["codes"] for c in ("OVER", "DUPLICATE"))
                            else "review" if case["codes"] else "clear")
    return sorted(cases, key=lambda c: (c["priority"] == "high", c["priority"] == "review",
                                        -c["model_score"]), reverse=True)
