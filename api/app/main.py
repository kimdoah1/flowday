from contextlib import asynccontextmanager
from fastapi import FastAPI
from app.db import initialize
from app.routers import events, proposals, extract, meetings, google_auth
from app.routers import plan


@asynccontextmanager
async def lifespan(app):
    initialize()
    yield


app = FastAPI(title="AI Calendar API", lifespan=lifespan)
from app.workspaces import router as workspace_router
from app.access import workspace_access
app.middleware('http')(workspace_access)
app.include_router(workspace_router)
app.include_router(events.router)
app.include_router(proposals.router)
app.include_router(google_auth.router)
app.include_router(extract.router, prefix="/api")
app.include_router(meetings.router, prefix="/api")


@app.get("/api/health")
def health_check():
    return {"status": "ok"}


app.include_router(
    plan.router,
    prefix="/api",
    tags=["AI Plan"]
)