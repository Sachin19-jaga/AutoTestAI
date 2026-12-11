
import csv
import json
import os
import sys

PATH = "data/rca_rating.csv"

if not os.path.exists(PATH):
    if len(sys.argv) < 2:
        print("Usage: python rca_rating.py <run_id>")
        sys.exit(1)

    run_id = sys.argv[1]
    bugs_file = f"data/runs/{run_id}/bugs.json"

    if not os.path.exists(bugs_file):
        print(f"Run file not found: {bugs_file}")
        print("Check the run ID inside data/runs/")
        sys.exit(1)

    with open(bugs_file, encoding="utf-8") as f:
        bugs = json.load(f)

    with open(PATH, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow([
            "bug_id", "endpoint", "kind", "explained_by",
            "root_cause", "suggested_fix", "rating"
        ])

        for b in bugs:
            w.writerow([
                b["bug_id"],
                b["endpoint"],
                b["kind"],
                b.get("explained_by", ""),
                b.get("root_cause", ""),
                b.get("suggested_fix", ""),
                ""
            ])

    print("Created", PATH)
    print("Open the CSV in Excel and fill rating:")
    print("2 = correct, 1 = partly correct, 0 = wrong")

else:
    with open(PATH, encoding="utf-8-sig") as f:
        rows = [
            r for r in csv.DictReader(f)
            if r["rating"].strip() in ("0", "1", "2")
        ]

    print(f"Rated explanations: {len(rows)}")

    for group in ("llm", "template"):
        g = [
            int(r["rating"])
            for r in rows
            if r["explained_by"] == group
        ]

        if g:
            print(
                f"{group:9} n={len(g):2} "
                f"fully correct={sum(x == 2 for x in g) / len(g):.0%} "
                f"score={sum(g) / (2 * len(g)):.0%}"
            )
