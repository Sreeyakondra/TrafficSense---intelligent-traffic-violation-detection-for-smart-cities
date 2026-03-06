import sqlite3
import os
import sys

# Try to import VIOLATION_TYPES from constants, handle path if run from root
try:
    from src.utils.constants import VIOLATION_TYPES
except ImportError:
    # If not found, use a fallback for verification
    VIOLATION_TYPES = {
        "NO_HELMET": "no_helmet",
        "NO_HELMET_PILLION": "no_helmet_pillion",
        "TRIPLE_RIDING": "triple_riding",
        "SIGNAL_JUMP": "signal_jump"
    }

def verify_violations(db_path, db_name):
    if not os.path.exists(db_path):
        print(f"Database not found at {db_path} for {db_name}")
        return

    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    try:
        if "cloud" in db_name.lower():
            table_name = "cloud_violations"
        else:
            table_name = "violations"
            
        cursor.execute(f"SELECT id, violation_type FROM {table_name}")
        records = cursor.fetchall()
        
        invalid_records = []
        valid_count = 0

        valid_types = set(VIOLATION_TYPES.values())

        for record_id, v_type in records:
            if v_type not in valid_types:
                invalid_records.append((record_id, v_type))
            else:
                valid_count += 1

        print(f"\n--- {db_name} ---")
        print(f"Total records checked: {len(records)}")
        print(f"Valid records (snake_case): {valid_count}")
        
        if invalid_records:
            print(f"FOUND {len(invalid_records)} INVALID RECORDS:")
            for record_id, v_type in invalid_records:
                print(f"  ID: {record_id} | Type: '{v_type}'")
        else:
            print("SUCCESS: All records are valid snake_case violation types.")

    except sqlite3.OperationalError as e:
        print(f"Error querying {db_name}: {e}")
    finally:
        conn.close()

if __name__ == "__main__":
    print("Verifying Violation Types...")
    cloud_db_path = os.path.join("cloud", "data", "cloud_violations.db")
    edge_db_path = os.path.join("data", "violations.db")
    
    verify_violations(cloud_db_path, "Cloud DB")
    verify_violations(edge_db_path, "Edge DB")
