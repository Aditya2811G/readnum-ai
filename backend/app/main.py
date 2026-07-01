import logging
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.config import settings
from app.database.connection import engine, Base
from app.api import auth, documents, chat, workspace

# Configure Logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler()],
)
logger = logging.getLogger("readnum")

# Create SQL Tables on Startup (Simulating DB migration initialization)
try:
    logger.info("Initializing relational database tables...")
    Base.metadata.create_all(bind=engine)
    logger.info("Database tables initialized successfully.")
except Exception as e:
    logger.error(f"Error initializing database tables: {str(e)}")

app = FastAPI(
    title=settings.PROJECT_NAME,
    description="Backend services for ReadNum AI Knowledge Workspace",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register Routers
app.include_router(
    auth.router, prefix=settings.API_V1_STR + "/auth", tags=["Authentication"]
)
app.include_router(
    documents.router, prefix=settings.API_V1_STR + "/documents", tags=["Documents"]
)
app.include_router(
    chat.router, prefix=settings.API_V1_STR + "/chat", tags=["Conversational Chat"]
)
app.include_router(
    workspace.router,
    prefix=settings.API_V1_STR + "/workspace",
    tags=["Workspace Studies"],
)
app.include_router(
    workspace.router,
    prefix=settings.API_V1_STR + "/workspaces",
    tags=["Workspace Studies Plural"],
)


@app.get("/health", status_code=200, tags=["Health"])
def health_check():
    """
    Public health check endpoint to verify backend operational readiness.
    """
    return {"status": "healthy", "project": settings.PROJECT_NAME, "version": "1.0.0"}
