# Authentication and authorization middleware

from fastapi import Depends, HTTPException, Security, Request
from fastapi.security import APIKeyHeader, HTTPBasic, HTTPBasicCredentials
from sqlalchemy.orm import Session
from typing import Optional
import logging
from datetime import datetime

from ..database import get_db
from ..models.user import User, AuditLog

logger = logging.getLogger(__name__)

# Security schemes
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)
http_basic = HTTPBasic(auto_error=False)


async def get_current_user(
    request: Request,
    api_key: Optional[str] = Security(api_key_header),
    credentials: Optional[HTTPBasicCredentials] = Security(http_basic),
    db: Session = Depends(get_db)
) -> Optional[User]:
    """
    Get current authenticated user from API key or Basic auth.
    Returns None if no auth provided (for public endpoints).
    """
    user = None
    
    # Try API key first
    if api_key:
        user = db.query(User).filter(
            User.api_key == api_key,
            User.is_active == True
        ).first()
    
    # Try Basic auth
    elif credentials:
        user = db.query(User).filter(
            User.username == credentials.username,
            User.is_active == True
        ).first()
        
        if user and not user.verify_password(credentials.password):
            user = None
    
    # Update last login
    if user:
        user.last_login = datetime.utcnow()
        db.commit()
    
    return user


async def require_auth(
    request: Request,
    user: Optional[User] = Depends(get_current_user)
) -> User:
    """Require authentication - raises 401 if not authenticated."""
    if not user:
        raise HTTPException(
            status_code=401,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Basic, ApiKey"}
        )
    return user


async def require_operator(
    user: User = Depends(require_auth)
) -> User:
    """Require operator or admin role."""
    if not user.can_manage():
        raise HTTPException(
            status_code=403,
            detail="Operator or admin access required"
        )
    return user


async def require_admin(
    user: User = Depends(require_auth)
) -> User:
    """Require admin role."""
    if not user.can_admin():
        raise HTTPException(
            status_code=403,
            detail="Admin access required"
        )
    return user


def log_audit(
    db: Session,
    user: Optional[User],
    action: str,
    resource_type: str,
    resource_id: int = None,
    details: dict = None,
    request: Request = None
):
    """Log an audit entry."""
    import json
    
    audit = AuditLog(
        user_id=user.id if user else None,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        details=json.dumps(details) if details else None,
        ip_address=request.client.host if request else None,
        user_agent=request.headers.get("user-agent") if request else None
    )
    
    db.add(audit)
    db.commit()
    
    logger.info(
        f"Audit: {action} {resource_type} {resource_id or ''} "
        f"by {user.username if user else 'anonymous'}"
    )


class PermissionChecker:
    """Check permissions for resource access."""
    
    def __init__(self, db: Session, user: User):
        self.db = db
        self.user = user
    
    def can_access_camera(self, camera_id: int) -> bool:
        """Check if user can access a camera."""
        if self.user.can_admin():
            return True
        
        from ..models.camera import Camera
        camera = self.db.query(Camera).filter(Camera.id == camera_id).first()
        if not camera:
            return False
        
        return self.user.can_access_camera(camera)
    
    def can_access_site(self, site_id: int) -> bool:
        """Check if user can access a site."""
        if self.user.can_admin():
            return True
        
        return any(site.id == site_id for site in self.user.sites)
    
    def filter_cameras(self, query):
        """Filter camera query based on user access."""
        if self.user.can_admin():
            return query
        
        from ..models.camera import Camera
        accessible_site_ids = [s.id for s in self.user.sites]
        
        # Include cameras in accessible sites or without site
        return query.filter(
            (Camera.site_id.in_(accessible_site_ids)) | (Camera.site_id == None)
        )
