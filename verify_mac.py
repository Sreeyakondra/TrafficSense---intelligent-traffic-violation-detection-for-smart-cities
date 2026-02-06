
import os
import sys

# Add project root to path
sys.path.append(os.getcwd())

from src.utils import config

def verify_mac_defaults():
    print("Testing macOS Defaults...")
    
    # Check DEVICE defaults to cpu
    print(f"DEVICE: {config.DEVICE}")
    assert config.DEVICE == "cpu", f"Expected DEVICE='cpu', got '{config.DEVICE}'"
    
    # Check imports work (YOLODetector can be imported without crashing)
    try:
        from src.detection.yolo_detector import YOLODetector
        print("YOLODetector importable: Yes")
    except ImportError as e:
        print(f"YOLODetector import failed: {e}")
        sys.exit(1)
        
    print("macOS Defaults Verification Passed")

if __name__ == "__main__":
    verify_mac_defaults()
