from fastapi import FastAPI

from .lifecycle import lifespan
from .routes import downloads, projects, tools, workspaces


app = FastAPI(title="SimpleVideoEdit", lifespan=lifespan)


@app.get("/api/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


app.include_router(workspaces.router)
app.include_router(downloads.router)
app.include_router(projects.router)
app.include_router(tools.router)
