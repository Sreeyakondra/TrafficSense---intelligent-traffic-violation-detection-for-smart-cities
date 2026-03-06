import sys
import logging
logging.basicConfig(level=logging.DEBUG, stream=sys.stdout)

from src.utils import config
from src.storage.sqlite_handler import SQLiteHandler
from src.mqtt.mqtt_publisher import MQTTPublisher
import time

pub = MQTTPublisher()
pub.start()
time.sleep(10)
pub.stop()
