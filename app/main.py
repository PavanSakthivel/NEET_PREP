from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from app.config import settings

app = FastAPI(title="NEET Study Prototype", version="0.1.0")

BASE_DIR = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))


@app.get("/", response_class=HTMLResponse)
async def home(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="base.html",
        context={
            "title": "NEET Study Prototype",
            "docs_root": str(settings.docs_root),
        },
    )


@app.get("/health")
async def health():
    return {
        "status": "ok",
        "docs_root_exists": settings.docs_root.exists(),
    }
