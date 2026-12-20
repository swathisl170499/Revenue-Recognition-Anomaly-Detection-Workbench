"""Small synthetic scenario check. Labels are contract IDs, not training features."""
from .demo import scenario
from .engine import analyze

def main():
    labels = {"clean": set(), "cutoff": {"C-005", "C-012"},
              "mixed": {"C-003", "C-009", "C-005", "C-012", "C-007", "C-014"}}
    for kind, expected in labels.items():
        cases = analyze(scenario(kind))
        predicted = {c["contract_id"] for c in cases if c["codes"]}
        tp, fp, fn = len(predicted & expected), len(predicted - expected), len(expected - predicted)
        print(f"{kind}: TP={tp} FP={fp} FN={fn} "
              f"precision={tp/(tp+fp) if tp+fp else 0:.3f} recall={tp/(tp+fn) if tp+fn else 0:.3f}")

if __name__ == "__main__":
    main()
