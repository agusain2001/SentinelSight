# Analytics API routes - Heatmaps, Webhooks, Clips

from fastapi import APIRouter, Depends, HTTPException, Response, Query
from sqlalchemy.orm import Session
from typing import Optional, List
from pydantic import BaseModel, Field
import cv2

from ..database import get_db
from ..models.camera import Camera
from ..middleware.auth import require_auth, require_operator
from ..models.user import User

router = APIRouter(prefix="/analytics", tags=["analytics"])


# ============== Heatmap Endpoints ==============

@router.get("/heatmaps/{camera_id}")
def get_heatmap_image(camera_id: int, db: Session = Depends(get_db)):
    """Get heatmap image for a camera."""
    camera = db.query(Camera).filter(Camera.id == camera_id).first()
    if not camera:
        raise HTTPException(status_code=404, detail="Camera not found")
    
    from ..services.heatmap import get_heatmap_analytics
    analytics = get_heatmap_analytics()
    
    heatmap_img = analytics.get_heatmap_image(camera_id)
    if heatmap_img is None:
        raise HTTPException(status_code=404, detail="No heatmap data available")
    
    _, jpeg = cv2.imencode('.jpg', heatmap_img)
    return Response(content=jpeg.tobytes(), media_type="image/jpeg")


@router.get("/heatmaps/{camera_id}/stats")
def get_heatmap_stats(camera_id: int, db: Session = Depends(get_db)):
    """Get heatmap statistics for a camera."""
    camera = db.query(Camera).filter(Camera.id == camera_id).first()
    if not camera:
        raise HTTPException(status_code=404, detail="Camera not found")
    
    from ..services.heatmap import get_heatmap_analytics
    analytics = get_heatmap_analytics()
    
    return analytics.get_stats(camera_id)


@router.get("/heatmaps/{camera_id}/trends")
def get_heatmap_trends(
    camera_id: int, 
    hours: int = Query(24, ge=1, le=168),
    db: Session = Depends(get_db)
):
    """Get hourly activity trends for a camera."""
    camera = db.query(Camera).filter(Camera.id == camera_id).first()
    if not camera:
        raise HTTPException(status_code=404, detail="Camera not found")
    
    from ..services.heatmap import get_heatmap_analytics
    analytics = get_heatmap_analytics()
    
    return analytics.get_trend_data(camera_id, hours)


@router.post("/heatmaps/{camera_id}/reset")
def reset_heatmap(
    camera_id: int,
    current_user: User = Depends(require_operator),
    db: Session = Depends(get_db)
):
    """Reset heatmap for a camera."""
    camera = db.query(Camera).filter(Camera.id == camera_id).first()
    if not camera:
        raise HTTPException(status_code=404, detail="Camera not found")
    
    from ..services.heatmap import get_heatmap_analytics
    analytics = get_heatmap_analytics()
    analytics.reset_heatmap(camera_id)
    
    return {"message": "Heatmap reset successfully"}


@router.post("/heatmaps/{camera_id}/save")
def save_heatmap(
    camera_id: int,
    current_user: User = Depends(require_operator),
    db: Session = Depends(get_db)
):
    """Save heatmap image to disk."""
    camera = db.query(Camera).filter(Camera.id == camera_id).first()
    if not camera:
        raise HTTPException(status_code=404, detail="Camera not found")
    
    from ..services.heatmap import get_heatmap_analytics
    analytics = get_heatmap_analytics()
    
    filepath = analytics.save_heatmap(camera_id)
    if not filepath:
        raise HTTPException(status_code=404, detail="No heatmap data to save")
    
    return {"filepath": filepath}


# ============== Webhook Endpoints ==============

class WebhookCreate(BaseModel):
    id: str = Field(..., min_length=1)
    url: str = Field(..., min_length=1)
    events: List[str] = ["*"]
    headers: dict = {}


class WebhookResponse(BaseModel):
    id: str
    url: str
    events: List[str]
    enabled: bool


@router.get("/webhooks")
def list_webhooks(current_user: User = Depends(require_operator)):
    """List all configured webhooks."""
    from ..services.publisher import get_event_publisher
    publisher = get_event_publisher()
    
    return {
        "webhooks": [
            WebhookResponse(
                id=w.id,
                url=w.url,
                events=w.events,
                enabled=w.enabled
            ) for w in publisher.webhooks.values()
        ],
        "stats": publisher.get_stats()
    }


@router.post("/webhooks", status_code=201)
def add_webhook(
    webhook: WebhookCreate,
    current_user: User = Depends(require_operator)
):
    """Add a new webhook endpoint."""
    from ..services.publisher import get_event_publisher, WebhookConfig
    publisher = get_event_publisher()
    
    config = WebhookConfig(
        id=webhook.id,
        url=webhook.url,
        events=webhook.events,
        headers=webhook.headers
    )
    
    publisher.add_webhook(config)
    
    return {"message": f"Webhook {webhook.id} added successfully"}


@router.delete("/webhooks/{webhook_id}")
def remove_webhook(
    webhook_id: str,
    current_user: User = Depends(require_operator)
):
    """Remove a webhook endpoint."""
    from ..services.publisher import get_event_publisher
    publisher = get_event_publisher()
    
    if webhook_id not in publisher.webhooks:
        raise HTTPException(status_code=404, detail="Webhook not found")
    
    publisher.remove_webhook(webhook_id)
    
    return {"message": f"Webhook {webhook_id} removed"}


# ============== MQTT Endpoints ==============

class MQTTConfig(BaseModel):
    broker: str = "localhost"
    port: int = 1883
    username: Optional[str] = None
    password: Optional[str] = None
    topic_prefix: str = "sentinelsight"
    enabled: bool = True


@router.get("/mqtt/status")
def get_mqtt_status(current_user: User = Depends(require_operator)):
    """Get MQTT connection status."""
    from ..services.publisher import get_event_publisher
    publisher = get_event_publisher()
    
    return {
        "configured": publisher.mqtt_config is not None,
        "enabled": publisher.mqtt_config.enabled if publisher.mqtt_config else False,
        "connected": publisher.mqtt_client is not None and 
                     hasattr(publisher.mqtt_client, 'is_connected') and 
                     publisher.mqtt_client.is_connected() if publisher.mqtt_client else False,
        "broker": publisher.mqtt_config.broker if publisher.mqtt_config else None,
        "topic_prefix": publisher.mqtt_config.topic_prefix if publisher.mqtt_config else None
    }


@router.post("/mqtt/configure")
def configure_mqtt(
    config: MQTTConfig,
    current_user: User = Depends(require_operator)
):
    """Configure MQTT connection."""
    from ..services.publisher import get_event_publisher, MQTTConfig as MQTTConfigDataclass
    publisher = get_event_publisher()
    
    mqtt_config = MQTTConfigDataclass(
        broker=config.broker,
        port=config.port,
        username=config.username,
        password=config.password,
        topic_prefix=config.topic_prefix,
        enabled=config.enabled
    )
    
    publisher.configure_mqtt(mqtt_config)
    
    return {"message": "MQTT configured successfully"}


# ============== Clip Endpoints ==============

@router.get("/clips")
def list_clips():
    """List all recorded clips."""
    from ..services.clip_recorder import get_clip_recorder
    recorder = get_clip_recorder()
    
    return {"clips": recorder.list_clips()}


@router.get("/clips/{event_id}")
def get_event_clip(event_id: int, db: Session = Depends(get_db)):
    """Get clip for an event."""
    from ..services.clip_recorder import get_clip_recorder
    recorder = get_clip_recorder()
    
    clip_path = recorder.get_clip_path(event_id)
    if not clip_path:
        raise HTTPException(status_code=404, detail="No clip found for this event")
    
    import os
    if not os.path.exists(clip_path):
        raise HTTPException(status_code=404, detail="Clip file not found")
    
    with open(clip_path, "rb") as f:
        video_data = f.read()
    
    return Response(content=video_data, media_type="video/mp4")


@router.post("/clips/request")
def request_clip(
    camera_id: int,
    event_id: int,
    pre_seconds: float = 5.0,
    post_seconds: float = 5.0,
    current_user: User = Depends(require_operator),
    db: Session = Depends(get_db)
):
    """Request a clip to be recorded."""
    camera = db.query(Camera).filter(Camera.id == camera_id).first()
    if not camera:
        raise HTTPException(status_code=404, detail="Camera not found")
    
    from ..services.clip_recorder import get_clip_recorder, ClipRequest
    recorder = get_clip_recorder()
    
    request = ClipRequest(
        camera_id=camera_id,
        event_id=event_id,
        pre_seconds=pre_seconds,
        post_seconds=post_seconds
    )
    
    recorder.request_clip(request)
    
    return {"message": "Clip recording requested"}


# ============== Audit Log Endpoints ==============

@router.get("/audit-logs")
def get_audit_logs(
    user_id: Optional[int] = None,
    action: Optional[str] = None,
    resource_type: Optional[str] = None,
    limit: int = Query(100, ge=1, le=1000),
    current_user: User = Depends(require_operator),
    db: Session = Depends(get_db)
):
    """Get audit logs."""
    from ..models.user import AuditLog
    
    query = db.query(AuditLog)
    
    if user_id:
        query = query.filter(AuditLog.user_id == user_id)
    if action:
        query = query.filter(AuditLog.action == action)
    if resource_type:
        query = query.filter(AuditLog.resource_type == resource_type)
    
    logs = query.order_by(AuditLog.timestamp.desc()).limit(limit).all()
    
    return {"logs": [log.to_dict() for log in logs]}
