from fastapi import FastAPI

from app.config import settings
from app.routers import projects, reports

app = FastAPI(title=settings.app_name, version="0.1.0")

app.include_router(projects.router, prefix="/api/v1")
app.include_router(reports.router, prefix="/api/v1")

@app.get("/health", tags=["system"])
def health():
    return {"status": "ok"}