import time
import threading
import json
import logging
from datetime import datetime, timezone
from src.utils import config
from src.mqtt.mqtt_publisher import MQTTPublisher
from src.utils.logger import setup_logger

logger = setup_logger(__name__)

class HeartbeatThread(threading.Thread):
    def __init__(self, publisher: MQTTPublisher, device_id: str = "edge_1", interval: int = 10):
        super().__init__()
        self.publisher = publisher
        self.device_id = device_id
        self.interval = interval
        self._stop_event = threading.Event()
        self.daemon = True # allow main thread to exit

    def run(self):
        logger.info(f"Heartbeat thread started for device {self.device_id}")
        # Wait for publisher to connect, but publisher has its own thread. 
        # We can just publish, it will store-and-forward or send if connected.
        while not self._stop_event.is_set():
            payload = {
                "camera_id": self.device_id,
                "device": "edge",
                "timestamp": datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')
            }
            
            topic = "traffic/heartbeat"
            try:
                if self.publisher.connected:
                    self.publisher.client.publish(topic, json.dumps(payload), qos=1)
                    logger.info(f"Heartbeat sent to {topic}")
            except Exception as e:
                logger.error(f"Failed to send heartbeat: {e}")
                
            self._stop_event.wait(self.interval)

    def stop(self):
        self._stop_event.set()
        logger.info("Heartbeat thread stopped")
