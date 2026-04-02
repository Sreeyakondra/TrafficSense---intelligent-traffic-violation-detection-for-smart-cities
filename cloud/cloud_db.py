import sqlite3
import os
import logging
from datetime import datetime, timezone
from cloud.config import CLOUD_DB_PATH

logger = logging.getLogger("cloud_logger")

class CloudDBHandler:
    def __init__(self):
        """
        Initialize CloudDBHandler.
        """
        self.db_path = CLOUD_DB_PATH
        self._initialize_db()

    def _initialize_db(self):
        """
        Initialize the database and create tables if they don't exist.
        """
        try:
            # Ensure the directory exists
            db_dir = os.path.dirname(self.db_path)
            if db_dir and not os.path.exists(db_dir):
                os.makedirs(db_dir)

            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS cloud_violations (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        edge_id INTEGER,
                        timestamp TEXT NOT NULL,
                        violation_type TEXT NOT NULL,
                        vehicle_type TEXT,
                        rider_helmet BOOLEAN,
                        pillion_helmet BOOLEAN,
                        snapshot_path TEXT,
                        evidence_id TEXT,
                        track_id INTEGER,
                        camera_id TEXT,
                        evidence_hash TEXT,
                        received_at TEXT NOT NULL
                    )
                ''')
                
                # Check column migrations
                cursor.execute("PRAGMA table_info(cloud_violations)")
                columns = [info[1] for info in cursor.fetchall()]
                if 'evidence_id' not in columns:
                    cursor.execute("ALTER TABLE cloud_violations ADD COLUMN evidence_id TEXT")
                if 'track_id' not in columns:
                    cursor.execute("ALTER TABLE cloud_violations ADD COLUMN track_id INTEGER")
                if 'camera_id' not in columns:
                    cursor.execute("ALTER TABLE cloud_violations ADD COLUMN camera_id TEXT")
                if 'evidence_hash' not in columns:
                    cursor.execute("ALTER TABLE cloud_violations ADD COLUMN evidence_hash TEXT")

                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS pending_evidence (
                        evidence_hash TEXT PRIMARY KEY,
                        evidence_id TEXT NOT NULL,
                        snapshot_path TEXT NOT NULL,
                        created_at TEXT NOT NULL
                    )
                ''')

                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS system_status (
                        camera_id TEXT PRIMARY KEY,
                        status TEXT NOT NULL,
                        last_heartbeat REAL NOT NULL
                    )
                ''')
                
                # Check column migrations for system_status
                cursor.execute("PRAGMA table_info(system_status)")
                columns = [info[1] for info in cursor.fetchall()]
                if 'camera_id' not in columns:
                    cursor.execute("DROP TABLE system_status")
                    cursor.execute('''
                        CREATE TABLE system_status (
                            camera_id TEXT PRIMARY KEY,
                            status TEXT NOT NULL,
                            last_heartbeat REAL NOT NULL
                        )
                    ''')
                conn.commit()
            logger.info(f"Cloud SQLite DB initialized at: {self.db_path}")
        except sqlite3.Error as e:
            logger.critical(f"Failed to initialize cloud database: {e}")
            raise

    def insert_violation(self, violation_data):
        """
        Insert a violation record into the cloud database.
        
        Args:
            violation_data (dict): Dictionary containing violation details from edge.
        
        Returns:
            int: The ID of the inserted record, or None if failed.
        """
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    INSERT INTO cloud_violations (
                        edge_id, timestamp, violation_type, vehicle_type, 
                        rider_helmet, pillion_helmet, snapshot_path, evidence_id, track_id, 
                        camera_id, evidence_hash, received_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (
                    violation_data.get('id'), # This is the edge ID
                    violation_data.get('timestamp'),
                    violation_data.get('violation_type'),
                    violation_data.get('vehicle_type'),
                    violation_data.get('rider_helmet'),
                    violation_data.get('pillion_helmet'),
                    violation_data.get('snapshot_path'),
                    violation_data.get('evidence_id'),
                    violation_data.get('track_id'),
                    violation_data.get('camera_id'),
                    violation_data.get('evidence_hash'),
                    datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z') # Cloud received timezone-aware timestamp
                ))
                conn.commit()
                logger.info(f"Violation stored in cloud DB. Edge ID: {violation_data.get('id')}")
                return cursor.lastrowid
        except sqlite3.Error as e:
            logger.error(f"Failed to insert violation into cloud DB: {e}")
            return None

    def link_evidence(self, evidence_hash, evidence_id, snapshot_path):
        """
        Links an uploaded evidence image to an existing violation record using evidence_hash.
        """
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    UPDATE cloud_violations 
                    SET snapshot_path = ?, evidence_id = ?
                    WHERE evidence_hash = ?
                ''', (snapshot_path, evidence_id, evidence_hash))
                conn.commit()
                if cursor.rowcount > 0:
                    logger.info(f"Evidence linked to violation using hash: {evidence_hash}")
                    return True
                else:
                    logger.warning(f"No violation record found for hash: {evidence_hash}")
                    return False
        except sqlite3.Error as e:
            logger.error(f"Failed to link evidence in cloud DB: {e}")
            return False

    def store_pending_evidence(self, evidence_hash, evidence_id, snapshot_path):
        """
        Stores evidencemetadata when the violation record hasn't arrived yet.
        """
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    INSERT OR REPLACE INTO pending_evidence (
                        evidence_hash, evidence_id, snapshot_path, created_at
                    ) VALUES (?, ?, ?, ?)
                ''', (evidence_hash, evidence_id, snapshot_path, datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')))
                conn.commit()
                logger.info(f"Stored pending evidence for hash: {evidence_hash}")
                return True
        except sqlite3.Error as e:
            logger.error(f"Failed to store pending evidence: {e}")
            return False

    def get_pending_evidence_by_hash(self, evidence_hash):
        """
        Retrieves pending evidence data if it exists for a given evidence_hash.
        """
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.row_factory = sqlite3.Row
                cursor = conn.cursor()
                cursor.execute('SELECT * FROM pending_evidence WHERE evidence_hash = ?', (evidence_hash,))
                row = cursor.fetchone()
                return dict(row) if row else None
        except sqlite3.Error as e:
            logger.error(f"Failed to retrieve pending evidence: {e}")
            return None

    def delete_pending_evidence_by_hash(self, evidence_hash):
        """
        Deletes a pending evidence record by evidence_hash.
        """
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute('DELETE FROM pending_evidence WHERE evidence_hash = ?', (evidence_hash,))
                conn.commit()
        except sqlite3.Error as e:
            logger.error(f"Failed to delete pending evidence: {e}")

    def update_status(self, camera_id, status, last_heartbeat):
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    INSERT OR REPLACE INTO system_status (camera_id, status, last_heartbeat)
                    VALUES (?, ?, ?)
                ''', (camera_id, status, last_heartbeat))
                conn.commit()
        except sqlite3.Error as e:
            logger.error(f"Failed to update system status: {e}")

    def get_status(self):
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute('SELECT camera_id, status, last_heartbeat FROM system_status')
                rows = cursor.fetchall()
                if rows:
                    # Return all available edge statuses
                    return [{"camera_id": row[0], "status": row[1], "last_heartbeat": row[2]} for row in rows]
        except sqlite3.Error as e:
            logger.error(f"Failed to get system status: {e}")
        return []
