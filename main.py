import cv2
from src.utils.logger import setup_logger
from src.camera.camera_stream import CameraStream
from src.utils import config

from src.detection.yolo_detector import YOLODetector

logger = setup_logger(__name__)

def main():
    logger.info("Starting Traffic Violation Detection System...")
    
    # Initialize Camera
    logger.info(f"Initializing camera... config: {config.CAMERA_TYPE}")
    camera = CameraStream()
    
    # Start the camera producer thread
    camera.start()
    
    # Initialize Detector
    logger.info("Initializing YOLO Detector...")
    try:
        detector = YOLODetector()
    except Exception as e:
        logger.critical(f"Failed to initialize detector: {e}")
        camera.release()
        return

    if not camera.is_opened():
        logger.warning("Camera could not be initialized immediately. Will retry in loop if possible.")
        
    logger.info("Press 'q' to exit the application.")
    
    try:
        while True:
            # Use get_frame() which fetches from the queue
            frame = camera.get_frame()
            
            if frame is None:
                # If queue is empty, we just continue. 
                # The camera thread will populate it.
                # Avoid busy loop if queue is empty (though get_frame has a small timeout)
                continue

            # Run Object Detection
            detections = detector.detect(frame)
            
            # Draw detections
            for det in detections:
                x1, y1, x2, y2 = det['box']
                label = f"{det['class_name']} {det['confidence']:.2f}"
                
                # Color code could be added based on class, using distinct colors for now
                color = (0, 255, 0) # Green
                
                cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
                cv2.putText(frame, label, (x1, y1 - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 2)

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
        camera.release()
        cv2.destroyAllWindows()
        logger.info("Application stopped.")

if __name__ == "__main__":
    main()
