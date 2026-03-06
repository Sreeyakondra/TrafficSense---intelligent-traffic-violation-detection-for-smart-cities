# PROJECT EXECUTION GUIDE
*Traffic Violation Detection System*

This document provides complete instructions to set up, run, and verify the Traffic Violation Detection System. It is structured for developers, operators, and evaluators to run the project without confusion.

---

## 1. SYSTEM ARCHITECTURE OVERVIEW

The system uses a decoupled Edge-to-Cloud architecture:

*   **Edge Node (e.g., Jetson Nano, Local Mac/PC):** Runs computationally heavy Computer Vision tasks (YOLOv11 vehicle detection, Helmet detection). It buffers violations in a local SQLite database and publishes them to the cloud via MQTT.
*   **Cloud Node (Laptop/Server):** Acts as the central data aggregator. It runs an MQTT Subscriber to listen for events, stores them in a cloud-side SQLite database, and serves a FastAPI REST backend for UI/Dashboards. 

**Data Flow Pipeline:**
`Camera → Detection (YOLO + Logic) → Local SQLite (Edge DB) → MQTT Publisher → MQTT Broker → MQTT Subscriber → Cloud SQLite (Cloud DB) → FastAPI REST API`

---

## 2. PREREQUISITES

Before starting, ensure your system meets the following requirements:

*   **Python Version:** Python 3.8+
*   **Operating System:** macOS (M-series/Intel), Linux (Ubuntu/Debian), or NVIDIA Jetson (JetPack 4.6+). 
*   **Required Tools:**
    *   `pip` (Python package manager)
    *   `sqlite3` (Command-line database inspector)
    *   MQTT Broker (Internet access required if using public HiveMQ, or local Mosquitto broker)

---

## 3. PROJECT SETUP (FIRST TIME ONLY)

Follow these steps to install the required dependencies.

### Edge Side (Jetson / Mac / Local PC)
Open a terminal in the main project root directory:

```bash
# Install core dependencies for camera, OpenCV, and MQTT
pip install -r requirements.txt
```
*(Note for Jetson Nano: Use `pip3 install -r requirements_jetson.txt` to avoid overwriting NVIDIA PyTorch wheels).*

### Cloud Side
Open a separate terminal and navigate to the cloud directory:

```bash
cd cloud
# Install FastAPI, Uvicorn, and MQTT client for backend services
pip install -r requirements.txt
```

---

## 4. RUNNING THE COMPLETE SYSTEM

To run the full end-to-end pipeline, start the services in the following order. You will need **three separate terminal windows**.

### STEP 1: Start Cloud Subscriber
Listen to MQTT messages and store valid data in the cloud DB.

```bash
# Terminal 1
cd cloud
python3 mqtt_subscriber.py
```
*Expected output:* `Connected to MQTT Broker: broker.hivemq.com` and `Subscribed to topic: traffic/violations`

### STEP 2: Start FastAPI Server
Run the REST API to expose cloud data.

```bash
# Terminal 2
cd cloud
uvicorn api:app --reload
```
*Expected:* The server will start on `http://127.0.0.1:8000`. You can access the auto-generated Swagger UI documentation at `http://127.0.0.1:8000/docs`.

### STEP 3: Run Edge System
Run camera ingestion, object detection, and MQTT publishing.

```bash
# Terminal 3 (From project root)
python3 main.py
```
*Expected:* The live camera feed will open. Detected violations are buffered locally and asynchronously sent to the cloud.

---

## 5. VERIFY SYSTEM IS WORKING

Use the following commands to verify data is flowing correctly.

### EDGE DB (Local Buffer)
Check if edge detections are saving correctly:
```bash
cd data
sqlite3 violations.db
SELECT * FROM violations;
```

### CLOUD DB (Central Storage)
Check if the cloud subscriber successfully saved the MQTT messages:
```bash
cd cloud/data
sqlite3 cloud_violations.db
SELECT * FROM cloud_violations;
```

### API Backend
Open your web browser and navigate to:
*   **Swagger Docs:** [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)
*   **Test Endpoint /violations:** Directly view all violation records.
*   **Test Endpoint /stats/summary:** View aggregated counts (e.g., total, helmets, today).

### MQTT Transmission
To verify messages are being sent over the network:
1.  Download [MQTT Explorer](http://mqtt-explorer.com/).
2.  Connect to your broker (e.g., `broker.hivemq.com` on port `1883`).
3.  Subscribe to the topic `traffic/violations` to see live JSON payloads arriving.

---

## 6. DATA FLOW VERIFICATION

To confirm end-to-end functionality, follow a single violation event:

1.  **Dectection:** Bring a camera feed up in `main.py` and trigger a violation (e.g., block the helmet logic or present a test image). Wait for the log: `VIOLATION CONFIRMED: Rider X - No Helmet detected!`
2.  **Stored in Edge:** Verify the cooldown logged it. `SQLite DB initialized at: ...`
3.  **Published to MQTT:** The edge console will output `Published violation ID X to traffic/violations`. The edge record is immediately deleted after publishing to ensure zero duplication.
4.  **Received in Cloud:** Terminal 1 (`mqtt_subscriber.py`) will output `Message received on traffic/violations`.
5.  **Stored in Cloud DB:** Run the `sqlite3` query in the `cloud/data` directory to see the new record.
6.  **Visible in API:** Refresh `http://127.0.0.1:8000/stats/summary` and observe the `total_violations` count increment by 1.

---

## 7. TROUBLESHOOTING

### MQTT Not Connecting
*   **Symptom:** Logs show `Failed to connect, return code 5` or timeout.
*   **Fix:** Ensure your machine has active internet access. Check `src/utils/config.py` and `cloud/config.py` to verify the `MQTT_BROKER` address is correct. If using a corporate network, port `1883` may be blocked (try a websocket or local broker).

### No Data in Cloud DB
*   **Symptom:** Subscriber logs receipt, but API shows no rows.
*   **Fix:** Verify payload JSON format. If it is rejected, the subscriber logs `Validation failed.` Confirm `violation_type` strictly matches the snake_case enum (e.g., `no_helmet`). 

### Helmet Count = 0 Issue (Case Mismatch)
*   **Symptom:** `stats/summary` endpoint shows `0` for helmet violations despite entries existing.
*   **Fix:** Ensure the database uses standard snake_case formats. Verify `api.py` utilizes the backward-compatible `LOWER(violation_type) = 'no_helmet'` query.

### Camera Not Opening
*   **Symptom:** `Warning: Could not open camera 0`.
*   **Fix:** Change `CAMERA_TYPE` in `src/utils/config.py` from `webcam` to `video` and map `VIDEO_FILE_PATH` to a testing `.mp4` file. Check Mac Privacy settings to ensure terminal access to the camera.

### Python Import Errors
*   **Symptom:** `ModuleNotFoundError: No module named 'src'`.
*   **Fix:** Always run edge scripts from the main repository root. Set `PYTHONPATH` if necessary: `export PYTHONPATH=$(pwd)` on Mac/Linux.

---

## FUTURE UPDATES INSTRUCTION

*Maintainers:* If new modules are added in the future (e.g., Dashboard UI, standard ANPR integration, Signal Detection), please **DO NOT rewrite this file from scratch.** 
Instead:
- **Append** new setup instructions under `PROJECT SETUP`.
- **Add** the relevant running steps (e.g., `STEP 4: Start Dashboard`) sequentially under `RUNNING THE COMPLETE SYSTEM`.
- **Maintain** the markdown formatting, code blocks, and existing architecture references. Updates should reflect the *current working system* without destroying previous configuration documentation.
