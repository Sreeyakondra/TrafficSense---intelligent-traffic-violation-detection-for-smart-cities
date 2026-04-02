import os
import requests
import threading
from src.utils.logger import setup_logger

logger = setup_logger(__name__)

# Cloud endpoint for evidence upload
# In a real system, this might be read from config.py
CLOUD_API_URL = "http://127.0.0.1:8000/upload-evidence"

def upload_evidence_background(evidence_id, file_path, edge_id, evidence_hash):
    """
    Trigger the background thread to upload evidence to the cloud.
    """
    thread = threading.Thread(target=_upload_and_delete, args=(evidence_id, file_path, edge_id, evidence_hash), daemon=True)
    thread.start()

def _upload_and_delete(evidence_id, file_path, edge_id, evidence_hash):
    """
    Uploads the evidence image to the cloud and deletes the local backup upon success.
    """
    if not os.path.exists(file_path):
        logger.error(f"Upload failed: File not found {file_path}")
        return

    logger.info(f"Uploading evidence to cloud: {evidence_id} for edge_id: {edge_id}")
    
    try:
        with open(file_path, 'rb') as f:
            files = {'file': (f'{evidence_id}.jpg', f, 'image/jpeg')}
            data = {'evidence_id': evidence_id, 'edge_id': edge_id, 'evidence_hash': evidence_hash}
            
            response = requests.post(CLOUD_API_URL, files=files, data=data, timeout=10)
            
            if response.status_code == 200:
                logger.info(f"Upload successful: {evidence_id}")
                
                # Delete edge backup
                try:
                    os.remove(file_path)
                    logger.info(f"Edge backup deleted: {file_path}")
                except OSError as e:
                    logger.error(f"Failed to delete local backup {file_path}: {e}")
            else:
                logger.error(f"Upload failed for {evidence_id}: {response.status_code} - {response.text}")
    except requests.exceptions.RequestException as e:
        logger.error(f"HTTP request failed for {evidence_id}: {e}")
    except Exception as e:
        logger.error(f"Unexpected error uploading {evidence_id}: {e}")
