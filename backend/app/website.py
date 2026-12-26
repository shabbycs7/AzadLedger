"""Serves the finished website (frontend/dist) from the backend, so one address is enough when the demonstration is shared online."""
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse

# Written out because some Windows computers have wrong types registered, and the browser then refuses the page.
TYPES = {".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".svg": "image/svg+xml", ".woff2": "font/woff2", ".woff": "font/woff", ".png": "image/png", ".json": "application/json"}
POLICY = "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; font-src 'self' data:; media-src 'self' blob:; connect-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'self'"


def serve(app: FastAPI, folder: Path) -> None:
    root = folder.resolve()

    @app.get("/{path:path}", include_in_schema=False)
    def page(path: str) -> FileResponse:
        if path == "api" or path.startswith("api/"):
            raise HTTPException(404, "Not found.")
        f = (root / path).resolve()
        if not (f.is_relative_to(root) and f.is_file() and f.suffix in TYPES):
            f = root / "index.html"
        keep = "public, max-age=31536000, immutable" if f.parent.name == "assets" else "no-cache"
        return FileResponse(f, media_type=TYPES[f.suffix], headers={"Cache-Control": keep, "Content-Security-Policy": POLICY})
