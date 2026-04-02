# How to Run the System

This is your step-by-step guide to running the TrafficSense project locally on your machine or deploying it to a Jetson Nano for demo purposes.

---

## 💻 Running on a Local Machine (Mac/Windows)

### 1. What You Need
- Python 3.10
- At least 8GB of RAM
- A working webcam or a sample traffic video to test with

### 2. Initial Setup
Open your terminal in the project folder and install the required Python libraries:
```bash
pip install -r requirements.txt
```
Next, review your `.env` file (or `src/utils/config.py`). Ensure `VIDEO_PATH` points to your test video if you aren't using a webcam.

### 3. Firing up the System
You need to start three separate processes for the system to work fully end-to-end. Open three different terminal tabs:

**Tab 1: The Cloud Database Subscriber**
This catches data being sent over the internet (via MQTT).
```bash
python -m cloud.mqtt_subscriber
```

**Tab 2: The Backend Server**
This runs the API that powers the dashboard.
```bash
uvicorn cloud.api:app --reload
```

**Tab 3: The Edge Traffic Processor**
This runs the actual video processing logic.
```bash
python main.py
```

### 4. Viewing the Results
Once the system starts logging violations, you can monitor the live feed by double-clicking the `cloud/dashboard/index.html` file in your browser. 

---

## 🤖 Deploying on an NVIDIA Jetson 

### 1. Pre-Deployment Checklist
- Check your python version (`python3 --version` should return 3.8 or 3.10)
- Confirm CUDA is enabled. Your YOLO models should print `device: 0` or `cuda` on startup, not `cpu`.

### 2. Tweak Your Settings
Running on edge hardware requires a few optimizations in your `.env` or configuration file:
- `DEVICE="cuda"` (Forces the GPU on)
- `CAMERA_TYPE="rtsp"` (If using an IP camera)
- `TARGET_FPS=10` (Lowering the FPS slightly helps the Jetson breathe without missing events)

### 3. Execution
The run steps are perfectly identical to the local setup:
Start the subscriber, load FastAPI, and execute `main.py`.

### 4. Final Demo Checks
Before presenting your project, double-check these three things:
1. **Model Loads:** When you run `main.py`, verify the console specifies it loaded on your GPU/CUDA.
2. **Camera Window:** An OpenCV popup should appear with bounding boxes drawn over the traffic.
3. **Data Sync:** Check your API terminal tab to verify that REST POST requests (`200 OK`) are landing successfully.
