import streamlit as st
import sqlite3
import json
from datetime import datetime, timedelta
import pandas as pd

st.set_page_config(page_title="IoT Utility Monitoring", layout="wide")

st.title("IoT Utility Monitoring Dashboard")
st.write("Real-time telemetry from local IoT server")

# Database connection
DB_PATH = "iot_data.db"

@st.cache_resource
def get_db_connection():
    return sqlite3.connect(DB_PATH, check_same_thread=False)

def get_latest_telemetry(window_minutes=10):
    conn = get_db_connection()
    cursor = conn.cursor()
    recent = (datetime.utcnow() - timedelta(minutes=window_minutes)).isoformat() + "Z"
    try:
        cursor.execute(
            "SELECT device_id, metric, timestamp, value, unit, status FROM telemetry WHERE timestamp >= ? ORDER BY timestamp DESC LIMIT 200",
            (recent,)
        )
        rows = cursor.fetchall()
        return [
            {"device_id": r[0], "metric": r[1], "timestamp": r[2], "value": r[3], "unit": r[4], "status": r[5]}
            for r in rows
        ]
    except Exception:
        return []

def get_device_summary():
    conn = get_db_connection()
    cursor = conn.cursor() # Fixed the error here
    try:
        cursor.execute("SELECT DISTINCT device_id FROM telemetry ORDER BY device_id")
        return [r[0] for r in cursor.fetchall()]
    except Exception:
        return []

# Sidebar controls
st.sidebar.header("Controls")
window = st.sidebar.slider("Time window (minutes)", 1, 60, 10)
refresh_button = st.sidebar.button("Refresh Data")

if refresh_button:
    st.rerun()

# Main dashboard
col1, col2, col3 = st.columns(3)

with col1:
    st.metric("Active Devices", len(get_device_summary()))

with col2:
    telemetry = get_latest_telemetry(window)
    if isinstance(telemetry, list) and len(telemetry) > 0:
        try:
            latest_time = datetime.fromisoformat(telemetry[0]["timestamp"].replace("Z", "+00:00"))
            st.metric("Latest Reading", latest_time.strftime("%H:%M:%S"))
        except Exception:
            st.metric("Latest Reading", "Format Error")
    else:
        st.metric("Latest Reading", "No data")

with col3:
    st.metric("Total Records", len(telemetry) if isinstance(telemetry, list) else 0)

st.divider()

# Telemetry table
st.subheader("Latest Telemetry")
if isinstance(telemetry, list) and len(telemetry) > 0:
    df = pd.DataFrame(telemetry)
    df = df[["device_id", "metric", "value", "unit", "timestamp", "status"]]
    st.dataframe(df, use_container_width=True)
else:
    st.info("No telemetry data available in the selected time window.")

st.divider()

# API endpoint test
st.subheader("API Health Check")
try:
    import urllib.request
    with urllib.request.urlopen("http://localhost:5000/static/signup.html", timeout=5) as r:
        st.success(f"✅ Local IoT server is responding on Port 5000 (HTTP {r.status})")
        st.info("Your backend system is online and serving files properly.")
except Exception as e:
    st.error(f"❌ Unable to reach local IoT server: {e}")
