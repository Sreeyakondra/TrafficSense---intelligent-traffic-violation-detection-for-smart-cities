import sqlite3
import os

db_path = "data/violations.db"

def verify_schema():
    if not os.path.exists(db_path):
        print(f"Database not found at {db_path}")
        return

    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        # Check if table exists
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='violations';")
        table_exists = cursor.fetchone()
        
        if table_exists:
            print("Table 'violations' exists.")
            
            # Check columns
            cursor.execute("PRAGMA table_info(violations);")
            columns = cursor.fetchall()
            print("\nColumns:")
            for col in columns:
                print(f"- {col[1]} ({col[2]})")
                
        else:
            print("Table 'violations' DOES NOT exist.")
            
        conn.close()
        
    except sqlite3.Error as e:
        print(f"SQLite error: {e}")

if __name__ == "__main__":
    verify_schema()
