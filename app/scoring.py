"""Versioned synthetic baseline for anomaly triage."""
from functools import lru_cache
import numpy as np
from sklearn.ensemble import IsolationForest

MODEL_VERSION = "synthetic-iforest-v1"

@lru_cache(maxsize=1)
def model():
    # Scenario labels are never used to train the model.
    rng = np.random.default_rng(72)
    history = np.column_stack([
        np.abs(rng.normal(0, .012, 1200)),
        np.zeros(1200), np.zeros(1200), np.abs(rng.normal(0, .008, 1200))
    ])
    return IsolationForest(n_estimators=120, contamination=.02, random_state=42).fit(history)

def score(features):
    return model().decision_function(np.asarray(features))
