
import json
import os
from collections import Counter
from typing import TypedDict

from app import runs

from app.agents.anomaly import score, train
from app.agents.bug_detector import detect as detect_bugs
from app.agents.executor import Executor
from app.agents.requirement_analyzer import analyze_all
from app.agents.root_cause import explain_all
from app.agents.test_generator import generate_all
from app.agents.report import build_report

from app.llm import get_llm
from app.openapi_parser import load_spec, parse_spec


# Optional LangGraph support
try:
    from langgraph.graph import END, StateGraph
except Exception:
    StateGraph = END = None


ENGINE = "langgraph" if StateGraph else "plain"


# ---------------- STATE ----------------

class State(TypedDict, total=False):
    run_id: str
    spec_url: str
    base_url: str
    allow_hosts: list
    use_llm: bool
    run_anomaly: bool

    spec: dict
    endpoints: list
    requirements: list
    cases: list
    results: list
    bugs: list
    anomalies: dict
    summary: dict
    report_path: str
    error: str


# ---------------- LLM ----------------

def _llm(s):
    return get_llm if s.get("use_llm", True) else None


# ---------------- PIPELINE NODES ----------------

def analyze(s):
    print("Step 1: Analyzing API specification")

    spec = load_spec(s["spec_url"])
    endpoints = parse_spec(spec)

    requirements = analyze_all(
        endpoints,
        _llm(s)
    )

    return {
        "spec": spec,
        "endpoints": endpoints,
        "requirements": requirements
    }


def generate(s):
    print("Step 2: Generating test cases")

    cases = generate_all(
        s["endpoints"],
        s["requirements"],
        _llm(s)
    )

    if not cases:
        raise RuntimeError("No test cases were generated")

    return {"cases": cases}


def execute(s):
    print("Step 3: Executing test cases")

    ex = Executor(
        s["base_url"],
        s.get("allow_hosts", []),
        perf_runs=10
    )

    results = ex.run_all(s["cases"])

    return {"results": results}


def detect(s):
    print("Step 4: Detecting bugs")

    bugs = detect_bugs(
        s["results"],
        s["cases"],
        s["spec"]
    )

    return {"bugs": bugs}


def explain(s):
    print("Step 5: Explaining root causes")

    bugs = explain_all(
        s["bugs"],
        s["spec"],
        _llm(s)
    )

    return {"bugs": bugs}


def anomaly(s):
    print("Step 6: Running anomaly detection")

    ex = Executor(
        s["base_url"],
        s.get("allow_hosts", []),
        perf_runs=3
    )

    baseline = [
        ex.run_test(c)
        for c in s["cases"]
        if c.category == "happy"
        for _ in range(30)
    ]

    baseline = [
        r for r in baseline
        if r.status_match and not r.error
    ]

    anomalies = score(
        train(baseline),
        s["results"]
    )

    return {"anomalies": anomalies}


def abort(s):
    print("Pipeline aborted: too many connection errors")

    n = sum(
        1 for r in s["results"]
        if r.error
    )

    return {
        "error": (
            f"Target unreachable: {n} of "
            f"{len(s['results'])} tests had connection errors"
        )
    }


# ---------------- FINISH AND REPORT ----------------

def finish(s):
    print("Step 7: Saving results and generating HTML report")

    out = os.path.join(
        "data",
        "runs",
        s["run_id"]
    )

    os.makedirs(out, exist_ok=True)

    def dump(name, obj):
        path = os.path.join(out, name)

        with open(path, "w", encoding="utf-8") as f:
            json.dump(
                obj,
                f,
                indent=2,
                default=str
            )

    results = s["results"]
    bugs = s["bugs"]

    # Save test cases
    dump(
        "cases.json",
        [c.model_dump() for c in s["cases"]]
    )

    # Save execution results
    dump(
        "results.json",
        [r.model_dump() for r in results]
    )

    # Save detected bugs
    dump(
        "bugs.json",
        [b.model_dump() for b in bugs]
    )

    # Save anomaly results if enabled
    if s.get("anomalies") is not None:
        dump(
            "anomalies.json",
            s["anomalies"]
        )

    # Build summary
    summary = {
        "endpoints": len(s["endpoints"]),

        "tests": len(results),

        "status_mismatches": sum(
            1 for r in results
            if not r.status_match and not r.error
        ),

        "execution_errors": sum(
            1 for r in results
            if r.error
        ),

        "bugs": len(bugs),

        "by_severity": dict(
            Counter(b.severity for b in bugs)
        ),

        "found_by": dict(
            Counter(
                "+".join(b.sources)
                for b in bugs
            )
        ),

        "explained_by": dict(
            Counter(b.explained_by for b in bugs)
        ),

        "anomalies_flagged": (
            len(s["anomalies"])
            if s.get("anomalies") is not None
            else None
        )
    }

    # Save summary
    dump("summary.json", summary)

    # Save run metadata for HTML report
    meta = {
        "base_url": s.get("base_url"),
        "use_llm": s.get("use_llm", True),
        "spec_url": s.get("spec_url")
    }

    dump("meta.json", meta)

    # Generate HTML report
    report_path = build_report(out)

    print(f"HTML report generated: {report_path}")

    return {
        "summary": summary,
        "report_path": report_path
    }


# ---------------- NODE COLLECTION ----------------

STEPS = {
    "analyze": analyze,
    "generate": generate,
    "execute": execute,
    "detect": detect,
    "explain": explain,
    "anomaly": anomaly,
    "abort": abort,
    "finish": finish
}


def _tracked(name, fn):

    def wrapper(state):
        runs.set_status(
            state["run_id"],
            step=name
        )

        return fn(state)

    wrapper.__name__ = name

    return wrapper


# ---------------- ROUTING ----------------

def after_execute(s):

    errors = sum(
        1 for r in s["results"]
        if r.error
    )

    total = max(len(s["results"]), 1)

    if errors > 0.3 * total:
        return "abort"

    return "detect"


def after_explain(s):

    if s.get("run_anomaly"):
        return "anomaly"

    return "finish"


# ---------------- LANGGRAPH ----------------

def build_graph():

    g = StateGraph(State)

    for name, fn in STEPS.items():
        g.add_node(
            name,
            _tracked(name, fn)
        )

    g.set_entry_point("analyze")

    g.add_edge("analyze", "generate")
    g.add_edge("generate", "execute")

    g.add_conditional_edges(
        "execute",
        after_execute,
        {
            "detect": "detect",
            "abort": "abort"
        }
    )

    g.add_edge("detect", "explain")

    g.add_conditional_edges(
        "explain",
        after_explain,
        {
            "anomaly": "anomaly",
            "finish": "finish"
        }
    )

    g.add_edge("anomaly", "finish")

    g.add_edge("finish", END)
    g.add_edge("abort", END)

    return g.compile()


_GRAPH = None


# ---------------- MAIN PIPELINE ----------------

def run_pipeline(state: State) -> State:

    global _GRAPH

    # Use LangGraph if available
    if StateGraph is not None:

        if _GRAPH is None:
            _GRAPH = build_graph()

        return _GRAPH.invoke(state)

    # Plain Python fallback
    print("Running pipeline using plain Python engine")

    for name in (
        "analyze",
        "generate",
        "execute"
    ):

        state.update(
            _tracked(name, STEPS[name])(state)
        )

    # Check connection errors
    if after_execute(state) == "abort":

        state.update(
            _tracked("abort", abort)(state)
        )

        return state

    # Continue remaining pipeline
    order = [
        "detect",
        "explain"
    ]

    if state.get("run_anomaly"):
        order.append("anomaly")

    order.append("finish")

    for name in order:

        state.update(
            _tracked(name, STEPS[name])(state)
        )

    return state
