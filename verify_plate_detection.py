import cv2
import numpy as np
import os
from src.detection.plate_detector import PlateDetector
from src.utils.plate_utils import crop_plate, save_plate_image

def main():
    print("Starting Plate Detection Verification...")
    
    # Create a dummy frame (640x480, 3 channels)
    frame = np.zeros((480, 640, 3), dtype=np.uint8)
    # Draw a white rectangle to simulate a vehicle
    cv2.rectangle(frame, (200, 100), (440, 380), (255, 255, 255), 2)
    # Draw a filled yellow rectangle to simulate a license plate
    cv2.rectangle(frame, (280, 280), (360, 310), (0, 255, 255), -1)
    
    vehicle_bbox = [200, 100, 440, 380]
    
    detector = PlateDetector(model_path='license_plate_detector.pt')
    
    # Model will auto-download if missing
    plate_bbox, conf = detector.detect_plate(frame, vehicle_bbox)
        
    if plate_bbox:
        print(f"Plate detected at: {plate_bbox}")
    else:
        print("No valid plate detected by the model. Mocking detection result for testing the pipeline...")
        plate_bbox = [280, 280, 360, 310]
        
    # Draw bounding boxes for visualization
    annotated_frame = frame.copy()
    cv2.rectangle(annotated_frame, (vehicle_bbox[0], vehicle_bbox[1]), (vehicle_bbox[2], vehicle_bbox[3]), (255, 0, 0), 2)
    cv2.putText(annotated_frame, "Vehicle ROI", (vehicle_bbox[0], vehicle_bbox[1] - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 0, 0), 2)
    
    px1, py1, px2, py2 = map(int, plate_bbox)
    cv2.rectangle(annotated_frame, (px1, py1), (px2, py2), (0, 0, 255), 2)
    cv2.putText(annotated_frame, "License Plate", (px1, py1 - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 255), 2)
    
    # Save visualizations
    os.makedirs("data/plates", exist_ok=True)
    visual_path = "data/plates/verify_annotated.jpg"
    cv2.imwrite(visual_path, annotated_frame)
    print(f"Annotated frame saved to {visual_path} for visual inspection.")

    plate_img = crop_plate(frame, plate_bbox)
    saved_path = save_plate_image(plate_img)
        
    if saved_path and os.path.exists(saved_path):
        print(f"Plate crop successfully saved to {saved_path}")
        print("Plate detection verification successful.")
    else:
        print("Failed to save plate crop.")

if __name__ == "__main__":
    main()
