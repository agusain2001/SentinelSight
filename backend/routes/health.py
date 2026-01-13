# Health and metrics API routes

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import text
from datetime import datetime, timedelta
import time

from ..database import get_db
from ..models.camera import Camera
from ..models.event import Event
from ..schemas import HealthResponse, SystemMetrics, CameraMetrics
from ..config import settings

router = APIRouter(tags=["health"])

# Track application start time
START_TIME = time.time()


@router.get("/health", response_model=HealthResponse)
def health_check(db: Session = Depends(get_db)):
    """System health check endpoint."""
    # Check database
    try:
        db.execute(text("SELECT 1"))
        db_status = "connected"
    except Exception as e:
        db_status = f"error: {str(e)}"
    
    # Check inference engine
    try:
        from ..services.detector import detector
        inference_status = "loaded" if detector and detector.model else "not loaded"
    except:
        inference_status = "not initialized"
    
    # Get camera stats
    cameras = db.query(Camera).all()
    cameras_online = sum(1 for c in cameras if c.status == "online")
    
    # Determine overall status
    if db_status != "connected":
        status = "unhealthy"
    elif cameras_online < len(cameras) // 2:
        status = "degraded"
    else:
        status = "healthy"
    
    return HealthResponse(
        status=status,
        version=settings.APP_VERSION,
        database=db_status,
        inference_engine=inference_status,
        cameras_online=cameras_online,
        cameras_total=len(cameras)
    )


@router.get("/metrics", response_model=SystemMetrics)
def get_metrics(db: Session = Depends(get_db)):
    """Get system performance metrics."""
    # Calculate uptime
    uptime = time.time() - START_TIME
    
    # Get cameras
    cameras = db.query(Camera).all()
    cameras_online = sum(1 for c in cameras if c.status == "online")
    
    # Get events stats
    total_events = db.query(Event).count()
    last_hour = datetime.utcnow() - timedelta(hours=1)
    events_last_hour = db.query(Event).filter(Event.timestamp >= last_hour).count()
    
    # Get pipeline metrics
    try:
        from ..services.pipeline import pipeline_manager
        if pipeline_manager:
            pipeline_metrics = pipeline_manager.get_metrics()
        else:
            pipeline_metrics = {
                "avg_inference_time_ms": 0.0,
                "queue_sizes": {}
            }
    except:
        pipeline_metrics = {
            "avg_inference_time_ms": 0.0,
            "queue_sizes": {}
        }
    
    # Build camera metrics
    camera_metrics = []
    for camera in cameras:
        # Get event counts for this camera
        cam_events = db.query(Event).filter(Event.camera_id == camera.id)
        last_event = cam_events.order_by(Event.timestamp.desc()).first()
        
        camera_metrics.append(CameraMetrics(
            camera_id=camera.id,
            camera_name=camera.name,
            status=camera.status,
            fps=camera.fps or 0.0,
            frames_processed=0,  # Would need to track this
            detections_count=0,  # Would need to track this
            events_count=cam_events.count(),
            last_detection_time=last_event.timestamp if last_event else None
        ))
    
    return SystemMetrics(
        uptime_seconds=uptime,
        cameras_online=cameras_online,
        cameras_total=len(cameras),
        total_events=total_events,
        events_last_hour=events_last_hour,
        avg_inference_time_ms=pipeline_metrics.get("avg_inference_time_ms", 0.0),
        queue_sizes=pipeline_metrics.get("queue_sizes", {}),
        camera_metrics=camera_metrics
    )
