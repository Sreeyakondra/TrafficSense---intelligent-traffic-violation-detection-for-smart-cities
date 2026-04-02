from dotenv import load_dotenv
load_dotenv()  # Load .env before any os.environ reads (needed when running standalone)

import json
import logging
import time
import sys
import paho.mqtt.client as mqtt
from cloud.config import MQTT_BROKER, MQTT_PORT, MQTT_TOPIC, LOG_FILE, LOG_LEVEL
from cloud.cloud_db import CloudDBHandler
from src.utils.constants import VIOLATION_TYPES
from cloud.email_alert import send_email
import threading

# Configure logging
logging.basicConfig(
    filename=LOG_FILE,
    level=getattr(logging, LOG_LEVEL),
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
# Add console handler for immediate feedback
console_handler = logging.StreamHandler(sys.stdout)
console_handler.setLevel(logging.INFO)
formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
console_handler.setFormatter(formatter)
logging.getLogger().addHandler(console_handler)

logger = logging.getLogger("cloud_subscriber")

class CloudSubscriber:
    def __init__(self):
        self.db_handler = CloudDBHandler()
        self.client = mqtt.Client(client_id="CloudSubscriber_TrafficSense", protocol=mqtt.MQTTv311, callback_api_version=mqtt.CallbackAPIVersion.VERSION2)
        self.client.on_connect = self.on_connect
        self.client.on_message = self.on_message
        self.client.on_disconnect = self.on_disconnect
        
        # Edge status tracking: {'camera_id': last_seen_timestamp}
        self.edge_status = {}
        # Edge online state: {'camera_id': 'ONLINE'/'OFFLINE'}
        self.edge_online_state = {}
        # Tracking last email sent time per camera to prevent spam: {'camera_id': last_email_time}
        self.edge_email_cooldown = {}

    def on_connect(self, client, userdata, flags, rc, properties=None):
        if rc == 0:
            logger.info(f"Connected to MQTT Broker: {MQTT_BROKER}")
            client.subscribe(MQTT_TOPIC)
            client.subscribe("traffic/heartbeat")
            logger.info(f"Subscribed to topics: {MQTT_TOPIC}, traffic/heartbeat")
        else:
            logger.error(f"Failed to connect, return code {rc}")

    def on_disconnect(self, client, userdata, flags, rc, properties=None):
        logger.warning(f"Disconnected from MQTT Broker. Return code: {rc}")
        if rc != 0:
            logger.info("Attempting to reconnect...")

    def on_message(self, client, userdata, msg):
        try:
            payload = msg.payload.decode('utf-8')
            
            if msg.topic == "traffic/heartbeat":
                heartbeat_data = json.loads(payload)
                camera_id = heartbeat_data.get("camera_id")
                if camera_id:
                    self.edge_status[camera_id] = time.time()
                    
                    # If this device was previously offline, it's back online!
                    if self.edge_online_state.get(camera_id) != "ONLINE":
                        logger.info(f"Heartbeat received from {camera_id}. System status updated to ONLINE.")
                        self.edge_online_state[camera_id] = "ONLINE"
                        
                    self.db_handler.update_status(camera_id, "ONLINE", self.edge_status[camera_id])
                return

            logger.info(f"Message received on {msg.topic}")
            data = json.loads(payload)
            if self.validate_message(data):
                self.db_handler.insert_violation(data)
                
                # Check for pending evidence
                evidence_id = data.get('evidence_id')
                evidence_hash = data.get('evidence_hash')
                if evidence_hash and evidence_id:
                    pending = self.db_handler.get_pending_evidence_by_hash(evidence_hash)
                    if pending:
                        self.db_handler.link_evidence(evidence_hash, evidence_id, pending['snapshot_path'])
                        self.db_handler.delete_pending_evidence_by_hash(evidence_hash)
                        logger.info(f"Evidence linked successfully after violation arrival using hash")
                        
            else:
                logger.warning(f"Invalid message format dropped: {data}")

        except json.JSONDecodeError as e:
            logger.error(f"Failed to decode JSON: {e}")
            logger.debug(f"Raw payload: {msg.payload}")
        except Exception as e:
            logger.error(f"Unexpected error processing message: {e}")

    def validate_message(self, data):
        """
        Validate that the message contains all required fields.
        Required fields: id, timestamp, violation_type, vehicle_type, 
        rider_helmet, pillion_helmet, snapshot_path
        """
        required_fields = [
            "id", "timestamp", "violation_type", "vehicle_type",
            "rider_helmet", "pillion_helmet", "snapshot_path"
        ]
        
        missing_fields = [field for field in required_fields if field not in data]
        
        if missing_fields:
            logger.error(f"Validation failed. Missing fields: {missing_fields}")
            return False
            
        violation_type = data.get("violation_type")
        if violation_type not in VIOLATION_TYPES.values():
            logger.error(f"Validation failed. Invalid violation_type: {violation_type}")
            return False
        
        return True

    def monitor_health(self):
        """Background thread: checks for devices that have stopped sending heartbeats."""
        interval = 10
        OFFLINE_THRESHOLD = 60   # seconds without a heartbeat → device is OFFLINE
        EMAIL_COOLDOWN    = 300  # seconds between repeated offline alerts for same device

        logger.info("Health monitor thread running (checks every %ds, offline threshold %ds).",
                    interval, OFFLINE_THRESHOLD)

        while True:
            current_time = time.time()

            # Take a snapshot of tracked devices to avoid dict-size-change-during-iteration
            for camera_id in list(self.edge_status.keys()):
                last_seen = self.edge_status[camera_id]
                time_diff = current_time - last_seen

                logger.debug(
                    "Device %s — last heartbeat: %s (%.1fs ago)",
                    camera_id, time.ctime(last_seen), time_diff
                )

                if time_diff > OFFLINE_THRESHOLD:
                    current_status = self.edge_online_state.get(camera_id, "ONLINE")

                    # ── Transition ONLINE → OFFLINE ──────────────────────────────────
                    if current_status == "ONLINE":
                        logger.warning(
                            "Device %s considered OFFLINE — no heartbeat for %.1fs "
                            "(last seen: %s).",
                            camera_id, time_diff, time.ctime(last_seen)
                        )
                        self.edge_online_state[camera_id] = "OFFLINE"
                        self.db_handler.update_status(camera_id, "OFFLINE", last_seen)

                    # ── Email alert (fires on transition AND re-fires after cooldown) ─
                    last_email_time = self.edge_email_cooldown.get(camera_id, 0)
                    seconds_since_last_email = current_time - last_email_time

                    if seconds_since_last_email > EMAIL_COOLDOWN:
                        subject = f"Edge Device Offline: {camera_id}"
                        message = (
                            f"The edge device '{camera_id}' has not sent a heartbeat "
                            f"for more than {OFFLINE_THRESHOLD} seconds.\n\n"
                            f"Last heartbeat received: {time.ctime(last_seen)}\n"
                            f"Time since last heartbeat: {time_diff:.0f}s\n\n"
                            "Please check the device connectivity and restart if necessary."
                        )

                        logger.info(
                            "Attempting to send offline alert email for device %s "
                            "(%.1fs since last alert).",
                            camera_id, seconds_since_last_email
                        )

                        try:
                            success = send_email(subject, message)
                            if success:
                                logger.info(
                                    "Offline alert email triggered for device %s.",
                                    camera_id
                                )
                                self.edge_email_cooldown[camera_id] = current_time
                            else:
                                logger.error(
                                    "Email alert failed for device %s — "
                                    "check SMTP credentials in .env.",
                                    camera_id
                                )
                        except Exception as exc:
                            logger.error(
                                "Email alert raised an exception for device %s: %s",
                                camera_id, exc
                            )
                    else:
                        logger.debug(
                            "Offline alert for device %s skipped — cooldown active "
                            "(%.1fs / %ds elapsed).",
                            camera_id, seconds_since_last_email, EMAIL_COOLDOWN
                        )

            time.sleep(interval)

    def run(self):
        logger.info(f"Starting Cloud Subscriber service...")
        logger.info(f"Connecting to {MQTT_BROKER}:{MQTT_PORT}...")
        
        # Start monitoring thread
        monitor_thread = threading.Thread(target=self.monitor_health, daemon=True)
        monitor_thread.start()
        logger.info("Monitoring thread started.")
        
        try:
            self.client.connect(MQTT_BROKER, MQTT_PORT, 60)
            self.client.loop_forever()
        except KeyboardInterrupt:
            logger.info("Cloud Subscriber stopped by user.")
            self.client.disconnect()
        except Exception as e:
            logger.critical(f"Cloud Subscriber crashed: {e}")

if __name__ == "__main__":
    subscriber = CloudSubscriber()
    subscriber.run()
