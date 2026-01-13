# Clip Recorder Service - Record video clips around events

import cv2
import os
import threading
import queue
import logging
from typing import Dict, Optional, List
from dataclasses import dataclass, field
from datetime import datetime
from collections import deque
import time

from ..config import settings

logger = logging.getLogger(__name__)


@dataclass
class ClipRequest:
    """Request to record a clip."""
    camera_id: int
    event_id: int
    pre_seconds: float = 5.0
    post_seconds: float = 5.0
    output_path: Optional[str] = None


@dataclass
class FrameBuffer:
    """Circular buffer for storing recent frames."""
    max_seconds: float = 10.0
    fps: float = 10.0
    frames: deque = field(default_factory=deque)
    timestamps: deque = field(default_factory=deque)
    
    def add_frame(self, frame, timestamp: float):
        """Add a frame to the buffer."""
        max_frames = int(self.max_seconds * self.fps)
        
        self.frames.append(frame.copy())
        self.timestamps.append(timestamp)
        
        # Remove old frames
        while len(self.frames) > max_frames:
            self.frames.popleft()
            self.timestamps.popleft()
    
    def get_frames_since(self, start_time: float) -> List:
        """Get all frames since a given timestamp."""
        result = []
        for frame, ts in zip(self.frames, self.timestamps):
            if ts >= start_time:
                result.append((frame, ts))
        return result
    
    def get_all_frames(self) -> List:
        """Get all buffered frames."""
        return list(zip(self.frames, self.timestamps))


class ClipRecorder:
    """
    Records video clips around events.
    Maintains a rolling buffer of recent frames for pre-event recording.
    """
    
    def __init__(self):
        self.frame_buffers: Dict[int, FrameBuffer] = {}
        self.recording_threads: Dict[int, threading.Thread] = {}
        self.clip_queue: queue.Queue = queue.Queue(maxsize=100)
        
        # Clips directory
        self.clips_dir = os.path.join(str(settings.DATA_DIR), "clips")
        os.makedirs(self.clips_dir, exist_ok=True)
        
        # Start clip processing thread
        self.running = True
        self.processor_thread = threading.Thread(
            target=self._clip_processor_loop,
            daemon=True,
            name="clip-processor"
        )
        self.processor_thread.start()
        
        logger.info("ClipRecorder initialized")
    
    def ensure_buffer(self, camera_id: int, fps: float = 10.0):
        """Ensure a frame buffer exists for a camera."""
        if camera_id not in self.frame_buffers:
            self.frame_buffers[camera_id] = FrameBuffer(fps=fps)
    
    def add_frame(self, camera_id: int, frame, timestamp: float = None):
        """Add a frame to the camera's buffer."""
        if timestamp is None:
            timestamp = time.time()
        
        self.ensure_buffer(camera_id)
        self.frame_buffers[camera_id].add_frame(frame, timestamp)
    
    def request_clip(self, request: ClipRequest):
        """Queue a clip for recording."""
        try:
            self.clip_queue.put_nowait(request)
            logger.info(f"Clip requested for event {request.event_id} on camera {request.camera_id}")
        except queue.Full:
            logger.warning("Clip queue full, dropping request")
    
    def _clip_processor_loop(self):
        """Process clip requests from queue."""
        while self.running:
            try:
                request = self.clip_queue.get(timeout=1.0)
                self._create_clip(request)
            except queue.Empty:
                continue
            except Exception as e:
                logger.error(f"Clip processor error: {e}")
    
    def _create_clip(self, request: ClipRequest):
        """Create a video clip from buffered frames."""
        camera_id = request.camera_id
        
        if camera_id not in self.frame_buffers:
            logger.warning(f"No frame buffer for camera {camera_id}")
            return None
        
        buffer = self.frame_buffers[camera_id]
        
        # Get pre-event frames
        event_time = time.time()
        pre_start = event_time - request.pre_seconds
        
        # Get all available frames (pre-event + wait for post-event)
        pre_frames = buffer.get_frames_since(pre_start)
        
        if not pre_frames:
            logger.warning(f"No frames available for clip on camera {camera_id}")
            return None
        
        # Wait for post-event frames
        time.sleep(request.post_seconds)
        
        # Collect all frames including post-event
        all_frames = buffer.get_frames_since(pre_start)
        
        if not all_frames:
            return None
        
        # Generate output path
        if request.output_path:
            output_path = request.output_path
        else:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            output_path = os.path.join(
                self.clips_dir, 
                f"event_{request.event_id}_{timestamp}.mp4"
            )
        
        # Write video file
        try:
            first_frame = all_frames[0][0]
            height, width = first_frame.shape[:2]
            fps = buffer.fps
            
            fourcc = cv2.VideoWriter_fourcc(*'mp4v')
            writer = cv2.VideoWriter(output_path, fourcc, fps, (width, height))
            
            for frame, _ in all_frames:
                writer.write(frame)
            
            writer.release()
            
            logger.info(f"Clip saved: {output_path} ({len(all_frames)} frames)")
            return output_path
            
        except Exception as e:
            logger.error(f"Failed to write clip: {e}")
            return None
    
    def get_clip_path(self, event_id: int) -> Optional[str]:
        """Get the clip path for an event if it exists."""
        for filename in os.listdir(self.clips_dir):
            if f"event_{event_id}_" in filename:
                return os.path.join(self.clips_dir, filename)
        return None
    
    def list_clips(self) -> List[dict]:
        """List all recorded clips."""
        clips = []
        for filename in os.listdir(self.clips_dir):
            if filename.endswith('.mp4'):
                path = os.path.join(self.clips_dir, filename)
                clips.append({
                    "filename": filename,
                    "path": path,
                    "size": os.path.getsize(path),
                    "created": datetime.fromtimestamp(os.path.getctime(path)).isoformat()
                })
        return clips
    
    def shutdown(self):
        """Shutdown the recorder."""
        self.running = False
        self.processor_thread.join(timeout=5.0)
        logger.info("ClipRecorder shutdown complete")


# Global clip recorder instance
clip_recorder: Optional[ClipRecorder] = None


def get_clip_recorder() -> ClipRecorder:
    """Get or create the global clip recorder."""
    global clip_recorder
    if clip_recorder is None:
        clip_recorder = ClipRecorder()
    return clip_recorder
