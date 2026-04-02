import os

# Camera Settings
# CAMERA_ID for distributed system
CAMERA_ID = os.getenv("CAMERA_ID", "HYD_JNTU_CAM01")

# CAMERA_TYPE options: "webcam", "rtsp", "video"
CAMERA_TYPE = os.getenv("CAMERA_TYPE", "video")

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
VIDEO_PATH = os.getenv("VIDEO_PATH", "/Users/shero/Desktop/Major project ag/test videos/14985169_1920_1080_25fps.mp4")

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

# Helmet Violation Detection Settings
HELMET_CONF_THRESHOLD = float(os.getenv("HELMET_CONF_THRESHOLD", 0.3))  # YOLO inference conf floor
HELMET_HISTORY_FRAMES = int(os.getenv("HELMET_HISTORY_FRAMES", 5))  # Frames in temporal buffer (violation needs 4/5)
PERSON_BIKE_DISTANCE_THRESHOLD = int(os.getenv("PERSON_BIKE_DISTANCE_THRESHOLD", 50))  # Max px distance to associate person with bike

# Path to the pretrained YOLOv8 helmet detection model weights.
HELMET_MODEL_PATH = os.getenv("HELMET_MODEL_PATH", "models/helmet_detector.pt")

# Fraction of the person bounding box height used as the head region crop.
# Increased to 1.0 (full body) because testing revealed YOLOv8 model assumes full-body context,
# and stripping torso leads to catastrophic rate of false "Helmet" confidence.
HELMET_HEAD_RATIO = float(os.getenv("HELMET_HEAD_RATIO", 1.0))

# Minimum model confidence to keep a raw detection in the scoring pool.
# 0.25 is low intentionally — head crops from distant cameras are small.
HELMET_VALID_CONF_MIN = float(os.getenv("HELMET_VALID_CONF_MIN", 0.25))

# Minimum winning confidence to commit to a model decision.
# Below this the frame is skipped (returns None) — NOT routed to heuristic.
# Lowered from 0.55 → 0.40 to capture more genuine no-helmet cases.
HELMET_DECISION_CONF_MIN = float(os.getenv("HELMET_DECISION_CONF_MIN", 0.40))

# Cloud API endpoint for evidence upload
CLOUD_API_URL = os.getenv("CLOUD_API_URL", "http://127.0.0.1:8000/upload-evidence")

# Database Settings
# Path to the SQLite database file
# DB_PATH = "data/violations.db"
DB_PATH = os.getenv("DB_PATH", "data/violations.db")

# Violation Cooldown Settings
# Cooldown in seconds to prevent duplicate logs for the same violation event
VIOLATION_COOLDOWN_SECONDS = int(os.getenv("VIOLATION_COOLDOWN_SECONDS", 10))

# MQTT Settings
MQTT_BROKER = os.getenv("MQTT_BROKER", "broker.hivemq.com")
MQTT_PORT = int(os.getenv("MQTT_PORT", 1883))
MQTT_TOPIC = os.getenv("MQTT_TOPIC", "traffic/violations")
MQTT_QOS = int(os.getenv("MQTT_QOS", 1))
MQTT_KEEPALIVE = int(os.getenv("MQTT_KEEPALIVE", 60))
MQTT_RETRY_INTERVAL = int(os.getenv("MQTT_RETRY_INTERVAL", 5))
