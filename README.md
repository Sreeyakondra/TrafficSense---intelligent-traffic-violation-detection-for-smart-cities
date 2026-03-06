# Traffic Violation Detection System

## Overview
This project aims to build a production-grade Traffic Violation Detection system using Computer Vision.

## Day 1 Setup
- Basic project structure.
- Camera stream handling (Webcam/RTSP/Video File).
- Logging and Configuration.
- Clean and modular design.

## Day 2 – Camera Robustness
- Enhanced camera configuration (Webcam, RTSP, Video File).
- Automatic reconnection logic for stream failures.
- FPS throttling for consistent processing.
- Improved error handling and logging.

## Frame-Accurate Processing (Zero Frame Loss)
The system uses a **Producer-Consumer** architecture to ensure no frames are dropped.
- **Producer**: A dedicated thread captures frames from the camera and puts them into a queue.
- **Consumer**: The main application processes frames from the queue sequentially.
- **Config**: `MAX_FRAME_QUEUE_SIZE` controls the buffer size (default 100).
- **Trade-off**: If processing is slower than the camera FPS, the system will accumulate latency (lag) rather than skipping frames. This ensures every single frame is analyzed.

## Day 3 – YOLO Object Detection
Integrated **YOLOv11** (via `ultralytics`) for real-time object detection.
- **Model**: Default is `yolo11n.pt` (nano) for performance, optimized for CPU.
- **Classes**: Detects Persons, Cars, Motorcycles, Buses, and Trucks.
- **Pipeline**: Detections run sequentially on the buffered frames, ensuring every frame is analyzed.

## How to Run
1. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
2. Run the main application:
   ```bash
   python3 main.py
   ```
3. To exit the application, press 'q'.

## Configuration

## Day 4 – Helmet Violation Detection
Implemented a robust helmet violation detection system for two-wheelers.

### Key Logic
1. **Association**: 
    - Persons are associated with motorcycles based on spatial proximity (Euclidean distance) and IoU overlap.
    - Identification of **Rider** and **Pillion** logic ensures accurate targeting.

2. **Helmet Detection**:
    - A dedicated `HelmetDetector` module analyzes the head region of associated riders.
    - Uses a confidence threshold (`HELMET_CONF_THRESHOLD`) for reliable classification.
    - *Note: Currently uses a placeholder logic (brightness heuristic) or loads a custom YOLO model if provided.*

3. **False-Positive Control**:
    - **Multi-Frame Validation**: A history buffer (default 5 frames) tracks each person's helmet status.
    - A violation is flagged **ONLY** if the helmet is missing consistently across all frames in the buffer.
    - This prevents single-frame detection failures (flickering) from triggering false alerts.

### Configuration
Updated `src/utils/config.py` with tracking parameHELMET_HISTORY_FRAMES = int(os.getenv("HELMET_HISTORY_FRAMES", 5)) # Number of frames to check for persistent violation
PERSON_BIKE_DISTANCE_THRESHOLD = int(os.getenv("PERSON_BIKE_DISTANCE_THRESHOLD", 50)) # Max distance (pixels) to associate person with bike

## Day 5 – Local Storage with SQLite
Integrated **SQLite** for lightweight, reliable local storage of violation events.

### Core Design Principles
1. **Event-Based Logging**: 
    - A confirmed violation is logged **ONLY ONCE** per event.
    - Continuous detection of the same violation across frames does NOT create duplicate records.
    - A **Cooldown Mechanism** (default 10s) ensures no spamming for the same track ID.
2. **Schema**:
    - Single table `violations` stores all relevant data.
    - Fields: `timestamp`, `violation_type`, `vehicle_type`, `rider_helmet`, `pillion_helmet`.
    - Future-proof for adding image paths and cloud sync status.
3. **Cloud Compatibility**:
    - This local database acts as a buffer. 
    - Future modules can read from this DB to publish MQTT messages to the cloud without blocking the main detection loop.

### Verifying SQLite Storage
The system now explicitly logs the database path on startup. To manually inspect the data:
```bash
sqlite3 data/violations.db "SELECT * FROM violations;"
```
Note: Tables are created immediately upon application start.

## Day 6 – MQTT Edge-to-Cloud Communication
Implemented a reliable **Store-and-Forward** architecture for Edge-to-Cloud data transmission.

### Core Design Principles
1. **Zero Data Loss**: 
    - The local SQLite database acts as the **Single Source of Truth** and buffer.
    - Violations are published to the MQTT broker asynchronously.
    - **Records are deleted from SQLite ONLY after successful publication.**
2. **Non-Blocking Operation**:
    - Publishing runs in a background thread (`MQTTPublisher`), ensuring the main detection loop is **never blocked** by network latency or outages.
3. **Resilience**:
    - If the network fails, data accumulates locally in SQLite.
    - When the network restores, the publisher automatically drains the queue (FIFO).

### Configuration
Update `src/utils/config.py` with your broker details:
```python
MQTT_BROKER = "broker.hivemq.com"
MQTT_TOPIC = "traffic/violations"
MQTT_RETRY_INTERVAL = 5 # Seconds
```

### Dependencies
- `paho-mqtt`
- `sqlite3`

## Violation Type Standardization
To maintain data integrity across edge logging, MQTT transmission, and cloud storage, the system enforces a strict snake_case standard for violation types.
- **Internal Format:** Standardized snake_case (e.g., `no_helmet`, `no_helmet_pillion` or `signal_jump`).
- **Display Format:** Helper functions (`get_violation_display_name`) map internal formats back to Human Readable strings for UIs and API responses.
- **Why Consistency is Required:** Ensures accurate SQL aggregation (e.g., COUNT), case-insensitive queries (`LOWER()`), scalable API stats, and proper validation before MQTT transmission and DB insertions.

## Day 12 — License Plate Detection
Added Automatic License Plate Recognition (ANPR) Stage 1 capability to crop plates from violating vehicles.

### Automatic License Plate Model Setup
- **Automatic Download**: To ensure seamless setup, the `PlateDetector` checks for `license_plate_detector.pt`. If missing, it automatically downloads a lightweight fallback YOLO model and initializes.
- **Directories**: Automatically ensures `data/plates/` exists before saving crops.

### Core Features
- **Plate Detection Strategy**: The system attempts detection within the bounding box (ROI) of the violating vehicle. If not found, it falls back to a full-frame search.
- **Cropping & Storage**: Saves cropped plate images in `data/plates/` with timestamped filenames.
- **Database Storage**: The SQLite API has been migrated to include a `plate_image_path` TEXT column in the `violations` table, which is updated whenever a plate is saved.
- **Efficiency**: Plate extraction *only* triggers upon successfully confirmed violations to maintain a lightweight pipeline.
