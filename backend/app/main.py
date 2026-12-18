from contextlib import asynccontextmanager
import re

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from pymongo.errors import PyMongoError

from app.api.router import api_router
from app.config import get_settings
from app.database.mongo import close_mongo_client
from app.core.exceptions import (
    database_exception_handler,
    http_exception_handler,
    request_validation_exception_handler,
    unhandled_exception_handler,
)
from app.core.middleware import RequestLoggingMiddleware
from app.core.observability import configure_observability


settings = get_settings()


@asynccontextmanager
async def lifespan(application: FastAPI):
    settings.validate_runtime_configuration()
    configure_observability()
    try:
        yield
    finally:
        close_mongo_client()

app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    debug=settings.debug,
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_origin_regex=r"https://([a-zA-Z0-9-]+\.)*vercel\.app",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(RequestLoggingMiddleware)
app.include_router(api_router)


@app.middleware("http")
async def guarantee_synaptra_cors(request: Request, call_next):
    origin = request.headers.get("origin")
    allowed = (
        origin in settings.cors_origins
        or origin == "http://localhost:5173"
        or (
            origin is not None
            and re.fullmatch(r"https://([a-zA-Z0-9-]+\.)*vercel\.app", origin) is not None
        )
    )
    response = await call_next(request)
    if allowed and origin:
        response.headers.setdefault("access-control-allow-origin", origin)
        response.headers.setdefault("access-control-allow-credentials", "true")
        response.headers.setdefault("vary", "Origin")
    return response

app.add_exception_handler(HTTPException, http_exception_handler)
app.add_exception_handler(
    RequestValidationError,
    request_validation_exception_handler,
)
app.add_exception_handler(PyMongoError, database_exception_handler)
app.add_exception_handler(Exception, unhandled_exception_handler)
