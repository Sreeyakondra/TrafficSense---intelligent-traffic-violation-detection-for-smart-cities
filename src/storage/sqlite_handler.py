import sqlite3
import os
import time
from datetime import datetime, timezone
from src.utils.logger import setup_logger
from src.utils.constants import VIOLATION_TYPES
from src.utils import config

logger = setup_logger(__name__)

class SQLiteHandler:
    def __init__(self, db_path):
        """
        Initialize SQLiteHandler.
        
        Args:
            db_path (str): Path to the SQLite database file.
        """
        self.db_path = db_path
        self.active_violations = {}
        self.cooldown_seconds = config.VIOLATION_COOLDOWN_SECONDS
        self._initialize_db()

    def _initialize_db(self):
        """
        Initialize the database and create tables if they don't exist.
        """
        try:
            # Ensure the directory exists
            abs_path = os.path.abspath(self.db_path)
            db_dir = os.path.dirname(abs_path)
            if db_dir and not os.path.exists(db_dir):
                os.makedirs(db_dir)

            with sqlite3.connect(abs_path) as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS violations (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        timestamp TEXT NOT NULL,
                        violation_type TEXT NOT NULL,
                        vehicle_type TEXT,
                        rider_helmet BOOLEAN,
                        pillion_helmet BOOLEAN,
                        snapshot_path TEXT,
                        evidence_id TEXT,
                        track_id INTEGER,
                        camera_id TEXT,
                        evidence_hash TEXT
                    )
                ''')

                # Migration check for new columns
                cursor.execute("PRAGMA table_info(violations)")
                columns = [info[1] for info in cursor.fetchall()]
                if 'evidence_id' not in columns:
                    cursor.execute("ALTER TABLE violations ADD COLUMN evidence_id TEXT")
                if 'track_id' not in columns:
                    cursor.execute("ALTER TABLE violations ADD COLUMN track_id INTEGER")
                if 'camera_id' not in columns:
                    cursor.execute("ALTER TABLE violations ADD COLUMN camera_id TEXT")
                if 'evidence_hash' not in columns:
                    cursor.execute("ALTER TABLE violations ADD COLUMN evidence_hash TEXT")


                conn.commit()
            logger.info(f"SQLite DB initialized at: {abs_path}")
        except sqlite3.Error as e:
            logger.critical(f"Failed to initialize database: {e}")
            raise

    def verify_tables(self):
        """
        Verify that required tables exist and log the result.
        """
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='violations';")
                table_exists = cursor.fetchone()
                
                if table_exists:
                    logger.info("Database verification successful: Table 'violations' exists.")
                else:
                    logger.critical("Database verification FAILED: Table 'violations' NOT found.")
        except sqlite3.Error as e:
            logger.error(f"Database verification failed with error: {e}")

    def log_violation(self, violation_data):
        """
        Insert a violation record into the database.
        
        Args:
            violation_data (dict): Dictionary containing violation details.
        
        Returns:
            int: The ID of the inserted record, or None if failed.
        """
        violation_type = violation_data.get('violation_type')
        if violation_type not in VIOLATION_TYPES.values():
            raise ValueError(f"Invalid violation type: {violation_type}")

        # Track-based deduplication
        track_id = violation_data.get('track_id')
        current_time = time.time()
        
        if track_id is not None:
            last_violation_time = self.active_violations.get(track_id, 0)
            if current_time - last_violation_time < self.cooldown_seconds:
                logger.info(f"Duplicate violation suppressed: track_id={track_id}")
                return None
                
            # Log the time immediately to active violations to prevent race conditions or subsequent calls
            self.active_violations[track_id] = current_time

        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    INSERT INTO violations (
                        timestamp, violation_type, vehicle_type, 
                        rider_helmet, pillion_helmet, snapshot_path,
                        evidence_id, track_id, camera_id, evidence_hash
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (
                    datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z'),  # Explicitly append timezone correctly for Cloud Dashboard parsing
                    violation_data.get('violation_type'),
                    violation_data.get('vehicle_type'),
                    violation_data.get('rider_helmet'),
                    violation_data.get('pillion_helmet'),
                    violation_data.get('snapshot_path'),
                    violation_data.get('evidence_id'),
                    track_id,
                    violation_data.get('camera_id'),
                    violation_data.get('evidence_hash')
                ))
                conn.commit()
                logger.info(f"Violation logged: track_id={track_id} type={violation_data.get('violation_type')}")
                return cursor.lastrowid
        except sqlite3.Error as e:
            logger.error(f"Failed to log violation: {e}")
            return None

    def fetch_violations(self, limit=10):
        """
        Fetch the most recent violations.
        
        Args:
            limit (int): Number of records to fetch.
            
        Returns:
            list: List of violation records.
        """
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.row_factory = sqlite3.Row
                cursor = conn.cursor()
                cursor.execute('SELECT id as edge_id, * FROM violations ORDER BY id DESC LIMIT ?', (limit,))
                rows = cursor.fetchall()
                return [dict(row) for row in rows]
        except sqlite3.Error as e:
            logger.error(f"Failed to fetch violations: {e}")
            return []

    def fetch_oldest_violations(self, limit=10):
        """
        Fetch the oldest violations for Store-and-Forward publishing.
        
        Args:
            limit (int): Number of records to fetch.
            
        Returns:
            list: List of violation records.
        """
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.row_factory = sqlite3.Row
                cursor = conn.cursor()
                # Fetch oldest first (FIFO)
                cursor.execute('SELECT id as edge_id, * FROM violations ORDER BY id ASC LIMIT ?', (limit,))
                rows = cursor.fetchall()
                return [dict(row) for row in rows]
        except sqlite3.Error as e:
            logger.error(f"Failed to fetch oldest violations: {e}")
            return []

    def delete_violation(self, violation_id):
        """
        Delete a violation record by ID.
        
        Args:
            violation_id (int): The ID of the violation to delete.
            
        Returns:
            bool: True if deleted, False otherwise.
        """
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute('DELETE FROM violations WHERE id = ?', (violation_id,))
                conn.commit()
                return cursor.rowcount > 0
        except sqlite3.Error as e:
            logger.error(f"Failed to delete violation {violation_id}: {e}")
            return False
