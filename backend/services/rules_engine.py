# Rules engine - Zone detection and event generation

import logging
import time
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass, field
from datetime import datetime
import numpy as np
from shapely.geometry import Point, Polygon

from .detector import Detection
from ..config import settings

logger = logging.getLogger(__name__)


@dataclass
class TrackedObject:
    """Tracks an object across frames for loitering detection."""
    object_id: str
    class_name: str
    first_seen: float
    last_seen: float
    zone_name: str
    positions: List[Tuple[int, int]] = field(default_factory=list)
    
    @property
    def duration(self) -> float:
        """Time spent in zone in seconds."""
        return self.last_seen - self.first_seen


@dataclass
class ZoneConfig:
    """Configuration for a detection zone."""
    id: int
    name: str
    zone_type: str  # polygon, rectangle
    coordinates: List[List[float]]  # [[x1,y1], [x2,y2], ...]
    rule_type: str  # intrusion, loitering
    rule_params: dict  # e.g., {"loiter_seconds": 10}
    enabled: bool = True
    
    _polygon: Optional[Polygon] = field(default=None, repr=False)
    
    def get_polygon(self) -> Polygon:
        """Get Shapely polygon for this zone."""
        if self._polygon is None:
            self._polygon = Polygon(self.coordinates)
        return self._polygon
    
    def contains_point(self, x: int, y: int) -> bool:
        """Check if a point is inside this zone."""
        return self.get_polygon().contains(Point(x, y))


@dataclass
class EventPayload:
    """Payload for a generated event."""
    camera_id: int
    timestamp: datetime
    rule_type: str
    object_type: str
    confidence: float
    bounding_boxes: List[dict]
    zone_name: str
    object_id: Optional[str] = None
    duration: Optional[float] = None
    metadata: dict = field(default_factory=dict)


class RulesEngine:
    """Processes detections against zones to generate events."""
    
    def __init__(self, camera_id: int, zones: List[ZoneConfig] = None):
        """
        Initialize rules engine for a camera.
        
        Args:
            camera_id: Camera ID this engine is for
            zones: List of zone configurations
        """
        self.camera_id = camera_id
        self.zones = zones or []
        
        # Object tracking for loitering
        self.tracked_objects: Dict[str, TrackedObject] = {}
        self.object_counter = 0
        
        # Event deduplication
        self.recent_events: Dict[str, float] = {}  # key -> timestamp
        self.event_cooldown = 5.0  # seconds between same events
        
        logger.info(f"RulesEngine initialized for camera {camera_id} with {len(self.zones)} zones")
    
    def update_zones(self, zones: List[ZoneConfig]):
        """Update zone configurations."""
        self.zones = zones
        logger.info(f"Updated zones for camera {self.camera_id}: {len(zones)} zones")
    
    def process_detections(self, detections: List[Detection]) -> List[EventPayload]:
        """
        Process detections and generate events based on rules.
        
        Args:
            detections: List of detections from detector
        
        Returns:
            List of event payloads to store
        """
        events = []
        current_time = time.time()
        
        for zone in self.zones:
            if not zone.enabled:
                continue
            
            for detection in detections:
                # Check if detection center is in zone
                if not zone.contains_point(*detection.center):
                    continue
                
                # Apply rule
                if zone.rule_type == "intrusion":
                    event = self._handle_intrusion(zone, detection, current_time)
                    if event:
                        events.append(event)
                
                elif zone.rule_type == "loitering":
                    event = self._handle_loitering(zone, detection, current_time)
                    if event:
                        events.append(event)
        
        # Cleanup old tracked objects
        self._cleanup_tracked_objects(current_time)
        
        return events
    
    def _handle_intrusion(self, zone: ZoneConfig, detection: Detection, 
                          current_time: float) -> Optional[EventPayload]:
        """Handle intrusion rule - any object entering zone."""
        # Check cooldown
        event_key = f"intrusion_{zone.id}_{detection.class_name}"
        if self._is_in_cooldown(event_key, current_time):
            return None
        
        self.recent_events[event_key] = current_time
        
        return EventPayload(
            camera_id=self.camera_id,
            timestamp=datetime.utcnow(),
            rule_type="intrusion",
            object_type=detection.class_name,
            confidence=detection.confidence,
            bounding_boxes=[detection.to_dict()],
            zone_name=zone.name,
            metadata={"zone_id": zone.id}
        )
    
    def _handle_loitering(self, zone: ZoneConfig, detection: Detection,
                          current_time: float) -> Optional[EventPayload]:
        """Handle loitering rule - object in zone for too long."""
        loiter_threshold = zone.rule_params.get("loiter_seconds", settings.LOITERING_THRESHOLD)
        
        # Find or create tracked object
        object_id = self._find_or_create_object(detection, zone.name, current_time)
        tracked = self.tracked_objects.get(object_id)
        
        if tracked is None:
            return None
        
        # Update tracking
        tracked.last_seen = current_time
        tracked.positions.append(detection.center)
        
        # Check if loitering threshold exceeded
        if tracked.duration >= loiter_threshold:
            event_key = f"loitering_{zone.id}_{object_id}"
            if self._is_in_cooldown(event_key, current_time):
                return None
            
            self.recent_events[event_key] = current_time
            
            return EventPayload(
                camera_id=self.camera_id,
                timestamp=datetime.utcnow(),
                rule_type="loitering",
                object_type=detection.class_name,
                confidence=detection.confidence,
                bounding_boxes=[detection.to_dict()],
                zone_name=zone.name,
                object_id=object_id,
                duration=tracked.duration,
                metadata={"zone_id": zone.id, "threshold": loiter_threshold}
            )
        
        return None
    
    def _find_or_create_object(self, detection: Detection, zone_name: str,
                               current_time: float) -> str:
        """Find existing tracked object or create new one."""
        # Simple matching: find object of same class near this position
        for obj_id, obj in self.tracked_objects.items():
            if obj.class_name != detection.class_name:
                continue
            if obj.zone_name != zone_name:
                continue
            
            # Check if last position is close enough (simple tracking)
            if obj.positions:
                last_pos = obj.positions[-1]
                distance = np.sqrt(
                    (last_pos[0] - detection.center[0])**2 +
                    (last_pos[1] - detection.center[1])**2
                )
                if distance < 100:  # pixels threshold
                    return obj_id
        
        # Create new tracked object
        self.object_counter += 1
        object_id = f"obj_{self.camera_id}_{self.object_counter}"
        
        self.tracked_objects[object_id] = TrackedObject(
            object_id=object_id,
            class_name=detection.class_name,
            first_seen=current_time,
            last_seen=current_time,
            zone_name=zone_name,
            positions=[detection.center]
        )
        
        return object_id
    
    def _is_in_cooldown(self, event_key: str, current_time: float) -> bool:
        """Check if an event type is in cooldown period."""
        last_time = self.recent_events.get(event_key, 0)
        return (current_time - last_time) < self.event_cooldown
    
    def _cleanup_tracked_objects(self, current_time: float, max_age: float = 10.0):
        """Remove tracked objects that haven't been seen recently."""
        stale_ids = [
            obj_id for obj_id, obj in self.tracked_objects.items()
            if (current_time - obj.last_seen) > max_age
        ]
        for obj_id in stale_ids:
            del self.tracked_objects[obj_id]
    
    def draw_zones(self, frame: np.ndarray) -> np.ndarray:
        """Draw zones on a frame for visualization."""
        import cv2
        
        output = frame.copy()
        overlay = frame.copy()
        
        for zone in self.zones:
            if not zone.enabled:
                continue
            
            # Parse color (expected format: #RRGGBB)
            color = (0, 0, 255)  # Default red in BGR
            if hasattr(zone, 'color') and zone.color:
                try:
                    hex_color = zone.color.lstrip('#')
                    r, g, b = tuple(int(hex_color[i:i+2], 16) for i in (0, 2, 4))
                    color = (b, g, r)  # BGR
                except:
                    pass
            
            # Draw filled polygon on overlay
            pts = np.array(zone.coordinates, np.int32).reshape((-1, 1, 2))
            cv2.fillPoly(overlay, [pts], color)
            
            # Draw border
            cv2.polylines(output, [pts], True, color, 2)
            
            # Draw zone name
            center = np.mean(zone.coordinates, axis=0).astype(int)
            cv2.putText(output, zone.name, tuple(center), 
                       cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
        
        # Blend overlay with original
        opacity = 0.3
        output = cv2.addWeighted(overlay, opacity, output, 1 - opacity, 0)
        
        return output
