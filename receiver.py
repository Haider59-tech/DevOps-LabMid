"""Local Flask HTTP receiver for Jenkins pipeline test reports."""

import json
import os
import sys
from pathlib import Path

from flask import Flask, jsonify, request

app = Flask(__name__)
REPORT_PATH = Path(__file__).resolve().parent / "test-report.json"


@app.route("/report", methods=["POST"])
def receive_report():
    """Receive JSON test report, persist it to disk, and log summary."""
    payload = request.get_json(silent=True)
    if payload is None:
        return jsonify({"error": "Invalid or missing JSON payload"}), 400

    REPORT_PATH.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    timestamp = payload.get("timestamp", "N/A")
    overall_status = payload.get("overallStatus", "UNKNOWN")
    counts = payload.get("counts", {})
    total = counts.get("total", 0)
    passed = counts.get("passed", 0)
    failed = counts.get("failed", 0)

    print("---------------------------------------------------", flush=True)
    print(f"Timestamp      : {timestamp}", flush=True)
    print(f"Overall Status : {overall_status}", flush=True)
    print(f"Counts         : total={total}, passed={passed}, failed={failed}", flush=True)
    print(f"Saved Report   : {REPORT_PATH}", flush=True)
    print("---------------------------------------------------", flush=True)

    return (
        jsonify(
            {
                "status": "ok",
                "message": "Report saved to test-report.json",
                "overallStatus": overall_status,
            }
        ),
        200,
    )


if __name__ == "__main__":
    port = int(os.environ.get("RECEIVER_PORT", "5001"))
    print(f"Flask report receiver listening on http://0.0.0.0:{port}/report", file=sys.stdout, flush=True)
    app.run(host="0.0.0.0", port=port)
