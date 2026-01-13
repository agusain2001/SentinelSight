# Camera API routes

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session
from typing import Optional
import json

from ..database import get_db
from ..models.camera import Camera
from ..models.zone import Zone
from ..schemas import (
    CameraCreate, CameraUpdate, CameraResponse, 
    CameraListResponse, ZoneCreate, ZoneResponse
)

router = APIRouter(prefix="/cameras", tags=["cameras"])


@router.get("", response_model=CameraListResponse)
def list_cameras(
    status: Optional[str] = None,
    enabled: Optional[bool] = None,
    db: Session = Depends(get_db)
):
    """List all cameras with optional filters."""
    query = db.query(Camera)
    
    if status:
        query = query.filter(Camera.status == status)
    if enabled is not None:
        query = query.filter(Camera.enabled == enabled)
    
    cameras = query.all()
    return CameraListResponse(
        cameras=[_camera_to_response(c) for c in cameras],
        total=len(cameras)
    )


@router.post("", response_model=CameraResponse, status_code=201)
def create_camera(camera_data: CameraCreate, db: Session = Depends(get_db)):
    """Add a new RTSP camera stream."""
    # Create camera
    camera = Camera(
        name=camera_data.name,
        location=camera_data.location,
        rtsp_url=camera_data.rtsp_url,
        enabled=camera_data.enabled,
        max_fps=camera_data.max_fps,
        status="offline"
    )
    db.add(camera)
    db.flush()  # Get the ID
    
    # Create zones if provided
    for zone_data in camera_data.zones or []:
        zone = Zone(
            camera_id=camera.id,
            name=zone_data.name,
            zone_type=zone_data.zone_type,
            coordinates=json.dumps(zone_data.coordinates),
            rule_type=zone_data.rule_type,
            rule_params=json.dumps(zone_data.rule_params),
            color=zone_data.color,
            opacity=zone_data.opacity,
            enabled=zone_data.enabled
        )
        db.add(zone)
    
    db.commit()
    db.refresh(camera)
    
    # Notify ingestion service to start stream (if running)
    from ..services.pipeline import pipeline_manager
    if pipeline_manager:
        pipeline_manager.add_camera(camera.id)
    
    return _camera_to_response(camera)


@router.get("/{camera_id}", response_model=CameraResponse)
def get_camera(camera_id: int, db: Session = Depends(get_db)):
    """Get camera details by ID."""
    camera = db.query(Camera).filter(Camera.id == camera_id).first()
    if not camera:
        raise HTTPException(status_code=404, detail="Camera not found")
    return _camera_to_response(camera)


@router.put("/{camera_id}", response_model=CameraResponse)
def update_camera(
    camera_id: int, 
    camera_data: CameraUpdate, 
    db: Session = Depends(get_db)
):
    """Update camera configuration."""
    camera = db.query(Camera).filter(Camera.id == camera_id).first()
    if not camera:
        raise HTTPException(status_code=404, detail="Camera not found")
    
    update_data = camera_data.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(camera, field, value)
    
    db.commit()
    db.refresh(camera)
    
    # Notify pipeline of config change
    from ..services.pipeline import pipeline_manager
    if pipeline_manager:
        pipeline_manager.update_camera(camera.id)
    
    return _camera_to_response(camera)


@router.delete("/{camera_id}", status_code=204)
def delete_camera(camera_id: int, db: Session = Depends(get_db)):
    """Remove a camera."""
    camera = db.query(Camera).filter(Camera.id == camera_id).first()
    if not camera:
        raise HTTPException(status_code=404, detail="Camera not found")
    
    # Stop stream first
    from ..services.pipeline import pipeline_manager
    if pipeline_manager:
        pipeline_manager.remove_camera(camera.id)
    
    db.delete(camera)
    db.commit()
    return Response(status_code=204)


@router.get("/{camera_id}/frame")
def get_camera_frame(camera_id: int, db: Session = Depends(get_db)):
    """Get the latest frame from a camera as JPEG."""
    camera = db.query(Camera).filter(Camera.id == camera_id).first()
    if not camera:
        raise HTTPException(status_code=404, detail="Camera not found")
    
    from ..services.pipeline import pipeline_manager
    if not pipeline_manager:
        raise HTTPException(status_code=503, detail="Pipeline not running")
    
    frame = pipeline_manager.get_latest_frame(camera.id)
    if frame is None:
        raise HTTPException(status_code=404, detail="No frame available")
    
    import cv2
    _, jpeg = cv2.imencode('.jpg', frame)
    return Response(content=jpeg.tobytes(), media_type="image/jpeg")


@router.get("/{camera_id}/zones", response_model=list[ZoneResponse])
def get_camera_zones(camera_id: int, db: Session = Depends(get_db)):
    """Get all zones for a camera."""
    camera = db.query(Camera).filter(Camera.id == camera_id).first()
    if not camera:
        raise HTTPException(status_code=404, detail="Camera not found")
    
    return [_zone_to_response(z) for z in camera.zones]


@router.post("/{camera_id}/zones", response_model=ZoneResponse, status_code=201)
def create_zone(camera_id: int, zone_data: ZoneCreate, db: Session = Depends(get_db)):
    """Add a new zone to a camera."""
    camera = db.query(Camera).filter(Camera.id == camera_id).first()
    if not camera:
        raise HTTPException(status_code=404, detail="Camera not found")
    
    zone = Zone(
        camera_id=camera.id,
        name=zone_data.name,
        zone_type=zone_data.zone_type,
        coordinates=json.dumps(zone_data.coordinates),
        rule_type=zone_data.rule_type,
        rule_params=json.dumps(zone_data.rule_params),
        color=zone_data.color,
        opacity=zone_data.opacity,
        enabled=zone_data.enabled
    )
    db.add(zone)
    db.commit()
    db.refresh(zone)
    
    return _zone_to_response(zone)


@router.delete("/{camera_id}/zones/{zone_id}", status_code=204)
def delete_zone(camera_id: int, zone_id: int, db: Session = Depends(get_db)):
    """Remove a zone from a camera."""
    zone = db.query(Zone).filter(
        Zone.id == zone_id, 
        Zone.camera_id == camera_id
    ).first()
    if not zone:
        raise HTTPException(status_code=404, detail="Zone not found")
    
    db.delete(zone)
    db.commit()
    return Response(status_code=204)


def _camera_to_response(camera: Camera) -> CameraResponse:
    """Convert Camera model to response schema."""
    return CameraResponse(
        id=camera.id,
        name=camera.name,
        location=camera.location,
        rtsp_url=camera.rtsp_url,
        status=camera.status,
        fps=camera.fps or 0.0,
        last_frame_time=camera.last_frame_time,
        error_message=camera.error_message,
        enabled=camera.enabled,
        max_fps=camera.max_fps,
        zones=[_zone_to_response(z) for z in camera.zones],
        created_at=camera.created_at,
        updated_at=camera.updated_at
    )


def _zone_to_response(zone: Zone) -> ZoneResponse:
    """Convert Zone model to response schema."""
    return ZoneResponse(
        id=zone.id,
        camera_id=zone.camera_id,
        name=zone.name,
        zone_type=zone.zone_type,
        coordinates=zone.coords,
        rule_type=zone.rule_type,
        rule_params=zone.params,
        color=zone.color,
        opacity=zone.opacity,
        enabled=zone.enabled
    )
