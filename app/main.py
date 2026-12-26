from contextlib import asynccontextmanager
from fastapi import FastAPI, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.database import Base, engine, get_db
from app import models  # noqa: F401 - imports models so SQLAlchemy registers their tables
from app.api import all_routers


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Prototype convenience. For production, use Alembic migrations instead.
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title="Smart Message Collector System API",
    description="Backend API for collecting, classifying, and managing academic announcements and deadlines.",
    version="1.0.0",
    lifespan=lifespan,
)

for api_router in all_routers:
    app.include_router(api_router, prefix="/api/v1")


@app.get("/", tags=["Health"])
def root():
    return {"message": "Smart Message Collector System API", "status": "running"}


@app.get("/health", tags=["Health"])
def health():
    return {"status": "healthy"}


@app.get("/health/db", tags=["Health"])
def database_health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "healthy", "database": "connected"}
