
import cv2
from ultralytics import YOLO
from src.utils.logger import setup_logger
from src.utils import config
import logging

# Set ultralytics logger to only show errors to keep console clean
logging.getLogger("ultralytics").setLevel(logging.ERROR)

logger = setup_logger(__name__)

class YOLODetector:
    """
    Wrapper class for YOLOv11 detection using ultralytics.
    """
    def __init__(self):
        self.model_name = config.YOLO_MODEL_NAME
        self.conf_threshold = config.YOLO_CONF_THRESHOLD
        self.classes = config.YOLO_CLASSES
        self.device = config.DEVICE # "cpu" or "cuda"
        self.model = None
        self._load_model()

    def _load_model(self):
        """
        Loads the YOLO model. Downloads it if not present (handled by ultralytics).
        """
        logger.info(f"Loading YOLO model: {self.model_name} on device: {self.device}")
        try:
            # We explicitly pass the device to the YOLO object if the library supports it during inference,
            # or we rely on the library's internal check if we don't force it.
            # Ultralytics YOLO usually accepts a 'device' argument in the predict/track methods,
            # but initializing on the device helps.
            self.model = YOLO(self.model_name)
            
            # If cuda is requested, we can verify or warm up
            if self.device == "cuda":
                logger.info("CUDA device requested. Model will be moved to GPU during inference if available.")
            
            logger.info("YOLO model loaded successfully.")
        except Exception as e:
            logger.error(f"Failed to load YOLO model: {e}")
            raise

    def detect(self, frame):
        """
        Runs object detection and tracking on the frame using ByteTrack.
        
        Args:
            frame: Input image (numpy array).
            
        Returns:
            detections: List of dictionaries, each containing:
                - class_id (int)
                - class_name (str)
                - confidence (float)
                - box (list): [x1, y1, x2, y2]
                - id (int): Tracking ID from ByteTrack (or None if not assigned)
        """
        if self.model is None:
            return []

        # Run inference with tracking
        # persist=True keeps tracking history across frames
        results = self.model.track(
            frame, 
            conf=self.conf_threshold, 
            classes=self.classes, 
            device=self.device, 
            verbose=False,
            persist=True,               # Crucial for persistent tracking
            tracker="bytetrack.yaml"    # Use ByteTrack
        )
        
        detections = []
        
        for result in results:
            boxes = result.boxes
            for box in boxes:
                # box.xyxy is a tensor, convert to list
                x1, y1, x2, y2 = box.xyxy[0].tolist()
                conf = float(box.conf[0])
                cls_id = int(box.cls[0])
                cls_name = result.names[cls_id]
                
                # Extract track ID if available
                # Ultralytics track returns 'id' if persist=True and object is tracked
                track_id = int(box.id[0]) if box.id is not None else None
                
                detections.append({
                    "class_id": cls_id,
                    "class_name": cls_name,
                    "confidence": conf,
                    "box": [int(x1), int(y1), int(x2), int(y2)],
                    "id": track_id
                })
                
        return detections
