"""Control centre: one page for all the services.   python -m control.server   then http://localhost:8002

It is a program of its own, so that the page still opens when the simulator, Docker or Kafka is stopped. It reads
the services, and starts or stops them when the page asks for an action of the closed list of actions.py. The commands of the
simulation go from the page to the simulator, as those of the 3D view.

Environment variables: PORT (default 8002), SIMULATOR (default http://localhost:8001).
"""
import os
import urllib.error
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import readers
from .actions import Busy
from .state import Platform

WEB_DIR = readers.ROOT / "web" / "dist"      # built by: npm run build


@asynccontextmanager
async def lifespan(app):
    app.state.platform = Platform()
    app.state.platform.start()
    yield
    app.state.platform.closing.set()


app = FastAPI(title="Urban traffic control centre", lifespan=lifespan, docs_url=None, redoc_url=None)
# a foreign site cannot pass for this computer to read the page
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])


@app.get("/api/state")
def get_state():
    return app.state.platform.snapshot()


@app.get("/api/busy")
def get_busy():
    """For demo/awake.ps1."""
    return {"busy": app.state.platform.busy()}


class Action(BaseModel):
    action: str
    service: str | None = None


@app.post("/api/actions", status_code=202)
def post_action(asked: Action, request: Request):
    # Only this page: a browser always says which site sends a request like this one, and cannot lie about it
    if request.headers.get("origin") != f"http://{request.headers.get('host')}":
        raise HTTPException(403, "only the page of the control centre can do this")
    try:
        app.state.platform.actions.launch(asked.action, asked.service)
    except ValueError as error:
        raise HTTPException(400, str(error))
    except Busy:
        raise HTTPException(409, "another action is running")


def from_simulator(path):
    try:
        return readers.get_json(f"{readers.SIMULATOR}{path}", timeout=10)
    except (urllib.error.URLError, OSError, ValueError):
        raise HTTPException(503, "the simulator does not answer")


@app.get("/api/scenarios")
def get_scenarios():
    return from_simulator("/api/scenarios")


@app.get("/api/junction")
def get_junction():
    return from_simulator("/api/junction")


app.mount("/drift", StaticFiles(directory=readers.DATA / "drift", check_dir=False), name="drift")
if WEB_DIR.exists():
    app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")
else:
    @app.get("/")
    def page_not_built():
        return PlainTextResponse("La page web n'est pas construite. Dans le dossier web : npm install, puis npm run build. "
                                 "Relancer ensuite ce programme.", status_code=503)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("PORT", 8002)), log_level="warning")
