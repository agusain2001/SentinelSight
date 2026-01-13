# SentinelSight - AI Video Analytics Platform
# FastAPI Application Entry Point

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, HTMLResponse
from contextlib import asynccontextmanager
import logging
import os

from .config import settings
from .database import init_db, SessionLocal
from .routes import cameras_router, events_router, health_router

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan handler."""
    # Startup
    logger.info(f"Starting {settings.APP_NAME} v{settings.APP_VERSION}")
    
    # Initialize database
    init_db()
    logger.info("Database initialized")
    
    # Initialize pipeline manager
    from .services.pipeline import init_pipeline_manager
    pipeline = init_pipeline_manager(SessionLocal)
    logger.info("Pipeline manager initialized")
    
    # Start pipeline with existing cameras
    try:
        pipeline.start()
        logger.info("Pipeline started")
    except Exception as e:
        logger.error(f"Failed to start pipeline: {e}")
    
    # Initialize bonus feature services
    try:
        from .services.publisher import get_event_publisher
        from .services.clip_recorder import get_clip_recorder
        from .services.heatmap import get_heatmap_analytics
        
        get_event_publisher()
        get_clip_recorder()
        get_heatmap_analytics()
        logger.info("Bonus services initialized (publisher, clip recorder, heatmaps)")
    except Exception as e:
        logger.warning(f"Could not initialize some bonus services: {e}")
    
    yield
    
    # Shutdown
    logger.info("Shutting down...")
    from .services.pipeline import pipeline_manager
    if pipeline_manager:
        pipeline_manager.shutdown()
    logger.info("Shutdown complete")


# Create FastAPI application
app = FastAPI(
    title=settings.APP_NAME,
    description="AI-powered video analytics platform for multi-camera surveillance",
    version=settings.APP_VERSION,
    lifespan=lifespan
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, restrict this
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)

# Include API routers
app.include_router(cameras_router, prefix="/api")
app.include_router(events_router, prefix="/api")
app.include_router(health_router, prefix="/api")

# Bonus feature routers
from .routes import users_router, sites_router, analytics_router
app.include_router(users_router, prefix="/api")
app.include_router(sites_router, prefix="/api")
app.include_router(analytics_router, prefix="/api")

# Also include without /api prefix for backward compatibility
app.include_router(cameras_router)
app.include_router(events_router)
app.include_router(health_router)

# Mount static files for frontend
frontend_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "frontend"))
logger.info(f"Frontend path: {frontend_path}")
if os.path.exists(frontend_path):
    app.mount("/static", StaticFiles(directory=frontend_path), name="static")


@app.get("/", response_class=HTMLResponse)
async def root():
    """Serve the main dashboard."""
    frontend_index = os.path.join(frontend_path, "index.html")
    logger.info(f"Looking for index.html at: {frontend_index}")
    if os.path.exists(frontend_index):
        with open(frontend_index, 'r', encoding='utf-8') as f:
            return HTMLResponse(content=f.read())
    
    # Fallback welcome message
    return HTMLResponse(content="""
    <!DOCTYPE html>
    <html>
    <head>
        <title>SentinelSight</title>
        <style>
            body { 
                font-family: system-ui, sans-serif; 
                background: #0a0a0a; 
                color: #fff;
                display: flex;
                justify-content: center;
                align-items: center;
                height: 100vh;
                margin: 0;
            }
            .container { text-align: center; }
            h1 { color: #00ff88; margin-bottom: 0.5rem; }
            p { color: #888; }
            a { color: #00c4ff; }
        </style>
    </head>
    <body>
        <div class="container">
            <h1>🎯 SentinelSight</h1>
            <p>AI Video Analytics Platform</p>
            <p>API Documentation: <a href="/docs">/docs</a></p>
        </div>
    </body>
    </html>
    """)


@app.get("/api")
async def api_info():
    """API information endpoint."""
    return {
        "name": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "endpoints": {
            "cameras": "/api/cameras",
            "events": "/api/events",
            "health": "/api/health",
            "metrics": "/api/metrics",
            "docs": "/docs"
        }
    }


# Run with: uvicorn backend.main:app --reload
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "backend.main:app",
        host=settings.HOST,
        port=settings.PORT,
        reload=settings.DEBUG
    )
