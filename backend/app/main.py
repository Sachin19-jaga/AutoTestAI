
import json
import os
import uuid
from urllib.parse import urlparse

from fastapi import BackgroundTasks, FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app import runs
from app.graph import ENGINE, run_pipeline

app = FastAPI(title="AutoTestAI")

RUNS_DIR = os.path.join("data", "runs")
STATIC_DIR = os.path.join(os.path.dirname(__file__), "static")


class RunRequest(BaseModel):
    spec_url: str = "http://localhost:9000/openapi.json"
    base_url: str = "http://localhost:9000"
    use_llm: bool = True
    run_anomaly: bool = False
    allow_hosts: list[str] = Field(default_factory=list)


def _validate_target(url: str, allowed_hosts: list[str]):
    parsed = urlparse(url)

    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise HTTPException(400, f"Invalid target URL: {url}")

    host = parsed.hostname.lower()

    local_hosts = {"localhost", "127.0.0.1", "::1"}

    approved_hosts = {
        h.strip().lower()
        for h in allowed_hosts
        if h.strip()
    }

    # Explicitly trusted external demo API.
    trusted_external_hosts = {
        "petstore3.swagger.io"
    }

    if host in trusted_external_hosts and parsed.scheme != "https":
        raise HTTPException(
            400,
            "External API must use HTTPS"
        )

    if (
        host not in local_hosts
        and host not in approved_hosts
        and host not in trusted_external_hosts
    ):
        raise HTTPException(
            403,
            f"PermissionError: target host '{host}' is not authorized"
        )


def _disk_run(run_id: str):
    if not run_id.isalnum():
        return None

    path = os.path.join(RUNS_DIR, run_id, "summary.json")

    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return {
                "status": "done",
                "step": "finish",
                "summary": json.load(f)
            }

    return None


@app.get("/", include_in_schema=False)
def home():
    path = os.path.join(STATIC_DIR, "index.html")

    if not os.path.isfile(path):
        raise HTTPException(
            404,
            "Dashboard HTML file not created yet"
        )

    return FileResponse(path)


@app.get("/health")
def health():
    return {
        "status": "ok",
        "engine": ENGINE
    }


def _execute(run_id: str, req: RunRequest):
    runs.set_status(run_id, status="running")

    try:
        state = run_pipeline({
            "run_id": run_id,
            **req.model_dump()
        })

        if state.get("error"):
            runs.set_status(
                run_id,
                status="failed",
                error=state["error"]
            )
        else:
            runs.set_status(
                run_id,
                status="done",
                step="finish",
                summary=state["summary"]
            )

    except Exception as e:
        runs.set_status(
            run_id,
            status="failed",
            error=f"{type(e).__name__}: {e}"
        )


@app.post("/runs", status_code=202)
def create_run(req: RunRequest, bg: BackgroundTasks):

    _validate_target(req.spec_url, req.allow_hosts)
    _validate_target(req.base_url, req.allow_hosts)

    if any(
        r["status"] in ("queued", "running")
        for r in runs.RUNS.values()
    ):
        raise HTTPException(
            409,
            "another run is still in progress"
        )

    run_id = uuid.uuid4().hex[:8]

    runs.new_run(run_id, req.model_dump())

    bg.add_task(_execute, run_id, req)

    return {
        "run_id": run_id,
        "status": "queued"
    }


@app.get("/runs")
def list_runs():

    items = {
        k: {
            "run_id": k,
            "status": v["status"],
            "step": v["step"]
        }
        for k, v in runs.RUNS.items()
    }

    if os.path.isdir(RUNS_DIR):
        for folder in sorted(os.listdir(RUNS_DIR)):
            if folder not in items and _disk_run(folder):
                items[folder] = {
                    "run_id": folder,
                    "status": "done",
                    "step": "finish"
                }

    return list(items.values())


@app.get("/runs/{run_id}")
def get_run(run_id: str):

    run = runs.RUNS.get(run_id) or _disk_run(run_id)

    if not run:
        raise HTTPException(404, "run not found")

    return {
        "run_id": run_id,
        **run
    }


@app.get("/runs/{run_id}/bugs")
def get_bugs(run_id: str):

    run = runs.RUNS.get(run_id) or _disk_run(run_id)

    if not run:
        raise HTTPException(404, "run not found")

    if run["status"] != "done":
        raise HTTPException(
            409,
            f"run is {run['status']}"
        )

    if not run_id.isalnum():
        raise HTTPException(400, "invalid run ID")

    path = os.path.join(
        RUNS_DIR,
        run_id,
        "bugs.json"
    )

    if not os.path.isfile(path):
        raise HTTPException(404, "bug report not found")

    with open(path, encoding="utf-8") as f:
        return json.load(f)


@app.get("/runs/{run_id}/report")
def get_report(run_id: str):

    if not run_id.isalnum():
        raise HTTPException(400, "invalid run ID")

    run = runs.RUNS.get(run_id) or _disk_run(run_id)

    if not run:
        raise HTTPException(404, "run not found")

    if run["status"] != "done":
        raise HTTPException(
            409,
            f"run is {run['status']}"
        )

    path = os.path.join(
        RUNS_DIR,
        run_id,
        "report.html"
    )

    if not os.path.isfile(path):
        raise HTTPException(404, "HTML report not found")

    return FileResponse(
        path,
        media_type="text/html"
    )
