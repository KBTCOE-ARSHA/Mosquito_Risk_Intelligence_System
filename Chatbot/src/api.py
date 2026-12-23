"""
FastAPI wrapper for the Mosquito RAG Nashik pipeline.

Exposes:
    GET  /health/live   — process liveness (no dependency checks)
    GET  /health/ready  — pipeline, active retrieval, structured data and Ollama
    GET  /health        — readiness alias (backward compatible)
    POST /ask           — run a question through the RAG pipeline
    GET  /              — service metadata

Render start command:
    uvicorn src.api:app --host 0.0.0.0 --port $PORT
"""

from __future__ import annotations

import asyncio
import json
import logging
import math
import os
import secrets
import sqlite3
import sys
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from threading import Lock, Thread
from typing import Any, Dict, List, Literal, Optional, Tuple

from dotenv import load_dotenv

# Ensure project root is on PYTHONPATH so `src.*` imports resolve
# both when running locally and under uvicorn on Render.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

load_dotenv(PROJECT_ROOT / ".env")

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, Query, Request, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator
from starlette.concurrency import run_in_threadpool
from src import request_timing

from src.reports import (
    REPORT_STATUS_TO_VERIFICATION,
    ALLOWED_IMAGE_MIME_TYPES,
    MAX_IMAGE_BYTES,
    ReportConflictError,
    ReportValidationError, ReportKeyConflict,
    assign_report_jurisdiction,
    get_report_image_path,
    get_report_scope_data,
    list_assignable_jurisdictions,
    list_report_events,
    list_reports,
    public_report_view,
    save_report,
    update_report_status,
    validate_image_bytes,
    validate_uploaded_filename,
)
from src.capability_registry import Capability, Intent
from src.evidence import Evidence, build_workflow_evidence
from src.operations import (
    CandidateConflictError,
    CandidateError,
    CandidateNotFoundError,
    CandidatePromotionConflictError,
    CandidateSourceIneligibleError,
    candidates_by_source_report,
    create_candidate,
    decide_candidate,
    get_candidate,
    list_candidate_events,
    list_candidates,
    list_operational_hotspots,
    promote_candidate,
    source_report_status,
    source_report_zone,
)

from src.auth import (
    ANONYMOUS_USER,
    AuthState,
    DataClassification,
    LEGACY_STAFF_HEADER,
    Permission,
    PermissionDeniedError,
    Role,
    UserContext,
    is_staff_configured,
    resolve_auth_result,
)
from src.policy_engine import (
    GovernanceBoundary,
    PolicyAction,
    PolicyDenyReason,
    PolicyEngine,
    PolicyEnforcementError,
    ResourceTarget,
    ResourceType,
    get_policy_engine,
)
from src.db import get_official_hotspots_data, structured_data_ready
from src.provenance import SYNTHETIC_DEMO_SURVEILLANCE_DATABASE, VerificationStatus
from src.llm import OllamaLLM, create_text_generator, inference_budget, is_external, TextModelProfile
from src.response_schema import ResponseMetadata, UnifiedResponse
from src.hybrid_retriever import RetrievalUnavailableError
from src.vectorstore import (
    ENHANCED_CHROMA_DIR,
    PINECONE_API_KEY,
    PINECONE_INDEX_NAME,
    PineconeVectorStore,
    get_vectorstore,
)
from src import inference_capacity
from src.rate_limit import QUOTA_COOKIE, browser_label, build_public_rate_limiter, new_quota_cookie

# ── Configuration ──
APP_TITLE = "Mosquito RAG Nashik API"
APP_VERSION = "0.6.0"
logger = logging.getLogger(__name__)

ENVIRONMENT = os.getenv("ENVIRONMENT", os.getenv("APP_ENV", "development")).lower()
IS_PRODUCTION = ENVIRONMENT == "production"

raw_cors = os.getenv("CORS_ORIGINS", "").strip()
if raw_cors:
    CORS_ORIGINS = [origin.strip() for origin in raw_cors.split(",") if origin.strip()]
else:
    # The static UI is same-origin. These defaults preserve local API testing
    # without opening browser access to arbitrary web origins.
    CORS_ORIGINS = ["http://localhost:8000", "http://127.0.0.1:8000"]

if "*" in CORS_ORIGINS:
    logger.error("Ignoring insecure CORS_ORIGINS wildcard; configure explicit origins instead")
    CORS_ORIGINS = [origin for origin in CORS_ORIGINS if origin != "*"]
    if not CORS_ORIGINS:
        CORS_ORIGINS = ["http://localhost:8000", "http://127.0.0.1:8000"]

REPORTS_ADMIN_HEADER = "X-Reports-Admin-Token"


# ── Request/Response schemas ──
class AskLocation(BaseModel):
    """Ephemeral proximity criteria; never an identity or scope assertion."""
    latitude: float = Field(..., ge=-90, le=90, description="WGS84 latitude")
    longitude: float = Field(..., ge=-180, le=180, description="WGS84 longitude")
    radius_km: Optional[float] = Field(None, gt=0, le=50, description="Search radius in km; defaults to 5")

    @field_validator("latitude", "longitude", "radius_km", mode="before")
    @classmethod
    def finite_number(cls, value: Any) -> Any:
        if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float))
                                  or not math.isfinite(value)):
            raise ValueError("Location values must be finite numbers")
        return value


class AskRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=4000, description="User question")
    language: Optional[str] = Field("auto", max_length=16, description="Target response language: 'auto', 'en', 'mr', 'hi'")
    request_id: Optional[str] = Field(None, max_length=128, description="Optional client-supplied UUID request identifier")
    conversation_id: Optional[str] = Field(None, max_length=128, description="Opaque server-issued conversation identifier")
    location: Optional[AskLocation] = Field(None, description="Optional request-scoped proximity criteria")


class AskResponse(BaseModel):
    answer: str
    sources: list[dict[str, Any]]
    metadata: dict[str, Any]
    capability: Optional[str] = Field(None, description="Deterministic canonical capability executed")
    evidence: Optional[list[dict[str, Any]]] = Field(None, description="Authorization-filtered structured evidence items")
    conversation_id: Optional[str] = Field(None, description="Opaque server-issued conversation identifier")
    conversation_reset: Optional[bool] = Field(None, description="Requested context was unavailable or identity-bound elsewhere")
    context_used: Optional[bool] = Field(None, description="Deterministic follow-up hint was applied")


class OfficialHotspotItem(BaseModel):
    id: int = Field(..., description="Synthetic/demo surveillance record ID")
    ward_id: int = Field(..., description="Ward numeric identifier")
    ward_name: str = Field(..., description="Demo ward name (not an NMC prabhag name)")
    zone: str = Field(..., description="Municipal administrative zone")
    locality: str = Field(..., description="Locality or landmark description within the ward")
    risk_level: str = Field(..., description="Demo risk classification (High, Medium, Low)")
    house_index: float = Field(..., description="House Index percentage (HI)")
    breteau_index: float = Field(..., description="Breteau Index (BI)")
    container_index: float = Field(..., description="Container Index percentage (CI)")
    pupal_index: float = Field(..., description="Pupal Index (PI)")
    primary_species: str = Field(..., description="Dominant vector mosquito species identified")
    dengue_cases: int = Field(..., description="Recorded dengue cases in the surveillance period")
    malaria_cases: int = Field(..., description="Recorded malaria cases in the surveillance period")
    chikungunya_cases: int = Field(..., description="Recorded chikungunya cases in the surveillance period")
    survey_date: str = Field(..., description="Date of the vector surveillance survey (YYYY-MM-DD)")
    month: str = Field(..., description="Surveillance month")
    year: int = Field(..., description="Surveillance year")
    latitude: Optional[float] = Field(None, description="Latitude coordinate if mapped (None if unmapped)")
    longitude: Optional[float] = Field(None, description="Longitude coordinate if mapped (None if unmapped)")
    has_coordinates: bool = Field(False, description="Whether valid geographic coordinates are attached to this record")


class OfficialHotspotsResponse(BaseModel):
    status: Literal["success"] = "success"
    source: Literal["synthetic_demo_surveillance_database"] = SYNTHETIC_DEMO_SURVEILLANCE_DATABASE
    count: int = Field(..., description="Number of hotspot records returned")
    total_wards: int = Field(..., description="Total number of distinct wards represented")
    data: list[OfficialHotspotItem] = Field(..., description="List of synthetic/demo hotspot surveillance records")
    has_geographic_coordinates: bool = Field(
        False,
        description="Indicates whether underlying structured surveillance records contain lat/lon coordinates"
    )


# ── Pipeline singleton (lazy) ──
_pipeline: Any | None = None
_pipeline_lock = Lock()
_store_lock = Lock()
READINESS_TIMEOUT_SECONDS = 3.0
PRELOAD_RETRY_SECONDS = 15.0

# Vector store handle held only for readiness probes before the pipeline loads.
_health_store: Any | None = None


def _should_refresh_empty_chroma(vs: Any) -> bool:
    """Return True if an empty pre-bootstrap fallback store can be swapped for chroma_enhanced."""
    persist_dir = getattr(vs, "_persist_dir", None)
    if (
        _pipeline is not None
        or not isinstance(persist_dir, (str, Path))
        or (PINECONE_API_KEY and PINECONE_API_KEY.strip())
        or not ENHANCED_CHROMA_DIR.exists()
    ):
        return False
    return Path(persist_dir).resolve() != ENHANCED_CHROMA_DIR.resolve() and vs.count() == 0


def _ensure_health_store() -> Any:
    """Build or reuse the readiness vector store without holding _pipeline_lock across full init."""
    global _health_store
    vs = getattr(_pipeline, "vectorstore", None) or _health_store
    if vs is not None and not _should_refresh_empty_chroma(vs):
        return vs
    with _store_lock:
        vs = getattr(_pipeline, "vectorstore", None) or _health_store
        if vs is None or _should_refresh_empty_chroma(vs):
            vs = _health_store = get_vectorstore()
    return vs


def _get_pipeline() -> Any:
    """Lazy singleton for the heavy RAG pipeline."""
    global _pipeline
    if _pipeline is None:
        with _pipeline_lock:
            if _pipeline is None:
                from src.main import RAGPipeline
                # Acquire/share the vector store under _store_lock only, so /health/ready stays
                # non-blocking while the reranker and BM25 index finish initializing.
                store = _ensure_health_store()
                _pipeline = RAGPipeline(
                    vectorstore=store, text_generator=create_text_generator(_active_profile())
                )
    return _pipeline


def _get_location_provider() -> Any:
    """Use an injected pipeline provider when present without loading Ollama."""
    if _pipeline is not None and getattr(_pipeline, "hotspot_provider", None) is not None:
        return _pipeline.hotspot_provider
    from src.location_chat import default_location_provider
    return default_location_provider()


def _answer_with_pipeline(
    question: str,
    language: str = "auto",
    request_id: Optional[str] = None,
    user_context: Optional["UserContext"] = None,
) -> Dict[str, Any]:
    """Run the synchronous pipeline outside the ASGI event-loop thread."""
    return _get_pipeline().answer(
        question, language=language, request_id=request_id, user_context=user_context
    )


def _canonical_api_error(
    question: str,
    started_at: float,
    error_type: str = "general",
    request_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Return the public, credential-safe error shape used by pipeline routes."""
    err = UnifiedResponse.create_error(
        error_type=error_type,
        query=question,
        metadata=ResponseMetadata(
            request_id=request_id,
            route="unknown",
            total_ms=round((time.time() - started_at) * 1000, 2),
        ),
    ).to_dict()
    err["capability"] = "UNSUPPORTED"
    err["evidence"] = []
    return err


def _check_retrieval() -> Dict[str, Any]:
    """
    Check the retrieval backend the pipeline actually serves from.

    `get_vectorstore()` selects Pinecone when PINECONE_API_KEY is configured and
    falls back to the local Chroma store otherwise, so readiness probes that same
    factory rather than asserting one specific backend. Pinecone configuration is
    still reported as-is and never inferred from a populated fallback store.
    """
    global _health_store
    pinecone_configured = bool(PINECONE_API_KEY and PINECONE_API_KEY.strip())
    detail: Dict[str, Any] = {
        "ok": False,
        "backend": None,
        "pinecone_configured": pinecone_configured,
        "index": PINECONE_INDEX_NAME if pinecone_configured else None,
        "vector_count": 0,
        "error": None,
    }
    try:
        # get_vectorstore() builds a fresh embedding model (~15s), and the UI polls
        # readiness every 15s, so the store handle is reused: the loaded pipeline's
        # when there is one, otherwise one cached here. count() is still called live
        # on every probe, so an emptied or unreachable index is still reported.
        vs = _ensure_health_store()
        detail["backend"] = getattr(vs, "backend_name", type(vs).__name__)
        vector_count = vs.count()
        detail["vector_count"] = vector_count
        if vector_count <= 0:
            detail["error"] = "Retrieval index is empty"
        elif isinstance(vs, PineconeVectorStore) and not vs.has_health_evidence():
            detail["error"] = "Public health evidence unavailable"
        else:
            detail["ok"] = True
    except Exception as exc:
        logger.warning("Retrieval readiness check failed (%s)", type(exc).__name__)
        detail["error"] = "Retrieval backend check failed"
    return detail


def _active_profile():
    if getattr(app.state, "configuration_failed", False):
        raise ValueError("Invalid provider settings")
    profile = getattr(getattr(_pipeline, "llm", None), "profile", None)
    if isinstance(profile, TextModelProfile):
        return profile
    return getattr(app.state, "text_profile", None) or TextModelProfile.from_env()


def _check_text():
    try:
        profile = _active_profile()
    except ValueError:
        return dict(ok=False, provider="invalid", model=None, error="Invalid text provider settings")
    if profile.provider == "compatible":
        return dict(ok=True, model=profile.model, provider=profile.provider,
                    external=True, check="configuration_only")
    if is_external(profile.base_url) and not (
            profile.allow_external and profile.base_url.startswith("https://")):
        return dict(ok=False, provider="ollama", external=True, model=profile.model,
                    error="External text processing requires HTTPS and opt-in")
    return _check_ollama()


def _check_ollama() -> Dict[str, Any]:
    """Check configured Ollama endpoint reachability without loading the pipeline."""
    llm = create_text_generator(_active_profile())
    detail: Dict[str, Any] = {
        "ok": False,
        "model": llm.model,
        "external": is_external(llm.base_url),
        "error": None,
    }
    if not llm.base_url:
        detail["error"] = "OLLAMA_BASE_URL is not configured"
        return detail
    try:
        detail["ok"] = llm.is_available()
        if not detail["ok"]:
            detail["error"] = "Ollama unreachable or configured model unavailable"
    except Exception as exc:
        logger.warning("Ollama readiness check failed (%s)", type(exc).__name__)
        detail["error"] = "Ollama check failed"
    return detail


def _preload_pipeline() -> None:
    """Build the pipeline at startup so the first question does not pay model loading."""
    try:
        _get_pipeline()
    except Exception as exc:
        logger.warning("Pipeline preload failed (%s)", type(exc).__name__)


def _schedule_preload(application: FastAPI) -> None:
    """Called on the event loop. Only one background build may run at a time."""
    state = application.state
    if _pipeline is not None or not getattr(state, "preload_enabled", False):
        return
    if state.preload_thread is not None and state.preload_thread.is_alive():
        return
    if time.monotonic() < state.retry_after:
        return

    def build():
        try:
            _preload_pipeline()
        finally:
            state.retry_after = time.monotonic() + PRELOAD_RETRY_SECONDS

    state.preload_thread = Thread(target=build, name="pipeline-preload", daemon=True)
    state.preload_thread.start()


@asynccontextmanager
async def lifespan(application: FastAPI):
    """Load environment-backed process state at server/test-client startup."""
    application.state.public_rate_limiter = build_public_rate_limiter()
    try:
        application.state.text_profile = TextModelProfile.from_env()
        application.state.configuration_failed = False
    except ValueError:
        application.state.text_profile = None
        application.state.configuration_failed = True
        logger.error("Invalid text provider configuration")
    application.state.preload_enabled = (not application.state.configuration_failed and
                                         os.getenv("ARSHA_PRELOAD_PIPELINE", "1") != "0")
    application.state.preload_thread = None
    application.state.probes = {}
    application.state.retry_after = 0.0
    _schedule_preload(application)
    try:
        yield
    finally:
        application.state.preload_enabled = False
        application.state.text_profile = None
        application.state.configuration_failed = False


app = FastAPI(
    title=APP_TITLE,
    version=APP_VERSION,
    description="Production FastAPI wrapper for the grounded RAG pipeline.",
    lifespan=lifespan,
)

# This is intentionally process-local: it protects the demo's expensive entry
# points without adding infrastructure. Each server process enforces its own quota.
app.state.public_rate_limiter = build_public_rate_limiter()

from src.request_bounds import RequestBoundsMiddleware
app.add_middleware(RequestBoundsMiddleware)


@app.middleware("http")
async def rate_limit_expensive_public_posts(request: Request, call_next):
    """Reject bursts before request bodies or expensive endpoint work are processed."""
    limited_scope = {
        ("POST", "/ask"): "ask",
        ("POST", "/reports"): "reports",
    }.get((request.method, request.url.path))
    cookie = request.cookies.get(QUOTA_COOKIE)
    label = browser_label(cookie)
    ui = request.method == "GET" and request.url.path in {"/ui", "/static/index.html"}
    # Tabs open across a restart can renew through polling or a POST, even
    # when the shared peer allowance has already returned 429.
    renew = cookie is not None and (limited_scope or request.url.path == "/health/ready")
    if limited_scope is not None:
        peer = request.client.host if request.client else "unavailable-client"
        key = "browser:" + label if label else "peer:" + peer
        decision = app.state.public_rate_limiter.check(limited_scope, key, network=peer)
        if not decision.allowed:
            result = JSONResponse(
                status_code=429,
                content={"detail": "Too many requests. Please try again later."},
                headers={"Retry-After": str(decision.retry_after_seconds)},
            )
        else:
            result = await call_next(request)
    else:
        result = await call_next(request)
    # Stable asset URLs must revalidate across releases, even with a valid cookie.
    if not ui and request.url.path.startswith("/static/"):
        result.headers["Cache-Control"] = "no-cache"
    else:
        result.headers["Cache-Control"] = "private, no-store"
    if (ui or renew) and not label:
        result.set_cookie(QUOTA_COOKIE, new_quota_cookie(), httponly=True,
                          secure=request.url.scheme == "https", samesite="lax")
    return result

app.add_middleware(request_timing.AskTimingMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Retry-After", "X-Request-ID"],
)


STATIC_DIR = PROJECT_ROOT / "static"
if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


def _request_identity(authorization: Optional[str], legacy_token: Optional[str]):
    """Resolve once and keep authentication failure separate from authorization."""
    result = resolve_auth_result(authorization=authorization, legacy_token=legacy_token)
    if result.state is AuthState.UNAVAILABLE:
        raise HTTPException(status_code=503, detail="Authentication provider is unavailable.")
    if result.state in {AuthState.INVALID, AuthState.EXPIRED}:
        raise HTTPException(
            status_code=401, detail="Invalid authorization token.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return result


def resolve_user(
    authorization: Optional[str] = Header(None, alias="Authorization"),
    legacy_token: Optional[str] = Header(None, alias=REPORTS_ADMIN_HEADER),
) -> UserContext:
    """FastAPI dependency — resolve caller identity from request headers."""
    return _request_identity(authorization, legacy_token).user


def _require_staff_permission(
    permission: Permission,
    authorization: Optional[str] = Header(None, alias="Authorization"),
    legacy_token: Optional[str] = Header(None, alias=REPORTS_ADMIN_HEADER),
) -> UserContext:
    """Validate server configuration and enforce staff permission on incoming request."""
    # Check if staff administration is configured on server (Phase 7G: at least one active staff user)
    if not is_staff_configured():
        raise HTTPException(status_code=503, detail="Report administration is not configured.")

    result = _request_identity(authorization, legacy_token)
    user = result.user

    if result.state is AuthState.ANONYMOUS:
        raise HTTPException(
            status_code=401,
            detail="Staff authorization is required.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.has_permission(permission):
        raise HTTPException(status_code=403, detail="Insufficient permissions.")

    return user


def require_reports_admin(
    authorization: Optional[str] = Header(None, alias="Authorization"),
    legacy_token: Optional[str] = Header(None, alias=REPORTS_ADMIN_HEADER),
) -> str:
    """Backward-compatible dependency returning the verifier role string."""
    user = _require_staff_permission(Permission.VIEW_REPORTS, authorization, legacy_token)
    return user.user_id


def require_staff_view(
    authorization: Optional[str] = Header(None, alias="Authorization"),
    legacy_token: Optional[str] = Header(None, alias=REPORTS_ADMIN_HEADER),
) -> UserContext:
    return _require_staff_permission(Permission.VIEW_REPORTS, authorization, legacy_token)


def require_staff_verify(
    authorization: Optional[str] = Header(None, alias="Authorization"),
    legacy_token: Optional[str] = Header(None, alias=REPORTS_ADMIN_HEADER),
) -> UserContext:
    return _require_staff_permission(Permission.VERIFY_REPORTS, authorization, legacy_token)


def require_staff_image(
    authorization: Optional[str] = Header(None, alias="Authorization"),
    legacy_token: Optional[str] = Header(None, alias=REPORTS_ADMIN_HEADER),
) -> UserContext:
    return _require_staff_permission(Permission.VIEW_REPORT_IMAGES, authorization, legacy_token)


def require_report_manager(
    authorization: Optional[str] = Header(None, alias="Authorization"),
    legacy_token: Optional[str] = Header(None, alias=REPORTS_ADMIN_HEADER),
) -> UserContext:
    return _require_staff_permission(Permission.MANAGE_REPORTS, authorization, legacy_token)


def _require_candidate_permission(
    permission: Permission,
    authorization: Optional[str] = Header(None, alias="Authorization"),
    legacy_token: Optional[str] = Header(None, alias=REPORTS_ADMIN_HEADER),
) -> UserContext:
    """Enforce an explicit candidate action plus operational/source-report access via PolicyEngine."""
    user = _require_staff_permission(permission, authorization, legacy_token)
    policy = get_policy_engine()
    action_map = {
        Permission.VIEW_HOTSPOT_CANDIDATES: PolicyAction.READ_HOTSPOT_CANDIDATE,
        Permission.CREATE_HOTSPOT_CANDIDATE: PolicyAction.CREATE_HOTSPOT_CANDIDATE,
        Permission.REVIEW_HOTSPOT_CANDIDATE: PolicyAction.REVIEW_HOTSPOT_CANDIDATE,
        Permission.PROMOTE_HOTSPOT_CANDIDATE: PolicyAction.PROMOTE_HOTSPOT_CANDIDATE,
    }
    action = action_map.get(permission, PolicyAction.READ_HOTSPOT_CANDIDATE)
    decision = policy.evaluate_resource(user, action)
    if not decision.is_allowed:
        if decision.deny_reason == PolicyDenyReason.INSUFFICIENT_CLASSIFICATION:
            raise HTTPException(status_code=403, detail="Operational candidate access is not permitted.")
        if decision.deny_reason == PolicyDenyReason.MISSING_PERMISSION:
            raise HTTPException(status_code=403, detail="Source report access is not permitted.")
        raise HTTPException(status_code=403, detail="Operational candidate access is not permitted.")
    return user


def require_candidate_view(
    authorization: Optional[str] = Header(None, alias="Authorization"),
    legacy_token: Optional[str] = Header(None, alias=REPORTS_ADMIN_HEADER),
) -> UserContext:
    return _require_candidate_permission(Permission.VIEW_HOTSPOT_CANDIDATES, authorization, legacy_token)


def require_candidate_create(
    authorization: Optional[str] = Header(None, alias="Authorization"),
    legacy_token: Optional[str] = Header(None, alias=REPORTS_ADMIN_HEADER),
) -> UserContext:
    return _require_candidate_permission(Permission.CREATE_HOTSPOT_CANDIDATE, authorization, legacy_token)


def require_candidate_review(
    authorization: Optional[str] = Header(None, alias="Authorization"),
    legacy_token: Optional[str] = Header(None, alias=REPORTS_ADMIN_HEADER),
) -> UserContext:
    return _require_candidate_permission(Permission.REVIEW_HOTSPOT_CANDIDATE, authorization, legacy_token)


def require_candidate_promotion(
    authorization: Optional[str] = Header(None, alias="Authorization"),
    legacy_token: Optional[str] = Header(None, alias=REPORTS_ADMIN_HEADER),
) -> UserContext:
    return _require_candidate_permission(Permission.PROMOTE_HOTSPOT_CANDIDATE, authorization, legacy_token)


def require_operational_gis(
    authorization: Optional[str] = Header(None, alias="Authorization"),
    legacy_token: Optional[str] = Header(None, alias=REPORTS_ADMIN_HEADER),
) -> UserContext:
    user = _require_staff_permission(Permission.VIEW_OPERATIONAL_GIS, authorization, legacy_token)
    policy = get_policy_engine()
    decision = policy.evaluate_resource(user, PolicyAction.READ_OPERATIONAL_GIS)
    if not decision.is_allowed:
        if decision.deny_reason == PolicyDenyReason.INSUFFICIENT_CLASSIFICATION:
            raise HTTPException(status_code=403, detail="Operational GIS access is not permitted.")
        if decision.deny_reason == PolicyDenyReason.MISSING_PERMISSION:
            raise HTTPException(status_code=403, detail="Source report access is not permitted.")
        raise HTTPException(status_code=403, detail="Operational GIS access is not permitted.")
    return user




async def _read_validated_photo(photo: UploadFile) -> tuple[bytes, str]:
    """Read a bounded upload incrementally, then verify its MIME, name, and bytes."""
    content_type = (photo.content_type or "").lower()
    expected_format = ALLOWED_IMAGE_MIME_TYPES.get(content_type)
    if not expected_format:
        raise HTTPException(status_code=415, detail="Only JPEG, PNG, and WebP images are supported.")
    try:
        extension = validate_uploaded_filename(photo.filename)
        chunks: list[bytes] = []
        total_bytes = 0
        while chunk := await photo.read(64 * 1024):
            total_bytes += len(chunk)
            if total_bytes > MAX_IMAGE_BYTES:
                raise HTTPException(status_code=413, detail="Photo file size exceeds 5MB limit.")
            chunks.append(chunk)
        image_bytes = b"".join(chunks)
        # Pillow verification/decode is synchronous and may be CPU-intensive for
        # compressed images, so keep it off the event-loop thread.  The async
        # upload reads above remain bounded and preserve the existing size limit.
        actual_extension = await run_in_threadpool(
            validate_image_bytes, image_bytes, extension
        )
    except ReportValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    finally:
        await photo.close()

    expected_extension = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp"}[expected_format]
    if actual_extension != expected_extension:
        raise HTTPException(status_code=422, detail="Image MIME type does not match its actual format.")
    return image_bytes, actual_extension


@app.get("/ui", response_class=FileResponse)
async def ui():
    """Serve the Mosquito RAG Chatbot UI frontend demo."""
    index_file = STATIC_DIR / "index.html"
    if not index_file.exists():
        raise HTTPException(status_code=404, detail="UI index.html not found.")
    return FileResponse(index_file)


@app.get("/dashboard", response_class=FileResponse)
async def dashboard():
    """Serve the Staff Verification & Governance Dashboard."""
    dashboard_file = STATIC_DIR / "dashboard.html"
    if not dashboard_file.exists():
        raise HTTPException(status_code=404, detail="Dashboard dashboard.html not found.")
    return FileResponse(dashboard_file)



@app.get("/")
async def root() -> Dict[str, Any]:
    return {
        "service": APP_TITLE,
        "version": APP_VERSION,
        "ui": "/ui",
        "hotspots": "/hotspots",
        "public_operational_gis": "/public/operational-hotspots/gis",
        "staff_operational_gis": "/operational/hotspots/gis",
        "docs": "/docs",
        "health_live": "/health/live",
        "health_ready": "/health/ready",
    }


@app.get("/auth/session")
async def get_auth_session(
    authorization: Optional[str] = Header(None, alias="Authorization"),
    legacy_token: Optional[str] = Header(None, alias=LEGACY_STAFF_HEADER),
) -> Dict[str, Any]:
    """Report the caller's own server-verified access mode.

    Lets the UI show what the server actually granted instead of what the user
    selected. It echoes only the caller's own identity and grants nothing: every
    protected endpoint still authorizes independently. A supplied token that does
    not verify is a 401, the same as on /ask, so a wrong token can never be shown
    as a staff session.
    """
    user = _request_identity(authorization, legacy_token).user
    if not user.authenticated:
        return {"access_mode": "citizen", "authenticated": False, "role": user.role.value,
                "user_id": None, "permissions": sorted(p.value for p in user.permissions)}
    return {"access_mode": "staff", "authenticated": True, "role": user.role.value,
            "user_id": user.user_id, "permissions": sorted(p.value for p in user.permissions)}


@app.get("/health/live")
async def health_live() -> Dict[str, Any]:
    """Process liveness only — no dependency or pipeline initialization."""
    return {
        "status": "alive",
        "service": APP_TITLE,
        "version": APP_VERSION,
    }


async def _run_probe(check):
    try:
        return await run_in_threadpool(check)
    except Exception as exc:
        logger.warning("Readiness check unavailable (%s)", type(exc).__name__)
        return None


async def _bounded_probe(check):
    # A timed-out HTTP wait cannot stop a synchronous SDK call. Keep at most
    # one such call per dependency in flight. Never reuse completed results.
    probes = getattr(app.state, "probes", {})
    task = probes.get(check)
    if task is None or task.done() or task.get_loop() is not asyncio.get_running_loop():
        task = probes[check] = asyncio.create_task(_run_probe(check))
    done, _ = await asyncio.wait([task], timeout=READINESS_TIMEOUT_SECONDS)
    return task.result() if done else None


async def _probe_active_store():
    # Don't start a second expensive embedding load on a health poll, especially
    # after failed preload or when lazy initialization is explicitly configured.
    if _pipeline is None and _health_store is None:
        return None
    return await _bounded_probe(_check_retrieval)


@app.get("/health/ready")
async def health_ready(response: Response) -> Dict[str, Any]:
    """Full-service readiness. Lazy mode requires a separate warm-up request."""
    t0 = time.perf_counter()
    _schedule_preload(app)
    # Snapshot before probing. A pipeline published mid-probe needs a fresh check.
    loaded = _pipeline is not None
    retrieval, ollama, sql_ready = await asyncio.gather(
        _probe_active_store(),
        _bounded_probe(_check_text),
        _bounded_probe(structured_data_ready),
    )
    if retrieval is None:
        retrieval = dict(ok=False, backend=None, vector_count=0, index=None,
                         pinecone_configured=bool((PINECONE_API_KEY or "").strip()),
                         error="Retrieval check unavailable or timed out")
    if ollama is None:
        ollama = dict(ok=False, model=None, error="Ollama check unavailable or timed out")

    # Render platform probes use /health/live so a missing Ollama host does not
    # kill the process, but /health/ready stays honest about full /ask capacity.
    ready = loaded and sql_ready is True and retrieval["ok"] and ollama["ok"]
    response.status_code = 200 if ready else 503

    payload: Dict[str, Any] = {
        "status": "ready" if ready else "not_ready",
        "retrieval": {
            "backend": retrieval["backend"],
            "connected": retrieval["ok"],
            "vector_count": retrieval["vector_count"],
            "pinecone_configured": retrieval["pinecone_configured"],
            "index": retrieval["index"],
        },
        "text_provider": {
            "provider": ollama.get("provider", "ollama"),
            "available": ollama["ok"],
            "check": ollama.get("check", "model_inventory"),
            "model": ollama["model"],
        },
        "ollama": None if ollama.get("provider", "ollama") != "ollama" else {
            "available": ollama["ok"],
            "model": ollama["model"],
        },
        "external_text": ollama.get("external"),
        "pipeline_loaded": loaded,
        "structured_data_ready": sql_ready is True,
        "health_check_ms": round((time.perf_counter() - t0) * 1000, 2),
    }

    errors = [e for e in (retrieval.get("error"), ollama.get("error")) if e]
    if not loaded:
        errors.append("Pipeline not initialized")
    if sql_ready is not True:
        errors.append("Structured data unavailable")
    if errors:
        payload["errors"] = errors

    return payload


@app.get("/health")
async def health(response: Response) -> Dict[str, Any]:
    """Backward-compatible alias for readiness."""
    return await health_ready(response)


class InferenceBusy(Exception):
    """No worker is available within the request budget."""


async def _admit_chat(http_request, started, *args):
    profile = getattr(getattr(_pipeline, "llm", None), "profile", None)
    if not isinstance(profile, TextModelProfile):
        profile = getattr(app.state, "text_profile", None)
    provider = (profile.provider if isinstance(profile, TextModelProfile)
                else os.getenv("LLM_PROVIDER", "ollama").strip().lower())
    budget = profile.ask_deadline_seconds if isinstance(profile, TextModelProfile) else inference_budget()
    slots = (inference_capacity.compatible_slots if provider == "compatible"
             else inference_capacity.slots)
    if not slots.acquire(blocking=False):
        raise InferenceBusy

    def answer():
        # Include body ingress and any wait for a general-purpose worker.
        if time.perf_counter() - started >= budget:
            raise InferenceBusy
        return _answer_with_pipeline(*args)

    async def run():
        try:
            return await run_in_threadpool(answer)
        finally:
            slots.release()

    if http_request is None:
        return await run()
    # Client cancellation must not release a slot while the worker still runs.
    task = asyncio.create_task(run())
    try:
        done, _ = await asyncio.wait([task], timeout=max(0, budget - (time.perf_counter() - started)))
        if not done:
            task.add_done_callback(lambda t: None if t.cancelled() else t.exception())
            raise InferenceBusy
        return task.result()
    except asyncio.CancelledError:
        task.add_done_callback(lambda t: None if t.cancelled() else t.exception())
        raise


@app.post("/ask", response_model=AskResponse, response_model_exclude_none=True)
async def ask(
    request: AskRequest,
    response: Response,
    authorization: Optional[str] = Header(None, alias="Authorization"),
    legacy_token: Optional[str] = Header(None, alias=LEGACY_STAFF_HEADER),
    http_request: Request = None,
) -> Dict[str, Any]:
    """Run a user question through the RAG pipeline."""
    if not request.question.strip():
        raise HTTPException(status_code=400, detail="Question cannot be empty.")

    # Derive effective user from headers. If no token is supplied, it falls back
    # to ANONYMOUS_USER (community role), preserving the public nature of the
    # endpoint while enabling staff access to restricted knowledge.
    auth_started = time.perf_counter()
    user_context = _request_identity(authorization, legacy_token).user

    # Conversation hints are consulted only after the current credential has
    # been verified. They cannot supply identity, permission, evidence or data.
    from src.conversation_context import CONVERSATIONS, resolve_followup
    from src.location_chat import (LocationResult, LocationState, asks_current_official,
                                   is_location_intent, is_reference_followup,
                                   location_response, query_nearby, radius_from_question)
    from src.hotspot_provider import ProximityCriteria
    from src.multilingual import detect_language
    language = request.language if request.language in {"en", "hi", "mr"} else detect_language(request.question)
    conversation = None
    effective_question = request.question
    context_used = False
    needs_clarification = False
    try:
        conversation = CONVERSATIONS.open(user_context, authorization, legacy_token, request.conversation_id)
        effective_question, context_used, needs_clarification = resolve_followup(
            request.question, conversation, language
        )
    except Exception as exc:
        # Storage failure must not change authorization or stop a normal /ask.
        logger.warning("Conversation store unavailable (type=%s)", type(exc).__name__)

    started_at = time.time()
    trace = getattr(http_request.state, "ask_trace", None) if http_request else None
    if trace is None:
        trace = request_timing.RequestTiming(str(uuid.uuid4()), started=auth_started)
    req_id = request.request_id or trace.request_id
    trace.request_id = request_timing.safe_request_id(req_id) or trace.request_id
    arrived = trace.started
    trace.add("authentication_context", (time.perf_counter() - auth_started) * 1000)
    trace_token = request_timing.activate(trace)
    try:
        location_intent = is_location_intent(request.question)
        if location_intent:
            try:
                radius = (request.location.radius_km if request.location and request.location.radius_km is not None
                          else radius_from_question(request.question))
            except ValueError as exc:
                raise HTTPException(status_code=422, detail=str(exc)) from exc
            radius = 5.0 if radius is None else radius
            if request.location is None:
                location_result = LocationResult(LocationState.LOCATION_REQUIRED)
            elif is_reference_followup(request.question) and not (conversation and conversation.proximity):
                location_result = LocationResult(LocationState.CONTEXT_REQUIRED)
            elif asks_current_official(request.question):
                location_result = LocationResult(LocationState.LOCATION_UNAVAILABLE)
            else:
                criteria = ProximityCriteria(request.location.latitude,
                                             request.location.longitude, radius)
                try:
                    provider = _get_location_provider()
                except Exception:
                    location_result = LocationResult(LocationState.ERROR)
                else:
                    with request_timing.span("location_provider_and_threadpool"):
                        location_result = await run_in_threadpool(
                            query_nearby, provider, request.question,
                            criteria, user=user_context,
                        )
            result = location_response(location_result, language=language, radius_km=radius,
                                       request_id=req_id,
                                       official_requested=asks_current_official(request.question))
            trace.route = "structured"
            if conversation is not None:
                result.update(conversation_id=conversation.conversation_id,
                              conversation_reset=conversation.reset,
                              context_used=bool(conversation.proximity and
                                                is_reference_followup(request.question) and
                                                request.location is not None))
                if location_result.state is not LocationState.LOCATION_REQUIRED:
                    try:
                        CONVERSATIONS.record(conversation, user_context, request.question, result, language)
                    except Exception as exc:
                        logger.warning("Conversation hint recording failed (type=%s)", type(exc).__name__)
            return result
        if needs_clarification:
            clarification = {
                "en": "Which earlier topic or demo area do you mean? Please name it so I can check it safely.",
                "hi": "आप किस पहले विषय या डेमो क्षेत्र की बात कर रहे हैं? सुरक्षित जाँच के लिए उसका नाम बताएं।",
                "mr": "तुम्ही आधीचा कोणता विषय किंवा डेमो भाग म्हणता आहात? सुरक्षितपणे तपासण्यासाठी त्याचे नाव सांगा.",
            }
            result = {
                "answer": clarification.get(language, clarification["en"]),
                "sources": [], "evidence": [], "capability": "SYSTEM_INFO",
                "metadata": {"request_id": req_id, "route": "system", "language": language,
                             "answer_mode": "conversation_clarification"},
            }
            if conversation is not None:
                result.update(conversation_id=conversation.conversation_id,
                              conversation_reset=conversation.reset, context_used=False)
            return result
        if getattr(app.state, "configuration_failed", False):
            trace.failure = "configuration"
            response.status_code = 503
            result = _canonical_api_error(request.question, started_at, request_id=req_id,
                                          error_type="llm_unavailable")
            result["metadata"]["provider_error"] = "configuration"
            return result
        # Location and clarification above are independent of pipeline startup.
        # Never queue ordinary traffic behind the background initialization lock.
        if _pipeline is None and getattr(app.state, "preload_enabled", False):
            _schedule_preload(app)
            trace.failure = "pipeline_not_ready"
            response.status_code = 503
            result = _canonical_api_error(request.question, started_at, request_id=req_id)
            result["metadata"]["error_type"] = "pipeline_not_ready"
            result["answer"] = {
                "en": "Chat is not ready yet. Please try again shortly.",
                "hi": "चैट अभी तैयार नहीं है। कृपया थोड़ी देर बाद फिर प्रयास करें।",
                "mr": "चॅट अद्याप तयार नाही. कृपया थोड्या वेळाने पुन्हा प्रयत्न करा.",
            }.get(language, "Chat is not ready yet. Please try again shortly.")
            return result
        with request_timing.span("pipeline_and_threadpool"):
            result = await _admit_chat(
                http_request, arrived,
                effective_question,
                language if context_used else (request.language or "auto"),
                req_id,
                user_context,
            )
        trace.route = (result.get("metadata") or {}).get("route")
        if (result.get("metadata") or {}).get("error_type") in ("retrieval_failed", "llm_unavailable"):
            trace.failure = result["metadata"]["error_type"]
            if trace.failure == "llm_unavailable" and trace.model_calls:
                reason = trace.model_calls[-1].get("failure")
                if reason:
                    result["metadata"]["provider_error"] = reason
                    if reason in {"rate_limit", "upstream", "transport", "connection", "connect_timeout"}:
                        response.headers["Retry-After"] = str(trace.model_calls[-1].get("retry_after") or 5)
            response.status_code = 503
        if conversation is not None:
            result.update(conversation_id=conversation.conversation_id,
                          conversation_reset=conversation.reset, context_used=context_used)
            try:
                CONVERSATIONS.record(conversation, user_context, effective_question, result, language)
            except Exception as exc:
                logger.warning("Conversation hint recording failed (type=%s)", type(exc).__name__)
        return result
    except InferenceBusy:
        trace.failure = "inference_busy"
        response.status_code = 503
        response.headers["Retry-After"] = "5"
        result = _canonical_api_error(request.question, started_at, request_id=req_id)
        result["metadata"]["error_type"] = "inference_busy"
        result["answer"] = {
            "hi": "चैट अभी व्यस्त है। कृपया थोड़ी देर बाद फिर प्रयास करें।",
            "mr": "चॅट सध्या व्यस्त आहे. कृपया थोड्या वेळाने पुन्हा प्रयत्न करा.",
        }.get(language, "Chat is busy. Please try again shortly.")
        return result
    except HTTPException:
        raise
    except RetrievalUnavailableError:
        trace.failure = "retrieval_failed"
        logger.error("/ask retrieval dependency unavailable (request_id=%s)", request_timing.safe_request_id(req_id))
        response.status_code = 503
        return _canonical_api_error(
            request.question,
            started_at,
            error_type="retrieval_failed",
            request_id=req_id,
        )
    except Exception as exc:
        trace.failure = "pipeline_error"
        # Do not serialize exception text: SDK errors can contain internal URLs
        # or credentials. The type is sufficient for server-side diagnostics.
        logger.error("Unhandled /ask pipeline failure (request_id=%s, type=%s)", request_timing.safe_request_id(req_id), type(exc).__name__)
        response.status_code = 500
        return _canonical_api_error(request.question, started_at, request_id=req_id)
    finally:
        request_timing.reset(trace_token)


# ── Citizen Hotspot & Photo Reporting Endpoints (Phase 4) ──
# Human review vocabulary. ``dismissed`` is the legacy disposition, still accepted.
ReportStatus = Literal[
    "pending_verification", "verified", "rejected", "needs_inspection", "duplicate", "dismissed"
]


@app.post("/reports")
async def create_citizen_report(
    user_query: Optional[str] = Form(None, max_length=2000),
    latitude: Optional[float] = Form(None),
    longitude: Optional[float] = Form(None),
    location_accuracy: Optional[float] = Form(None),
    language: Optional[str] = Form("en", max_length=16),
    photo: Optional[UploadFile] = File(None),
    idempotency_key: Optional[str] = Header(None, alias="Idempotency-Key"),
    form_key: Optional[str] = Form(None, alias="idempotency_key", max_length=36),
) -> Dict[str, Any]:
    """Accept a public report while returning only a privacy-preserving receipt."""
    if idempotency_key is not None and form_key is not None and form_key != idempotency_key:
        raise HTTPException(status_code=409, detail="Conflicting report retry keys.")
    if idempotency_key is None:
        idempotency_key = form_key
    image_bytes = None
    image_extension = None
    if photo is not None:
        image_bytes, image_extension = await _read_validated_photo(photo)
    try:
        # Keep the existing synchronous report unit coherent in one worker.  It
        # performs the second defensive Pillow validation, vision inference,
        # image write/cleanup, and the SQLite report + audit transaction.
        report = await run_in_threadpool(
            save_report,
            idempotency_key=idempotency_key,
            user_query=user_query,
            image_bytes=image_bytes,
            image_extension=image_extension,
            latitude=latitude,
            longitude=longitude,
            location_accuracy=location_accuracy,
            language=language or "en",
        )
    except ReportKeyConflict as exc:
        raise HTTPException(status_code=409, detail="Report retry content changed.") from exc
    except ReportValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    receipt = public_report_view(report)
    # Internal evidence is built in full and then filtered down to what an
    # anonymous community caller may see. The citizen-report item is OPERATIONAL
    # and is therefore dropped here — the citizen receives only the PUBLIC marker
    # stating that any attached visual assessment is AI-generated and unverified.
    internal_evidence = [
        Evidence.for_citizen_report(
            report_id=report["report_id"],
            verification_status=VerificationStatus.PENDING_VERIFICATION,
        ),
    ]
    if report.get("vision_generated"):
        # A photo was analysed. The structured assessment detail stays on the staff
        # surface; the citizen gets only the marker that this output is model-generated.
        internal_evidence.append(
            Evidence.for_model_output(capability=Capability.VISION_ASSESSMENT.value)
        )
    receipt["evidence"] = build_workflow_evidence(
        capability=Capability.CITIZEN_REPORT,
        intent=Intent.OPERATIONAL_ACTION,
        user=ANONYMOUS_USER,
        evidence_items=internal_evidence,
        # Public submission is genuinely unauthenticated: no PolicyEngine decision
        # governs it, and none is fabricated here.
        policy_decision=None,
    )
    return receipt


# FastAPI dispatches synchronous endpoints to workers. Keep the entire
# SQLite unit off the event loop, including scope lookups and transactions.
@app.get("/reports")
def get_reports(
    status: Optional[ReportStatus] = Query(None),
    limit: int = Query(50, ge=1, le=100),
    user: UserContext = Depends(require_staff_view),
) -> Dict[str, Any]:
    """List citizen reports for an authorized staff caller only, filtered by jurisdiction scope."""
    may_dispatch_unassigned = user.has_permission(Permission.MANAGE_REPORTS)
    reports = list_reports(
        status_filter=status,
        scope_zones=user.scope_zones,
        include_unassigned=may_dispatch_unassigned,
        limit=limit,
    )
    # Link each report to its hotspot candidate (if any) so the review queue shows
    # an existing promotion instead of offering a duplicate one. Reports/candidates
    # follow the source zone; joined hotspot details require their own scope check.
    if user.has_permission(Permission.VIEW_HOTSPOT_CANDIDATES):
        links = candidates_by_source_report([r["report_id"] for r in reports])
        for report in reports:
            link = links.get(report["report_id"])
            if link is not None:
                _filter_hotspot_link(link, user)
            report["hotspot_candidate"] = link
    response: Dict[str, Any] = {"reports": reports, "count": len(reports)}
    if may_dispatch_unassigned:
        response["assignable_jurisdictions"] = list_assignable_jurisdictions()
    return response


class ReportStatusUpdate(BaseModel):
    status: ReportStatus
    admin_notes: Optional[str] = Field(None, max_length=2000, description="Optional officer inspection notes")
    expected_status: Optional[ReportStatus] = Field(
        None,
        description="Status the reviewer was looking at; a stale decision is refused with 409.",
    )


class ReportJurisdictionAssignment(BaseModel):
    zone: str = Field(..., min_length=1, max_length=100)
    expected_zone: Optional[str] = Field(
        ...,
        max_length=100,
        description="Jurisdiction the dispatcher saw; null means the report was unassigned.",
    )


class HotspotCandidateCreate(BaseModel):
    source_report_id: str = Field(..., min_length=1, max_length=100)
    creation_reason: str = Field(..., min_length=1, max_length=2000)


@app.patch("/reports/{report_id}/jurisdiction")
def assign_report_zone(
    report_id: str,
    assignment: ReportJurisdictionAssignment,
    user: UserContext = Depends(require_report_manager),
) -> Dict[str, Any]:
    """Assign an unscoped citizen report through an explicit human dispatcher action."""
    scope_data = get_report_scope_data(report_id)
    if not scope_data:
        raise HTTPException(status_code=404, detail="Report ID not found.")
    target = ResourceTarget(
        resource_type=ResourceType.CITIZEN_REPORT,
        resource_id=report_id,
        zone=scope_data.get("detected_zone"),
        classification=DataClassification.OPERATIONAL,
    )
    decision = get_policy_engine().evaluate_resource(
        user, PolicyAction.ASSIGN_REPORT_JURISDICTION, target
    )
    if not decision.is_allowed:
        raise HTTPException(status_code=404, detail="Report ID not found.")
    try:
        updated = assign_report_jurisdiction(
            report_id,
            assignment.zone,
            assigned_by=user.user_id,
            actor_type=user.actor_type,
            expected_zone=assignment.expected_zone,
        )
    except ReportConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ReportValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if not updated:
        raise HTTPException(status_code=404, detail="Report ID not found.")
    return updated


class HotspotCandidateDecision(BaseModel):
    status: Literal["accepted", "rejected", "closed", "pending_operational_review"]
    review_reason: str = Field(..., min_length=1, max_length=2000)
    expected_status: Literal["accepted", "pending_operational_review", "rejected", "closed"] = Field(
        ...,
        description="Candidate state the reviewer saw; stale decisions are refused with 409.",
    )


class HotspotCandidatePromotion(BaseModel):
    promotion_reason: str = Field(..., min_length=1, max_length=2000)
    expected_status: Literal["accepted", "pending_operational_review", "rejected", "closed"] = Field(
        "accepted",
        description="Candidate state the officer reviewed; stale requests are refused with 409.",
    )


@app.get("/reports/{report_id}/image")
def get_report_image(
    report_id: str,
    user: UserContext = Depends(require_staff_image),
) -> FileResponse:
    """Serve a report image only after staff authorization and scope check."""
    scope_data = get_report_scope_data(report_id)
    if not scope_data:
        raise HTTPException(status_code=404, detail="Report image not found.")
    target = ResourceTarget(
        resource_type=ResourceType.REPORT_IMAGE,
        resource_id=report_id,
        zone=scope_data.get("detected_zone"),
        classification=DataClassification.OPERATIONAL,
    )
    decision = get_policy_engine().evaluate_resource(user, PolicyAction.READ_REPORT_IMAGE, target)
    if not decision.is_allowed:
        raise HTTPException(status_code=404, detail="Report image not found.")
    image_path = get_report_image_path(report_id)
    if image_path is None:
        raise HTTPException(status_code=404, detail="Report image not found.")
    media_type = {".jpg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}[image_path.suffix]
    return FileResponse(
        image_path,
        media_type=media_type,
        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"},
    )


@app.patch("/reports/{report_id}")
def update_report(
    report_id: str,
    update: ReportStatusUpdate,
    user: UserContext = Depends(require_staff_verify),
) -> Dict[str, Any]:
    """Update a citizen report verification state as an authorized staff role within scope."""
    scope_data = get_report_scope_data(report_id)
    if not scope_data:
        raise HTTPException(status_code=404, detail="Report ID not found.")
    target = ResourceTarget(
        resource_type=ResourceType.CITIZEN_REPORT,
        resource_id=report_id,
        zone=scope_data.get("detected_zone"),
        classification=DataClassification.OPERATIONAL,
    )
    decision = get_policy_engine().evaluate_resource(user, PolicyAction.VERIFY_REPORT, target)
    if not decision.is_allowed:
        raise HTTPException(status_code=404, detail="Report ID not found.")
    try:
        updated = update_report_status(
            report_id,
            update.status,
            update.admin_notes,
            verified_by=user.user_id,
            actor_type=user.actor_type,
            expected_status=update.expected_status,
        )
    except ReportConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ReportValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    if not updated:
        raise HTTPException(status_code=404, detail="Report ID not found.")

    # The AI assessment evidence stays UNVERIFIED and model-generated even when the
    # human just marked the report verified: human verification applies to the
    # report, never retroactively to the model's output.
    snapshot = _parse_ai_snapshot(updated.get("ai_assessment_snapshot"))
    vision_items = ([Evidence.for_vision_assessment(report_id, snapshot)]
                    if snapshot.get("ai_ran") and snapshot.get("success", True) else [])
    updated["evidence"] = build_workflow_evidence(
        capability=Capability.CITIZEN_REPORT,
        intent=Intent.OPERATIONAL_ACTION,
        user=user,
        evidence_items=[
            Evidence.for_citizen_report(
                report_id=report_id,
                verification_status=REPORT_STATUS_TO_VERIFICATION.get(
                    updated.get("status"), VerificationStatus.UNVERIFIED
                ),
            ),
            *vision_items,
        ],
        policy_decision=decision,
    )
    return updated


@app.get("/reports/{report_id}/events")
def get_report_events(
    report_id: str,
    user: UserContext = Depends(require_staff_view),
) -> Dict[str, Any]:
    """Return the append-only audit trail for a citizen report (staff only, within scope)."""
    scope_data = get_report_scope_data(report_id)
    if not scope_data:
        raise HTTPException(status_code=404, detail="Report ID not found.")
    target = ResourceTarget(
        resource_type=ResourceType.REPORT_EVENT,
        resource_id=report_id,
        zone=scope_data.get("detected_zone"),
        classification=DataClassification.OPERATIONAL,
    )
    decision = get_policy_engine().evaluate_resource(user, PolicyAction.READ_REPORT_EVENTS, target)
    if not decision.is_allowed:
        raise HTTPException(status_code=404, detail="Report ID not found.")
    events = list_report_events(report_id)
    if not events:
        raise HTTPException(status_code=404, detail="Report ID not found.")
    return {"report_id": report_id, "events": events, "count": len(events)}


# ── Non-authoritative operational hotspot candidates (Phase 7F.1 / Phase 7G) ──
def _filter_hotspot_link(candidate: Dict[str, Any], user: UserContext) -> None:
    """Authorize joined hotspot provenance independently of its mutable source."""
    hotspot_zone = candidate.pop("operational_hotspot_zone", None)
    hotspot_id = candidate.get("operational_hotspot_id")
    if hotspot_id is None:
        return
    target = ResourceTarget(
        resource_type=ResourceType.OPERATIONAL_GIS,
        resource_id=hotspot_id,
        zone=hotspot_zone,
        classification=DataClassification.OPERATIONAL,
    )
    if not get_policy_engine().evaluate_resource(
        user, PolicyAction.READ_OPERATIONAL_GIS, target
    ).is_allowed:
        for field in (
            "operational_hotspot_id", "promotion_status", "promotion_reason",
            "promoted_by", "promoted_at",
        ):
            candidate[field] = None


def _candidate_for_authorized_user(
    candidate_id: str,
    user: UserContext,
    action: PolicyAction = PolicyAction.READ_HOTSPOT_CANDIDATE,
) -> Tuple[Dict[str, Any], Any]:
    """Load a candidate and fail closed when its canonical source is unavailable or out of scope.

    *action* is the policy action actually being performed. A mutation passes its own
    action so the decision is evaluated against the stored candidate, rather than
    inheriting a read-scoped verdict. Every denial returns the same non-enumerating
    404 as a nonexistent candidate.

    Returns ``(candidate, policy_decision)``. The real decision is returned so the
    evidence surface can carry the actual authorization that permitted the request
    instead of fabricating one.
    """
    try:
        candidate = get_candidate(candidate_id)
    except CandidateNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Hotspot candidate not found.") from exc
    current_source_status = source_report_status(candidate["source_report_id"])
    if current_source_status is None:
        # Do not expose an orphaned candidate to a caller who cannot resolve the
        # canonical report boundary. A normal candidate can become stale (for
        # example, dismissed), but its source row must still exist.
        raise HTTPException(status_code=404, detail="Hotspot candidate not found.")
    source_zone = source_report_zone(candidate["source_report_id"])
    target = ResourceTarget(
        resource_type=ResourceType.HOTSPOT_CANDIDATE,
        resource_id=candidate_id,
        zone=source_zone,
        classification=(
            DataClassification.AUTHORITATIVE
            if action == PolicyAction.PROMOTE_HOTSPOT_CANDIDATE
            else DataClassification.OPERATIONAL
        ),
        source_status=current_source_status,
    )
    decision = get_policy_engine().evaluate_resource(user, action, target)
    if not decision.is_allowed:
        raise HTTPException(status_code=404, detail="Hotspot candidate not found.")
    candidate["current_source_report_status"] = current_source_status
    _filter_hotspot_link(candidate, user)
    return candidate, decision


def _parse_ai_snapshot(raw: Any) -> Dict[str, Any]:
    """Decode the stored AI snapshot column, failing soft to an empty snapshot."""
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str) and raw:
        try:
            parsed = json.loads(raw)
        except (ValueError, TypeError):
            return {}
        return parsed if isinstance(parsed, dict) else {}
    return {}


def _candidate_evidence(candidate: Dict[str, Any]) -> List[Evidence]:
    """Internal (pre-filter) evidence describing one operational hotspot candidate.

    Preserves the distinctions the project depends on:
      citizen report  !=  operational candidate  !=  official surveillance, and
      human review of a candidate  !=  verification of anything.
    Per ADR 009 a candidate status never maps to a verification status. Both items
    therefore carry the SOURCE report's current verification; the admin decision is
    carried only as ``candidate_status`` metadata. The candidate keeps
    ``source_kind=CITIZEN_REPORT`` and is never AUTHORITATIVE.
    """
    source_verification = REPORT_STATUS_TO_VERIFICATION.get(
        candidate.get("current_source_report_status"), VerificationStatus.UNVERIFIED
    )
    source_report_id = candidate["source_report_id"]
    return [
        Evidence.for_hotspot_candidate(
            candidate_id=candidate["candidate_id"],
            source_report_id=source_report_id,
            verification_status=source_verification,
            candidate_status=candidate.get("status"),
        ),
        Evidence.for_citizen_report(
            report_id=source_report_id,
            verification_status=source_verification,
        ),
    ]


@app.post("/hotspot-candidates", status_code=201)
def create_hotspot_candidate(
    request: HotspotCandidateCreate,
    user: UserContext = Depends(require_candidate_create),
) -> Dict[str, Any]:
    """Manually propose operational review for a currently verified citizen report within scope."""
    source_zone = source_report_zone(request.source_report_id)
    source_status = source_report_status(request.source_report_id)
    target = ResourceTarget(
        resource_type=ResourceType.CITIZEN_REPORT,
        resource_id=request.source_report_id,
        zone=source_zone,
        classification=DataClassification.OPERATIONAL,
        source_status=source_status,
    )
    if source_status is None:
        raise HTTPException(status_code=404, detail="Source report not found.")
    decision = get_policy_engine().evaluate_resource(user, PolicyAction.READ_REPORT, target)
    if not decision.is_allowed:
        raise HTTPException(status_code=404, detail="Source report not found.")
    try:
        candidate = create_candidate(
            request.source_report_id,
            request.creation_reason,
            created_by=user.user_id,
        )
    except CandidateSourceIneligibleError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except CandidateConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except CandidateError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    candidate["evidence"] = build_workflow_evidence(
        capability=Capability.HOTSPOT_CANDIDATE,
        intent=Intent.OPERATIONAL_ACTION,
        user=user,
        evidence_items=_candidate_evidence(candidate),
        policy_decision=decision,
    )
    return candidate


def _collect_authorized(fetch, accept, limit: int, batch: int = 200) -> list:
    """Page through stable-ordered rows until ``limit`` ones pass authorization.

    LIMIT must not run before the policy check, or newer out-of-scope rows would
    crowd eligible older ones out of the page. ``accept`` returns the item to
    keep, or None to drop it.
    """
    # ponytail: offset paging; concurrent inserts can shift a scan, keyset paging if that matters
    out: list = []
    offset = 0
    while len(out) < limit:
        rows = fetch(batch, offset)
        for row in rows:
            item = accept(row)
            if item is not None:
                out.append(item)
                if len(out) >= limit:
                    break
        if len(rows) < batch:
            break
        offset += batch
    return out


@app.get("/hotspot-candidates")
def get_hotspot_candidates(
    limit: int = Query(50, ge=1, le=100),
    user: UserContext = Depends(require_candidate_view),
) -> Dict[str, Any]:
    """List candidate metadata for staff permitted to access operational data within scope."""
    policy = get_policy_engine()

    def accept(candidate):
        current_source_status = source_report_status(candidate["source_report_id"])
        if current_source_status is None:
            return None
        source_zone = source_report_zone(candidate["source_report_id"])
        target = ResourceTarget(
            resource_type=ResourceType.HOTSPOT_CANDIDATE,
            resource_id=candidate["candidate_id"],
            zone=source_zone,
            classification=DataClassification.OPERATIONAL,
            source_status=current_source_status,
        )
        if not policy.evaluate_resource(user, PolicyAction.READ_HOTSPOT_CANDIDATE, target).is_allowed:
            return None
        candidate["current_source_report_status"] = current_source_status
        _filter_hotspot_link(candidate, user)
        return candidate

    candidates = _collect_authorized(
        lambda n, off: list_candidates(limit=n, offset=off), accept, limit
    )
    return {"candidates": candidates, "count": len(candidates)}


@app.get("/hotspot-candidates/{candidate_id}")
def get_hotspot_candidate(
    candidate_id: str,
    user: UserContext = Depends(require_candidate_view),
) -> Dict[str, Any]:
    """Return one operational candidate, never its photo/location/AI snapshot."""
    candidate, decision = _candidate_for_authorized_user(candidate_id, user)
    candidate["evidence"] = build_workflow_evidence(
        capability=Capability.HOTSPOT_CANDIDATE,
        intent=Intent.OPERATIONAL_ACTION,
        user=user,
        evidence_items=_candidate_evidence(candidate),
        policy_decision=decision,
    )
    return candidate


@app.post("/hotspot-candidates/{candidate_id}/decision")
def decide_hotspot_candidate(
    candidate_id: str,
    request: HotspotCandidateDecision,
    user: UserContext = Depends(require_candidate_review),
) -> Dict[str, Any]:
    """Apply an admin-authorized candidate transition after source revalidation and scope check."""
    # Resolve first so a missing or out-of-scope source cannot be treated as an operable
    # object, and evaluate the REVIEW action itself against the stored candidate.
    _, decision = _candidate_for_authorized_user(
        candidate_id, user, PolicyAction.REVIEW_HOTSPOT_CANDIDATE
    )
    try:
        candidate = decide_candidate(
            candidate_id,
            request.status,
            request.review_reason,
            reviewed_by=user.user_id,
            actor_type=user.actor_type,
            expected_status=request.expected_status,
        )
    except CandidateNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Hotspot candidate not found.") from exc
    except CandidateSourceIneligibleError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except CandidateConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except CandidateError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    # A human decision about a candidate is not an AI assessment and is not official
    # surveillance: the candidate stays source_kind=CITIZEN_REPORT at OPERATIONAL.
    candidate["evidence"] = build_workflow_evidence(
        capability=Capability.HOTSPOT_CANDIDATE,
        intent=Intent.OPERATIONAL_ACTION,
        user=user,
        evidence_items=_candidate_evidence(candidate),
        policy_decision=decision,
    )
    return candidate


@app.post("/hotspot-candidates/{candidate_id}/promote", status_code=201)
def promote_hotspot_candidate(
    candidate_id: str,
    request: HotspotCandidatePromotion,
    user: UserContext = Depends(require_candidate_promotion),
) -> Dict[str, Any]:
    """Explicitly create an authoritative operational hotspot from an accepted candidate."""
    _candidate_for_authorized_user(
        candidate_id, user, PolicyAction.PROMOTE_HOTSPOT_CANDIDATE
    )
    try:
        return promote_candidate(
            candidate_id,
            request.promotion_reason,
            promoted_by=user.user_id,
            actor_type=user.actor_type,
            expected_status=request.expected_status,
        )
    except CandidateNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Hotspot candidate not found.") from exc
    except CandidatePromotionConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except CandidateError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/hotspot-candidates/{candidate_id}/events")
def get_hotspot_candidate_events(
    candidate_id: str,
    user: UserContext = Depends(require_candidate_view),
) -> Dict[str, Any]:
    """Return an authorized candidate's append-only operational audit trail."""
    candidate, _decision = _candidate_for_authorized_user(candidate_id, user)
    events = list_candidate_events(candidate_id)
    if candidate.get("operational_hotspot_id") is None:
        # Promotion audit carries the hotspot's protected actor/time/reason too.
        events = [event for event in events if event["event_type"] != "candidate_promoted"]
    return {
        "candidate_id": candidate["candidate_id"],
        "events": events,
        "count": len(events),
    }


@app.get("/operational/hotspot-candidates/gis", deprecated=True)
@app.get("/operational/hotspots/gis")
def get_operational_hotspots_gis(
    status: Optional[Literal["promoted"]] = Query(
        None, description="Optional authoritative hotspot status filter"
    ),
    zone: Optional[str] = Query(None, description="Filter by detected zone"),
    limit: int = Query(100, ge=1, le=500, description="Maximum number of authoritative hotspot records to return"),
    user: UserContext = Depends(require_operational_gis),
) -> Dict[str, Any]:
    """
    Staff-only operational GIS sourced exclusively from authoritative operational hotspots.

    Authorization:
        - Authenticated staff with VIEW_OPERATIONAL_GIS permission and OPERATIONAL data classification access.
        - Server-side jurisdiction scope enforcement (user.scope_zones).

    Data Boundary:
        - Only explicitly promoted rows in operational_hotspots are returned.
        - Accepted/pending/rejected/closed candidates are never hotspot records.
        - Coordinates are the immutable promotion-time snapshot and are revalidated before plotting.
        - Scope uses the hotspot's stored jurisdiction snapshot, never the current report zone.
        - Zero writes or reads to synthetic demo hotspots.db.
        - Citizen PII, user query text, image URLs, and credentials are never exposed.
    """
    policy = get_policy_engine()
    decisions = []

    def accept(hotspot):
        detected_zone = hotspot.get("detected_zone")
        target = ResourceTarget(
            resource_type=ResourceType.OPERATIONAL_GIS,
            resource_id=hotspot.get("operational_hotspot_id"),
            zone=detected_zone,
            classification=DataClassification.OPERATIONAL,
        )
        gis_decision = policy.evaluate_resource(user, PolicyAction.READ_OPERATIONAL_GIS, target)
        if not gis_decision.is_allowed:
            return None
        decisions.append(gis_decision)
        return hotspot

    hotspots = _collect_authorized(
        lambda n, off: list_operational_hotspots(limit=n, offset=off, zone=zone), accept, limit
    )
    last_decision = decisions[-1] if decisions else None
    authorized_zones = []
    for hotspot in hotspots:
        detected_zone = hotspot.get("detected_zone")
        if detected_zone is not None and detected_zone not in authorized_zones:
            authorized_zones.append(detected_zone)

    mapped_count = sum(1 for hotspot in hotspots if hotspot.get("has_coordinates"))
    unmapped_count = len(hotspots) - mapped_count

    # Evidence is derived ONLY from hotspots that already passed per-resource
    # authorization above, so an out-of-scope zone can never appear here. The GIS
    # evidence factory carries a zone label and no coordinates by construction.
    return {
        "hotspots": hotspots,
        "count": len(hotspots),
        "mapped_count": mapped_count,
        "unmapped_count": unmapped_count,
        "source": "operational_hotspots",
        "status": status or "promoted",
        "evidence": build_workflow_evidence(
            capability=Capability.OPERATIONAL_GIS,
            intent=Intent.OPERATIONAL_ACTION,
            user=user,
            evidence_items=[Evidence.for_gis_data(z) for z in authorized_zones],
            policy_decision=last_decision,
        ),
    }


@app.get("/public/operational-hotspots/gis")
def get_public_operational_hotspots_gis() -> Dict[str, Any]:
    """Return no operational records until explicit publication governance exists.

    Promotion establishes an authoritative *operational* hotspot only. It is not a
    publication decision. The current schema has no public-visibility state or
    separately audited publication action, so this boundary fails closed without
    reading or projecting operational_hotspots at all.
    """
    return {
        "hotspots": [],
        "count": 0,
        "mapped_count": 0,
        "unmapped_count": 0,
        "source": "operational_hotspots_public",
        "publication_status": "not_configured",
        "detail": (
            "Operational hotspot promotion does not publish records to public GIS. "
            "A separate explicit publication decision is required."
        ),
    }


# ── Structured Hotspots Map Data Endpoint (Phase 5.1) — synthetic/demo source ──
@app.get("/api/hotspots", response_model=OfficialHotspotsResponse)
@app.get("/hotspots", response_model=OfficialHotspotsResponse)
async def get_official_hotspots(
    zone: Optional[str] = Query(None, description="Filter by municipal administrative zone"),
    risk_level: Optional[Literal["High", "Medium", "Low", "high", "medium", "low"]] = Query(
        None, description="Filter by risk classification"
    ),
    ward_id: Optional[int] = Query(None, ge=1, le=100, description="Filter by ward ID"),
    latest_only: bool = Query(True, description="Return only the latest surveillance survey per ward"),
    limit: int = Query(100, ge=1, le=1000, description="Maximum number of records to return"),
) -> Dict[str, Any]:
    """
    Read-only endpoint returning structured hotspot records from hotspots.db.

    Provenance:
        - hotspots.db is SYNTHETIC/DEMO data generated by src/seed_db.py (random.seed(42)).
          It is NOT authoritative Nashik Municipal Corporation surveillance data, and the
          response `source` field reports it as such.

    Data Boundary Enforcement:
        - Reads exclusively from the structured records in hotspots.db.
        - Never queries reports.db or unverified citizen inputs.
        - Exposes only epidemiological surveillance data, not internal RAG/system diagnostics.
    """
    try:
        return await run_in_threadpool(
            get_official_hotspots_data,
            zone=zone,
            risk_level=risk_level,
            ward_id=ward_id,
            latest_only=latest_only,
            limit=limit,
        )
    except sqlite3.OperationalError as exc:
        logger.warning("Hotspots database unavailable (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=503,
            detail="Official hotspots database is unavailable or uninitialized.",
        ) from exc
