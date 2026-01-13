# Site management API routes

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from typing import Optional, List
from pydantic import BaseModel, Field

from ..database import get_db
from ..models.user import Site, User
from ..models.camera import Camera
from ..middleware.auth import require_auth, require_admin, require_operator, log_audit

router = APIRouter(prefix="/sites", tags=["sites"])


# ============== Schemas ==============

class SiteCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    code: str = Field(..., min_length=1, max_length=50)
    region: Optional[str] = None
    city: Optional[str] = None
    building: Optional[str] = None
    floor: Optional[str] = None
    tags: List[str] = []
    timezone: str = "UTC"


class SiteUpdate(BaseModel):
    name: Optional[str] = None
    region: Optional[str] = None
    city: Optional[str] = None
    building: Optional[str] = None
    floor: Optional[str] = None
    tags: Optional[List[str]] = None
    timezone: Optional[str] = None
    enabled: Optional[bool] = None


class SiteResponse(BaseModel):
    id: int
    name: str
    code: str
    region: Optional[str]
    city: Optional[str]
    building: Optional[str]
    floor: Optional[str]
    tags: List[str]
    timezone: str
    enabled: bool
    camera_count: int


class SiteListResponse(BaseModel):
    sites: List[SiteResponse]
    total: int


# ============== Endpoints ==============

@router.get("", response_model=SiteListResponse)
def list_sites(
    region: Optional[str] = None,
    city: Optional[str] = None,
    current_user: User = Depends(require_auth),
    db: Session = Depends(get_db)
):
    """List all sites."""
    query = db.query(Site)
    
    # Filter by user access if not admin
    if not current_user.can_admin():
        accessible_ids = [s.id for s in current_user.sites]
        query = query.filter(Site.id.in_(accessible_ids))
    
    if region:
        query = query.filter(Site.region == region)
    if city:
        query = query.filter(Site.city == city)
    
    sites = query.all()
    
    return SiteListResponse(
        sites=[SiteResponse(**s.to_dict()) for s in sites],
        total=len(sites)
    )


@router.post("", response_model=SiteResponse, status_code=201)
def create_site(
    site_data: SiteCreate,
    request: Request,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    """Create a new site (admin only)."""
    # Check code uniqueness
    existing = db.query(Site).filter(Site.code == site_data.code).first()
    if existing:
        raise HTTPException(status_code=400, detail="Site code already exists")
    
    import json
    site = Site(
        name=site_data.name,
        code=site_data.code,
        region=site_data.region,
        city=site_data.city,
        building=site_data.building,
        floor=site_data.floor,
        tags=json.dumps(site_data.tags),
        timezone=site_data.timezone
    )
    
    db.add(site)
    db.commit()
    db.refresh(site)
    
    log_audit(db, current_user, "create", "site", site.id, request=request)
    
    return SiteResponse(**site.to_dict())


@router.get("/{site_id}", response_model=SiteResponse)
def get_site(
    site_id: int,
    current_user: User = Depends(require_auth),
    db: Session = Depends(get_db)
):
    """Get site by ID."""
    site = db.query(Site).filter(Site.id == site_id).first()
    if not site:
        raise HTTPException(status_code=404, detail="Site not found")
    
    # Check access
    if not current_user.can_admin():
        if site.id not in [s.id for s in current_user.sites]:
            raise HTTPException(status_code=403, detail="Access denied")
    
    return SiteResponse(**site.to_dict())


@router.put("/{site_id}", response_model=SiteResponse)
def update_site(
    site_id: int,
    site_data: SiteUpdate,
    request: Request,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    """Update site (admin only)."""
    site = db.query(Site).filter(Site.id == site_id).first()
    if not site:
        raise HTTPException(status_code=404, detail="Site not found")
    
    import json
    update_data = site_data.model_dump(exclude_unset=True)
    
    for field, value in update_data.items():
        if field == "tags" and value is not None:
            site.tags = json.dumps(value)
        else:
            setattr(site, field, value)
    
    db.commit()
    db.refresh(site)
    
    log_audit(db, current_user, "update", "site", site_id, 
              details=update_data, request=request)
    
    return SiteResponse(**site.to_dict())


@router.delete("/{site_id}", status_code=204)
def delete_site(
    site_id: int,
    request: Request,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    """Delete site (admin only)."""
    site = db.query(Site).filter(Site.id == site_id).first()
    if not site:
        raise HTTPException(status_code=404, detail="Site not found")
    
    # Check for cameras
    camera_count = db.query(Camera).filter(Camera.site_id == site_id).count()
    if camera_count > 0:
        raise HTTPException(
            status_code=400, 
            detail=f"Cannot delete site with {camera_count} cameras. Reassign cameras first."
        )
    
    log_audit(db, current_user, "delete", "site", site_id, request=request)
    
    db.delete(site)
    db.commit()


@router.get("/{site_id}/cameras")
def get_site_cameras(
    site_id: int,
    current_user: User = Depends(require_auth),
    db: Session = Depends(get_db)
):
    """Get all cameras in a site."""
    site = db.query(Site).filter(Site.id == site_id).first()
    if not site:
        raise HTTPException(status_code=404, detail="Site not found")
    
    cameras = db.query(Camera).filter(Camera.site_id == site_id).all()
    
    return {
        "site": SiteResponse(**site.to_dict()),
        "cameras": [c.to_dict() for c in cameras]
    }


@router.post("/{site_id}/users/{user_id}")
def assign_user_to_site(
    site_id: int,
    user_id: int,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    """Assign a user to a site (admin only)."""
    site = db.query(Site).filter(Site.id == site_id).first()
    if not site:
        raise HTTPException(status_code=404, detail="Site not found")
    
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    if site not in user.sites:
        user.sites.append(site)
        db.commit()
    
    return {"message": f"User {user.username} assigned to site {site.code}"}


@router.delete("/{site_id}/users/{user_id}")
def remove_user_from_site(
    site_id: int,
    user_id: int,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    """Remove a user from a site (admin only)."""
    site = db.query(Site).filter(Site.id == site_id).first()
    if not site:
        raise HTTPException(status_code=404, detail="Site not found")
    
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    if site in user.sites:
        user.sites.remove(site)
        db.commit()
    
    return {"message": f"User {user.username} removed from site {site.code}"}
