
import json
import shutil
from pathlib import Path

files = {
    "data/test_cases.json": "id",
    "data/test_results.json": "test_id",
}

for filename, id_key in files.items():
    path = Path(filename)

    if not path.exists():
        print(f"File not found: {filename}")
        continue

    # Keep a backup before editing
    shutil.copy2(path, str(path) + ".backup")

    with path.open("r", encoding="utf-8") as f:
        data = json.load(f)

    original_count = len(data)
    cleaned_data = [
        item for item in data
        if item.get(id_key) != "T026"
    ]

    with path.open("w", encoding="utf-8") as f:
        json.dump(cleaned_data, f, indent=2, ensure_ascii=False)

    print(
        f"{filename}: removed {original_count - len(cleaned_data)} "
        f"T026 entry/entries. Remaining: {len(cleaned_data)}"
    )

print("\nCleanup completed. Other test IDs were not renumbered.")
