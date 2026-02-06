import sys
import os

try:
    print("Verifying imports...")
    from src.utils import config
    print("Config imported.")
    
    from src.utils.logger import setup_logger
    logger = setup_logger("test_logger")
    print("Logger setup complete.")
    
    from src.camera.camera_stream import CameraStream
    print("CameraStream imported.")
    
    print("Verifying directory structure...")
    assert os.path.exists("src/camera"), "src/camera missing"
    assert os.path.exists("src/utils"), "src/utils missing"
    assert os.path.exists("data"), "data missing"
    assert os.path.exists("logs"), "logs missing"
    assert os.path.exists("requirements.txt"), "requirements.txt missing"
    assert os.path.exists("main.py"), "main.py missing"
    
    print("All checks passed.")
    
except ImportError as e:
    print(f"Import failed: {e}")
    sys.exit(1)
except AssertionError as e:
    print(f"Assertion failed: {e}")
    sys.exit(1)
except Exception as e:
    print(f"Unexpected error: {e}")
    sys.exit(1)
