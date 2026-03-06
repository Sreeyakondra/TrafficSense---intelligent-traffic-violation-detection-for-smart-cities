
import numpy as np
import logging
from src.utils.logger import setup_logger
from src.utils import config

logger = setup_logger(__name__)

def calculate_iou(box1, box2):
    """
    Calculates Intersection over Union (IoU) between two bounding boxes.
    Box format: [x1, y1, x2, y2]
    """
    x1 = max(box1[0], box2[0])
    y1 = max(box1[1], box2[1])
    x2 = min(box1[2], box2[2])
    y2 = min(box1[3], box2[3])

    intersection_area = max(0, x2 - x1) * max(0, y2 - y1)
    
    box1_area = (box1[2] - box1[0]) * (box1[3] - box1[1])
    box2_area = (box2[2] - box2[0]) * (box2[3] - box2[1])
    
    union_area = box1_area + box2_area - intersection_area
    
    if union_area == 0:
        return 0
    return intersection_area / union_area

def calculate_distance(box1, box2):
    """
    Calculates Euclidean distance between centers of two bounding boxes.
    """
    c1_x = (box1[0] + box1[2]) / 2
    c1_y = (box1[1] + box1[3]) / 2
    
    c2_x = (box2[0] + box2[2]) / 2
    c2_y = (box2[1] + box2[3]) / 2
    
    return np.sqrt((c1_x - c2_x)**2 + (c1_y - c2_y)**2)

def associate_persons_to_bikes(detections):
    """
    Associates person detections with motorcycle detections based on spatial proximity.
    
    Args:
        detections: List of detection dictionaries from YOLODetector.
    
    Returns:
        associations: List of dictionaries:
            {
                'bike': bike_detection,
                'rider': person_detection (or None),
                'pillion': person_detection (or None)
            }
    """
    persons = [d for d in detections if d['class_name'] == 'person']
    bikes = [d for d in detections if d['class_name'] == 'motorcycle']
    
    associations = []
    
    used_persons = set()
    
    for bike in bikes:
        bike_box = bike['box']
        nearby_persons = []
        
        for i, person in enumerate(persons):
            if i in used_persons:
                continue
                
            person_box = person['box']
            distance = calculate_distance(bike_box, person_box)
            iou = calculate_iou(bike_box, person_box)
            
            # Criteria for association:
            # 1. Close distance 
            # 2. OR significant overlap (IoU > 0)
            # We use a distance threshold from config
            if distance < config.PERSON_BIKE_DISTANCE_THRESHOLD or iou > 0.01:
                nearby_persons.append(person)
                # We don't mark as used yet, assuming a person can only belong to one bike 
                # but we need to resolve conflicts if needed. 
                # For simplicity, we'll assign to the first valid bike found (Greedy)
                # OR we could sort by distance.
                
        # Sort nearby persons by distance to bike center to pick the most likely candidates
        nearby_persons.sort(key=lambda p: calculate_distance(bike_box, p['box']))
        
        # We only consider at most 2 people for a bike
        selected_persons = nearby_persons[:2]
        
        # Determine Rider vs Pillion
        # Logic: On a bike, rider is usually "in front". 
        # Visually, in most camera angles (CCTV), the rider is more "centered" or "lower"/higher depending on view?
        # Let's assume standard view:
        # If we have 2 people:
        # - The one with lower Y-center (top of image) might be further away (if bike moving away)
        # - But usually, Rider is closer to the handlebars.
        # Let's try a heuristic: Rider has more overlap with bike box?
        # Or simply: Sort by Y coordinate. The one with smaller Y (higher in image) could be pillion if bike is coming towards config?
        # Let's stick to a simpler logic for now:
        # - Rider is the one closest to the bike center. 
        # - Pillion is the second closest.
        
        img_rider = None
        img_pillion = None
        
        if len(selected_persons) >= 1:
            img_rider = selected_persons[0]
            if len(selected_persons) >= 2:
                img_pillion = selected_persons[1]
                
        # If we have a rider, we count this as a valid association for violation check
        if img_rider:
            associations.append({
                'bike': bike,
                'rider': img_rider,
                'pillion': img_pillion
            })
            
            # Mark these persons as used so they aren't assigned to another bike
            # (In a dense crowd this might be needed)
            # Find index in original list to add to set
            for p in selected_persons:
                 # inefficient look up but safe
                 idx = persons.index(p)
                 used_persons.add(idx)
                 
    return associations
