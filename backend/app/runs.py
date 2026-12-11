
import threading
import time

RUNS: dict = {}
_lock = threading.Lock()


def new_run(run_id: str, request: dict):
    with _lock:
        RUNS[run_id] = {
            "status": "queued",
            "step": None,
            "request": request,
            "started": time.time()
        }


def set_status(run_id: str, **fields):
    with _lock:
        RUNS[run_id].update(fields)
