"""
Convert JMeter CSV JTL to Allure result JSON files.
Strategy: one summary result per request label + individual results for failed samples.
"""
import csv
import json
import uuid
import os
import statistics
from collections import defaultdict

INPUT = r"C:\Users\Franz-JamesWefagiKab\Downloads\clock it\results.jtl"
OUTPUT_DIR = r"C:\Users\Franz-JamesWefagiKab\Downloads\clock it\allure-results"

os.makedirs(OUTPUT_DIR, exist_ok=True)

def safe_int(val, default=0):
    try:
        return int(val)
    except (ValueError, TypeError):
        return default

# Group rows by label
groups = defaultdict(list)
with open(INPUT, encoding="utf-8", newline="") as f:
    reader = csv.DictReader(f)
    for row in reader:
        label = row.get("label", "Unknown").strip()
        groups[label].append(row)

print(f"Loaded {sum(len(v) for v in groups.values())} samples, {len(groups)} labels.")

all_result_ids = []

for label, rows in groups.items():
    elapseds = [safe_int(r.get("elapsed", 0)) for r in rows]
    latencies = [safe_int(r.get("Latency", 0)) for r in rows]
    successes = [r.get("success", "true").strip().lower() == "true" for r in rows]
    codes = [r.get("responseCode", "").strip() for r in rows]

    total = len(rows)
    passed_count = sum(successes)
    failed_count = total - passed_count
    error_rate = (failed_count / total * 100) if total else 0

    start_ts = min(safe_int(r.get("timeStamp", 0)) for r in rows)
    last_row = max(rows, key=lambda r: safe_int(r.get("timeStamp", 0)))
    stop_ts = safe_int(last_row.get("timeStamp", 0)) + safe_int(last_row.get("elapsed", 0))
    duration_s = (stop_ts - start_ts) / 1000.0

    avg_elapsed = statistics.mean(elapseds) if elapseds else 0
    med_elapsed = statistics.median(elapseds) if elapseds else 0
    p90_elapsed = sorted(elapseds)[int(len(elapseds) * 0.90)] if elapseds else 0
    p95_elapsed = sorted(elapseds)[int(len(elapseds) * 0.95)] if elapseds else 0
    p99_elapsed = sorted(elapseds)[int(len(elapseds) * 0.99)] if elapseds else 0
    max_elapsed = max(elapseds) if elapseds else 0
    min_elapsed = min(elapseds) if elapseds else 0
    avg_latency = statistics.mean(latencies) if latencies else 0
    throughput = total / duration_s if duration_s > 0 else 0

    bytes_list = [safe_int(r.get("bytes", 0)) for r in rows]
    total_bytes = sum(bytes_list)

    # Overall status: passed if error rate < 1%, broken if ≥ 50%, else failed
    if error_rate == 0:
        overall_status = "passed"
    elif error_rate < 1:
        overall_status = "passed"  # minor noise
    elif error_rate >= 50:
        overall_status = "broken"
    else:
        overall_status = "failed"

    summary_id = str(uuid.uuid4())
    all_result_ids.append(summary_id)

    url_sample = rows[0].get("URL", "").strip()
    thread_sample = rows[0].get("threadName", "").strip()
    # Strip the thread number suffix to get the group name
    thread_group = "-".join(thread_sample.split("-")[:-1]) if "-" in thread_sample else thread_sample

    summary_result = {
        "uuid": summary_id,
        "historyId": str(uuid.uuid5(uuid.NAMESPACE_DNS, label)),
        "name": label,
        "fullName": label,
        "status": overall_status,
        "start": start_ts,
        "stop": stop_ts,
        "description": (
            f"**JMeter Performance Summary**\n\n"
            f"- URL: `{url_sample}`\n"
            f"- Thread Group: `{thread_group}`\n"
            f"- Total Samples: {total}\n"
            f"- Passed: {passed_count} | Failed: {failed_count}\n"
            f"- Error Rate: {error_rate:.2f}%\n"
            f"- Throughput: {throughput:.2f} req/s\n"
            f"- Total Data Received: {total_bytes / 1024:.1f} KB"
        ),
        "labels": [
            {"name": "suite", "value": "JMeter Performance Test"},
            {"name": "subSuite", "value": thread_group},
            {"name": "tag", "value": "performance"},
            {"name": "tag", "value": "jmeter"},
            {"name": "framework", "value": "JMeter"},
            {"name": "language", "value": "Java"},
        ],
        "parameters": [
            {"name": "Total Samples", "value": str(total)},
            {"name": "Passed", "value": str(passed_count)},
            {"name": "Failed", "value": str(failed_count)},
            {"name": "Error Rate", "value": f"{error_rate:.2f}%"},
            {"name": "Throughput (req/s)", "value": f"{throughput:.2f}"},
            {"name": "Avg Response (ms)", "value": f"{avg_elapsed:.0f}"},
            {"name": "Median Response (ms)", "value": f"{med_elapsed:.0f}"},
            {"name": "90th Pct (ms)", "value": str(p90_elapsed)},
            {"name": "95th Pct (ms)", "value": str(p95_elapsed)},
            {"name": "99th Pct (ms)", "value": str(p99_elapsed)},
            {"name": "Min Response (ms)", "value": str(min_elapsed)},
            {"name": "Max Response (ms)", "value": str(max_elapsed)},
            {"name": "Avg Latency (ms)", "value": f"{avg_latency:.0f}"},
        ],
        "steps": [
            {
                "name": f"Sample execution ({total} requests)",
                "status": overall_status,
                "start": start_ts,
                "stop": stop_ts,
                "steps": [],
                "attachments": [],
                "parameters": [],
                "statusDetails": {},
            }
        ],
        "attachments": [],
        "links": [{"url": url_sample, "name": "Target URL", "type": "link"}] if url_sample else [],
        "statusDetails": (
            {"message": f"Error rate: {error_rate:.2f}% ({failed_count}/{total} requests failed)"}
            if failed_count > 0 else {}
        ),
    }

    out_path = os.path.join(OUTPUT_DIR, f"{summary_id}-result.json")
    with open(out_path, "w", encoding="utf-8") as out:
        json.dump(summary_result, out, indent=2)

    # Individual results for failed samples only
    failed_rows = [r for r in rows if r.get("success", "true").strip().lower() != "true"]
    for i, row in enumerate(failed_rows[:200]):  # cap at 200 failures per label
        ts = safe_int(row.get("timeStamp", 0))
        elapsed = safe_int(row.get("elapsed", 0))
        code = row.get("responseCode", "").strip()
        message = row.get("responseMessage", "").strip()
        thread = row.get("threadName", "").strip()
        url = row.get("URL", "").strip()
        failure_msg = row.get("failureMessage", "").strip()
        latency = safe_int(row.get("Latency", 0))

        st = "broken" if code.startswith("5") else "failed"
        fail_id = str(uuid.uuid4())
        all_result_ids.append(fail_id)

        fail_result = {
            "uuid": fail_id,
            "historyId": str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{label}_fail_{i}")),
            "name": f"[FAIL] {label} — HTTP {code}",
            "fullName": label,
            "status": st,
            "start": ts,
            "stop": ts + elapsed,
            "description": f"Failed request #{i+1} in label: **{label}**\n\nURL: `{url}`\nThread: `{thread}`",
            "labels": [
                {"name": "suite", "value": "JMeter Performance Test"},
                {"name": "subSuite", "value": f"{label} — Failures"},
                {"name": "tag", "value": "failure"},
                {"name": "tag", "value": "jmeter"},
                {"name": "framework", "value": "JMeter"},
                {"name": "language", "value": "Java"},
            ],
            "parameters": [
                {"name": "URL", "value": url},
                {"name": "Response Code", "value": code},
                {"name": "Response Message", "value": message},
                {"name": "Elapsed (ms)", "value": str(elapsed)},
                {"name": "Latency (ms)", "value": str(latency)},
                {"name": "Thread", "value": thread},
            ],
            "steps": [],
            "attachments": [],
            "links": [{"url": url, "name": "Target URL", "type": "link"}] if url else [],
            "statusDetails": {
                "message": failure_msg or f"HTTP {code}: {message}",
                "trace": f"URL: {url}\nThread: {thread}\nResponse Code: {code}\nResponse Message: {message}",
            },
        }

        out_path = os.path.join(OUTPUT_DIR, f"{fail_id}-result.json")
        with open(out_path, "w", encoding="utf-8") as out:
            json.dump(fail_result, out, indent=2)

    print(f"  [{label}] {total} samples | {passed_count} passed | {failed_count} failed | "
          f"avg {avg_elapsed:.0f}ms | p90 {p90_elapsed}ms | {error_rate:.2f}% errors")

# categories.json for better Allure failure grouping
categories = [
    {"name": "Server Errors (5xx)", "matchedStatuses": ["broken"]},
    {"name": "Client Errors (4xx)", "matchedStatuses": ["failed"]},
    {"name": "Passed", "matchedStatuses": ["passed"]},
]
with open(os.path.join(OUTPUT_DIR, "categories.json"), "w", encoding="utf-8") as f:
    json.dump(categories, f, indent=2)

result_files = [x for x in os.listdir(OUTPUT_DIR) if x.endswith("-result.json")]
print(f"\nDone. Written {len(result_files)} result files to: {OUTPUT_DIR}")
