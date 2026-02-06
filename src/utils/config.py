import os

# Camera Settings
# CAMERA_TYPE options: "webcam", "rtsp", "video"
CAMERA_TYPE = os.getenv("CAMERA_TYPE", "rtsp")

# Specific configurations for each type
# For webcam, CAMERA_SOURCE is usually an integer index (0, 1, etc.)
CAMERA_SOURCE = os.getenv("CAMERA_SOURCE", 0) 
try:
    CAMERA_SOURCE = int(CAMERA_SOURCE)
except ValueError:
    pass

# For RTSP stream
RTSP_URL = os.getenv("RTSP_URL", "rtsp://192.0.0.4:8080/h264_ulaw.sdp")#this rtsp link can change do changes acordingly

# For Video File
VIDEO_PATH = os.getenv("VIDEO_PATH", "/Users/shero/Downloads/14985169_1920_1080_25fps.mp4")

# Frame Rate Control
TARGET_FPS = int(os.getenv("TARGET_FPS", 15))

# Queue Size for Zero Frame Loss
MAX_FRAME_QUEUE_SIZE = int(os.getenv("MAX_FRAME_QUEUE_SIZE", 100))

# Frame Resolution
FRAME_WIDTH = int(os.getenv("FRAME_WIDTH", 640))
FRAME_HEIGHT = int(os.getenv("FRAME_HEIGHT", 480))

# Logging Settings
# Options: DEBUG, INFO, WARNING, ERROR, CRITICAL
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
LOG_FILE = "logs/app.log"

# YOLO Object Detection Settings
# Using YOLOv11 nano model for speed. 
# Options: yolo11n.pt, yolo11s.pt, yolo11m.pt, etc.
YOLO_MODEL_NAME = os.getenv("YOLO_MODEL_NAME", "yolo11n.pt")
YOLO_CONF_THRESHOLD = float(os.getenv("YOLO_CONF_THRESHOLD", 0.4))

# Compute Device
# Options: "cpu" (macOS/Development), "cuda" (Jetson Nano/GPU)
# Default is "cpu" to maintain macOS compatibility.
# For Jetson Nano, set DEVICE="cuda" in environment variables.
DEVICE = os.getenv("DEVICE", "cpu")

# Jetson Nano Optimization Defaults (Suggestions):
# TARGET_FPS = 10-15
# MAX_FRAME_QUEUE_SIZE = 30-50
# FRAME_WIDTH = 640
# FRAME_HEIGHT = 480

# COCO Class IDs to detect
# 0: person, 2: car, 3: motorcycle, 5: bus, 7: truck
YOLO_CLASSES = [0, 2, 3, 5, 7]
