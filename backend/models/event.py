# Event model - represents a detected analytics event

from sqlalchemy import Column, Integer, String, Float, DateTime, Text, ForeignKey
from sqlalchemy.orm import relationship
from datetime import datetime
import json

from ..database import Base


class Event(Base):
    """Event entity representing an analytics alert/detection."""
    
    __tablename__ = "events"
    
    id = Column(Integer, primary_key=True, index=True)
    camera_id = Column(Integer, ForeignKey("cameras.id"), nullable=False)
    
    # Event details
    timestamp = Column(DateTime, default=datetime.utcnow, index=True)
    rule_type = Column(String(50), nullable=False, index=True)  # intrusion, loitering
    object_type = Column(String(50), nullable=False)  # person, vehicle
    confidence = Column(Float, nullable=False)
    
    # Detection data
    bounding_boxes = Column(Text, default="[]")  # JSON array of boxes
    zone_name = Column(String(100), nullable=True)
    
    # Snapshot
    snapshot_path = Column(String(500), nullable=True)
    
    # Additional metadata
    extra_data_json = Column(Text, default="{}")
    
    # Tracking
    object_id = Column(String(50), nullable=True)  # For object tracking
    duration = Column(Float, nullable=True)  # For loitering events
    
    # Relationships
    camera = relationship("Camera", back_populates="events")
    
    @property
    def boxes(self):
        """Parse bounding boxes from JSON."""
        try:
            return json.loads(self.bounding_boxes) if self.bounding_boxes else []
        except:
            return []
    
    @boxes.setter
    def boxes(self, value):
        """Serialize bounding boxes to JSON."""
        self.bounding_boxes = json.dumps(value)
    
    @property
    def extra_data(self):
        """Parse extra data from JSON."""
        try:
            return json.loads(self.extra_data_json) if self.extra_data_json else {}
        except:
            return {}
    
    @extra_data.setter
    def extra_data(self, value):
        """Serialize extra data to JSON."""
        self.extra_data_json = json.dumps(value)
    
    def to_dict(self):
        """Convert to dictionary for API responses."""
        return {
            "id": self.id,
            "camera_id": self.camera_id,
            "camera_name": self.camera.name if self.camera else None,
            "timestamp": self.timestamp.isoformat() if self.timestamp else None,
            "rule_type": self.rule_type,
            "object_type": self.object_type,
            "confidence": self.confidence,
            "bounding_boxes": self.boxes,
            "zone_name": self.zone_name,
            "snapshot_path": self.snapshot_path,
            "object_id": self.object_id,
            "duration": self.duration,
            "metadata": self.extra_data,
        }

