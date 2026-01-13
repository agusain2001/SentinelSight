# Events API routes

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session
from sqlalchemy import desc
from typing import Optional
from datetime import datetime
import os

from ..database import get_db
from ..models.event import Event
from ..models.camera import Camera
from ..schemas import EventResponse, EventListResponse
from ..config import settings

router = APIRouter(prefix="/events", tags=["events"])


@router.get("", response_model=EventListResponse)
def list_events(
    camera_id: Optional[int] = Query(None, description="Filter by camera ID"),
    rule_type: Optional[str] = Query(None, description="Filter by rule type (intrusion, loitering)"),
    object_type: Optional[str] = Query(None, description="Filter by object type (person, vehicle)"),
    from_time: Optional[datetime] = Query(None, alias="from", description="Start time filter"),
    to_time: Optional[datetime] = Query(None, alias="to", description="End time filter"),
    min_confidence: Optional[float] = Query(None, ge=0, le=1, description="Minimum confidence"),
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(50, ge=1, le=200, description="Items per page"),
    db: Session = Depends(get_db)
):
    """List events with filtering and pagination."""
    query = db.query(Event)
    
    # Apply filters
    if camera_id:
        query = query.filter(Event.camera_id == camera_id)
    if rule_type:
        query = query.filter(Event.rule_type == rule_type)
    if object_type:
        query = query.filter(Event.object_type == object_type)
    if from_time:
        query = query.filter(Event.timestamp >= from_time)
    if to_time:
        query = query.filter(Event.timestamp <= to_time)
    if min_confidence:
        query = query.filter(Event.confidence >= min_confidence)
    
    # Get total count
    total = query.count()
    
    # Apply pagination and ordering
    events = query.order_by(desc(Event.timestamp))\
        .offset((page - 1) * page_size)\
        .limit(page_size)\
        .all()
    
    return EventListResponse(
        events=[_event_to_response(e) for e in events],
        total=total,
        page=page,
        page_size=page_size
    )


@router.get("/{event_id}", response_model=EventResponse)
def get_event(event_id: int, db: Session = Depends(get_db)):
    """Get event details by ID."""
    event = db.query(Event).filter(Event.id == event_id).first()
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")
    return _event_to_response(event)


@router.get("/{event_id}/snapshot")
def get_event_snapshot(event_id: int, db: Session = Depends(get_db)):
    """Get event snapshot image."""
    event = db.query(Event).filter(Event.id == event_id).first()
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")
    
    if not event.snapshot_path:
        raise HTTPException(status_code=404, detail="No snapshot available")
    
    # Construct full path
    snapshot_path = os.path.join(str(settings.SNAPSHOTS_DIR), event.snapshot_path)
    
    if not os.path.exists(snapshot_path):
        raise HTTPException(status_code=404, detail="Snapshot file not found")
    
    with open(snapshot_path, "rb") as f:
        image_data = f.read()
    
    return Response(content=image_data, media_type="image/jpeg")


@router.delete("/{event_id}", status_code=204)
def delete_event(event_id: int, db: Session = Depends(get_db)):
    """Delete an event."""
    event = db.query(Event).filter(Event.id == event_id).first()
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")
    
    # Delete snapshot file if exists
    if event.snapshot_path:
        snapshot_path = os.path.join(str(settings.SNAPSHOTS_DIR), event.snapshot_path)
        if os.path.exists(snapshot_path):
            os.remove(snapshot_path)
    
    db.delete(event)
    db.commit()
    return Response(status_code=204)


@router.get("/stats/summary")
def get_events_summary(
    camera_id: Optional[int] = None,
    hours: int = Query(24, ge=1, le=168, description="Hours to look back"),
    db: Session = Depends(get_db)
):
    """Get event statistics summary."""
    from datetime import timedelta
    
    cutoff = datetime.utcnow() - timedelta(hours=hours)
    query = db.query(Event).filter(Event.timestamp >= cutoff)
    
    if camera_id:
        query = query.filter(Event.camera_id == camera_id)
    
    events = query.all()
    
    # Calculate stats
    stats = {
        "total_events": len(events),
        "by_rule_type": {},
        "by_object_type": {},
        "by_camera": {},
        "hourly_distribution": {}
    }
    
    for event in events:
        # By rule type
        if event.rule_type not in stats["by_rule_type"]:
            stats["by_rule_type"][event.rule_type] = 0
        stats["by_rule_type"][event.rule_type] += 1
        
        # By object type
        if event.object_type not in stats["by_object_type"]:
            stats["by_object_type"][event.object_type] = 0
        stats["by_object_type"][event.object_type] += 1
        
        # By camera
        camera_key = str(event.camera_id)
        if camera_key not in stats["by_camera"]:
            stats["by_camera"][camera_key] = 0
        stats["by_camera"][camera_key] += 1
        
        # Hourly distribution
        hour_key = event.timestamp.strftime("%Y-%m-%d %H:00")
        if hour_key not in stats["hourly_distribution"]:
            stats["hourly_distribution"][hour_key] = 0
        stats["hourly_distribution"][hour_key] += 1
    
    return stats


def _event_to_response(event: Event) -> EventResponse:
    """Convert Event model to response schema."""
    return EventResponse(
        id=event.id,
        camera_id=event.camera_id,
        camera_name=event.camera.name if event.camera else None,
        timestamp=event.timestamp,
        rule_type=event.rule_type,
        object_type=event.object_type,
        confidence=event.confidence,
        bounding_boxes=event.boxes,
        zone_name=event.zone_name,
        snapshot_path=f"/events/{event.id}/snapshot" if event.snapshot_path else None,
        object_id=event.object_id,
        duration=event.duration,
        metadata=event.metadata
    )
