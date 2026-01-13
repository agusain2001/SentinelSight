# Pydantic schemas for API request/response validation

from pydantic import BaseModel, Field
from typing import Optional, List, Any
from datetime import datetime


# ============== Camera Schemas ==============

class ZoneBase(BaseModel):
    """Base zone schema."""
    name: str = Field(..., min_length=1, max_length=100)
    zone_type: str = Field(default="polygon")  # polygon, rectangle
    coordinates: List[List[float]] = Field(...)  # [[x1,y1], [x2,y2], ...]
    rule_type: str = Field(...)  # intrusion, loitering
    rule_params: dict = Field(default_factory=dict)
    color: str = Field(default="#ff0000")
    opacity: float = Field(default=0.3, ge=0, le=1)
    enabled: bool = Field(default=True)


class ZoneCreate(ZoneBase):
    """Schema for creating a zone."""
    pass


class ZoneResponse(ZoneBase):
    """Schema for zone response."""
    id: int
    camera_id: int
    
    class Config:
        from_attributes = True


class CameraBase(BaseModel):
    """Base camera schema."""
    name: str = Field(..., min_length=1, max_length=100)
    location: Optional[str] = Field(None, max_length=255)
    rtsp_url: str = Field(..., min_length=1)
    enabled: bool = Field(default=True)
    max_fps: int = Field(default=10, ge=1, le=30)


class CameraCreate(CameraBase):
    """Schema for creating a camera."""
    zones: Optional[List[ZoneCreate]] = Field(default_factory=list)


class CameraUpdate(BaseModel):
    """Schema for updating a camera."""
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    location: Optional[str] = Field(None, max_length=255)
    rtsp_url: Optional[str] = Field(None, min_length=1)
    enabled: Optional[bool] = None
    max_fps: Optional[int] = Field(None, ge=1, le=30)


class CameraResponse(CameraBase):
    """Schema for camera response."""
    id: int
    status: str
    fps: float
    last_frame_time: Optional[datetime]
    error_message: Optional[str]
    zones: List[ZoneResponse] = []
    created_at: Optional[datetime]
    updated_at: Optional[datetime]
    
    class Config:
        from_attributes = True


class CameraListResponse(BaseModel):
    """Schema for camera list response."""
    cameras: List[CameraResponse]
    total: int


# ============== Event Schemas ==============

class BoundingBox(BaseModel):
    """Bounding box schema."""
    x: float
    y: float
    width: float
    height: float
    confidence: float = Field(ge=0, le=1)


class EventBase(BaseModel):
    """Base event schema."""
    camera_id: int
    rule_type: str
    object_type: str
    confidence: float = Field(ge=0, le=1)
    bounding_boxes: List[BoundingBox] = []
    zone_name: Optional[str] = None
    object_id: Optional[str] = None
    duration: Optional[float] = None
    metadata: dict = Field(default_factory=dict)


class EventCreate(EventBase):
    """Schema for creating an event."""
    snapshot_path: Optional[str] = None


class EventResponse(EventBase):
    """Schema for event response."""
    id: int
    timestamp: datetime
    camera_name: Optional[str] = None
    snapshot_path: Optional[str] = None
    
    class Config:
        from_attributes = True


class EventListResponse(BaseModel):
    """Schema for event list response."""
    events: List[EventResponse]
    total: int
    page: int
    page_size: int


class EventFilter(BaseModel):
    """Schema for event filtering."""
    camera_id: Optional[int] = None
    rule_type: Optional[str] = None
    object_type: Optional[str] = None
    from_time: Optional[datetime] = None
    to_time: Optional[datetime] = None
    min_confidence: Optional[float] = Field(None, ge=0, le=1)


# ============== Metrics Schemas ==============

class CameraMetrics(BaseModel):
    """Metrics for a single camera."""
    camera_id: int
    camera_name: str
    status: str
    fps: float
    frames_processed: int
    detections_count: int
    events_count: int
    last_detection_time: Optional[datetime]


class SystemMetrics(BaseModel):
    """System-wide metrics."""
    uptime_seconds: float
    cameras_online: int
    cameras_total: int
    total_events: int
    events_last_hour: int
    avg_inference_time_ms: float
    queue_sizes: dict
    camera_metrics: List[CameraMetrics]


class HealthResponse(BaseModel):
    """Health check response."""
    status: str  # healthy, degraded, unhealthy
    version: str
    database: str
    inference_engine: str
    cameras_online: int
    cameras_total: int
