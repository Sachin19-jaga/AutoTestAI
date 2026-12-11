
from fastapi import FastAPI

app = FastAPI(title="AutoTestAI")

@app.get("/health")
def health():
    return {"status": "ok"}
