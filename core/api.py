from fastapi import FastAPI
from model.api import ApiError, HealthStatus

from .lifecycle import lifespan
from .routes import downloads, preferences, projects, tools, workspaces


app = FastAPI(
    title="SimpleVideoEdit",
    lifespan=lifespan,
    responses={"default": {"model": ApiError, "description": "接口主动返回的 HTTP 错误"}},
)


@app.get("/api/health")
async def health() -> HealthStatus:
    return {"status": "ok"}


app.include_router(workspaces.router)
app.include_router(preferences.router)
app.include_router(downloads.router)
app.include_router(projects.router)
app.include_router(tools.router)
