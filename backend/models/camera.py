# Camera model - represents a video source

from sqlalchemy import Column, Integer, String, Float, DateTime, Boolean, Text, ForeignKey
from sqlalchemy.orm import relationship
from datetime import datetime
import json

from ..database import Base


class Camera(Base):
    """Camera entity representing an RTSP video source."""
    
    __tablename__ = "cameras"
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    location = Column(String(255), nullable=True)
    rtsp_url = Column(String(500), nullable=False)
    
    # Site association for multi-site support
    site_id = Column(Integer, ForeignKey("sites.id"), nullable=True)
    
    # Status tracking
    status = Column(String(20), default="offline")  # online, offline, error
    fps = Column(Float, default=0.0)
    last_frame_time = Column(DateTime, nullable=True)
    error_message = Column(Text, nullable=True)
    
    # Configuration
    enabled = Column(Boolean, default=True)
    max_fps = Column(Integer, default=10)
    
    # Zones stored as JSON
    zones_json = Column(Text, default="[]")
    
    # Metadata
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    events = relationship("Event", back_populates="camera", cascade="all, delete-orphan")
    zones = relationship("Zone", back_populates="camera", cascade="all, delete-orphan")
    
    @property
    def zones_list(self):
        """Parse zones from JSON."""
        try:
            return json.loads(self.zones_json) if self.zones_json else []
        except:
            return []
    
    @zones_list.setter
    def zones_list(self, value):
        """Serialize zones to JSON."""
        self.zones_json = json.dumps(value)
    
    def to_dict(self):
        """Convert to dictionary for API responses."""
        return {
            "id": self.id,
            "name": self.name,
            "location": self.location,
            "rtsp_url": self.rtsp_url,
            "site_id": self.site_id,
            "status": self.status,
            "fps": self.fps,
            "last_frame_time": self.last_frame_time.isoformat() if self.last_frame_time else None,
            "error_message": self.error_message,
            "enabled": self.enabled,
            "max_fps": self.max_fps,
            "zones": self.zones_list,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
