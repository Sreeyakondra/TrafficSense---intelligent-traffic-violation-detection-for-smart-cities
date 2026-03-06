import cv2
import numpy as np
from src.utils.logger import setup_logger
from src.camera.camera_stream import CameraStream
from src.utils import config
from src.detection.yolo_detector import YOLODetector
from src.detection.association import associate_persons_to_bikes
from src.detection.helmet_detector import HelmetDetector
from src.storage.sqlite_handler import SQLiteHandler
from src.utils.constants import VIOLATION_TYPES
from src.utils.upload_utils import upload_evidence_background
from datetime import datetime, timezone
import os
import time
import hashlib


logger = setup_logger(__name__)

class SimpleTracker:
    def __init__(self):
        self.tracks = {}  # id -> {'box': box, 'history': collections.deque(maxlen=N)}
        self.next_id = 0
        self.max_history = config.HELMET_HISTORY_FRAMES

    def update(self, detections):
        """
        Updates tracks with new detections.
        Simple centroid tracking.
        """
        # detections: list of {'box': [x1, y1, x2, y2], ...}
        # Return detections with 'id' added
        
        updated_detections = []
        
        # Calculate centers
        centers = []
        for det in detections:
            box = det['box']
            cx = (box[0] + box[2]) / 2
            cy = (box[1] + box[3]) / 2
            centers.append((cx, cy))
            
        # Match to existing tracks
        used_tracks = set()
        matched_dict = {} # det_idx -> track_id
        
        if self.tracks and centers:
            track_ids = list(self.tracks.keys())
            track_centers = []
            for tid in track_ids:
                box = self.tracks[tid]['box']
                tcx = (box[0] + box[2]) / 2
                tcy = (box[1] + box[3]) / 2
                track_centers.append((tcx, tcy))
                
            # Simple distance matrix
            dists = np.zeros((len(centers), len(track_centers)))
            for i, c in enumerate(centers):
                for j, tc in enumerate(track_centers):
                    dists[i, j] = np.sqrt((c[0]-tc[0])**2 + (c[1]-tc[1])**2)
            
            # Greedy assignment
            # Threshold for matching (e.g., 50 pixels)
            MATCH_DIST = 100 
            
            # Flatten and sort
            valid_matches = []
            rows, cols = dists.shape
            for i in range(rows):
                for j in range(cols):
                    if dists[i, j] < MATCH_DIST:
                        valid_matches.append((dists[i, j], i, j))
            
            valid_matches.sort(key=lambda x: x[0])
            
            used_detections = set()
            used_track_indices = set()
            
            for d, det_idx, track_idx in valid_matches:
                if det_idx in used_detections or track_idx in used_track_indices:
                    continue
                    
                tid = track_ids[track_idx]
                matched_dict[det_idx] = tid
                used_detections.add(det_idx)
                used_track_indices.add(track_idx)
                used_tracks.add(tid)
        
        # Prepare result
        for i, det in enumerate(detections):
            if i in matched_dict:
                tid = matched_dict[i]
                # Update track
                self.tracks[tid]['box'] = det['box']
                # Missing updates (history) handled later or kept
            else:
                # New track
                tid = self.next_id
                self.next_id += 1
                self.tracks[tid] = {'box': det['box'], 'history': []}
                
            det['id'] = tid
            updated_detections.append(det)
            
        # Remove old tracks (simple logic: if not updated this frame, remove? 
        # Or keep for checking missing frames. 
        # For this requirement "Short history", we need to know if helmet WAS missing.
        # If person is lost, history is lost.
        # We'll remove tracks not seen in X frames to keep memory low, 
        # but for simplicity, remove logic:
        # If track not used in this update, remove it immediately (strict)
        # or keep with 'missing' counter.
        # Let's remove immediately for simplicity of the prompt's scope.
        # Except we want to avoid flickering ID.
        # I'll enable strict remove for now.)
        
        current_ids = set(d['id'] for d in updated_detections)
        msg_keys = [k for k in self.tracks.keys() if k not in current_ids]
        for k in msg_keys:
            del self.tracks[k]
            
        return updated_detections

    def update_history(self, pid, has_helmet):
        if pid in self.tracks:
            history = self.tracks[pid]['history']
            history.append(has_helmet)
            if len(history) > self.max_history:
                history.pop(0)
                
    def check_violation(self, pid):
        if pid in self.tracks:
            history = self.tracks[pid]['history']
            # Violation if helmet missing in ALL tracked frames? 
            # "Helmet violation should be flagged ONLY if helmet is missing in all N frames"
            # N = max_history (5)
            # So if we have 5 frames and ALL are False => Violation.
            if len(history) >= self.max_history:
                if not any(history): # All False
                    return True
        return False

def main():
    logger.info("Starting Traffic Violation Detection System...")
    logger.info(f"Camera ID loaded: {config.CAMERA_ID}")
    
    # Ensure evidence directory exists
    os.makedirs("data/evidence", exist_ok=True)
    
    # Initialize Camera
    logger.info(f"Initializing camera... config: {config.CAMERA_TYPE}")
    camera = CameraStream()
    
    # Start the camera producer thread
    camera.start()
    
    # Initialize Detectors
    logger.info("Initializing YOLO Detector...")
    try:
        detector = YOLODetector()
    except Exception as e:
        logger.critical(f"Failed to initialize detector: {e}")
        camera.release()
        return
        
    logger.info("Initializing Helmet Detector...")
    helmet_detector = HelmetDetector() # Use placeholder

    # Tracker
    person_tracker = SimpleTracker()

    # Storage Handler
    try:
        sqlite_handler = SQLiteHandler(config.DB_PATH)
        sqlite_handler.verify_tables()
    except Exception as e:
        logger.critical(f"Failed to initialize SQLite handler: {e}")
        return

    # MQTT Publisher
    from src.mqtt.mqtt_publisher import MQTTPublisher
    mqtt_publisher = MQTTPublisher()
    mqtt_publisher.start()

    # Heartbeat
    from src.mqtt.heartbeat import HeartbeatThread
    heartbeat_thread = HeartbeatThread(publisher=mqtt_publisher)
    heartbeat_thread.start()

    # Violation Cooldown Tracker
    # Key: (track_id, violation_type), Value: last_logged_timestamp
    violation_cooldowns = {}


    if not camera.is_opened():
        logger.warning("Camera could not be initialized immediately. Will retry in loop if possible.")
        
    logger.info("Press 'q' to exit the application.")
    
    try:
        while True:
            frame = camera.get_frame()
            
            if frame is None:
                continue

            # Run Object Detection
            detections = detector.detect(frame)
            
            # Separate persons for tracking
            person_detections = [d for d in detections if d['class_name'] == 'person']
            other_detections = [d for d in detections if d['class_name'] != 'person']
            
            # Track persons to get IDs
            tracked_persons = person_tracker.update(person_detections)
            
            # Combine for association
            all_detections = tracked_persons + other_detections
            
            # Associate
            associations = associate_persons_to_bikes(all_detections)
            
            # Process Associations
            for assoc in associations:
                bike = assoc['bike']
                rider = assoc['rider']
                pillion = assoc['pillion']
                
                # Draw Bike
                bx1, by1, bx2, by2 = bike['box']
                cv2.rectangle(frame, (bx1, by1), (bx2, by2), (255, 0, 0), 2)
                cv2.putText(frame, "Motorcycle", (bx1, by1 - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 0, 0), 2)
                
                # Process Rider
                if rider:
                    rx1, ry1, rx2, ry2 = rider['box']
                    rid = rider['id']
                    
                    # Ensure person box is within frame for cropping
                    # (Handled in helmet detector but good to verify box valid)
                    
                    # Detect Helmet
                    has_helmet, conf = helmet_detector.detect_helmet(frame, rider['box'])
                    
                    # Update History
                    # We treat None/Unknown as "True" (Helmet present) to be safe? 
                    # OR we just skip update.
                    # Prompt: "detect_helmet -> True/False/Unknown"
                    # "Flag violation ONLY if helmet missing in all N frames"
                    # If Unknown, we probably shouldn't count it as missing.
                    if has_helmet is not None:
                         person_tracker.update_history(rid, has_helmet)
                    
                    # Check Violation
                    is_violation = person_tracker.check_violation(rid)
                    
                    # Visuals
                    color = (0, 0, 255) if is_violation else (0, 255, 0)
                    status_text = "No Helmet" if is_violation else "Helmet"
                    if not is_violation and has_helmet is False:
                        status_text = "Checking..." # Not confirmed violation yet
                        color = (0, 165, 255) # Orange
                    
                    cv2.rectangle(frame, (rx1, ry1), (rx2, ry2), color, 2)
                    label = f"Rider {rid} | {status_text}"
                    cv2.putText(frame, label, (rx1, ry1 - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 2)
                    
                    if is_violation:
                        # Check Cooldown
                        current_time = time.time()
                        last_logged = violation_cooldowns.get((rid, 'helmet_violation'), 0)
                        
                        if current_time - last_logged > config.VIOLATION_COOLDOWN_SECONDS:
                             # Use UTC for standard timestamps
                             utc_now = datetime.now(timezone.utc)
                             ts_str = utc_now.strftime("%Y%m%d_%H%M%S")
                             evidence_id = f"EV_{ts_str}_{rid}"
                             
                             # Capture Evidence Frame
                             evidence_path = f"data/evidence/{evidence_id}.jpg"
                             cv2.imwrite(evidence_path, frame, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
                             logger.info(f"Evidence frame captured and saved locally: {evidence_path}")
                             
                             # Generate Evidence Hash
                             evidence_hash = ""
                             with open(evidence_path, "rb") as f:
                                 file_bytes = f.read()
                                 evidence_hash = hashlib.sha256(file_bytes).hexdigest()
                             
                             logger.info("Evidence hash generated")
                             
                             # Log to DB FIRST to get the edge_id
                             violation_data = {
                                 'timestamp': utc_now.strftime("%Y-%m-%dT%H:%M:%SZ"),
                                 'violation_type': VIOLATION_TYPES['NO_HELMET'],
                                 'vehicle_type': 'Motorcycle',
                                 'rider_helmet': False,
                                 'pillion_helmet': None, # Not checking pillion here
                                 'snapshot_path': None, # Not implemented yet
                                 'evidence_id': evidence_id,
                                 'track_id': rid,
                                 'camera_id': config.CAMERA_ID,
                                 'evidence_hash': evidence_hash
                             }
                             edge_id = sqlite_handler.log_violation(violation_data)
                             
                             # Trigger Background Upload WITH edge_id
                             upload_evidence_background(evidence_id, evidence_path, edge_id)
                             logger.info(f"Uploading evidence to cloud")
                        else:
                             logger.debug(f"Violation for Rider {rid} skipped due to cooldown.")
                        
                        logger.info(f"VIOLATION CONFIRMED: Rider {rid}")
                        logger.info(f"Camera: {config.CAMERA_ID}")


                # Process Pillion
                if pillion:
                    px1, py1, px2, py2 = pillion['box']
                    pid = pillion['id']
                    
                    has_helmet_p, conf_p = helmet_detector.detect_helmet(frame, pillion['box'])
                    
                    if has_helmet_p is not None:
                        person_tracker.update_history(pid, has_helmet_p)
                        
                    is_violation_p = person_tracker.check_violation(pid)
                    
                    color_p = (0, 0, 255) if is_violation_p else (0, 255, 0)
                    status_text_p = "No Helmet" if is_violation_p else "Helmet"
                    if not is_violation_p and has_helmet_p is False:
                        status_text_p = "Checking..." 
                        color_p = (0, 165, 255)

                    cv2.rectangle(frame, (px1, py1), (px2, py2), color_p, 2)
                    label_p = f"Pillion {pid} | {status_text_p}"
                    cv2.putText(frame, label_p, (px1, py1 - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.5, color_p, 2)
                    
                    if is_violation_p:
                        # Check Cooldown
                        current_time = time.time()
                        last_logged = violation_cooldowns.get((pid, 'helmet_violation_pillion'), 0)
                        
                        if current_time - last_logged > config.VIOLATION_COOLDOWN_SECONDS:
                             utc_now = datetime.now(timezone.utc)
                             ts_str = utc_now.strftime("%Y%m%d_%H%M%S")
                             evidence_id = f"EV_{ts_str}_{pid}"
                             
                             # Capture Evidence Frame
                             evidence_path = f"data/evidence/{evidence_id}.jpg"
                             cv2.imwrite(evidence_path, frame, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
                             logger.info(f"Evidence frame captured and saved locally: {evidence_path}")
                             
                             # Generate Evidence Hash
                             evidence_hash = ""
                             with open(evidence_path, "rb") as f:
                                 file_bytes = f.read()
                                 evidence_hash = hashlib.sha256(file_bytes).hexdigest()
                             
                             logger.info("Evidence hash generated")
                             
                             # Log to DB FIRST to get the edge_id
                             violation_data = {
                                 'timestamp': utc_now.strftime("%Y-%m-%dT%H:%M:%SZ"),
                                 'violation_type': VIOLATION_TYPES['NO_HELMET_PILLION'],
                                 'vehicle_type': 'Motorcycle',
                                 'rider_helmet': None, # Not checking rider here
                                 'pillion_helmet': False,
                                 'snapshot_path': None,
                                 'evidence_id': evidence_id,
                                 'track_id': pid,
                                 'camera_id': config.CAMERA_ID,
                                 'evidence_hash': evidence_hash
                             }
                             edge_id = sqlite_handler.log_violation(violation_data)

                             # Trigger Background Upload WITH edge_id
                             upload_evidence_background(evidence_id, evidence_path, edge_id)
                             logger.info(f"Uploading evidence to cloud")
                        else:
                             logger.debug(f"Violation for Pillion {pid} skipped due to cooldown.")

                        logger.info(f"VIOLATION CONFIRMED: Pillion {pid}")
                        logger.info(f"Camera: {config.CAMERA_ID}")


            # Display the frame
            cv2.imshow("Traffic Violation System - Live Feed", frame)

            # Exit on 'q' key
            if cv2.waitKey(1) & 0xFF == ord('q'):
                logger.info("Quit signal received.")
                break
                
    except KeyboardInterrupt:
        logger.info("KeyboardInterrupt received.")
        
    except Exception as e:
        logger.error(f"An unexpected error occurred: {e}", exc_info=True)
        
    finally:
        if 'heartbeat_thread' in locals():
            heartbeat_thread.stop()
            heartbeat_thread.join(timeout=2.0)
        mqtt_publisher.stop()
        camera.release()
        cv2.destroyAllWindows()
        logger.info("Application stopped.")

if __name__ == "__main__":
    main()
