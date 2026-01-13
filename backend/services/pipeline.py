# Pipeline manager - orchestrates the video analytics pipeline

import cv2
import threading
import logging
import time
import os
from typing import Dict, Optional, List
from datetime import datetime
from dataclasses import dataclass
import numpy as np
from concurrent.futures import ThreadPoolExecutor
import json

from .ingestion import StreamManager
from .detector import get_detector, Detection
from .rules_engine import RulesEngine, ZoneConfig, EventPayload
from ..config import settings

logger = logging.getLogger(__name__)


class PipelineManager:
    """Orchestrates the complete video analytics pipeline."""
    
    def __init__(self, db_session_factory):
        """
        Initialize the pipeline manager.
        
        Args:
            db_session_factory: Factory function to create database sessions
        """
        self.db_session_factory = db_session_factory
        
        # Components
        self.stream_manager = StreamManager()
        self.stream_manager.set_status_callback(self._on_stream_status_change)
        
        # Per-camera rules engines
        self.rules_engines: Dict[int, RulesEngine] = {}
        
        # Latest frames per camera
        self.latest_frames: Dict[int, np.ndarray] = {}
        self.frame_locks: Dict[int, threading.Lock] = {}
        
        # Processing threads
        self.processing_threads: Dict[int, threading.Thread] = {}
        self.running = True
        
        # Metrics
        self.metrics = {
            "inference_times": [],
            "events_generated": 0,
            "frames_processed": 0
        }
        
        # Thread pool for event processing
        self.event_executor = ThreadPoolExecutor(max_workers=4, thread_name_prefix="event")
        
        logger.info("PipelineManager initialized")
    
    def start(self):
        """Start the pipeline with existing cameras from database."""
        db = self.db_session_factory()
        try:
            from ..models.camera import Camera
            cameras = db.query(Camera).filter(Camera.enabled == True).all()
            
            for camera in cameras:
                self.add_camera(camera.id)
            
            logger.info(f"Pipeline started with {len(cameras)} cameras")
        finally:
            db.close()
    
    def add_camera(self, camera_id: int):
        """Add a camera to the pipeline."""
        db = self.db_session_factory()
        try:
            from ..models.camera import Camera
            camera = db.query(Camera).filter(Camera.id == camera_id).first()
            
            if not camera:
                logger.error(f"Camera {camera_id} not found")
                return
            
            if not camera.enabled:
                logger.info(f"Camera {camera_id} is disabled, skipping")
                return
            
            # Load zones for this camera
            zones = self._load_zones(camera)
            
            # Create rules engine
            self.rules_engines[camera_id] = RulesEngine(camera_id, zones)
            
            # Create frame lock
            self.frame_locks[camera_id] = threading.Lock()
            
            # Add stream
            self.stream_manager.add_stream(
                camera_id=camera.id,
                rtsp_url=camera.rtsp_url,
                max_fps=camera.max_fps
            )
            
            # Start processing thread
            self._start_processing_thread(camera_id)
            
            logger.info(f"Camera {camera_id} added to pipeline")
            
        finally:
            db.close()
    
    def remove_camera(self, camera_id: int):
        """Remove a camera from the pipeline."""
        # Stop processing thread
        if camera_id in self.processing_threads:
            # Thread will stop on next iteration when running is False for this camera
            del self.processing_threads[camera_id]
        
        # Remove stream
        self.stream_manager.remove_stream(camera_id)
        
        # Cleanup
        if camera_id in self.rules_engines:
            del self.rules_engines[camera_id]
        if camera_id in self.latest_frames:
            del self.latest_frames[camera_id]
        if camera_id in self.frame_locks:
            del self.frame_locks[camera_id]
        
        logger.info(f"Camera {camera_id} removed from pipeline")
    
    def update_camera(self, camera_id: int):
        """Update camera configuration."""
        # Reload zones
        db = self.db_session_factory()
        try:
            from ..models.camera import Camera
            camera = db.query(Camera).filter(Camera.id == camera_id).first()
            
            if camera and camera_id in self.rules_engines:
                zones = self._load_zones(camera)
                self.rules_engines[camera_id].update_zones(zones)
                logger.info(f"Camera {camera_id} configuration updated")
        finally:
            db.close()
    
    def get_latest_frame(self, camera_id: int) -> Optional[np.ndarray]:
        """Get the latest processed frame for a camera."""
        if camera_id not in self.frame_locks:
            return None
        
        with self.frame_locks[camera_id]:
            frame = self.latest_frames.get(camera_id)
            return frame.copy() if frame is not None else None
    
    def get_metrics(self) -> dict:
        """Get pipeline performance metrics."""
        detector = get_detector()
        
        return {
            "avg_inference_time_ms": detector.get_avg_inference_time(),
            "events_generated": self.metrics["events_generated"],
            "frames_processed": self.metrics["frames_processed"],
            "queue_sizes": {
                cid: self.stream_manager.get_status(cid).get("queue_size", 0)
                for cid in self.stream_manager.streams
            }
        }
    
    def _load_zones(self, camera) -> List[ZoneConfig]:
        """Load zone configurations for a camera."""
        zones = []
        for zone in camera.zones:
            zones.append(ZoneConfig(
                id=zone.id,
                name=zone.name,
                zone_type=zone.zone_type,
                coordinates=zone.coords,
                rule_type=zone.rule_type,
                rule_params=zone.params,
                enabled=zone.enabled
            ))
        return zones
    
    def _start_processing_thread(self, camera_id: int):
        """Start the frame processing thread for a camera."""
        thread = threading.Thread(
            target=self._processing_loop,
            args=(camera_id,),
            daemon=True,
            name=f"process-{camera_id}"
        )
        thread.start()
        self.processing_threads[camera_id] = thread
    
    def _processing_loop(self, camera_id: int):
        """Main processing loop for a camera."""
        detector = get_detector()
        
        while self.running and camera_id in self.processing_threads:
            try:
                # Get frame from queue
                frame = self.stream_manager.get_frame_from_queue(camera_id, timeout=0.5)
                if frame is None:
                    continue
                
                # Run detection
                detections = detector.detect(frame)
                self.metrics["frames_processed"] += 1
                
                # Process through rules engine
                rules_engine = self.rules_engines.get(camera_id)
                if rules_engine:
                    events = rules_engine.process_detections(detections)
                    
                    # Store events
                    for event in events:
                        self.event_executor.submit(self._store_event, event, frame)
                        self.metrics["events_generated"] += 1
                
                # Draw detections and zones on frame for display
                display_frame = detector.draw_detections(frame, detections)
                if rules_engine:
                    display_frame = rules_engine.draw_zones(display_frame)
                
                # Store latest frame
                with self.frame_locks[camera_id]:
                    self.latest_frames[camera_id] = display_frame
                
            except Exception as e:
                logger.error(f"Processing error for camera {camera_id}: {e}")
                time.sleep(0.5)
        
        logger.info(f"Processing loop stopped for camera {camera_id}")
    
    def _store_event(self, event: EventPayload, frame: np.ndarray):
        """Store an event in the database with snapshot."""
        db = self.db_session_factory()
        try:
            from ..models.event import Event
            
            # Save snapshot
            snapshot_filename = f"{event.camera_id}_{datetime.utcnow().strftime('%Y%m%d_%H%M%S_%f')}.jpg"
            snapshot_path = os.path.join(str(settings.SNAPSHOTS_DIR), snapshot_filename)
            
            # Draw bounding boxes on snapshot
            snapshot = frame.copy()
            for box in event.bounding_boxes:
                x, y, w, h = box['x'], box['y'], box['width'], box['height']
                cv2.rectangle(snapshot, (x, y), (x + w, y + h), (0, 0, 255), 2)
            
            cv2.imwrite(snapshot_path, snapshot)
            
            # Create event record
            db_event = Event(
                camera_id=event.camera_id,
                timestamp=event.timestamp,
                rule_type=event.rule_type,
                object_type=event.object_type,
                confidence=event.confidence,
                bounding_boxes=json.dumps(event.bounding_boxes),
                zone_name=event.zone_name,
                snapshot_path=snapshot_filename,
                object_id=event.object_id,
                duration=event.duration,
                extra_data_json=json.dumps(event.metadata)
            )
            
            db.add(db_event)
            db.commit()
            
            logger.info(f"Event stored: {event.rule_type} on camera {event.camera_id}")
            
        except Exception as e:
            logger.error(f"Failed to store event: {e}")
            db.rollback()
        finally:
            db.close()
    
    def _on_stream_status_change(self, camera_id: int, status: str, 
                                  fps: float, error: str = None):
        """Handle stream status changes."""
        db = self.db_session_factory()
        try:
            from ..models.camera import Camera
            camera = db.query(Camera).filter(Camera.id == camera_id).first()
            
            if camera:
                camera.status = status
                camera.fps = fps
                camera.error_message = error
                if status == "online":
                    camera.last_frame_time = datetime.utcnow()
                db.commit()
                
        except Exception as e:
            logger.error(f"Failed to update camera status: {e}")
            db.rollback()
        finally:
            db.close()
    
    def shutdown(self):
        """Shutdown the pipeline."""
        logger.info("Shutting down pipeline...")
        self.running = False
        
        # Stop stream manager
        self.stream_manager.shutdown()
        
        # Wait for processing threads
        for thread in self.processing_threads.values():
            if thread.is_alive():
                thread.join(timeout=5.0)
        
        # Shutdown executor
        self.event_executor.shutdown(wait=True)
        
        logger.info("Pipeline shutdown complete")


# Global pipeline manager instance
pipeline_manager: Optional[PipelineManager] = None


def get_pipeline_manager() -> Optional[PipelineManager]:
    """Get the global pipeline manager instance."""
    return pipeline_manager


def init_pipeline_manager(db_session_factory) -> PipelineManager:
    """Initialize the global pipeline manager."""
    global pipeline_manager
    pipeline_manager = PipelineManager(db_session_factory)
    return pipeline_manager
