
from app.llm import get_llm

llm = get_llm(json_mode=True)

response = llm.invoke(
    'Return JSON: {"status": "ok", "model": "working"}'
)

print("LLM Response:")
print(response.content)
