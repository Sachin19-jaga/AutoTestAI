
import json
import os
from collections import defaultdict
from datetime import datetime

from jinja2 import Environment

from app.agents.bug_detector import GROUND_TYPE, SEV_ORDER


TRUTH_PATH = os.path.join("..", "demo_app", "bugs.json")
DEMO_BASE = "http://localhost:9000"


def _load(path, default=None):
    if not os.path.exists(path):
        return default

    with open(path, encoding="utf-8") as f:
        return json.load(f)


def build_report(run_dir: str) -> str:
    j = lambda name, default=None: _load(
        os.path.join(run_dir, name), default
    )

    run_id = os.path.basename(os.path.normpath(run_dir))

    summary = j("summary.json", {})
    results = j("results.json", [])
    bugs = j("bugs.json", [])
    anomalies = j("anomalies.json")
    meta = j("meta.json", {})

    bugs.sort(
        key=lambda b: (
            SEV_ORDER.get(b["severity"], 9),
            b["bug_id"]
        )
    )

    for b in bugs:
        ev = b["evidence"]

        req = {
            k: ev[k]
            for k in (
                "auth",
                "request_body",
                "query",
                "path_params",
                "setup"
            )
            if ev.get(k)
        }

        b["request_text"] = json.dumps(
            req, indent=2, default=str
        )

    ep = defaultdict(
        lambda: {
            "tests": 0,
            "mismatch": 0,
            "times": []
        }
    )

    for r in results:
        e = ep[r["endpoint"]]
        e["tests"] += 1

        e["mismatch"] += int(
            not r["status_match"] and not r.get("error")
        )

        e["times"].extend(
            r.get("timings_ms")
            or [r.get("response_time_ms", 0)]
        )

    endpoints = [
        {
            "name": k,
            "tests": v["tests"],
            "mismatch": v["mismatch"],
            "avg": (
                sum(v["times"]) / len(v["times"])
                if v["times"] else 0
            ),
            "max": max(v["times"]) if v["times"] else 0
        }
        for k, v in sorted(ep.items())
    ]

    coverage = None
    truth = _load(TRUTH_PATH)

    if truth and meta.get("base_url", DEMO_BASE) == DEMO_BASE:
        rows = []

        for t in truth:
            name = f"{t['method']} {t['path']}"

            hits = [
                b["bug_id"]
                for b in bugs
                if b["endpoint"] == name
                and GROUND_TYPE.get(b["kind"]) == t["type"]
            ]

            rows.append({
                **t,
                "endpoint": name,
                "hits": hits
            })

        coverage = {
            "rows": rows,
            "total": len(rows),
            "covered": sum(
                1 for r in rows if r["hits"]
            )
        }

    html = Environment(autoescape=True).from_string(
        TEMPLATE
    ).render(
        run_id=run_id,
        meta=meta,
        summary=summary,
        bugs=bugs,
        endpoints=endpoints,
        anomalies=anomalies,
        coverage=coverage,
        generated=datetime.now().strftime(
            "%d %b %Y, %H:%M"
        )
    )

    out = os.path.join(run_dir, "report.html")

    with open(out, "w", encoding="utf-8") as f:
        f.write(html)

    return out


TEMPLATE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>AutoTestAI report {{ run_id }}</title>

<style>
body {
    font-family: "Segoe UI", Arial, sans-serif;
    margin: 0;
    background: #f5f6f8;
    color: #1d2330;
}
.wrap {
    max-width: 980px;
    margin: 0 auto;
    padding: 24px 16px 48px;
}
h1 { margin: 0 0 4px; }
h2 {
    margin: 32px 0 10px;
    border-bottom: 2px solid #dde1e8;
    padding-bottom: 6px;
}
.muted {
    color: #667085;
    font-size: 14px;
}
.cards {
    display: flex;
    flex-wrap: wrap;
    gap: 12px;
    margin: 18px 0;
}
.card {
    background: #fff;
    border: 1px solid #dde1e8;
    border-radius: 8px;
    padding: 12px 18px;
    min-width: 120px;
}
.card b {
    display: block;
    font-size: 26px;
}
table {
    width: 100%;
    border-collapse: collapse;
    background: #fff;
    font-size: 14px;
}
th, td {
    text-align: left;
    padding: 8px 10px;
    border-bottom: 1px solid #e6e9ef;
    vertical-align: top;
}
th { background: #eef0f4; }
.sev {
    display: inline-block;
    padding: 1px 8px;
    border-radius: 10px;
    color: #fff;
    font-size: 12px;
    text-transform: uppercase;
}
.sev-critical { background: #b42318; }
.sev-high { background: #dc6803; }
.sev-medium { background: #b58900; }
.sev-low { background: #667085; }
.tag {
    background: #e0e7ff;
    color: #3730a3;
    border-radius: 4px;
    padding: 0 6px;
    font-size: 12px;
}
.bug {
    background: #fff;
    border: 1px solid #dde1e8;
    border-radius: 8px;
    padding: 4px 16px 12px;
    margin: 12px 0;
}
.ok { color: #067647; font-weight: 600; }
.miss { color: #b42318; font-weight: 600; }
pre {
    background: #f0f2f6;
    padding: 8px;
    border-radius: 6px;
    overflow-x: auto;
    font-size: 12px;
    white-space: pre-wrap;
}
@media print {
    body { background: #fff; }
    details { display: block; }
}
</style>
</head>

<body>
<div class="wrap">

<h1>AutoTestAI Test Report</h1>

<p class="muted">
Run {{ run_id }} &middot; generated {{ generated }}
{% if meta.base_url %}
&middot; target {{ meta.base_url }}
{% endif %}
{% if meta.use_llm is defined %}
&middot; LLM {{ "on" if meta.use_llm else "off" }}
{% endif %}
</p>

<div class="cards">
    <div class="card">
        <b>{{ summary.endpoints }}</b>Endpoints
    </div>
    <div class="card">
        <b>{{ summary.tests }}</b>Tests run
    </div>
    <div class="card">
        <b>{{ summary.status_mismatches }}</b>Status mismatches
    </div>
    <div class="card">
        <b>{{ summary.bugs }}</b>Bugs found
    </div>
    <div class="card">
        <b>{{ summary.execution_errors }}</b>Execution errors
    </div>
</div>

{% if summary.by_severity %}
<p>By severity:
{% for k, v in summary.by_severity.items() %}
<span class="sev sev-{{ k }}">{{ k }} {{ v }}</span>
{% endfor %}
</p>
{% endif %}

<h2>Bugs</h2>

<table>
<tr>
    <th>ID</th>
    <th>Severity</th>
    <th>Endpoint</th>
    <th>Issue</th>
    <th>Tests</th>
    <th>Found by</th>
</tr>

{% for b in bugs %}
<tr>
    <td><a href="#{{ b.bug_id }}">{{ b.bug_id }}</a></td>
    <td>
        <span class="sev sev-{{ b.severity }}">
            {{ b.severity }}
        </span>
    </td>
    <td>{{ b.endpoint }}</td>
    <td>{{ b.title }}</td>
    <td>{{ b.test_ids|length }}</td>
    <td>{{ b.sources|join(" + ") }}</td>
</tr>
{% endfor %}
</table>

<h2>Bug details</h2>

{% for b in bugs %}
<div class="bug" id="{{ b.bug_id }}">

    <h3>
        <span class="sev sev-{{ b.severity }}">
            {{ b.severity }}
        </span>
        {{ b.bug_id }} &middot; {{ b.title }}
    </h3>

    <p class="muted">
        {{ b.endpoint }} &middot;
        kind: {{ b.kind }} &middot;
        tests: {{ b.test_ids|join(", ") }}
    </p>

    <p>
        <b>Likely root cause</b>
        <span class="tag">
            {{ "LLM hypothesis" if b.explained_by == "llm" else "template" }}
        </span>
        <br>
        {{ b.root_cause }}
    </p>

    <p>
        <b>Suggested fix</b><br>
        {{ b.suggested_fix }}
    </p>

    <details>
        <summary>
            Evidence: {{ b.evidence.test_id }}
            {{ b.evidence.test_name }}
        </summary>

        <p>
            Expected {{ b.evidence.expected_status }},
            got {{ b.evidence.actual_status }}
        </p>

        <pre>{{ b.request_text }}</pre>
        <pre>{{ b.evidence.response_snippet }}</pre>
    </details>

</div>
{% endfor %}

<h2>Endpoints</h2>

<table>
<tr>
    <th>Endpoint</th>
    <th>Tests</th>
    <th>Mismatches</th>
    <th>Avg ms</th>
    <th>Max ms</th>
</tr>

{% for e in endpoints %}
<tr>
    <td>{{ e.name }}</td>
    <td>{{ e.tests }}</td>
    <td>{{ e.mismatch }}</td>
    <td>{{ "%.0f"|format(e.avg) }}</td>
    <td>{{ "%.0f"|format(e.max) }}</td>
</tr>
{% endfor %}
</table>

{% if anomalies %}
<h2>ML anomalies (Isolation Forest)</h2>

<p class="muted">
Responses that look unusual compared with normal behaviour.
Higher score means more unusual.
</p>

<table>
<tr>
    <th>Test</th>
    <th>Score</th>
</tr>

{% for tid, sc in anomalies.items() %}
<tr>
    <td>{{ tid }}</td>
    <td>{{ sc }}</td>
</tr>
{% endfor %}
</table>
{% endif %}

{% if coverage %}
<h2>
Demo app ground truth
({{ coverage.covered }} of {{ coverage.total }} planted bugs covered)
</h2>

<table>
<tr>
    <th>ID</th>
    <th>Endpoint</th>
    <th>Type</th>
    <th>Result</th>
</tr>

{% for r in coverage.rows %}
<tr>
    <td>{{ r.id }}</td>
    <td>{{ r.endpoint }}</td>
    <td>{{ r.type }}</td>
    <td>
        {% if r.hits %}
        <span class="ok">
            FOUND ({{ r.hits|join(", ") }})
        </span>
        {% else %}
        <span class="miss">MISSED</span>
        {% endif %}
    </td>
</tr>
{% endfor %}
</table>
{% endif %}

<h2>Limitations</h2>

<ul class="muted">
    <li>
        Root causes are hypotheses from a small local LLM
        that sees one failing request and the API spec,
        not the source code.
    </li>
    <li>
        Bugs are grouped by endpoint, request field and status;
        a group can still hide two defects or split one.
    </li>
    <li>
        Ground-truth coverage matches on endpoint and bug type,
        so it measures recall only.
    </li>
    <li>
        Tests ran against the target as configured;
        only test applications you own or are authorized to test.
    </li>
</ul>

</div>
</body>
</html>
"""
