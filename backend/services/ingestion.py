# Video ingestion service - RTSP stream management

import cv2
import threading
import queue
import time
import logging
from typing import Optional, Dict, Callable
from dataclasses import dataclass, field
from datetime import datetime
import numpy as np

from ..config import settings

logger = logging.getLogger(__name__)


@dataclass
class StreamState:
    """State tracking for a single stream."""
    camera_id: int
    rtsp_url: str
    status: str = "offline"  # online, offline, connecting, error
    fps: float = 0.0
    last_frame_time: Optional[datetime] = None
    error_message: Optional[str] = None
    reconnect_attempts: int = 0
    frame_count: int = 0
    
    # Internal state
    capture: Optional[cv2.VideoCapture] = None
    thread: Optional[threading.Thread] = None
    running: bool = False
    frame_queue: queue.Queue = field(default_factory=lambda: queue.Queue(maxsize=30))
    latest_frame: Optional[np.ndarray] = None
    lock: threading.Lock = field(default_factory=threading.Lock)


class StreamManager:
    """Manages multiple RTSP video stream connections."""
    
    def __init__(self, on_frame_callback: Optional[Callable] = None):
        """
        Initialize stream manager.
        
        Args:
            on_frame_callback: Function called for each new frame (camera_id, frame)
        """
        self.streams: Dict[int, StreamState] = {}
        self.on_frame_callback = on_frame_callback
        self._global_running = True
        self._status_callback: Optional[Callable] = None
        logger.info("StreamManager initialized")
    
    def set_status_callback(self, callback: Callable):
        """Set callback for status updates."""
        self._status_callback = callback
    
    def _notify_status(self, camera_id: int, status: str, fps: float = 0.0, error: str = None):
        """Notify about camera status change."""
        if self._status_callback:
            self._status_callback(camera_id, status, fps, error)
    
    def add_stream(self, camera_id: int, rtsp_url: str, max_fps: int = 10) -> bool:
        """
        Add and start a new RTSP stream.
        
        Args:
            camera_id: Unique camera identifier
            rtsp_url: RTSP URL or video file path
            max_fps: Maximum FPS to process
        
        Returns:
            True if stream was added successfully
        """
        if camera_id in self.streams:
            logger.warning(f"Stream {camera_id} already exists, stopping first")
            self.remove_stream(camera_id)
        
        state = StreamState(camera_id=camera_id, rtsp_url=rtsp_url)
        state.running = True
        self.streams[camera_id] = state
        
        # Start stream thread
        state.thread = threading.Thread(
            target=self._stream_loop,
            args=(camera_id, max_fps),
            daemon=True,
            name=f"stream-{camera_id}"
        )
        state.thread.start()
        
        logger.info(f"Added stream {camera_id}: {rtsp_url}")
        return True
    
    def remove_stream(self, camera_id: int) -> bool:
        """Stop and remove a stream."""
        if camera_id not in self.streams:
            return False
        
        state = self.streams[camera_id]
        state.running = False
        
        # Wait for thread to stop
        if state.thread and state.thread.is_alive():
            state.thread.join(timeout=5.0)
        
        # Release capture
        if state.capture:
            state.capture.release()
        
        del self.streams[camera_id]
        logger.info(f"Removed stream {camera_id}")
        return True
    
    def get_latest_frame(self, camera_id: int) -> Optional[np.ndarray]:
        """Get the most recent frame from a camera."""
        if camera_id not in self.streams:
            return None
        
        state = self.streams[camera_id]
        with state.lock:
            return state.latest_frame.copy() if state.latest_frame is not None else None
    
    def get_frame_from_queue(self, camera_id: int, timeout: float = 0.1) -> Optional[np.ndarray]:
        """Get a frame from the queue (for processing pipeline)."""
        if camera_id not in self.streams:
            return None
        
        state = self.streams[camera_id]
        try:
            return state.frame_queue.get(timeout=timeout)
        except queue.Empty:
            return None
    
    def get_status(self, camera_id: int) -> Optional[dict]:
        """Get current status of a stream."""
        if camera_id not in self.streams:
            return None
        
        state = self.streams[camera_id]
        return {
            "camera_id": state.camera_id,
            "status": state.status,
            "fps": state.fps,
            "last_frame_time": state.last_frame_time,
            "error_message": state.error_message,
            "frame_count": state.frame_count,
            "queue_size": state.frame_queue.qsize()
        }
    
    def get_all_statuses(self) -> Dict[int, dict]:
        """Get status of all streams."""
        return {cid: self.get_status(cid) for cid in self.streams}
    
    def _stream_loop(self, camera_id: int, max_fps: int):
        """Main loop for reading frames from a stream."""
        state = self.streams[camera_id]
        frame_interval = 1.0 / max_fps
        
        while state.running and self._global_running:
            try:
                # Connect if not connected
                if state.capture is None or not state.capture.isOpened():
                    self._connect(state)
                    if state.status != "online":
                        time.sleep(settings.RTSP_RECONNECT_DELAY)
                        continue
                
                # Read frame
                start_time = time.time()
                ret, frame = state.capture.read()
                
                if not ret:
                    logger.warning(f"Failed to read frame from camera {camera_id}")
                    state.status = "error"
                    state.error_message = "Failed to read frame"
                    self._notify_status(camera_id, "error", 0.0, "Failed to read frame")
                    
                    # Trigger reconnect
                    if state.capture:
                        state.capture.release()
                        state.capture = None
                    continue
                
                # Update state
                state.frame_count += 1
                state.last_frame_time = datetime.utcnow()
                
                # Store latest frame
                with state.lock:
                    state.latest_frame = frame
                
                # Add to queue if not full
                if not state.frame_queue.full():
                    state.frame_queue.put(frame)
                
                # Call callback if set
                if self.on_frame_callback:
                    try:
                        self.on_frame_callback(camera_id, frame)
                    except Exception as e:
                        logger.error(f"Frame callback error: {e}")
                
                # Calculate FPS
                elapsed = time.time() - start_time
                if elapsed > 0:
                    state.fps = 0.9 * state.fps + 0.1 * (1.0 / elapsed)  # Smoothed
                
                # Rate limiting
                sleep_time = frame_interval - elapsed
                if sleep_time > 0:
                    time.sleep(sleep_time)
                
            except Exception as e:
                logger.error(f"Stream {camera_id} error: {e}")
                state.status = "error"
                state.error_message = str(e)
                self._notify_status(camera_id, "error", 0.0, str(e))
                time.sleep(settings.RTSP_RECONNECT_DELAY)
        
        # Cleanup
        if state.capture:
            state.capture.release()
        state.status = "offline"
        self._notify_status(camera_id, "offline", 0.0)
        logger.info(f"Stream {camera_id} stopped")
    
    def _connect(self, state: StreamState):
        """Attempt to connect to RTSP stream."""
        state.status = "connecting"
        state.error_message = None
        self._notify_status(state.camera_id, "connecting", 0.0)
        
        logger.info(f"Connecting to stream {state.camera_id}: {state.rtsp_url}")
        
        try:
            # Configure OpenCV capture
            cap = cv2.VideoCapture(state.rtsp_url)
            
            # Set buffer size to reduce latency
            cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            
            # Set timeout (if supported)
            cap.set(cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, settings.RTSP_TIMEOUT * 1000)
            cap.set(cv2.CAP_PROP_READ_TIMEOUT_MSEC, settings.RTSP_TIMEOUT * 1000)
            
            if cap.isOpened():
                state.capture = cap
                state.status = "online"
                state.reconnect_attempts = 0
                self._notify_status(state.camera_id, "online", 0.0)
                logger.info(f"Connected to stream {state.camera_id}")
            else:
                cap.release()
                state.reconnect_attempts += 1
                state.status = "error"
                state.error_message = f"Failed to open stream (attempt {state.reconnect_attempts})"
                self._notify_status(state.camera_id, "error", 0.0, state.error_message)
                logger.warning(f"Failed to connect to stream {state.camera_id}")
                
        except Exception as e:
            state.reconnect_attempts += 1
            state.status = "error"
            state.error_message = str(e)
            self._notify_status(state.camera_id, "error", 0.0, str(e))
            logger.error(f"Connection error for stream {state.camera_id}: {e}")
    
    def shutdown(self):
        """Stop all streams and cleanup."""
        logger.info("Shutting down StreamManager")
        self._global_running = False
        
        for camera_id in list(self.streams.keys()):
            self.remove_stream(camera_id)
        
        logger.info("StreamManager shutdown complete")
