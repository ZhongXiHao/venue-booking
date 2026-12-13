"""Read-only validation for the bundled Grafana dashboard. Python 3.9+, stdlib."""

import argparse
import json
import math
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path
from urllib.error import HTTPError


def request(base, endpoint, **params):
    url = (
        base.rstrip("/") + "/api/v1/" + endpoint + "?" + urllib.parse.urlencode(params)
    )
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            response = json.load(r)
    except HTTPError as e:
        raise ValueError(
            f"HTTP {e.code} {e.read(400).decode('utf-8', 'replace')}"
        ) from e
    if response.get("status") != "success":
        raise ValueError(response.get("error", "Invalid Prometheus response"))
    for warning in response.get("warnings", []):
        print("WARN", warning, file=sys.stderr)
    return response["data"]


def finite_samples(series):
    pairs = series["values"] if "values" in series else [series["value"]]
    return [float(v) for _, v in pairs if math.isfinite(float(v))]


def offline(dash):
    """Check the submitted dashboard and its query reference without an API."""
    panels = dash["panels"]
    variables = {v["name"]: v for v in dash["templating"]["list"]}
    if variables["namespace"]["multi"] or variables["ds"]["query"] != "prometheus":
        raise ValueError("Expected a single namespace and a Prometheus data source")
    ids, cells, expressions = set(), set(), []
    rows = []
    for panel in panels:
        ident = panel["id"]
        if ident in ids:
            raise ValueError(f"Duplicate panel id {ident}")
        ids.add(ident)
        g = panel["gridPos"]
        if min(g["x"], g["y"]) < 0 or min(g["w"], g["h"]) < 1 or g["x"] + g["w"] > 24:
            raise ValueError(f"Invalid grid for panel {ident}")
        for x in range(g["x"], g["x"] + g["w"]):
            for y in range(g["y"], g["y"] + g["h"]):
                if (x, y) in cells:
                    raise ValueError(f"Overlap at {x},{y}")
                cells.add((x, y))
        if panel["type"] == "row":
            rows.append(ident)
            continue
        if not panel.get("targets") or not rows or ident // 100 != rows[-1] // 100:
            raise ValueError(f"Missing query or wrong group: {ident}")
        for t in panel["targets"]:
            e = t["expr"]
            if (
                t["datasource"]["uid"] != "${ds}"
                or t["datasource"] != panel["datasource"]
            ):
                raise ValueError(f"Bad data source: {ident}")
            if (
                'namespace="$namespace"' not in e
                and e != "count(count by (node) (kube_node_info))"
            ):
                raise ValueError(f"Missing namespace: {ident}")
            expressions.append(e)
    if rows != [100, 200, 300, 400, 500, 600]:
        raise ValueError("Expected six Lab 3 groups")
    required = {
        "http_server_requests_seconds_count",
        "http_server_requests_seconds_bucket",
        "histogram_quantile(0.95",
        "venue_reservation_operations_total",
        "container_cpu_usage_seconds_total",
        "container_memory_working_set_bytes",
        "kube_deployment_spec_replicas",
        "kube_deployment_status_replicas_available",
        "kube_statefulset_replicas",
        "kube_statefulset_status_replicas_ready",
        "kube_statefulset_status_replicas_available",
        "kube_pod_container_status_restarts_total",
        "kube_daemonset_status_desired_number_scheduled",
        "kube_daemonset_status_number_ready",
        "kube_node_info",
        "kube_job_status_start_time",
        "kube_job_complete",
        "kube_job_failed",
        "kube_cronjob_status_last_schedule_time",
        "kube_cronjob_next_schedule_time",
    }
    missing = sorted(
        name for name in required if not any(name in e for e in expressions)
    )
    if missing:
        raise ValueError(f"Missing metrics: {missing}")
    index = Path(__file__).with_name("PromQL.md").read_text(encoding="utf-8")
    if re.findall(r"```promql\n(.*?)\n```", index, re.DOTALL) != expressions:
        raise ValueError("PromQL.md does not match dashboard targets in order")
    print(
        f"OK: {len(rows)} groups, {len(ids) - len(rows)} panels, {len(expressions)} queries"
    )
    return 0


def check(a):
    dash = json.loads(
        Path(__file__).with_name("venue-booking.json").read_text(encoding="utf-8")
    )
    if a.offline:
        return offline(dash)
    errors, missing, count = 0, 0, 0
    if a.end is None:
        targets = request(a.prom, "targets", state="active")["activeTargets"]
        pool = f"serviceMonitor/{a.namespace}/api/0"
        api = [t for t in targets if t.get("scrapePool") == pool]
        desired = request(
            a.prom,
            "query",
            query='max(kube_deployment_spec_replicas{namespace="'
            + a.namespace
            + '",deployment="api"})',
        )["result"]
        replicas = int(float(desired[0]["value"][1])) if desired else None
        up = {t["labels"].get("pod") for t in api if t.get("health") == "up"} - {None}
        print(f"Now: {len(up)} API pods UP / {len(api)} targets / {replicas} desired")
        if not (len(up) == len(api) == replicas and replicas > 0):
            print("CHECK ServiceMonitor / API replicas / current incident")
            missing += 1
    end = a.end if a.end is not None else int(time.time())
    print(
        f"namespace={a.namespace}   start={end - a.minutes * 60}   end={end}   step=15s"
    )
    evidence = {"pods": set(), "409": False, "manual": False, "scheduled": False}
    for p in dash["panels"]:
        if p["type"] == "row":
            print("\n" + p["title"])
            continue
        found = 0
        for t in p["targets"]:
            count += 1
            label = p["title"] + " / " + t["refId"]
            expr = t["expr"].replace("$namespace", a.namespace)
            try:
                if t["instant"]:
                    result = request(a.prom, "query", query=expr, time=end)
                else:
                    result = request(
                        a.prom,
                        "query_range",
                        query=expr,
                        start=end - a.minutes * 60,
                        end=end,
                        step=15,
                    )
                values = []
                for s in result["result"]:
                    v = finite_samples(s)
                    if not v:
                        continue
                    values.extend(v)
                    tags = s["metric"]
                    if p["id"] == 106 and max(v) > 0 and "pod" in tags:
                        evidence["pods"].add(tags["pod"])
                    if p["id"] == 105 and tags.get("status") == "409" and max(v) > 0:
                        evidence["409"] = True
                    if p["id"] == 604:
                        name = tags.get("job_name", "")
                        if re.fullmatch("report-[0-9]+", name):
                            evidence["manual"] = True
                        if re.fullmatch("report-cron-[0-9]+", name):
                            evidence["scheduled"] = True
                if values:
                    found += 1
                    print(
                        f"OK    {label}  n={len(values)}  min={min(values):.5g}  max={max(values):.5g}"
                    )
                else:
                    print("EMPTY", label, "(no finite sample)")
                    if p["id"] == 606 and t["refId"] in ("A", "B"):
                        missing += 1
                        print("CHECK node-check DaemonSet metric", t["refId"])
            except (OSError, ValueError, KeyError, TypeError) as exc:
                print("ERROR", label, exc)
                errors += 1
        if not found:
            print("CHECK empty panel", p["title"])
            missing += 1
    print("\nPods with traffic in range:", ", ".join(sorted(evidence["pods"])) or "-")
    print(
        "HTTP 409 seen:",
        evidence["409"],
        "manual Job seen:",
        evidence["manual"],
        "scheduled Job seen:",
        evidence["scheduled"],
    )
    print(
        f"{count} queries / {errors} request errors / {missing} target or empty-panel checks"
    )
    return 1 if errors else 2 if missing else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--offline",
        action="store_true",
        help="Only verify local JSON, layout and PromQL.md",
    )
    parser.add_argument("--prom", default="http://127.0.0.1:9090")
    parser.add_argument("--namespace", default="venue-booking")
    parser.add_argument("--minutes", type=int, default=15)
    parser.add_argument(
        "--end", type=int, help="Unix seconds. Omit for now and a current target check."
    )
    args = parser.parse_args()
    if (
        not re.fullmatch(r"[a-z0-9](?:[-a-z0-9]{0,61}[a-z0-9])?", args.namespace)
        or not 1 <= args.minutes <= 360
    ):
        parser.error("Use a valid Kubernetes namespace and 1..360 minutes")
    try:
        sys.exit(check(args))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        sys.exit(f"Cannot validate: {exc}")
