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

class TemporalViolationTracker:
    def __init__(self):
        self.tracks = {}  # id -> {'history': collections.deque(maxlen=N), 'violation_logged': bool}
        self.max_history = config.HELMET_HISTORY_FRAMES

    def get_or_create_track(self, tid):
        if tid not in self.tracks:
            self.tracks[tid] = {'history': [], 'violation_logged': False}
        return self.tracks[tid]

    def update_history(self, tid, has_helmet):
        if tid is None:
            return
        track = self.get_or_create_track(tid)
        history = track['history']
        history.append(has_helmet)
        if len(history) > self.max_history:
            history.pop(0)
                
    def check_violation(self, tid):
        if tid is None:
            return False
            
        track = self.get_or_create_track(tid)
        if track.get('violation_logged', False):
            return True # Already logged, keep the status as red/violation
            
        history = track['history']
        # Only confirm violation if we have enough history and at least 4 out of 5 frames show NO helmet
        if len(history) >= self.max_history:
            if history.count(False) >= 4:
                return True
        return False
        
    def mark_violation_logged(self, tid):
        if tid is not None:
            track = self.get_or_create_track(tid)
            track['violation_logged'] = True
            
    def is_violation_logged(self, tid):
        if tid is None:
            return False
        track = self.get_or_create_track(tid)
        return track.get('violation_logged', False)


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
    helmet_detector = HelmetDetector(model_path=config.HELMET_MODEL_PATH)

    # Tracker for holding history across ByteTrack identities
    temporal_tracker = TemporalViolationTracker()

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
    heartbeat_thread = HeartbeatThread(publisher=mqtt_publisher, device_id=config.CAMERA_ID)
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
            
            # Separate persons
            person_detections = [d for d in detections if d['class_name'] == 'person']
            other_detections = [d for d in detections if d['class_name'] != 'person']
            
            # Combine for association (Since YOLO ByteTrack gives an ID we don't need a separate tracker update loop here)
            all_detections = person_detections + other_detections
            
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
                rid = None
                is_rider_violating = False
                has_helmet_rider = None
                if rider:
                    rx1, ry1, rx2, ry2 = rider['box']
                    rid = rider['id']
                    
                    has_helmet_rider, conf = helmet_detector.detect_helmet(frame, rider['box'])
                    logger.info("Rider %s helmet detection → status=%s, conf=%.2f", rid, has_helmet_rider, conf)
                    # detect_helmet() always returns bool (never None) — guard kept as safety net
                    if has_helmet_rider is not None:
                        temporal_tracker.update_history(rid, has_helmet_rider)
                    
                    is_rider_violating = temporal_tracker.check_violation(rid)
                    
                    color = (0, 0, 255) if is_rider_violating else (0, 255, 0)
                    status_text = "No Helmet" if is_rider_violating else "Helmet"
                    if not is_rider_violating and has_helmet_rider is False:
                        status_text = "Checking..."
                        color = (0, 165, 255)
                    
                    cv2.rectangle(frame, (rx1, ry1), (rx2, ry2), color, 2)
                    label = f"Rider {rid if rid else 'N/A'} | {status_text}"
                    cv2.putText(frame, label, (rx1, ry1 - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 2)



                # Process Pillion
                pid = None
                is_pillion_violating = False
                has_helmet_pillion = None
                if pillion:
                    px1, py1, px2, py2 = pillion['box']
                    pid = pillion['id']
                    
                    has_helmet_pillion, conf_p = helmet_detector.detect_helmet(frame, pillion['box'])
                    logger.info("Pillion %s helmet detection → status=%s, conf=%.2f", pid, has_helmet_pillion, conf_p)
                    # detect_helmet() always returns bool (never None) — guard kept as safety net
                    if has_helmet_pillion is not None:
                        temporal_tracker.update_history(pid, has_helmet_pillion)
                        
                    is_pillion_violating = temporal_tracker.check_violation(pid)
                    
                    color_p = (0, 0, 255) if is_pillion_violating else (0, 255, 0)
                    status_text_p = "No Helmet" if is_pillion_violating else "Helmet"
                    if not is_pillion_violating and has_helmet_pillion is False:
                        status_text_p = "Checking..." 
                        color_p = (0, 165, 255)

                    cv2.rectangle(frame, (px1, py1), (px2, py2), color_p, 2)
                    label_p = f"Pillion {pid if pid else 'N/A'} | {status_text_p}"
                    cv2.putText(frame, label_p, (px1, py1 - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.5, color_p, 2)

                # Combined Motorcycle Violation Logic (Separated into Rider / Pillion)
                bike_id = bike.get('id')
                
                # Check Rider Violation
                if is_rider_violating:
                    v_type_rider = VIOLATION_TYPES['RIDER_NO_HELMET']
                    primary_track_id_rider = rid if rid is not None else bike_id
                    
                    # Cooldown check
                    cooldown_key = (primary_track_id_rider, v_type_rider)
                    last_logged_time = violation_cooldowns.get(cooldown_key, 0)
                    current_time = time.time()
                    
                    if current_time - last_logged_time > config.VIOLATION_COOLDOWN_SECONDS:
                        # Prepare to log
                        ts_str = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
                        evidence_id = f"EV_{ts_str}_{primary_track_id_rider}_R"
                        evidence_path = f"data/evidence/{evidence_id}.jpg"
                        
                        # Write the frame and immediately hash it BEFORE database log
                        cv2.imwrite(evidence_path, frame, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
                        with open(evidence_path, "rb") as f:
                            evidence_hash = hashlib.sha256(f.read()).hexdigest()
                        
                        violation_data = {
                            'violation_type': v_type_rider,
                            'vehicle_type': 'Motorcycle',
                            'rider_helmet': has_helmet_rider,
                            'pillion_helmet': False, # Not relevant for this specific violation
                            'snapshot_path': None,
                            'evidence_id': evidence_id,
                            'track_id': primary_track_id_rider,
                            'camera_id': config.CAMERA_ID,
                            'evidence_hash': evidence_hash
                        }
                        
                        edge_id = sqlite_handler.log_violation(violation_data)
                        if edge_id:
                            temporal_tracker.mark_violation_logged(rid)
                            violation_cooldowns[cooldown_key] = current_time
                            
                            upload_evidence_background(evidence_id, evidence_path, edge_id, evidence_hash)
                            logger.info(f"Violation confirmed | {v_type_rider} | track_id={primary_track_id_rider}")
                    else:
                        logger.debug(f"Duplicate violation suppressed | {v_type_rider} | track_id={primary_track_id_rider}")
                        

                # Check Pillion Violation
                if is_pillion_violating:
                    v_type_pillion = VIOLATION_TYPES['PILLION_NO_HELMET']
                    primary_track_id_pillion = pid if pid is not None else bike_id
                    
                    # Cooldown check
                    cooldown_key = (primary_track_id_pillion, v_type_pillion)
                    last_logged_time = violation_cooldowns.get(cooldown_key, 0)
                    current_time = time.time()
                    
                    if current_time - last_logged_time > config.VIOLATION_COOLDOWN_SECONDS:
                        # Prepare to log
                        ts_str = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
                        evidence_id = f"EV_{ts_str}_{primary_track_id_pillion}_P"
                        evidence_path = f"data/evidence/{evidence_id}.jpg"
                        
                        # Write the frame and immediately hash it BEFORE database log
                        cv2.imwrite(evidence_path, frame, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
                        with open(evidence_path, "rb") as f:
                            evidence_hash = hashlib.sha256(f.read()).hexdigest()
                        
                        violation_data = {
                            'violation_type': v_type_pillion,
                            'vehicle_type': 'Motorcycle',
                            'rider_helmet': False, # Not relevant
                            'pillion_helmet': has_helmet_pillion,
                            'snapshot_path': None,
                            'evidence_id': evidence_id,
                            'track_id': primary_track_id_pillion,
                            'camera_id': config.CAMERA_ID,
                            'evidence_hash': evidence_hash
                        }
                        
                        edge_id = sqlite_handler.log_violation(violation_data)
                        if edge_id:
                            temporal_tracker.mark_violation_logged(pid)
                            violation_cooldowns[cooldown_key] = current_time
                            
                            upload_evidence_background(evidence_id, evidence_path, edge_id, evidence_hash)
                            logger.info(f"Violation confirmed | {v_type_pillion} | track_id={primary_track_id_pillion}")
                    else:
                        logger.debug(f"Duplicate violation suppressed | {v_type_pillion} | track_id={primary_track_id_pillion}")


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
