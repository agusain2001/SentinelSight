# Routes package initialization

from .cameras import router as cameras_router
from .events import router as events_router
from .health import router as health_router
from .users import router as users_router
from .sites import router as sites_router
from .analytics import router as analytics_router

__all__ = [
    "cameras_router", 
    "events_router", 
    "health_router",
    "users_router",
    "sites_router",
    "analytics_router"
]
