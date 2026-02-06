import threading
import queue
import cv2
import time
from src.utils.logger import setup_logger
from src.utils import config

logger = setup_logger(__name__)

class CameraStream:
    """
    Class to handle camera stream capture from webcam, video file, or RTSP stream.
    Uses a producer-consumer architecture with a separate thread for frame capture
    to ensure ZERO frame loss.
    """
    def __init__(self):
        self.camera_type = config.CAMERA_TYPE
        self.source = self._get_source()
        self.cap = None
        
        # Threading & Queue
        self.queue = queue.Queue(maxsize=config.MAX_FRAME_QUEUE_SIZE)
        self.stopped = False
        self.thread = None
        
        # Reconnection stats
        self.consecutive_failures = 0
        self.max_failures_before_reconnect = 10
        self.is_connected = False
        
        # Initial Connection
        self._connect()

    def _get_source(self):
        """
        Determines the correct source based on configuration.
        """
        if self.camera_type == "rtsp":
            return config.RTSP_URL
        elif self.camera_type == "video":
            return config.VIDEO_PATH
        else: # Default to webcam
            return config.CAMERA_SOURCE

    def _connect(self):
        """
        Internal method to connect to the video source.
        """
        if self.cap is not None:
            self.cap.release()
        
        logger.info(f"Connecting to camera source: {self.source} (Type: {self.camera_type})")
        
        try:
            self.cap = cv2.VideoCapture(self.source)
            
            if not self.cap.isOpened():
                logger.error(f"Failed to open camera source: {self.source}")
                self.is_connected = False
                return False
                
            if self.camera_type == "webcam" and isinstance(self.source, int):
                self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, config.FRAME_WIDTH)
                self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, config.FRAME_HEIGHT)
                
            self.is_connected = True
            self.consecutive_failures = 0
            logger.info("Camera connected successfully")
            return True
            
        except Exception as e:
            logger.error(f"Exception during connection: {e}")
            self.is_connected = False
            return False

    def is_opened(self):
        """
        Checks if the camera stream is currently open and valid.
        """
        return self.is_connected and self.cap is not None and self.cap.isOpened()

    def start(self):
        """
        Starts the thread to read frames from the video stream.
        """
        if self.thread is not None and self.thread.is_alive():
            logger.warning("Camera thread is already running.")
            return

        self.stopped = False
        self.thread = threading.Thread(target=self._update, args=(), daemon=True)
        self.thread.start()
        logger.info("Camera stream thread started")

    def _update(self):
        """
        Producer thread: continuously calls read_frame logic and puts frames into the queue.
        Stops if self.stopped is True.
        """
        while not self.stopped:
            if not self.is_connected or self.cap is None:
                if not self._connect():
                    time.sleep(1) # Prevent busy loop if connect fails
                    continue

            # Read frame
            ret, frame = self.cap.read()

            if not ret:
                self.consecutive_failures += 1
                logger.warning(f"Failed to read frame. Consecutive failures: {self.consecutive_failures}")
                
                if self.consecutive_failures >= self.max_failures_before_reconnect:
                    logger.warning("Max failures reached. Re-initializing camera connection...")
                    self.is_connected = False
                    self.consecutive_failures = 0
                    time.sleep(1)
                    self._connect()
                else:
                    # Small sleep to avoid instant retry loop on transient fail
                    time.sleep(0.01)     
                continue

            # Reset connection stats
            self.consecutive_failures = 0

            # Put frame in queue. 
            # block=True means if queue is full, this thread pauses here until space is available.
            # This fulfills the requirement: "If queue is full, pause camera reading (do NOT discard frames)"
            self.queue.put(frame, block=True)
            
        logger.info("Camera stream thread exiting")

    def get_frame(self):
        """
        Consumer: returns the next frame from the queue.
        Returns None if queue is empty (non-blocking or small timeout).
        """
        try:
            # We use a small timeout to ensure checking self.stopped condition in main loop isn't blocked forever
            # But main requirement says "Application must not crash if queue is temporarily empty"
            # Return None if empty
            return self.queue.get(timeout=0.1)
        except queue.Empty:
            return None
    
    def get_queue_size(self):
        return self.queue.qsize()

    def release(self):
        """
        Stops the thread and releases the video source.
        """
        logger.info("Releasing camera resources")
        self.stopped = True
        
        # Wait for thread to finish
        if self.thread is not None and self.thread.is_alive():
            self.thread.join(timeout=2.0)
            
        if self.cap:
            self.cap.release()

