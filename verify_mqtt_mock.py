import unittest
from unittest.mock import MagicMock, patch
import json
import time
from src.mqtt.mqtt_publisher import MQTTPublisher

class TestMQTTPublisher(unittest.TestCase):
    @patch('src.mqtt.mqtt_publisher.config')
    @patch('src.mqtt.mqtt_publisher.SQLiteHandler')
    @patch('src.mqtt.mqtt_publisher.mqtt.Client')
    def test_store_and_forward(self, mock_mqtt_client_cls, mock_sqlite_cls, mock_config):
        # Setup mocks
        mock_mqtt_instance = mock_mqtt_client_cls.return_value
        mock_db_instance = mock_sqlite_cls.return_value
        
        # Mock Config
        mock_config.MQTT_BROKER = "test_broker"
        mock_config.MQTT_PORT = 1883
        mock_config.MQTT_TOPIC = "test/topic"
        mock_config.MQTT_QOS = 1
        mock_config.MQTT_KEEPALIVE = 60
        mock_config.MQTT_RETRY_INTERVAL = 0.1 # fast retry for test
        
        # Initialize Publisher
        publisher = MQTTPublisher()
        
        # Simulate Connect
        publisher.on_connect(mock_mqtt_instance, None, None, 0)
        self.assertTrue(publisher.connected)
        
        # Test 1: Empty Queue
        mock_db_instance.fetch_oldest_violations.return_value = []
        publisher.process_queue()
        mock_mqtt_instance.publish.assert_not_called()
        
        # Test 2: Publish Success
        violation = {'id': 1, 'type': 'test'}
        mock_db_instance.fetch_oldest_violations.return_value = [violation]
        mock_publish_result = MagicMock()
        mock_publish_result.rc = 0 # Success
        mock_mqtt_instance.publish.return_value = mock_publish_result
        mock_db_instance.delete_violation.return_value = True
        
        publisher.process_queue()
        
        mock_mqtt_instance.publish.assert_called_with("test/topic", json.dumps(violation), qos=1)
        mock_db_instance.delete_violation.assert_called_with(1)
        
        # Test 3: Publish Failure (Network Error)
        mock_mqtt_instance.reset_mock()
        mock_db_instance.reset_mock()
        
        mock_db_instance.fetch_oldest_violations.return_value = [violation]
        mock_publish_result.rc = 1 # Error
        mock_mqtt_instance.publish.return_value = mock_publish_result
        
        publisher.process_queue()
        
        mock_mqtt_instance.publish.assert_called()
        mock_db_instance.delete_violation.assert_not_called() # Should NOT delete if publish fails

        print("TestMQTTPublisher Passed!")

if __name__ == '__main__':
    unittest.main()
