
import json

excluded = [
    {
        "id": "T026",
        "source": "llm",
        "reason": "Empty product_id generated /products/, which is the product-list route."
    },
    {
        "id": "T058",
        "source": "llm",
        "reason": "Used order_id 12345, which did not exist. It tested a nonexistent order instead of another user's order."
    }
]

with open("data/excluded_tests.json", "w", encoding="utf-8") as f:
    json.dump(excluded, f, indent=2)

print("Excluded test records saved.")
print("Total excluded: 2")
print("LLM cases retained: 12")
