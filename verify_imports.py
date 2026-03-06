
import sys
import os

# Add project root to path
sys.path.append(os.getcwd())

try:
    print("Verifying imports...")
    from src.detection.association import associate_persons_to_bikes
    print(" - association module: OK")
    
    from src.detection.helmet_detector import HelmetDetector
    print(" - helmet_detector module: OK")
    
    from src.utils import config
    print(f" - config module: OK (Threshold: {config.HELMET_CONF_THRESHOLD})")
    
    print("All critical imports successful.")
    
except ImportError as e:
    print(f"Import failed: {e}")
    sys.exit(1)
except Exception as e:
    print(f"Verification failed: {e}")
    sys.exit(1)
