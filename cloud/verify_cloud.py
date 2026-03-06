import paho.mqtt.client as mqtt
import json
import time
import sqlite3
import os
import sys

# Add project root to path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from cloud.config import MQTT_BROKER, MQTT_PORT, MQTT_TOPIC, CLOUD_DB_PATH
from src.utils.constants import VIOLATION_TYPES

def verify_cloud():
    print("Starting Cloud Verification...")
    
    # 1. Clear DB for clean slate (optional, but good for test)
    # We won't clear it to simulate real persistence, but we'll check for a specific ID.
    test_id = int(time.time())
    
    client = mqtt.Client(client_id="CloudVerifier", callback_api_version=mqtt.CallbackAPIVersion.VERSION2)
    client.connect(MQTT_BROKER, MQTT_PORT, 60)
    
    # 2. Publish Valid Message
    valid_payload = {
        "id": test_id,
        "timestamp": "2023-10-27T10:00:00",
        "violation_type": VIOLATION_TYPES["NO_HELMET"],
        "vehicle_type": "Test Vehicle",
        "rider_helmet": False,
        "pillion_helmet": False,
        "snapshot_path": "/tmp/test.jpg"
    }
    
    print(f"Publishing valid message with ID {test_id}...")
    client.publish(MQTT_TOPIC, json.dumps(valid_payload))
    
    # 3. Publish Invalid Message (missing fields)
    invalid_payload = {
        "id": test_id + 1,
        "timestamp": "2023-10-27T10:01:00"
        # Missing other fields
    }
    
    print(f"Publishing invalid message with ID {test_id + 1}...")
    client.publish(MQTT_TOPIC, json.dumps(invalid_payload))
    
    time.sleep(2) # Wait for subscriber to process
    
    client.disconnect()
    
    # 4. Verify Database
    print(f"Checking database at {CLOUD_DB_PATH}...")
    if not os.path.exists(CLOUD_DB_PATH):
        print("❌ Database file NOT found!")
        return
        
    try:
        conn = sqlite3.connect(CLOUD_DB_PATH)
        cursor = conn.cursor()
        
        # Check valid message
        cursor.execute("SELECT * FROM cloud_violations WHERE edge_id=?", (test_id,))
        row = cursor.fetchone()
        
        if row:
            print(f"✅ Found valid message with edge_id {test_id}")
            # print(row)
        else:
            print(f"❌ Failed to find valid message with edge_id {test_id}")

        # Check invalid message
        cursor.execute("SELECT * FROM cloud_violations WHERE edge_id=?", (test_id + 1,))
        row_invalid = cursor.fetchone()
        
        if not row_invalid:
            print(f"✅ Invalid message with edge_id {test_id + 1} was correctly NOT inserted.")
        else:
            print(f"❌ Invalid message with edge_id {test_id + 1} WAS inserted (It should not have been).")
            
        conn.close()
        
    except sqlite3.Error as e:
        print(f"❌ Database error: {e}")

if __name__ == "__main__":
    verify_cloud()
