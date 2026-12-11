
import json
import shutil
from pathlib import Path

files = {
    "data/test_cases.json": "id",
    "data/test_results.json": "test_id",
}

for filename, id_key in files.items():
    path = Path(filename)

    shutil.copy2(path, str(path) + ".backup")

    with path.open("r", encoding="utf-8") as f:
        data = json.load(f)

    cleaned = [
        item for item in data
        if item.get(id_key) != "T058"
    ]

    with path.open("w", encoding="utf-8") as f:
        json.dump(cleaned, f, indent=2, ensure_ascii=False)

    print(f"{filename}: {len(data)} -> {len(cleaned)}")

print("T058 removed. Other IDs preserved.")
