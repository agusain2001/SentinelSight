# Zone model - represents a detection zone on a camera

from sqlalchemy import Column, Integer, String, Float, Text, ForeignKey, Boolean
from sqlalchemy.orm import relationship
import json

from ..database import Base


class Zone(Base):
    """Zone entity representing a detection area on a camera view."""
    
    __tablename__ = "zones"
    
    id = Column(Integer, primary_key=True, index=True)
    camera_id = Column(Integer, ForeignKey("cameras.id"), nullable=False)
    
    # Zone definition
    name = Column(String(100), nullable=False)
    zone_type = Column(String(20), default="polygon")  # polygon, rectangle
    coordinates = Column(Text, nullable=False)  # JSON array of points
    
    # Rule configuration
    rule_type = Column(String(50), nullable=False)  # intrusion, loitering
    rule_params = Column(Text, default="{}")  # JSON for rule-specific params
    
    # Visual settings
    color = Column(String(20), default="#ff0000")
    opacity = Column(Float, default=0.3)
    
    # Status
    enabled = Column(Boolean, default=True)
    
    # Relationships
    camera = relationship("Camera", back_populates="zones")
    
    @property
    def coords(self):
        """Parse coordinates from JSON."""
        try:
            return json.loads(self.coordinates) if self.coordinates else []
        except:
            return []
    
    @coords.setter
    def coords(self, value):
        """Serialize coordinates to JSON."""
        self.coordinates = json.dumps(value)
    
    @property
    def params(self):
        """Parse rule params from JSON."""
        try:
            return json.loads(self.rule_params) if self.rule_params else {}
        except:
            return {}
    
    @params.setter
    def params(self, value):
        """Serialize rule params to JSON."""
        self.rule_params = json.dumps(value)
    
    def to_dict(self):
        """Convert to dictionary for API responses."""
        return {
            "id": self.id,
            "camera_id": self.camera_id,
            "name": self.name,
            "zone_type": self.zone_type,
            "coordinates": self.coords,
            "rule_type": self.rule_type,
            "rule_params": self.params,
            "color": self.color,
            "opacity": self.opacity,
            "enabled": self.enabled,
        }
