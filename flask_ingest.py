from flask import Flask, request, jsonify
from flask_cors import CORS
import sqlite3
from datetime import datetime, timedelta
import os
import threading
import time

DB_PATH = "iot_data.db"

SQL_CREATE_TELEMETRY = """
CREATE TABLE IF NOT EXISTS telemetry (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    device_id TEXT NOT NULL,
    timestamp TEXT NOT NULL,
    metric TEXT NOT NULL,
    value REAL NOT NULL,
    unit TEXT,
    status TEXT,
    created_at TEXT NOT NULL
)
"""

app = Flask(__name__)
CORS(app)

# Simple SSE publish mechanism
last_update = None
update_event = threading.Event()


def init_db():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute(SQL_CREATE_TELEMETRY)
    conn.commit()
    conn.close()


def insert_rows(rows):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    now = datetime.utcnow().isoformat() + "Z"
    for row in rows:
        device_id = row.get("device_id", "unknown")
        timestamp = row.get("timestamp") or (datetime.utcnow().isoformat() + "Z")
        metric = row.get("metric", "unknown")
        try:
            value = float(row.get("value", 0))
        except Exception:
            value = 0.0
        unit = row.get("unit", "")
        status = row.get("status", "")
        cursor.execute(
            "INSERT INTO telemetry (device_id, timestamp, metric, value, unit, status, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (device_id, timestamp, metric, value, unit, status, now),
        )
    conn.commit()
    conn.close()


@app.route("/api/ingest", methods=["POST"])
def ingest():
    if not request.is_json:
        return jsonify({"status": "error", "message": "JSON required"}), 400
    payload = request.get_json()
    rows = payload if isinstance(payload, list) else [payload]
    try:
        insert_rows(rows)
        # notify SSE listeners that new telemetry arrived
        global last_update
        last_update = datetime.utcnow().isoformat() + "Z"
        update_event.set()
        return jsonify({"status": "ok", "rows": len(rows)}), 201
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route("/api/latest", methods=["GET"])
def latest():
    # optional query params: minutes (int)
    minutes = int(request.args.get("minutes", 10))
    threshold = (datetime.utcnow() - timedelta(minutes=minutes)).isoformat() + "Z"
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute(
        "SELECT device_id, timestamp, metric, value, unit, status FROM telemetry WHERE timestamp >= ? ORDER BY timestamp DESC LIMIT 500",
        (threshold,)
    )
    rows = cursor.fetchall()
    conn.close()
    data = [
        {
            "device_id": r[0],
            "timestamp": r[1],
            "metric": r[2],
            "value": r[3],
            "unit": r[4],
            "status": r[5],
        }
        for r in rows
    ]
    return jsonify({"status": "ok", "data": data})


@app.route("/", methods=["GET"])
def index():
    return "Garowe IoT Ingest Service"


@app.route('/api/stream')
def stream():
    def event_stream():
        last_sent = None
        # long-polling loop for SSE
        while True:
            # wait until update_event is set or timeout
            update_event.wait(15)
            if last_update and last_update != last_sent:
                yield f"data: {last_update}\n\n"
                last_sent = last_update
            # clear the event so we can wait for the next notification
            update_event.clear()
            # small sleep to avoid tight loop
            time.sleep(0.1)
    return app.response_class(event_stream(), mimetype='text/event-stream')


if __name__ == "__main__":
    init_db()
    port = int(os.environ.get("PORT", 5000))
    print(f"Starting Flask ingest service on port {port}")
    app.run(host="0.0.0.0", port=port)
