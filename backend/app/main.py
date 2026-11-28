import logging
import time
import uuid

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import auth, chat, documents, misc
from app.core.config import get_settings
from app.core.logging import setup_logging

s = get_settings()
setup_logging(s.is_prod)
log = logging.getLogger("indigrag")

app = FastAPI(title="IndiGRAG API", version="1.0.0", description="Multilingual (English / Hindi / Hinglish) PDF question answering",
              docs_url="/api/docs", openapi_url="/api/openapi.json")
app.add_middleware(CORSMiddleware, allow_origins=s.cors_list, allow_credentials=True, allow_methods=["*"], allow_headers=["*"])


@app.middleware("http")
async def access_log(request: Request, call_next):
    rid = uuid.uuid4().hex[:8]
    t0 = time.monotonic()
    try:
        response = await call_next(request)
    except Exception:
        log.exception("unhandled error", extra={"request_id": rid, "path": request.url.path})
        return JSONResponse({"detail": "Internal server error", "request_id": rid}, status_code=500)
    response.headers["X-Request-ID"] = rid
    response.headers["X-Content-Type-Options"] = "nosniff"
    log.info("request", extra={"request_id": rid, "path": request.url.path, "status": response.status_code, "ms": int((time.monotonic() - t0) * 1000)})
    return response


for r in (auth.router, documents.router, chat.router, misc.router):
    app.include_router(r)
