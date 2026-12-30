import json
import os
import sys

from .finder import scan


def load_sample():
    here = os.path.dirname(os.path.abspath(__file__))
    path = os.path.join(here, "..", "..", "data", "sample_usage.json")
    with open(path) as f:
        return json.load(f)["rows"]


def main():
    rows = load_sample()
    report = scan(rows)

    print("Sample log: %d calls (fictional, sample prices)" % report["calls"])
    print("Total spend: $%.4f" % report["total_spend"])
    print(
        "Estimated leak: $%.4f (%.1f%% of spend)"
        % (report["estimated_leak"], report["leak_percent"])
    )
    print()
    for finding in report["findings"]:
        print("- %s in %s: %s" % (finding["kind"], finding["feature"], finding["detail"]))
        print("  about $%.4f. Fix to try: %s" % (finding["wasted"], finding["fix"]))
    print()
    print("Estimate only. A duplicate may be on purpose, and a small")
    print("model may not be good enough. A person should check first.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
