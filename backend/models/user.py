# User and Site models for RBAC and multi-site support

from sqlalchemy import Column, Integer, String, Boolean, DateTime, Text, ForeignKey, Table
from sqlalchemy.orm import relationship
from datetime import datetime
import json
import hashlib
import secrets

from ..database import Base


# Association table for user-site access
user_sites = Table(
    'user_sites',
    Base.metadata,
    Column('user_id', Integer, ForeignKey('users.id'), primary_key=True),
    Column('site_id', Integer, ForeignKey('sites.id'), primary_key=True)
)


class Site(Base):
    """Site entity for multi-site grouping."""
    
    __tablename__ = "sites"
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    code = Column(String(50), unique=True, nullable=False)  # e.g., "dubai-site-a"
    
    # Location hierarchy
    region = Column(String(100), nullable=True)  # e.g., "Middle East"
    city = Column(String(100), nullable=True)    # e.g., "Dubai"
    building = Column(String(100), nullable=True) # e.g., "Tower A"
    floor = Column(String(50), nullable=True)    # e.g., "Floor 3"
    
    # Tags for flexible categorization
    tags = Column(Text, default="[]")  # JSON array
    
    # Configuration
    timezone = Column(String(50), default="UTC")
    enabled = Column(Boolean, default=True)
    
    # Metadata
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    cameras = relationship("Camera", backref="site", foreign_keys="Camera.site_id")
    users = relationship("User", secondary=user_sites, back_populates="sites")
    
    @property
    def tags_list(self):
        try:
            return json.loads(self.tags) if self.tags else []
        except:
            return []
    
    @tags_list.setter
    def tags_list(self, value):
        self.tags = json.dumps(value)
    
    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "code": self.code,
            "region": self.region,
            "city": self.city,
            "building": self.building,
            "floor": self.floor,
            "tags": self.tags_list,
            "timezone": self.timezone,
            "enabled": self.enabled,
            "camera_count": len(self.cameras) if self.cameras else 0,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class User(Base):
    """User entity for authentication and authorization."""
    
    __tablename__ = "users"
    
    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), unique=True, nullable=False, index=True)
    email = Column(String(255), unique=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    
    # Profile
    full_name = Column(String(100), nullable=True)
    
    # Role-based access control
    role = Column(String(20), default="viewer")  # admin, operator, viewer
    
    # API access
    api_key = Column(String(64), unique=True, nullable=True, index=True)
    
    # Status
    is_active = Column(Boolean, default=True)
    last_login = Column(DateTime, nullable=True)
    
    # Metadata
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    sites = relationship("Site", secondary=user_sites, back_populates="users")
    
    @staticmethod
    def hash_password(password: str) -> str:
        """Hash a password with salt."""
        salt = secrets.token_hex(16)
        hash_obj = hashlib.pbkdf2_hmac('sha256', password.encode(), salt.encode(), 100000)
        return f"{salt}${hash_obj.hex()}"
    
    def verify_password(self, password: str) -> bool:
        """Verify a password against the hash."""
        try:
            salt, hash_value = self.password_hash.split('$')
            hash_obj = hashlib.pbkdf2_hmac('sha256', password.encode(), salt.encode(), 100000)
            return hash_obj.hex() == hash_value
        except:
            return False
    
    @staticmethod
    def generate_api_key() -> str:
        """Generate a new API key."""
        return secrets.token_hex(32)
    
    def can_access_camera(self, camera) -> bool:
        """Check if user can access a camera."""
        if self.role == "admin":
            return True
        
        # Check site access
        if camera.site_id:
            return any(site.id == camera.site_id for site in self.sites)
        
        return True  # Cameras without site are accessible
    
    def can_manage(self) -> bool:
        """Check if user can manage resources."""
        return self.role in ["admin", "operator"]
    
    def can_admin(self) -> bool:
        """Check if user is admin."""
        return self.role == "admin"
    
    def to_dict(self, include_key: bool = False):
        result = {
            "id": self.id,
            "username": self.username,
            "email": self.email,
            "full_name": self.full_name,
            "role": self.role,
            "is_active": self.is_active,
            "last_login": self.last_login.isoformat() if self.last_login else None,
            "sites": [s.code for s in self.sites],
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
        if include_key and self.api_key:
            result["api_key"] = self.api_key
        return result


class AuditLog(Base):
    """Audit log for tracking user actions."""
    
    __tablename__ = "audit_logs"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    
    # Action details
    action = Column(String(50), nullable=False)  # create, update, delete, view, login
    resource_type = Column(String(50), nullable=False)  # camera, event, zone, user
    resource_id = Column(Integer, nullable=True)
    
    # Details
    details = Column(Text, nullable=True)  # JSON with extra info
    ip_address = Column(String(50), nullable=True)
    user_agent = Column(String(255), nullable=True)
    
    # Timestamp
    timestamp = Column(DateTime, default=datetime.utcnow, index=True)
    
    # Relationships
    user = relationship("User", backref="audit_logs")
    
    def to_dict(self):
        return {
            "id": self.id,
            "user_id": self.user_id,
            "username": self.user.username if self.user else None,
            "action": self.action,
            "resource_type": self.resource_type,
            "resource_id": self.resource_id,
            "details": json.loads(self.details) if self.details else None,
            "ip_address": self.ip_address,
            "timestamp": self.timestamp.isoformat(),
        }
