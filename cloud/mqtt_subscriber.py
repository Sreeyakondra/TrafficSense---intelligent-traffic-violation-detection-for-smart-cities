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
        
        self.last_heartbeat_time = time.time()
        self.last_email_sent_time = 0
        self.system_status = "OK"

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
                self.last_heartbeat_time = time.time()
                self.system_status = "OK"
                self.db_handler.update_status(self.system_status, self.last_heartbeat_time)
                logger.debug(f"Heartbeat received. Status updated to OK.")
                return

            logger.info(f"Message received on {msg.topic}")
            data = json.loads(payload)
            if self.validate_message(data):
                self.db_handler.insert_violation(data)
                
                # Check for pending evidence
                edge_id = data.get('edge_id') or data.get('id')
                evidence_id = data.get('evidence_id')
                if edge_id and evidence_id:
                    pending = self.db_handler.get_pending_evidence_by_edge_id(edge_id)
                    if pending:
                        self.db_handler.link_evidence(edge_id, evidence_id, pending['snapshot_path'], pending['evidence_hash'])
                        self.db_handler.delete_pending_evidence_by_edge_id(edge_id)
                        logger.info(f"Evidence linked successfully after violation arrival")
                        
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
        interval = 5
        while True:
            current_time = time.time()
            time_diff = current_time - self.last_heartbeat_time
            
            if time_diff > 15:
                if self.system_status == "OK":
                    logger.warning("System OFFLINE: No heartbeat received for over 15 seconds.")
                self.system_status = "OFFLINE"
            else:
                self.system_status = "OK"
                
            self.db_handler.update_status(self.system_status, self.last_heartbeat_time)

            if time_diff > 60 and (current_time - self.last_email_sent_time > 300):
                logger.error("System OFFLINE for over 60 seconds! Sending email alert.")
                subject = "🚨 Edge Device Offline Alert"
                message = "Edge device has been offline for more than 60 seconds. Immediate attention required."
                if send_email(subject, message):
                    self.last_email_sent_time = current_time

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
