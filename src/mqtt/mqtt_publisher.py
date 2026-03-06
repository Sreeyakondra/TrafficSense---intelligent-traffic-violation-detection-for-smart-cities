import paho.mqtt.client as mqtt
import json
import time
import threading
from src.utils import config
from src.utils.logger import setup_logger
from src.storage.sqlite_handler import SQLiteHandler

logger = setup_logger(__name__)

class MQTTPublisher:
    def __init__(self):
        """
        Initialize MQTT Publisher.
        """
        self.broker = config.MQTT_BROKER
        self.port = config.MQTT_PORT
        self.topic = config.MQTT_TOPIC
        self.client = mqtt.Client()
        self.client.on_connect = self.on_connect
        self.client.on_disconnect = self.on_disconnect
        self.client.on_publish = self.on_publish
        
        self.connected = False
        self.db_handler = SQLiteHandler(config.DB_PATH)
        self.running = False
        self.lock = threading.Lock()

    def on_connect(self, client, userdata, flags, rc):
        """
        Callback for when the client receives a CONNACK response from the server.
        """
        if rc == 0:
            logger.info("Connected to MQTT Broker!")
            self.connected = True
        else:
            logger.error(f"Failed to connect, return code {rc}")
            self.connected = False

    def on_disconnect(self, client, userdata, rc):
        """
        Callback for when the client disconnects from the server.
        """
        logger.warning(f"Disconnected from MQTT Broker. Result code: {rc}")
        self.connected = False

    def on_publish(self, client, userdata, mid):
        """
        Callback for when a message is published.
        """
        pass

    def start(self):
        """
        Start the MQTT client and the background publishing loop.
        """
        try:
            logger.info(f"Connecting to MQTT Broker {self.broker}:{self.port}...")
            self.client.connect(self.broker, self.port, config.MQTT_KEEPALIVE)
            self.client.loop_start()
            self.running = True
            
            # Start background thread for queue processing
            self.queue_thread = threading.Thread(target=self._queue_loop, daemon=True)
            self.queue_thread.start()
            logger.info("MQTT Publisher started with background queue processing.")
        except Exception as e:
            logger.error(f"Failed to start MQTT Publisher: {e}")

    def stop(self):
        """
        Stop the MQTT client and background threads.
        """
        self.running = False
        if hasattr(self, 'queue_thread'):
            self.queue_thread.join(timeout=2.0)
            
        self.client.loop_stop()
        self.client.disconnect()
        logger.info("MQTT Publisher stopped.")

    def _queue_loop(self):
        """
        Background loop to periodically check and publish violations.
        """
        while self.running:
            try:
                if self.connected:
                    self.process_queue()
                
                # Sleep for retry interval or a shorter duration if queue is empty/processed
                # But requirement says "Retry after MQTT_RETRY_INTERVAL" on failure
                # We can just check periodically.
                time.sleep(config.MQTT_RETRY_INTERVAL) 
            except Exception as e:
                logger.error(f"Error in queue loop: {e}")
                time.sleep(config.MQTT_RETRY_INTERVAL)

    def publish_violation(self, violation):
        """
        Publish a single violation to MQTT.
        
        Args:
            violation (dict): Violation data to publish.
            
        Returns:
            bool: True if published successfully, False otherwise.
        """
        if not self.connected:
            return False

        try:
            payload = json.dumps(violation)
            result = self.client.publish(self.topic, payload, qos=config.MQTT_QOS)
            status = result.rc
            
            if status == mqtt.MQTT_ERR_SUCCESS:
                # Wait for publish to complete
                result.wait_for_publish(timeout=2.0)
                if not result.is_published():
                    logger.warning(f"Publish timeout for violation ID {violation['id']}. Will retry.")
                    return False
                        
                logger.info(f"Published violation ID {violation['edge_id']} to {self.topic}")
                return True
            else:
                logger.error(f"Failed to publish message to topic {self.topic}")
                return False
        except Exception as e:
            logger.error(f"Exception during publish: {e}")
            return False

    def process_queue(self):
        """
        Check for pending violations in DB and publish them (Store-and-Forward).
        Should be called periodically from the main loop.
        """
        if not self.connected:
            return

        with self.lock:
            # Fetch one by one or small batch to ensure strict ordering and transactional integrity
            violations = self.db_handler.fetch_oldest_violations(limit=1)
            
            if not violations:
                logger.debug("No violations to publish.")
                return # Nothing to publish

            logger.debug(f"Fetched {len(violations)} violations to publish.")

            for violation in violations:
                success = self.publish_violation(violation)
                if success:
                    # Remove from DB only on success
                    deleted = self.db_handler.delete_violation(violation['edge_id'])
                    if deleted:
                        logger.debug(f"Removed violation ID {violation['edge_id']} from local DB.")
                    else:
                        logger.error(f"Failed to remove violation ID {violation['edge_id']} from DB after publish!")
                else:
                    # Stop processing queue on failure to preserve order and retry later
                    logger.warning("Publish failed, halting queue processing for now.")
                    break
