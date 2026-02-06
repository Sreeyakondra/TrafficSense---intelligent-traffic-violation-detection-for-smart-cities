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
Check `src/utils/config.py` to adjust settings like `CAMERA_SOURCE` and `LOG_LEVEL`.
