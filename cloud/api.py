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

app = FastAPI(
    title="TrafficSense Cloud API",
    description="REST API for accessing cloud-stored traffic violation data.",
    version="1.0.0"
)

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
        cursor.execute("SELECT COUNT(*) FROM cloud_violations WHERE LOWER(violation_type) = 'no_helmet' OR LOWER(violation_type) = 'no_helmet_pillion'")
        helmet_violations = cursor.fetchone()[0]
        
        # Violations today
        today_date = datetime.now().strftime("%Y-%m-%d")
        cursor.execute("SELECT COUNT(*) FROM cloud_violations WHERE timestamp LIKE ?", (f"{today_date}%",))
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
    return db_handler.get_status()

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
        
        # Link evidence in database using edge_id
        db_handler = CloudDBHandler()
        linked = db_handler.link_evidence(edge_id, evidence_id, snapshot_uri, evidence_hash)
        
        if not linked:
            db_handler.store_pending_evidence(edge_id, evidence_id, snapshot_uri, evidence_hash)
            logger.warning(f"No violation record found for edge_id: {edge_id}. Evidence stored and waiting for violation record.")
            
        return {
            "filename": file.filename, 
            "evidence_id": evidence_id,
            "edge_id": edge_id,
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
