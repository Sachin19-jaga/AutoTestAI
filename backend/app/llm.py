
import httpx


def get_llm(
    prompt: str,
    model: str = "qwen2.5:3b",
    json_mode: bool = False
) -> str:

    payload = {
        "model": model,
        "messages": [
            {"role": "user", "content": prompt}
        ],
        "stream": False,
        "options": {"temperature": 0}
    }

    if json_mode:
        payload["format"] = "json"

    response = httpx.post(
        "http://localhost:11434/api/chat",
        json=payload,
        timeout=120
    )

    response.raise_for_status()

    return response.json()["message"]["content"]
