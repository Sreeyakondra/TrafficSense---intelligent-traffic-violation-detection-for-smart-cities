
import cv2
import numpy as np
import logging
from src.utils.logger import setup_logger
from src.utils import config
from ultralytics import YOLO
import os

logger = setup_logger(__name__)

class HelmetDetector:
    """
    detects helmet presence on a person's head.
    """
    def __init__(self, model_path=None):
        """
        Initialize the helmet detector.
        
        Args:
           model_path: Path to the helmet detection model (e.g. YOLO weights).
                       If None, uses placeholder logic.
        """
        self.model = None
        self.conf_threshold = config.HELMET_CONF_THRESHOLD
        
        # Try to load model if path provided
        if model_path and os.path.exists(model_path):
            try:
                self.model = YOLO(model_path)
                logger.info(f"Loaded helmet detection model from {model_path}")
            except Exception as e:
                logger.error(f"Failed to load helmet model: {e}")
        else:
            logger.warning("No helmet model provided or found. Using placeholder logic.")

    def detect_helmet(self, frame, person_box):
        """
        Detects if a person is wearing a helmet.
        
        Args:
            frame: Full video frame (numpy array).
            person_box: Bounding box of the person [x1, y1, x2, y2].
            
        Returns:
            status: Boolean (True if helmet detected, False if not), or None if unknown.
            confidence: Float (confidence score), or 0.0.
        """
        x1, y1, x2, y2 = person_box
        
        # Ensure box is within frame
        h, w = frame.shape[:2]
        x1 = max(0, x1)
        y1 = max(0, y1)
        x2 = min(w, x2)
        y2 = min(h, y2)
        
        if x1 >= x2 or y1 >= y2:
            return None, 0.0
            
        # Define head region (Upper 1/3 of the person box)
        head_h = int((y2 - y1) / 3.0)
        head_y2 = y1 + head_h
        
        # Crop head region
        head_crop = frame[y1:head_y2, x1:x2]
        
        if head_crop.size == 0:
            return None, 0.0

        if self.model:
            # Use inference if model available
            results = self.model(head_crop, conf=self.conf_threshold, verbose=False)
            # Assuming model has class 'helmet' (id 0?) or similar.
            # We need to know the class mapping of the custom model.
            # Start with assumption: Any detection in head region = Helmet
            if len(results[0].boxes) > 0:
                return True, float(results[0].boxes.conf[0])
            else:
                return False, 0.0
        else:
            # Placeholder logic
            # For demonstration, we'll implement a visual heuristic or random.
            # Use color analysis? 
            # Or simply return False (Violation) to test the system alerts?
            # Let's return False to simulate "No Helmet" which is the violation we want to detect.
            # But maybe we want some variety.
            # If the crop is very bright/white, maybe it's a helmet? (Heuristic)
            
            # Simple Brightness check
            gray_head = cv2.cvtColor(head_crop, cv2.COLOR_BGR2GRAY)
            avg_brightness = np.mean(gray_head)
            
            # If head is very bright, maybe helmet?
            # This is just a dummy logic.
            # Return True (Helmet) if bright, False (No Helmet) if dark (hair).
            if avg_brightness > 100: 
                 return True, 0.8
            else:
                 return False, 0.6
