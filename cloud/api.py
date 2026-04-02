from dotenv import load_dotenv
load_dotenv()  # Must run before any os.environ reads

from fastapi import FastAPI, HTTPException, Query, File, UploadFile, Form
from fastapi.middleware.cors import CORSMiddleware
from typing import List
import sqlite3
import os
import shutil
from datetime import datetime
import hashlib
from fastapi.responses import FileResponse

from cloud.schemas import ViolationResponse, StatsSummary
from cloud.config import CLOUD_DB_PATH
import logging

logger = logging.getLogger("cloud_api")
logger.setLevel(logging.INFO)
ch = logging.StreamHandler()
ch.setLevel(logging.INFO)
formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
ch.setFormatter(formatter)
logger.addHandler(ch)

from cloud.cloud_db import CloudDBHandler
from cloud.email_alert import send_email

app = FastAPI(
    title="TrafficSense Cloud API",
    description="REST API for accessing cloud-stored traffic violation data.",
    version="1.0.0"
)

@app.on_event("startup")
async def validate_email_config():
    """Log whether email alert configuration is available at startup."""
    required = ["EMAIL_SENDER", "EMAIL_PASSWORD", "EMAIL_RECEIVER"]
    missing = [key for key in required if not os.environ.get(key)]
    if missing:
        logger.warning(
            f"Email alert system missing configuration. "
            f"Missing keys: {', '.join(missing)}. "
            "Set them in the .env file."
        )
    else:
        logger.info("Email alert system configured successfully.")

# Enable CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

def get_db_connection():
    conn = sqlite3.connect(CLOUD_DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

@app.get("/violations", response_model=List[ViolationResponse])
def get_violations(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000)
):
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT *
            FROM cloud_violations
            ORDER BY received_at DESC
            LIMIT ? OFFSET ?
            """,
            (limit, skip)
        )
        rows = cursor.fetchall()
        conn.close()
        
        results = []
        for row in rows:
            row_dict = dict(row)
            if 'camera_id' not in row_dict:
                row_dict['camera_id'] = None
            if 'evidence_hash' not in row_dict:
                row_dict['evidence_hash'] = None
            results.append(row_dict)
            
        return results
    except sqlite3.Error as e:
        raise HTTPException(status_code=500, detail=f"Database error: {str(e)}")

@app.get("/violations/{violation_id}", response_model=ViolationResponse)
def get_violation(violation_id: int):
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT *
            FROM cloud_violations
            WHERE id = ?
            """,
            (violation_id,)
        )
        row = cursor.fetchone()
        conn.close()
        
        if row is None:
            raise HTTPException(status_code=404, detail="Violation not found")
            
        row_dict = dict(row)
        if 'camera_id' not in row_dict:
            row_dict['camera_id'] = None
        if 'evidence_hash' not in row_dict:
            row_dict['evidence_hash'] = None
            
        return row_dict
    except sqlite3.Error as e:
        raise HTTPException(status_code=500, detail=f"Database error: {str(e)}")

@app.get("/stats/summary", response_model=StatsSummary)
def get_stats_summary():
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Total violations
        cursor.execute("SELECT COUNT(*) FROM cloud_violations")
        total_violations = cursor.fetchone()[0]
        
        # Helmet violations
        cursor.execute("SELECT COUNT(*) FROM cloud_violations WHERE LOWER(violation_type) IN ('rider_no_helmet', 'pillion_no_helmet')")
        helmet_violations = cursor.fetchone()[0]
        
        # Violations today — strftime handles ISO 8601 Z-suffix correctly; DATE() returns NULL for it
        cursor.execute("SELECT COUNT(*) FROM cloud_violations WHERE strftime('%Y-%m-%d', received_at) = strftime('%Y-%m-%d', 'now')")
        violations_today = cursor.fetchone()[0]
        
        # Violations by vehicle type
        cursor.execute("SELECT vehicle_type, COUNT(*) FROM cloud_violations GROUP BY vehicle_type")
        vehicle_type_rows = cursor.fetchall()
        
        violations_by_vehicle_type = {}
        for row in vehicle_type_rows:
            v_type = row[0] if row[0] else "unknown"
            violations_by_vehicle_type[v_type] = row[1]
            
        conn.close()
        
        return StatsSummary(
            total_violations=total_violations,
            helmet_violations=helmet_violations,
            violations_today=violations_today,
            violations_by_vehicle_type=violations_by_vehicle_type
        )
    except sqlite3.Error as e:
        raise HTTPException(status_code=500, detail=f"Database error: {str(e)}")

@app.get("/system/status")
def get_system_status():
    db_handler = CloudDBHandler()
    statuses = db_handler.get_status()
    # Return the first available status to maintain frontend compatibility
    # In a multi-camera dashboard, this would return the full list.
    if statuses and len(statuses) > 0:
        return {"camera_id": statuses[0]["camera_id"], "status": statuses[0]["status"]}
    return {"camera_id": "UNKNOWN", "status": "OFFLINE"}

# Directory to store uploaded evidence
EVIDENCE_DIR = "cloud/data/evidence"
os.makedirs(EVIDENCE_DIR, exist_ok=True)

@app.post("/upload-evidence")
async def upload_evidence(
    evidence_id: str = Form(...),
    edge_id: int = Form(...),
    file: UploadFile = File(...)
):
    try:
        # Validate file
        if not file.filename:
            raise HTTPException(status_code=400, detail="No file provided")
            
        file_path = os.path.join(EVIDENCE_DIR, f"{evidence_id}.jpg")
        
        # Save file and calculate hash in one pass
        sha256_hash = hashlib.sha256()
        with open(file_path, "wb") as buffer:
            while chunk := await file.read(8192):
                sha256_hash.update(chunk)
                buffer.write(chunk)
        
        evidence_hash = sha256_hash.hexdigest()
        snapshot_uri = f"/evidence/{evidence_id}"
        
        # Link evidence in database using evidence_hash
        db_handler = CloudDBHandler()
        linked = db_handler.link_evidence(evidence_hash, evidence_id, snapshot_uri)
        
        if not linked:
            db_handler.store_pending_evidence(evidence_hash, evidence_id, snapshot_uri)
            logger.warning(f"No violation record found for hash: {evidence_hash}. Evidence stored and waiting for violation record.")
            
        return {
            "filename": file.filename, 
            "evidence_id": evidence_id,
            "snapshot_path": snapshot_uri,
            "evidence_hash": evidence_hash,
            "linked_to_db": linked,
            "status": "success"
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Upload failed: {str(e)}")

@app.get("/evidence/{evidence_id}")
def get_evidence(evidence_id: str):
    """
    Serve the evidence image file.
    """
    # Prevent basic directory traversal
    if ".." in evidence_id or "/" in evidence_id:
        raise HTTPException(status_code=400, detail="Invalid evidence ID")
        
    file_path = os.path.join(EVIDENCE_DIR, f"{evidence_id}.jpg")
    
    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="Evidence file not found")
        
    return FileResponse(file_path, media_type="image/jpeg")


@app.post("/test-email")
def test_email():
    """
    Send a test email to verify the email alert system is working.
    Reads configuration from the .env file (loaded at startup).
    """
    subject = "TrafficSense — Test Email Alert"
    message = (
        "This is a test message from the TrafficSense Email Alert System.\n\n"
        "If you received this, your email configuration is working correctly.\n"
        "You will receive notifications when edge devices go offline."
    )
    success = send_email(subject, message)
    if success:
        return {"status": "success", "message": "Test email sent successfully."}
    raise HTTPException(
        status_code=500,
        detail="Failed to send test email. Check your .env configuration and server logs."
    )
