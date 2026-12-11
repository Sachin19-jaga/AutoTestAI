import json
import os
import uuid

from fastapi import BackgroundTasks, FastAPI, HTTPException
from pydantic import BaseModel, Field

from app import runs
from app.graph import ENGINE, run_pipeline

app = FastAPI(title="AutoTestAI")


class RunRequest(BaseModel):
    spec_url: str = "http://localhost:9000/openapi.json"
    base_url: str = "http://localhost:9000"
    use_llm: bool = True
    run_anomaly: bool = False
    allow_hosts: list[str] = Field(default_factory=list)   # non-local hosts you own


@app.get("/health")
def health():
    return {"status": "ok", "engine": ENGINE}


def _execute(run_id: str, req: RunRequest):
    runs.set_status(run_id, status="running")
    try:
        state = run_pipeline({"run_id": run_id, **req.model_dump()})
        if state.get("error"):
            runs.set_status(run_id, status="failed", error=state["error"])
        else:
            runs.set_status(run_id, status="done", step="finish",
                            summary=state["summary"])
    except Exception as e:
        runs.set_status(run_id, status="failed", error=f"{type(e).__name__}: {e}")


@app.post("/runs", status_code=202)
def create_run(req: RunRequest, bg: BackgroundTasks):
    if any(r["status"] in ("queued", "running") for r in runs.RUNS.values()):
        raise HTTPException(409, "another run is still in progress")
    run_id = uuid.uuid4().hex[:8]
    runs.new_run(run_id, req.model_dump())
    bg.add_task(_execute, run_id, req)
    return {"run_id": run_id, "status": "queued"}


@app.get("/runs")
def list_runs():
    return [{"run_id": k, "status": v["status"], "step": v["step"]}
            for k, v in runs.RUNS.items()]


@app.get("/runs/{run_id}")
def get_run(run_id: str):
    run = runs.RUNS.get(run_id)
    if not run:
        raise HTTPException(404, "run not found")
    return {"run_id": run_id, **run}


@app.get("/runs/{run_id}/bugs")
def get_bugs(run_id: str):
    run = runs.RUNS.get(run_id)
    if not run:
        raise HTTPException(404, "run not found")
    if run["status"] != "done":
        raise HTTPException(409, f"run is {run['status']}")
    with open(os.path.join("data", "runs", run_id, "bugs.json"), encoding="utf-8") as f:
        return json.load(f)