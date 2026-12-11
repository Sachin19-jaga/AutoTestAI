
from app.llm import get_llm

response = get_llm(
    prompt='Return JSON with status "ok" and model "working".',
    json_mode=True
)

print("LLM Response:")
print(response)
