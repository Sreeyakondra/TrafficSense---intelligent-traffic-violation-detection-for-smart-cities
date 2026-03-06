import os

# MQTT Configuration
MQTT_BROKER = "broker.hivemq.com"
MQTT_PORT = 1883
MQTT_TOPIC = "traffic/violations"

# Cloud Database Configuration
# Uses absolute path relative to the cloud directory or a fixed path
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CLOUD_DB_PATH = os.path.join(BASE_DIR, "data", "cloud_violations.db")

# Logging Configuration
LOG_FILE = os.path.join(BASE_DIR, "logs", "cloud.log")
LOG_LEVEL = "INFO"
