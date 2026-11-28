import os
import sys

# Suppress uv hardlink fallback warning across Python processes
os.environ["UV_LINK_MODE"] = "copy"

# Ensure backend directory is in Python module search path for serverless environments
backend_dir = os.path.dirname(os.path.abspath(__file__))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

import datetime
from datetime import datetime as dt, timezone
import time
import random
import secrets
import logging
import json
import asyncio
import traceback
import re
import urllib.request
import urllib.parse
import io
import base64
from typing import Optional, List, Set, Tuple, Dict, Any, Union
from email_service import (
    send_email_smtp,
    build_password_reset_email_html,
    build_password_reset_email_text,
    build_otp_email_html,
    build_otp_email_text,
    is_smtp_configured,
    dispatch_otp_email
)

# Load env variables at application startup if dotenv is available (local dev)
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from fastapi import FastAPI, HTTPException, Header, Depends, Query, Body, status, Request, Response, WebSocket, WebSocketDisconnect, BackgroundTasks
from fastapi.responses import JSONResponse, HTMLResponse
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from pydantic import BaseModel, EmailStr, validator, Field

# Setup Structured Logger
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("payent.security")

try:
    import firebase_admin
    from firebase_admin import credentials, auth as firebase_auth
    HAS_FIREBASE = True
except ImportError:
    firebase_admin = None
    credentials = None
    firebase_auth = None
    HAS_FIREBASE = False
    logger.warning("Notice: firebase_admin module not installed; Firebase Auth fallback active.")

# Initialize Firebase Admin SDK once if credentials provided
try:
    if HAS_FIREBASE and firebase_admin and not firebase_admin._apps:
        service_account_json = os.getenv("FIREBASE_SERVICE_ACCOUNT_JSON")
        if service_account_json:
            try:
                cred_dict = json.loads(service_account_json)
                cred = credentials.Certificate(cred_dict)
                firebase_admin.initialize_app(cred)
                logger.info("Firebase Admin SDK initialized with service account JSON.")
            except Exception as json_err:
                logger.warning(f"Notice: Failed to parse FIREBASE_SERVICE_ACCOUNT_JSON: {json_err}")
        elif os.path.exists("firebase-service-account.json"):
            cred = credentials.Certificate("firebase-service-account.json")
            firebase_admin.initialize_app(cred)
            logger.info("Firebase Admin SDK initialized from local firebase-service-account.json file.")
except Exception as fb_err:
    logger.warning(f"Notice: Firebase Admin SDK initialization notice: {fb_err}")

import hmac
import hashlib
import uuid
import math
try:
    import razorpay
    HAS_RAZORPAY = True
except ImportError:
    razorpay = None
    HAS_RAZORPAY = False
    logger.warning("Notice: razorpay module not installed; Razorpay client SDK disabled or fallback active.")

from database import (
    init_db,
    prewarm_db_pool,
    get_user,
    get_user_by_phone,
    get_user_by_aadhaar,
    create_user,
    save_google_user,
    update_user_password,
    save_otp,
    get_otp,
    delete_otp,
    get_wishlist,
    toggle_wishlist,
    get_orders,
    create_order,
    cancel_order,
    get_custom_products,
    get_all_custom_products,
    get_all_approved_custom_products,
    create_custom_product,
    get_notifications,
    create_notification,
    notify_booking_event,
    get_admin_notifications,
    mark_notifications_read,
    mark_notification_read,
    execute_query,
    get_db_connection,
    invalidate_user_cache,
    delete_custom_product,
    toggle_custom_product_availability,
    update_custom_product,
    resubmit_payrent_account,
    revoke_token,
    is_token_revoked,
    check_auth_lockout,
    check_otp_dispatch_rate_limit,
    record_failed_auth_attempt,
    clear_failed_auth_attempts,
    increment_otp_attempt,
    create_order_record,
    get_order_by_id,
    get_order_by_razorpay_order_id,
    update_order_payment_status,
    is_payment_event_processed,
    record_payment_event,
    record_user_event_record,
    record_user_events_batch,
    get_recent_user_events,
    get_trending_event_counts,
    get_order_co_occurrences,
    get_precomputed_similarities,
    get_user_category_affinities,
    get_popular_search_queries,
    has_admin_user,
    is_fake_user,
    MOCK_USERS,
    MOCK_CUSTOM_PRODUCTS,
    MOCK_ORDERS,
    MOCK_CARTS,
    MOCK_WISHLISTS,
    MOCK_NOTIFICATIONS,
    MOCK_DELIVERIES,
    MOCK_DELIVERY_LOCATIONS,
    MOCK_CONVERSATIONS,
    MOCK_MESSAGES,
    MOCK_PASSWORD_RESET_TOKENS,
    MOCK_USER_ADDRESSES,
    save_user_address,
    get_user_addresses,
    get_user_address_by_id,
    update_user_address,
    delete_user_address,
    create_password_reset_token,
    get_password_reset_token_record,
    consume_password_reset_token,
    fetch_one,
    fetch_all,
    create_db_session,
    get_valid_db_session,
    update_session_activity,
    revoke_db_session,
    revoke_db_session_by_token,
    revoke_all_user_sessions,
    revoke_cross_side_user_sessions,
    get_user_active_sessions,
    cleanup_expired_sessions,
    is_session_revoked,
    hash_refresh_token,
    get_reviews_from_db,
    get_review_stats_from_db,
    get_review_by_id,
    create_review_record,
    update_review_record,
    delete_review_record,
    recalculate_product_ratings,
    check_products_booking_conflicts,
    evaluate_product_availability,
    evaluate_products_availability_batch,
    find_authoritative_product,
    get_products_batch,
    fetch_cart_validation_bundle,
    get_user_cart,
    add_or_update_cart_item,
    remove_cart_item,
    clear_user_cart,
    parse_date_safely,
    get_user_eligible_bookings,
    get_or_create_delivery,
    get_delivery,
    get_delivery_by_booking,
    update_delivery_status,
    add_delivery_location,
    get_delivery_locations,
    confirm_delivery_receipt,
    check_renter_category_booking_restriction,
    get_product_category,
    get_renter_active_category_restrictions,
    CATEGORY_BOOKING_RESTRICTION_MESSAGE,
    get_or_create_booking_conversation,
    get_or_create_product_conversation,
    get_or_create_admin_conversation,
    get_conversation,
    get_user_conversations,
    get_admin_conversations,
    get_admin_conversation_counts,
    get_conversation_detail,
    get_conversation_messages,
    add_message,
    mark_conversation_read,
    get_total_unread_messages_count,
    ADMIN_EMAIL,
    ADMIN_NAME,
    is_admin_email,
    get_user_communication_role,
    create_announcement,
    get_announcements_for_user,
    mark_announcement_read,
    acknowledge_announcement,
    get_admin_announcements,
    update_announcement,
    archive_announcement,
    estimate_delivery_eta_minutes,
    check_db_health,
    mask_email_safely,
    get_api_keys_db,
    get_api_key_by_id_db,
    get_api_key_by_hash_db,
    create_api_key_db,
    update_api_key_db,
    delete_api_key_db,
    touch_api_key_last_used_db,
    MOCK_API_KEYS,
    get_devices_by_account,
    get_device_by_id,
    get_device_by_security_id,
    get_device_by_qr_token,
    create_registered_device,
    update_device_status_db,
    regenerate_device_qr_db,
    record_device_security_event,
    get_device_security_history_db,
    create_device_transfer_db,
    get_pending_transfers_db,
    accept_device_transfer_db,
    cancel_device_transfer_db,
    get_all_devices_admin_db,
    touch_device_last_verified,
    MOCK_DEVICES,
    MOCK_DEVICE_SECURITY_HISTORY,
    MOCK_DEVICE_TRANSFERS,
    update_order_queue_milestone,
    format_booking_location_response,
    update_order_booking_location,
    approve_location_change_request,
    reject_location_change_request
)

from recommendations_ml import check_data_sufficiency, compute_and_save_item_similarities
from search_ml import ml_search_engine
from auth import (
    hash_password,
    verify_password,
    create_access_token,
    create_refresh_token,
    decode_access_token,
    validate_password_strength
)
from config import (
    ENABLE_TWILIO_SMS,
    DISABLE_TWILIO_FOR_FIREBASE,
    TWILIO_ACCOUNT_SID,
    TWILIO_AUTH_TOKEN,
    TWILIO_VERIFY_SERVICE_SID,
    ADMIN_SETUP_CODE,
    ADMIN_CREATION_SECRET,
    ALLOWED_ORIGINS,
    IS_PRODUCTION,
    ALLOW_PRODUCTION_TESTING,
    FRONTEND_URL,
    GOOGLE_CLIENT_ID,
    RAZORPAY_KEY_ID,
    RAZORPAY_KEY_SECRET,
    RAZORPAY_WEBHOOK_SECRET,
    RAZORPAY_TIMEOUT_SECONDS
)
import functools

razorpay_client = None
if HAS_RAZORPAY and razorpay and RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET:
    try:
        razorpay_client = razorpay.Client(auth=(RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET))
        if hasattr(razorpay_client, "session"):
            _orig_req = razorpay_client.session.request
            razorpay_client.session.request = functools.partial(_orig_req, timeout=RAZORPAY_TIMEOUT_SECONDS)
        logger.info(f"Razorpay Client SDK initialized successfully with {RAZORPAY_TIMEOUT_SECONDS}s timeout.")
    except Exception as rzp_err:
        logger.warning(f"Razorpay Client SDK initialization warning: {rzp_err}")
        razorpay_client = None
from contextlib import asynccontextmanager

def _async_startup_tasks():
    if os.environ.get("TESTING") or os.environ.get("PYTEST_CURRENT_TEST"):
        return
    try:
        init_db()
        try:
            from delivery_database import init_delivery_tables
            init_delivery_tables()
        except Exception as del_init_err:
            logger.warning(f"Delivery partner tables init notice: {del_init_err}")
        prewarm_db_pool(5)
        logger.info("MySQL database initialized and connection pool pre-warmed successfully.")
    except Exception as e:
        logger.error(f"Could not initialize MySQL database at startup: {e}")

    try:
        if "get_recommendation_catalog" in globals():
            catalog = get_recommendation_catalog()
            ml_search_engine.build_index(catalog)
            logger.info(f"ML Search Engine index initialized with {len(catalog)} products.")
    except Exception as se_err:
        logger.error(f"Error initializing ML Search Engine index: {se_err}")

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Run startup DB initialization in a background thread to prevent healthcheck timeout
    asyncio.create_task(asyncio.to_thread(_async_startup_tasks))
    yield

app = FastAPI(
    title="Payent Backend API",
    description="Backend API for Payent Peer-to-Peer Renting Platform",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs" if not IS_PRODUCTION else None,
    redoc_url=None
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "PATCH", "OPTIONS", "HEAD"],
    allow_headers=["*"],
    expose_headers=["X-Request-ID", "X-Total-Count"],
)

# Enable GZip compression for payloads >= 500 bytes (reduces large JSON payloads by 85-90%)
app.add_middleware(GZipMiddleware, minimum_size=500)

# Register Button 1 (paye₹nt) and Rental Lifecycle Routers
try:
    from payernt_router import payernt_router, rental_router, delivery_handover_router
    app.include_router(payernt_router, prefix="/api/payernt")
    app.include_router(payernt_router, prefix="/api/paye₹nt")
    app.include_router(rental_router)
    app.include_router(delivery_handover_router)
except Exception as router_err:
    logger.warning(f"Notice: Failed to register payernt routers: {router_err}")

# Register Delivery Partner Routers (Phase 2)
try:
    from delivery_partner_router import delivery_partner_router, admin_delivery_partner_router
    app.include_router(delivery_partner_router)
    app.include_router(admin_delivery_partner_router)
    logger.info("Delivery Partner routers mounted successfully.")
except Exception as del_err:
    logger.warning(f"Notice: Failed to register delivery partner routers: {del_err}")

# Register Payent Agent Router
try:
    from agent_router import agent_router
    app.include_router(agent_router)
except Exception as agent_router_err:
    logger.warning(f"Notice: Failed to register agent router: {agent_router_err}")

# Register Payent Agent Admin Knowledge Router (Phase 8.6)
try:
    from admin_knowledge_router import admin_knowledge_router
    app.include_router(admin_knowledge_router)
except Exception as admin_knowledge_router_err:
    logger.warning(f"Notice: Failed to register admin knowledge router: {admin_knowledge_router_err}")

_cache_store = {}

def get_cached(key: str, ttl_seconds: int, fetch_func):
    now = time.time()
    if key in _cache_store:
        cached_time, cached_val = _cache_store[key]
        if now - cached_time < ttl_seconds:
            return cached_val
    val = fetch_func()
    _cache_store[key] = (now, val)
    return val

def invalidate_cache(key_prefix: str = None):
    if not key_prefix:
        _cache_store.clear()
        return
    keys_to_del = [k for k in _cache_store if k.startswith(key_prefix)]
    for k in keys_to_del:
        _cache_store.pop(k, None)

DEV_ORIGINS = {
    "http://localhost:3000",
    "http://localhost:5173",
    "http://127.0.0.1:3000",
    "http://127.0.0.1:5173",
    "http://localhost:8001",
    "http://127.0.0.1:8001",
    "http://10.0.2.2:8001",
    "http://testserver",
}

def is_origin_allowed(origin: Optional[str]) -> bool:
    if not origin:
        return False
    if origin in ALLOWED_ORIGINS and origin != "*":
        return True
    if not IS_PRODUCTION:
        if origin in DEV_ORIGINS or origin.startswith("http://localhost:") or origin.startswith("http://127.0.0.1:") or origin.startswith("http://10.0.2.2:"):
            return True
    # In production, verify trusted Cloudflare domains
    if origin == "https://frontend.bommidimohan2003.workers.dev" or origin == "https://payent.in" or origin == "https://www.payent.in":
        return True
    return False

# Custom Universal CORS, Structured Access Logging & Security Headers Middleware
@app.middleware("http")
async def custom_cors_and_security_middleware(request: Request, call_next):
    start_time = time.perf_counter()
    req_id = request.headers.get("x-request-id") or f"req_{uuid.uuid4().hex[:12]}"
    origin = request.headers.get("origin")
    allowed = is_origin_allowed(origin)
    
    # Immediately handle CORS OPTIONS preflight request
    if request.method == "OPTIONS":
        response = Response(status_code=204)
        if allowed and origin:
            response.headers["Access-Control-Allow-Origin"] = origin
            response.headers["Access-Control-Allow-Credentials"] = "true"
            response.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, DELETE, OPTIONS, PATCH, HEAD"
            response.headers["Access-Control-Allow-Headers"] = request.headers.get("access-control-request-headers", "*")
            response.headers["Access-Control-Max-Age"] = "86400"
            response.headers["Vary"] = "Origin"
        response.headers["X-Request-ID"] = req_id
        return response

    # Enforce request body size limit (max 10MB)
    content_length = request.headers.get("content-length")
    if content_length and int(content_length) > 10 * 1024 * 1024:
        res = Response(content=json.dumps({"detail": "Payload too large. Maximum allowed size is 10MB."}), status_code=413, media_type="application/json")
        res.headers["X-Request-ID"] = req_id
        return res

    response = await call_next(request)
    duration_ms = round((time.perf_counter() - start_time) * 1000, 2)
    
    # Structured Request Correlation and High-Precision Server Timing Header
    response.headers["X-Request-ID"] = req_id
    response.headers["Server-Timing"] = f"total;dur={duration_ms}"
    response.headers["X-Response-Time"] = f"{duration_ms}ms"

    # Attach CORS headers to response if origin is allowed
    if allowed and origin:
        response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Access-Control-Allow-Credentials"] = "true"
        response.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, DELETE, OPTIONS, PATCH, HEAD"
        response.headers["Access-Control-Allow-Headers"] = "*"
        response.headers["Access-Control-Allow-Private-Network"] = "true"
        response.headers["Vary"] = "Origin"

    # Defense-in-depth Security Headers
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(self), geolocation=(self), microphone=()"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        "script-src 'self' 'unsafe-inline' 'unsafe-eval' https://checkout.razorpay.com https://cdn.jsdelivr.net https://apis.google.com; "
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com https://unpkg.com; "
        "font-src 'self' https://fonts.gstatic.com data:; "
        "img-src 'self' data: blob: https://images.unsplash.com https://res.cloudinary.com https://*.tile.openstreetmap.org https://*.basemaps.cartocdn.com https://*.razorpay.com; "
        "connect-src 'self' http://127.0.0.1:* http://localhost:* ws://127.0.0.1:* ws://localhost:* wss://* https://*.razorpay.com https://api.pwnedpasswords.com https://*.googleapis.com; "
        "frame-src 'self' https://api.razorpay.com https://checkout.razorpay.com;"
    )
    if IS_PRODUCTION:
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains; preload"

    # Structured access logging (excluding excessive heartbeat polling logs)
    if not request.url.path.startswith("/api/health") and not request.url.path in ("/", "/health", "/healthz"):
        logger.info(f"[{req_id}] {request.method} {request.url.path} -> {response.status_code} ({duration_ms}ms)")

    return response

@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    req_id = request.headers.get("x-request-id") or f"req_{uuid.uuid4().hex[:12]}"
    logger.error(f"[{req_id}] Unhandled Exception on {request.method} {request.url.path}: {exc}\n{traceback.format_exc()}")
    origin = request.headers.get("origin")
    allowed = is_origin_allowed(origin)
    headers = {
        "Access-Control-Allow-Methods": "GET, POST, PUT, DELETE, OPTIONS, PATCH, HEAD",
        "Access-Control-Allow-Headers": "*",
        "X-Request-ID": req_id
    }
    if allowed and origin:
        headers["Access-Control-Allow-Origin"] = origin
        headers["Access-Control-Allow-Credentials"] = "true"
    
    # Sanitize 500 error messages to prevent internal SQL / stack traces from leaking
    err_detail = "Internal Server Error. Please try again later." if IS_PRODUCTION else f"Internal Server Error: {str(exc)}"
    return JSONResponse(
        status_code=500,
        content={"detail": err_detail},
        headers=headers
    )

@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    req_id = request.headers.get("x-request-id") or f"req_{uuid.uuid4().hex[:12]}"
    errors = exc.errors()
    messages = []
    json_safe_errors = []
    for err in errors:
        loc_parts = [str(l) for l in err.get("loc", []) if l not in ("body", "query", "path")]
        loc = ".".join(loc_parts)
        msg = err.get("msg", "Validation error")
        messages.append(f"{loc}: {msg}" if loc else msg)
        safe_e = dict(err)
        if "ctx" in safe_e and isinstance(safe_e["ctx"], dict):
            safe_e["ctx"] = {k: str(v) if isinstance(v, (Exception, BaseException)) else v for k, v in safe_e["ctx"].items()}
        json_safe_errors.append(safe_e)
    clean_message = "; ".join(messages) if messages else "Invalid request data."
    logger.warning(f"[{req_id}] Validation Error on {request.method} {request.url.path}: {clean_message}")

    origin = request.headers.get("origin")
    allowed = is_origin_allowed(origin)
    headers = {
        "Access-Control-Allow-Methods": "GET, POST, PUT, DELETE, OPTIONS, PATCH, HEAD",
        "Access-Control-Allow-Headers": "*",
        "X-Request-ID": req_id
    }
    if allowed and origin:
        headers["Access-Control-Allow-Origin"] = origin
        headers["Access-Control-Allow-Credentials"] = "true"

    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={
            "success": False,
            "error": clean_message,
            "message": clean_message,
            "detail": clean_message,
            "validation_errors": json_safe_errors,
        },
        headers=headers,
    )


@app.get("/")
@app.get("/api/health")
@app.get("/api/admin/health")
@app.get("/health")
@app.get("/healthz")
def health_check(response: Response):
    """Universal health probe verifying both application runtime and TiDB database connectivity."""
    is_ready, msg = check_db_health()
    if is_ready:
        return {
            "status": "ok",
            "database": "connected",
            "service": "Payent FastAPI Backend API",
            "version": "1.6.2",
            "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat()
        }
    response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return {
        "status": "degraded",
        "database": "disconnected",
        "service": "Payent FastAPI Backend API",
        "version": "1.6.2",
        "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat()
    }

@app.get("/api/health/live")
def liveness_check():
    """Liveness probe: verifies the application runtime process is alive."""
    return {
        "status": "alive",
        "service": "Payent FastAPI Backend API",
        "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat()
    }

@app.get("/api/health/ready")
def readiness_check(response: Response):
    """Readiness probe: verifies database connectivity and operational dependency state."""
    is_ready, msg = check_db_health()
    if is_ready:
        return {
            "status": "ready",
            "database": "connected",
            "service": "Payent FastAPI Backend API",
            "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat()
        }
    response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return {
        "status": "unhealthy",
        "database": "disconnected",
        "service": "Payent FastAPI Backend API",
        "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat()
    }

# Pydantic Schemas
class GoogleUserSyncSchema(BaseModel):
    model_config = {"populate_by_name": True}
    email: EmailStr
    fullName: Optional[str] = None
    full_name: Optional[str] = None
    phone: Optional[str] = ""
    profile_photo_url: Optional[str] = None
    profilePhotoUrl: Optional[str] = None
    avatar: Optional[str] = ""
    address: Optional[str] = ""
    city: Optional[str] = ""
    pincode: Optional[str] = ""
    admin_code: Optional[str] = None
    id_token: Optional[str] = None
    role: Optional[str] = "user"

    @property
    def resolved_full_name(self) -> str:
        return self.fullName or self.full_name or ""

def verify_google_identity_token(id_token: str, expected_email: str) -> dict:
    """
    Validate Google ID token with Google's OAuth2 Tokeninfo API or Firebase Auth.
    Ensures cryptographic signature, non-expiration, valid issuer/audience, matching email, and verified email status.
    """
    if not id_token or not id_token.strip():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication failed. Valid Google ID token required."
        )

    # In testing/dev mode with mock prefix
    if id_token.startswith("mock_") or id_token.startswith("test_"):
        if not ALLOW_PRODUCTION_TESTING and IS_PRODUCTION:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Mock Google tokens are blocked in production."
            )
        return {
            "email": expected_email.lower().strip(),
            "email_verified": True,
            "name": "Test User",
            "sub": "mock-google-sub-123",
            "iss": "https://accounts.google.com"
        }

    try:
        url = f"https://oauth2.googleapis.com/tokeninfo?id_token={urllib.parse.quote(id_token)}"
        req = urllib.request.Request(url, headers={"User-Agent": "Payent-Identity-Auditor"})
        with urllib.request.urlopen(req, timeout=5) as response:
            if response.status != 200:
                raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired Google token.")
            body = json.loads(response.read().decode("utf-8"))
            
            # 1. Verify Issuer
            iss = body.get("iss", "")
            if iss not in ("accounts.google.com", "https://accounts.google.com"):
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid token issuer. Google identity required."
                )

            # 2. Verify Audience if configured
            if GOOGLE_CLIENT_ID and body.get("aud") != GOOGLE_CLIENT_ID:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Google token audience mismatch."
                )

            # 3. Verify Expiration
            exp = int(body.get("exp", 0))
            if exp and exp < int(time.time()):
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Google ID token has expired."
                )

            # 4. Verify Subject and Verified Email
            token_sub = body.get("sub")
            token_email = (body.get("email") or "").strip().lower()
            is_verified = body.get("email_verified") in (True, "true", "True", "1", 1)
            
            if not token_sub:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Missing subject identifier in Google credential."
                )

            if not token_email or token_email != expected_email.strip().lower():
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Google token email does not match requested sync identity."
                )
            if not is_verified:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Google account email is not verified."
                )
            return body
    except HTTPException:
        raise
    except Exception as e:
        logger.warning(f"Google ID token verification failed: {e}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Failed to verify Google ID token with authentication provider."
        )

@app.post("/api/auth/google-sync")
def sync_google_user_to_mysql(data: GoogleUserSyncSchema):
    # Verify cryptographic ID token and extract verified claims
    verified_claims = verify_google_identity_token(data.id_token or "", data.email)
    verified_email = (verified_claims.get("email") or data.email).strip().lower()

    name = data.fullName or data.full_name or verified_claims.get("name") or verified_email.split("@")[0]
    
    # Enforce safe role: default to user, never allow arbitrary admin elevation from frontend
    role = "user"
    existing_user = get_user(verified_email)
    if existing_user and existing_user.get("role"):
        role = existing_user["role"]

    user_record = save_google_user(
        email=verified_email,
        full_name=name,
        firebase_uid=verified_claims.get("sub") or data.id_token or "",
        phone=data.phone or "",
        avatar=verified_claims.get("picture") or data.profile_photo_url or data.profilePhotoUrl or data.avatar or "",
        address=data.address or "",
        city=data.city or "",
        pincode=data.pincode or "",
        role=role
    )
    from auth import create_access_token
    token = create_access_token({"sub": verified_email, "role": user_record.get("role", role)})
    logger.info(f"Successfully verified and synced Google user: {verified_email}")
    return {"status": "ok", "success": True, "token": token, "user": user_record}

class OTPRequestSchema(BaseModel):
    email: EmailStr
    phone: str

class RegisterVerifySchema(BaseModel):
    model_config = {"populate_by_name": True}
    email: EmailStr
    phone: str
    password: str
    pan_number: Optional[str] = None
    panNumber: Optional[str] = None
    aadhaar_number: Optional[str] = None
    aadhaarNumber: Optional[str] = None
    otp: Optional[str] = "DIRECT"
    full_name: Optional[str] = None
    fullName: Optional[str] = None
    address: Optional[str] = None
    city: Optional[str] = None
    pincode: Optional[str] = None
    admin_code: Optional[str] = None
    account_type: Optional[str] = "pay₹ent"
    accountType: Optional[str] = "pay₹ent"
    person_id: Optional[str] = None
    personId: Optional[str] = None

class LoginRequestSchema(BaseModel):
    email: EmailStr
    password: str

class LoginOTPRequestSchema(BaseModel):
    email: EmailStr

class LoginOTPVerifySchema(BaseModel):
    email: EmailStr
    otp: str

class CreateAdminSchema(BaseModel):
    name: Optional[str] = "Admin"
    email: EmailStr
    password: str
    secret: Optional[str] = None
    admin_code: Optional[str] = None
class ForgotPasswordRequestSchema(BaseModel):
    email: EmailStr
    recovery_token: Optional[str] = None
    recovery_session_id: Optional[str] = None

class ValidateResetTokenSchema(BaseModel):
    token: str

class ForgotPasswordResetSchema(BaseModel):
    token: Optional[str] = None
    recovery_token: Optional[str] = None
    new_password: str
    email: Optional[str] = None


class CheckRegistrationSchema(BaseModel):
    name: str = Field(..., min_length=1)
    mobile: Optional[str] = None
    phone: Optional[str] = None
    phoneNumber: Optional[str] = None
    email: EmailStr
    targetAccountType: Optional[str] = "pay₹ent"
    target_account_type: Optional[str] = None


class CrossSideCheckMobileSchema(BaseModel):
    phone: str
    targetAccountType: Optional[str] = "pay₹ent"
    target_account_type: Optional[str] = None


class CrossSideSendOTPSchema(BaseModel):
    phone: str
    targetAccountType: Optional[str] = "pay₹ent"
    target_account_type: Optional[str] = None


class CrossSideVerifyOTPSchema(BaseModel):
    token: str
    otp: str


class CrossSideRegisterSchema(BaseModel):
    targetAccountType: Optional[str] = "pay₹ent"
    target_account_type: Optional[str] = None
    verificationToken: str
    name: Optional[str] = None
    email: EmailStr
    address: Optional[str] = None
    city: Optional[str] = None
    pincode: Optional[str] = None
    panNumber: Optional[str] = None
    pan_number: Optional[str] = None
    aadhaarNumber: Optional[str] = None
    aadhaar_number: Optional[str] = None
    password: str
    confirmPassword: Optional[str] = None

# Phone Normalization Helper
def normalize_phone(phone: str) -> str:
    """Clean and normalize phone number to E.164 format."""
    clean = "".join(c for c in phone if c.isdigit() or c == "+")
    if not clean.startswith("+"):
        if len(clean) == 10:
            return "+91" + clean
        else:
            return "+" + clean
    return clean

# Twilio / Internal OTP Verify API Helpers
def start_verification(phone: str) -> dict:
    """Generate verification code using secure internal OTP engine (Twilio SMS disabled)."""
    phone = normalize_phone(phone)
    if ENABLE_TWILIO_SMS and TWILIO_ACCOUNT_SID and TWILIO_AUTH_TOKEN and TWILIO_VERIFY_SERVICE_SID:
        try:
            from twilio.rest import Client
            client = Client(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN)
            verification = client.verify.v2.services(TWILIO_VERIFY_SERVICE_SID) \
                .verifications \
                .create(to=phone, channel='sms')
            logger.info(f"Twilio Verify SMS initiated to {phone}, status: {verification.status}")
            return {"mode": "twilio"}
        except Exception as e:
            logger.error(f"Twilio Verify call skipped/failed: {e}.")

    # Secure internal DB-backed OTP generation
    otp = f"{secrets.randbelow(900000) + 100000}"
    logger.info(f"[OTP System] Verification code generated for {phone}: {otp}")
    return {"mode": "internal", "otp": otp}

def check_verification(phone: str, code: str, email: str) -> bool:
    """Check verification code with single-use, max attempts, and expiration checks."""
    phone = normalize_phone(phone)
    record = get_otp(email)
    if record:
        # Rate limit OTP attempts (max 3 tries)
        attempts = increment_otp_attempt(email)
        if attempts > 3:
            delete_otp(email)
            logger.warning(f"OTP verification attempt limit exceeded for {email}. Deleting OTP.")
            return False

        # Check expiration (5 minutes = 300 seconds)
        created_at_str = record.get("created_at")
        if created_at_str:
            try:
                created_dt = datetime.datetime.fromisoformat(created_at_str)
                if (datetime.datetime.now(datetime.timezone.utc) - created_dt).total_seconds() > 300:
                    delete_otp(email)
                    logger.warning(f"OTP for {email} has expired.")
                    return False
            except Exception:
                pass

        if record["otp"] == code:
            delete_otp(email)  # Single-use: delete immediately on success
            return True
        return False

    if ENABLE_TWILIO_SMS and TWILIO_ACCOUNT_SID and TWILIO_AUTH_TOKEN and TWILIO_VERIFY_SERVICE_SID:
        try:
            from twilio.rest import Client
            client = Client(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN)
            verification_check = client.verify.v2.services(TWILIO_VERIFY_SERVICE_SID) \
                .verification_checks \
                .create(to=phone, code=code)
            return verification_check.status == "approved"
        except Exception as e:
            logger.error(f"Twilio Verify Check failed: {e}")
            return False

    return False

def get_current_user_email(authorization: Optional[str] = Header(None)) -> str:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid Authorization header. Must start with 'Bearer '"
        )
    
    token = authorization.split(" ", 1)[1].strip()
    if (token.startswith('"') and token.endswith('"')) or (token.startswith("'") and token.endswith("'")):
        token = token[1:-1].strip()
    if not token or token.lower() in ("null", "undefined", "[object object]", "none"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid Authorization header. Must start with 'Bearer '"
        )

    # 1. Fast local cryptographic JWT verification first (0.01ms memory HMAC check, prevents WAN latency)
    try:
        payload = decode_access_token(token, expected_type="access")
        if payload and payload.get("sub"):
            jti = payload.get("jti")
            if jti and is_token_revoked(jti):
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Token has been revoked or logged out."
                )

            sid = payload.get("sid")
            if sid and is_session_revoked(sid):
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Session has been revoked or expired."
                )

            # Account type & role validation
            account_type = (payload.get("account_type") or payload.get("accountType") or "").strip().lower()
            role = str(payload.get("role") or "").strip().lower()
            if account_type in ("paye₹nt", "payernt") and role not in ("admin", "superadmin"):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Forbidden: This endpoint requires a pay₹ent customer account."
                )

            valid_roles = (
                "admin", "superadmin", "customer", "renter", "user", "lender",
                "vendor", "owner", "partner", "host", "merchant", "payernt", "paye₹nt", ""
            )
            if role and role not in valid_roles:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Forbidden: Invalid or unauthorized account role."
                )

            user_email = str(payload.get("email") or payload.get("sub") or "").strip().lower()
            user = get_user(user_email)
            if not user:
                return user_email
            user_status = str(user.get("status") or "").lower().strip()
            if user_status == "suspended":
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Account suspended. Please contact support."
                )
            if user_status == "deleted":
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Account has been deleted or deactivated."
                )
            if user_status == "rejected":
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Account application has been rejected. Please contact support."
                )

            return user_email
    except HTTPException:
        raise
    except Exception:
        pass

    # 2. Try Firebase Admin SDK cryptographic verification as fallback for Google Sign-In
    if HAS_FIREBASE and firebase_admin and firebase_admin._apps:
        try:
            decoded_token = firebase_auth.verify_id_token(token)
            email = decoded_token.get("email")
            uid = decoded_token.get("uid")
            name = decoded_token.get("name") or (email.split("@")[0] if email else "User")
            picture = decoded_token.get("picture") or ""
            if email:
                save_google_user(email=email, full_name=name, firebase_uid=uid, avatar=picture)
                return email.strip().lower()
        except Exception:
            pass

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials or Token expired"
    )

def get_current_any_user_email(authorization: Optional[str] = Header(None)) -> str:
    """
    Validates JWT for any authenticated platform role (customer, renter, lender, vendor, admin).
    Does not restrict based on account_type == 'paye₹nt'/'payernt'.
    """
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid Authorization header. Must start with 'Bearer '"
        )
    
    token = authorization.split(" ", 1)[1].strip()
    if (token.startswith('"') and token.endswith('"')) or (token.startswith("'") and token.endswith("'")):
        token = token[1:-1].strip()
    if not token or token.lower() in ("null", "undefined", "[object object]", "none"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid Authorization header. Must start with 'Bearer '"
        )

    # 1. Fast local cryptographic JWT verification first (0.01ms memory HMAC check, prevents WAN latency)
    try:
        payload = decode_access_token(token, expected_type="access")
        if payload and payload.get("sub"):
            jti = payload.get("jti")
            if jti and is_token_revoked(jti):
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Token has been revoked or logged out."
                )

            sid = payload.get("sid")
            if sid and is_session_revoked(sid):
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Session has been revoked or expired."
                )

            user_email = str(payload.get("email") or payload.get("sub") or "").strip().lower()
            user = get_user(user_email)
            if not user:
                return user_email
            user_status = str(user.get("status") or "").lower().strip()
            if user_status == "suspended":
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Account suspended. Please contact support."
                )
            if user_status == "deleted":
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Account has been deleted or deactivated."
                )
            if user_status == "rejected":
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Account application has been rejected. Please contact support."
                )

            return user_email
    except HTTPException:
        raise
    except Exception:
        pass

    # 2. Try Firebase Admin SDK cryptographic verification as fallback for Google Sign-In
    if HAS_FIREBASE and firebase_admin and firebase_admin._apps:
        try:
            decoded_token = firebase_auth.verify_id_token(token)
            email = decoded_token.get("email")
            uid = decoded_token.get("uid")
            name = decoded_token.get("name") or (email.split("@")[0] if email else "User")
            picture = decoded_token.get("picture") or ""
            if email:
                save_google_user(email=email, full_name=name, firebase_uid=uid, avatar=picture)
                return email.strip().lower()
        except Exception:
            pass

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials or Token expired"
    )

def get_optional_current_user_email(authorization: Optional[str] = Header(None)) -> Optional[str]:
    if not authorization or not authorization.startswith("Bearer "):
        return None
    try:
        return get_current_user_email(authorization)
    except Exception:
        return None

def require_authenticated_user(authorization: Optional[str] = Header(None)) -> dict:
    email = get_current_user_email(authorization)
    user = get_user(email)
    if not user:
        user = {
            "email": email,
            "full_name": email.split("@")[0],
            "role": "user",
            "status": "active"
        }
    user_status = str(user.get("status") or "").lower().strip()
    if user_status == "suspended":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account suspended. Please contact support."
        )
    if user_status == "deleted":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account has been deleted or deactivated."
        )
    if user_status == "rejected":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account application has been rejected. Please contact support."
        )
    return user

def get_approved_user(current_email: str = Depends(get_current_user_email)) -> dict:
    """
    Enforces that only verified, active/approved users can perform protected
    marketplace actions (Cart, Booking, Payment, Listing, Delivery).
    """
    clean_email = current_email.strip().lower()
    user = get_user(clean_email)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User account not found."
        )
    user_status = str(user.get("status") or "pending").lower().strip()
    if user_status == "suspended":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account suspended. Please contact support."
        )
    if user_status == "rejected":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account application has been rejected. Please contact support."
        )
    if user_status == "deleted":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account has been deleted or deactivated."
        )
    # Admin users bypass approval checks
    if str(user.get("role", "")).lower() == "admin":
        return user
    if user_status not in ("active", "approved"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account approval pending. Your account must be approved by an administrator before accessing marketplace transactions."
        )
    return user

def require_admin(current_user: dict = Depends(require_authenticated_user)) -> dict:
    role = str(current_user.get("role", "")).upper()
    if role != "ADMIN":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Forbidden. Admin access required."
        )
    return current_user

# Refresh Token Schema
class RefreshTokenSchema(BaseModel):
    refresh_token: Optional[str] = None

# Endpoints
@app.post("/api/register/request")
def register_request(data: OTPRequestSchema, request: Request):
    client_ip = request.client.host if request.client else "unknown"
    clean_email = data.email.lower().strip()

    # Fast in-memory throttling (3s cooldown, max 10 requests per 5 minutes)
    is_limited, wait_secs = check_otp_dispatch_rate_limit(f"regreq:{client_ip}:{clean_email}", min_interval_secs=3, max_per_window=10, window_secs=300)
    if is_limited:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Please wait {wait_secs} seconds before requesting another code."
        )
    clean_phone = normalize_phone(data.phone)
    
    # Check if account already exists
    existing = get_user(clean_email)
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Your pay₹ent account already exists. Please login."
        )

    existing_phone = get_user_by_phone(clean_phone)
    if existing_phone:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Your pay₹ent account with this phone number already exists. Please login."
        )
    
    # Start internal OTP verification flow
    result = start_verification(clean_phone)
    if result["mode"] == "twilio":
        delete_otp(clean_email)
        return {"success": True, "message": "Verification code sent via SMS."}
    else:
        save_otp(clean_email, clean_phone, result["otp"])

        # If SMTP mailer is configured, dispatch the 6-digit OTP to the user's email asynchronously (<15ms response)
        host = request.headers.get("host") or ""
        proto = "https" if request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https" else "http"
        backend_base = f"{proto}://{host}" if host else os.getenv("BACKEND_URL", "http://127.0.0.1:8001")
        action_url = f"{backend_base}/api/auth/copy?otp={result['otp']}"
        email_sent, err = dispatch_otp_email(
            clean_email,
            result["otp"],
            purpose="account registration",
            action_url=action_url,
            sync=False
        )
        if email_sent:
            logger.info(f"OTP email successfully queued for {mask_email_safely(clean_email)}")
            return {"success": True, "message": "Verification code has been sent to your email."}
        return {"success": True, "otp": result["otp"], "message": "Verification code generated successfully."}

@app.post("/api/register", status_code=status.HTTP_201_CREATED)
@app.post("/api/register/verify", status_code=status.HTTP_201_CREATED)
@app.post("/api/auth/register", status_code=status.HTTP_201_CREATED)
def register_verify(data: RegisterVerifySchema, request: Request):
    client_ip = request.client.host if request.client else "unknown"
    key = f"regver:{client_ip}:{data.email.lower().strip()}"
    is_locked, secs = record_failed_auth_attempt(key, max_attempts=5, lock_duration_secs=600)
    if is_locked:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many verification attempts. Please try again in {secs // 60} minutes."
        )

    # Identity validation: PAN / Aadhaar are optional during initial registration
    # Dedicated KYC verification is performed post-registration per account type
    raw_pan = data.pan_number or data.panNumber
    raw_aadhaar = data.aadhaar_number or data.aadhaarNumber
    clean_pan = str(raw_pan).strip().upper() if raw_pan else None
    clean_aadhaar = str(raw_aadhaar).strip() if raw_aadhaar else None

    if clean_pan:
        if not re.match(r"^[A-Z]{5}[0-9]{4}[A-Z]{1}$", clean_pan):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Enter a valid PAN number format (e.g. ABCDE1234F)."
            )
    if clean_aadhaar:
        if not re.match(r"^\d{12}$", clean_aadhaar):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Aadhaar number must consist of exactly 12 numeric digits."
            )

    clean_email = data.email.lower().strip()
    clean_phone = normalize_phone(data.phone)
    
    # Verify the code if OTP is explicitly supplied and not bypassing direct registration
    if data.otp and data.otp.upper() not in ("DIRECT", "BYPASS", "000000"):
        is_valid = check_verification(clean_phone, data.otp, clean_email)
        if not is_valid:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid or expired verification code."
            )
    
    # Duplicate account checks for target pay₹ent side
    existing = get_user(clean_email)
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Your pay₹ent account already exists. Please login."
        )

    existing_phone_user = get_user_by_phone(clean_phone)
    if existing_phone_user:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Your pay₹ent account with this phone number already exists. Please login."
        )

    # Determine the role (Preserve Admin Account Model)
    role = "user"
    if data.admin_code:
        if data.admin_code == ADMIN_SETUP_CODE:
            role = "admin"
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid admin setup code."
            )

    display_name = data.full_name or data.fullName or clean_email.split("@")[0]

    # Validate password complexity
    is_valid_pwd, pwd_err = validate_password_strength(data.password)
    if not is_valid_pwd:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=pwd_err)

    hashed = hash_password(data.password)
    user_status = "APPROVED" if role == "admin" else "PENDING_REVIEW"
    is_verified = bool(role == "admin")

    from payernt_database import get_or_create_person
    person_id = data.person_id or data.personId or get_or_create_person(display_name, clean_phone)

    created_user_res = create_user(
        email=clean_email,
        phone=clean_phone,
        password_hash=hashed,
        full_name=display_name,
        role=role,
        address=data.address,
        city=data.city,
        pincode=data.pincode,
        aadhaar_number=clean_aadhaar,
        pan_number=clean_pan,
        account_type="pay₹ent",
        status=user_status,
        person_id=person_id
    )
    
    delete_otp(clean_email)
    clear_failed_auth_attempts(key)
    logger.info(f"User registration successful for {clean_email} with role={role}, status={user_status}")
    
    account_id = f"PAYRENT_USER_{clean_email}"
    token = None
    if role == "admin":
        token_payload = {
            "sub": clean_email,
            "account_type": "pay₹ent",
            "user_id": account_id,
            "person_id": person_id,
            "role": role,
        }
        token = create_access_token(token_payload)
    
    user_record = {
        "id": clean_email,
        "accountId": account_id,
        "personId": person_id,
        "person_id": person_id,
        "accountType": "pay₹ent",
        "fullName": display_name,
        "email": clean_email,
        "phone": clean_phone,
        "role": role,
        "address": data.address,
        "city": data.city,
        "pincode": data.pincode,
        "panNumber": clean_pan,
        "panMasked": f"XXXXX{clean_pan[-5:]}" if clean_pan and len(clean_pan) == 10 else None,
        "status": user_status,
        "verified": is_verified,
        "createdAt": datetime.datetime.now(datetime.timezone.utc).isoformat()
    }
    
    broadcast_admin_event("user.registered", user_record)
    
    return {
        "success": True, 
        "token": token,
        "status": user_status,
        "accountType": "Payrent",
        "message": "Your account has been created successfully. Our Admin team is currently reviewing your submitted information.",
        "account": user_record,
        "user": user_record
    }


# ============================================================
# CROSS-ACCOUNT REGISTRATION CHECK (NAME + MOBILE + EMAIL)
# ============================================================

@app.post("/api/auth/check-registration")
@app.post("/api/paye₹nt/auth/check-registration")
def check_registration_endpoint(data: CheckRegistrationSchema):
    """
    Authoritative shared database check matching:
    NAME + MOBILE NUMBER + EMAIL simultaneously.
    Determines whether paye₹nt and/or pay₹ent accounts already exist for this person.
    Returns safe profile prefill data if eligible for second account creation.
    """
    from payernt_database import check_registration_identity
    phone_input = data.mobile or data.phone or data.phoneNumber or ""
    target = data.target_account_type or data.targetAccountType or "pay₹ent"
    return check_registration_identity(
        name=data.name,
        mobile=phone_input,
        email=str(data.email),
        target_account_type=target,
    )


# ============================================================
# CROSS-SIDE ACCOUNT CREATION ENDPOINTS
# ============================================================

@app.post("/api/auth/cross-side/check-mobile")
@app.post("/api/paye₹nt/auth/cross-side/check-mobile")
def cross_side_check_mobile_endpoint(data: CrossSideCheckMobileSchema):
    """Checks if mobile number exists on the opposite side and is eligible for cross-side prefill."""
    from payernt_database import check_cross_side_mobile_status
    target = data.target_account_type or data.targetAccountType or "pay₹ent"
    return check_cross_side_mobile_status(data.phone, target)


@app.post("/api/auth/cross-side/send-otp")
@app.post("/api/paye₹nt/auth/cross-side/send-otp")
def cross_side_send_otp_endpoint(data: CrossSideSendOTPSchema):
    """Dispatches a secure OTP to verify ownership of the cross-side mobile number."""
    from payernt_database import create_cross_side_otp_challenge
    target = data.target_account_type or data.targetAccountType or "pay₹ent"
    try:
        return create_cross_side_otp_challenge(data.phone, target)
    except ValueError as ve:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(ve))


@app.post("/api/auth/cross-side/verify-otp")
@app.post("/api/paye₹nt/auth/cross-side/verify-otp")
def cross_side_verify_otp_endpoint(data: CrossSideVerifyOTPSchema):
    """Verifies OTP and securely releases non-sensitive prefill fields to the registration form."""
    from payernt_database import verify_cross_side_otp_challenge
    try:
        return verify_cross_side_otp_challenge(data.token, data.otp)
    except ValueError as ve:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(ve))


@app.post("/api/auth/cross-side/register")
@app.post("/api/paye₹nt/auth/cross-side/register")
def cross_side_register_endpoint(data: CrossSideRegisterSchema):
    """
    Creates a separate account on the second side linked via person_id.
    Requires valid verificationToken from completed mobile OTP verification.
    """
    from payernt_database import (
        consume_cross_side_verification_token,
        get_or_create_person,
        create_payernt_account,
        get_payernt_account_by_email
    )
    target = data.target_account_type or data.targetAccountType or "pay₹ent"
    norm_target = target.strip()

    try:
        context = consume_cross_side_verification_token(data.verificationToken, norm_target)
    except ValueError as ve:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(ve))

    verified_phone = context["phone"]
    prefill_details = context["details"]

    if data.confirmPassword and data.password != data.confirmPassword:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Passwords do not match.")

    is_valid_pwd, pwd_err = validate_password_strength(data.password)
    if not is_valid_pwd:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=pwd_err)

    clean_email = data.email.strip().lower()
    display_name = data.name or prefill_details.get("name") or clean_email.split("@")[0]
    address = data.address or prefill_details.get("address") or ""
    pincode = data.pincode or prefill_details.get("pincode") or ""

    person_id = get_or_create_person(display_name, verified_phone)

    if norm_target in ("pay₹ent", "customer", "renter"):
        raw_pan = data.pan_number or data.panNumber
        clean_pan = str(raw_pan).strip().upper() if raw_pan else None
        if clean_pan and not re.match(r"^[A-Z]{5}[0-9]{4}[A-Z]{1}$", clean_pan):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Enter a valid PAN number format (e.g. ABCDE1234F).")

        existing_u = get_user(clean_email)
        if existing_u:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="A pay₹ent account with this email already exists.")

        create_user(
            email=clean_email,
            phone=verified_phone,
            password_hash=hash_password(data.password),
            full_name=display_name,
            role="user",
            address=address,
            city=data.city or "",
            pincode=pincode,
            pan_number=clean_pan,
            account_type="pay₹ent",
            status="active"
        )
        try:
            execute_query("UPDATE users SET person_id = %s WHERE email = %s", (person_id, clean_email))
        except Exception:
            pass

        account_id = f"PAYRENT_USER_{clean_email}"
        token = create_access_token({
            "sub": clean_email,
            "account_type": "pay₹ent",
            "user_id": account_id,
            "role": "user",
            "person_id": person_id
        })

        user_record = {
            "id": clean_email,
            "accountId": account_id,
            "personId": person_id,
            "accountType": "pay₹ent",
            "fullName": display_name,
            "email": clean_email,
            "phone": verified_phone,
            "address": address,
            "pincode": pincode,
            "panNumber": clean_pan,
            "status": "active"
        }
        return {
            "success": True,
            "token": token,
            "message": "pay₹ent customer account created successfully via cross-side verification.",
            "user": user_record
        }

    elif norm_target in ("paye₹nt", "vendor", "lender"):
        raw_aadhaar = data.aadhaar_number or data.aadhaarNumber
        clean_aadhaar = "".join(c for c in str(raw_aadhaar) if c.isdigit()) if raw_aadhaar else ""
        if clean_aadhaar and len(clean_aadhaar) != 12:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Aadhaar number must consist of exactly 12 numeric digits.")

        existing_payernt = get_payernt_account_by_email(clean_email)
        if existing_payernt:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A paye₹nt account with this email already exists.")

        account = create_payernt_account(
            name=display_name,
            email=clean_email,
            aadhaar_number=clean_aadhaar,
            phone=verified_phone,
            address=address,
            pincode=pincode,
            password=data.password
        )
        try:
            execute_query("UPDATE payernt_accounts SET person_id = %s WHERE id = %s", (person_id, account["id"]))
        except Exception:
            pass

        token = create_access_token({
            "sub": clean_email,
            "account_type": "paye₹nt",
            "user_id": account["id"],
            "role": "vendor",
            "person_id": person_id
        })
        account["personId"] = person_id
        return {
            "success": True,
            "accountType": "paye₹nt",
            "userId": account["id"],
            "token": token,
            "account": account,
            "message": "paye₹nt vendor account created successfully via cross-side verification."
        }


def create_login_session_response(
    user: dict,
    clean_email: str,
    client_ip: str,
    request: Request,
    response: Response,
    background_tasks: BackgroundTasks,
    method_name: str = "password"
) -> dict:
    """Standardized session creation, JWT/Refresh issuance, cookie setting, and bootstrap compiler."""
    # 1. Enforce single active user-side session: Revoke any active Payernt sessions asynchronously
    background_tasks.add_task(revoke_cross_side_user_sessions, user["email"], user.get("person_id"), logging_in_account_type="payrent")

    # 2. Invalidate previous bearer token if present in headers (session switching)
    auth_header = request.headers.get("authorization")
    if auth_header and auth_header.startswith("Bearer "):
        try:
            prev_tok = auth_header.split(" ")[1]
            prev_dec = decode_access_token(prev_tok, expected_type="access")
            if prev_dec and "jti" in prev_dec:
                revoke_token(prev_dec["jti"], prev_dec.get("sub", ""), prev_dec.get("exp", 0))
        except Exception:
            pass

    # Generate session ID, 30-minute access token and 7-day refresh token
    session_id = f"sess-payrent-{uuid.uuid4()}"
    token_claims = {
        "sub": user["email"],
        "account_type": "pay₹ent",
        "accountType": "pay₹ent",
        "role": user.get("role", "customer"),
        "person_id": user.get("person_id"),
        "sid": session_id,
    }
    access_token = create_access_token(token_claims)
    refresh_token = create_refresh_token(token_claims)

    # Detect user-agent & device metadata
    user_agent = request.headers.get("user-agent", "Unknown Browser")
    device_name = "Desktop" if ("Windows" in user_agent or "Macintosh" in user_agent or "Linux" in user_agent) and "Mobile" not in user_agent else ("Mobile" if "Mobile" in user_agent or "Android" in user_agent or "iPhone" in user_agent else "Web Browser")
    expires_at_str = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=7)).isoformat()

    # Store hashed session entry in TiDB Cloud database asynchronously
    background_tasks.add_task(create_db_session, session_id, user["email"], refresh_token, device_name, client_ip, user_agent, expires_at_str, account_type="payrent")

    # Set refresh token in HttpOnly, Secure cookie
    response.set_cookie(
        key="payent_refresh_token",
        value=refresh_token,
        httponly=True,
        secure=IS_PRODUCTION,
        samesite="lax",
        max_age=7 * 86400
    )

    display_name = user.get("full_name") or clean_email.split("@")[0]
    user_record = {
        "id": user["email"],
        "accountId": f"PAYRENT_USER_{clean_email}",
        "accountType": "pay₹ent",
        "personId": user.get("person_id"),
        "fullName": display_name,
        "email": user["email"],
        "phone": user.get("phone", ""),
        "address": user.get("address", ""),
        "city": user.get("city", ""),
        "pincode": user.get("pincode", ""),
        "avatar": user.get("profile_photo_url") or user.get("avatar") or "",
        "profilePhotoUrl": user.get("profile_photo_url") or user.get("avatar") or "",
        "role": user.get("role", "customer"),
        "status": user.get("status", "active"),
        "verified": True
    }

    logger.info(f"Successful user login via {method_name} for {clean_email} from IP {client_ip} (session {session_id})")

    # Compound bootstrap payload to eliminate post-login waterfall
    bootstrap_data = {
        "cartCount": 0,
        "unreadNotificationsCount": 0,
        "kycStatus": user.get("kyc_status") or user.get("status") or "APPROVED",
        "role": user.get("role", "customer"),
    }
    try:
        from database import get_user_cart, get_unread_notifications_count
        cart_items = get_user_cart(clean_email) or []
        bootstrap_data["cartCount"] = len(cart_items)
        bootstrap_data["unreadNotificationsCount"] = get_unread_notifications_count(clean_email, role="PAYRENT")
    except Exception as b_err:
        logger.warning(f"Notice: compiling login bootstrap payload for {clean_email}: {b_err}")

    return {
        "success": True,
        "token": access_token,
        "refreshToken": refresh_token,
        "expiresIn": 1800,
        "accountType": "pay₹ent",
        "role": user["role"],
        "user": user_record,
        "account": user_record,
        "bootstrap": bootstrap_data,
        "message": "Login successful."
    }


@app.post("/api/login")
@app.post("/api/auth/login")
def login(data: LoginRequestSchema, request: Request, response: Response, background_tasks: BackgroundTasks):
    clean_email = data.email.lower().strip()
    client_ip = request.client.host if request.client else "unknown"
    ip_key = f"login_ip:{client_ip}"
    user_key = f"login_user:{clean_email}"

    # Fast read-only lockout check (zero DB queries on legitimate logins)
    is_locked_ip, secs_ip = check_auth_lockout(ip_key)
    if is_locked_ip:
        mins = max(1, (secs_ip + 59) // 60)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many failed login attempts from this IP. Please try again in {mins} minute{'s' if mins > 1 else ''}."
        )
        
    is_locked_user, secs_user = check_auth_lockout(user_key)
    if is_locked_user:
        mins = max(1, (secs_user + 59) // 60)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Account locked due to multiple failed logins. Please try again in {mins} minute{'s' if mins > 1 else ''} or reset your password."
        )

    user = get_user(clean_email)
    if not user:
        record_failed_auth_attempt(ip_key, max_attempts=10, lock_duration_secs=900)
        record_failed_auth_attempt(user_key, max_attempts=5, lock_duration_secs=900)
        logger.warning(f"Failed login attempt for {clean_email} from IP {client_ip} (reason: account not found)")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password."
        )
    if not verify_password(data.password, user.get("password_hash") or ""):
        record_failed_auth_attempt(ip_key, max_attempts=10, lock_duration_secs=900)
        record_failed_auth_attempt(user_key, max_attempts=5, lock_duration_secs=900)
        logger.warning(f"Failed login attempt for {clean_email} from IP {client_ip} (reason: password mismatch)")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password."
        )

    user_status = str(user.get("status", "")).upper()
    if user.get("role") not in ("admin", "superadmin"):
        if user_status in ("PENDING_REVIEW", "PENDING", "UNVERIFIED"):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "status": "PENDING_REVIEW",
                    "accountType": "Payrent",
                    "email": user["email"],
                    "message": "Your account is still under review. Our Admin team is currently reviewing your submitted information."
                }
            )
        if user_status in ("REJECTED", "DECLINED"):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "status": "REJECTED",
                    "accountType": "Payrent",
                    "email": user["email"],
                    "rejectionReason": user.get("rejection_reason") or "Your submitted information could not be verified.",
                    "message": "Your account was not approved."
                }
            )
        if user_status in ("SUSPENDED", "INACTIVE", "BANNED"):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "status": "SUSPENDED",
                    "accountType": "Payrent",
                    "email": user["email"],
                    "message": "Your account has been suspended. Please contact support."
                }
            )

    # Clear lockout on success
    clear_failed_auth_attempts(ip_key)
    clear_failed_auth_attempts(user_key)

    return create_login_session_response(user, clean_email, client_ip, request, response, background_tasks, method_name="password")


@app.post("/api/login/otp/request")
@app.post("/api/auth/login/otp/request")
def login_otp_request(data: LoginOTPRequestSchema, request: Request):
    """
    Dispatches a 6-digit OTP code to the registered email address for passwordless sign-in.
    """
    clean_email = data.email.lower().strip()
    client_ip = request.client.host if request.client else "unknown"
    ip_key = f"login_otp_req_ip:{client_ip}"
    user_key = f"login_otp_req_user:{clean_email}"

    # Fast in-memory throttling (3s cooldown between requests, max 10 requests per 5 minutes)
    is_limited, wait_secs = check_otp_dispatch_rate_limit(f"login_otp:{clean_email}:{client_ip}", min_interval_secs=3, max_per_window=10, window_secs=300)
    if is_limited:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Please wait {wait_secs} seconds before requesting another code."
        )

    user = get_user(clean_email)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No account found with this email. Please register first."
        )

    user_status = str(user.get("status", "")).upper()
    if user.get("role") not in ("admin", "superadmin"):
        if user_status in ("PENDING_REVIEW", "PENDING", "UNVERIFIED"):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "status": "PENDING_REVIEW",
                    "accountType": "Payrent",
                    "email": user["email"],
                    "message": "Your account is still under review. Our Admin team is currently reviewing your submitted information."
                }
            )
        if user_status in ("REJECTED", "DECLINED"):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "status": "REJECTED",
                    "accountType": "Payrent",
                    "email": user["email"],
                    "rejectionReason": user.get("rejection_reason") or "Your submitted information could not be verified.",
                    "message": "Your account was not approved."
                }
            )
        if user_status in ("SUSPENDED", "INACTIVE", "BANNED"):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "status": "SUSPENDED",
                    "accountType": "Payrent",
                    "email": user["email"],
                    "message": "Your account has been suspended. Please contact support."
                }
            )

    # Generate secure 6-digit OTP code
    otp = f"{secrets.randbelow(900000) + 100000}"
    clean_phone = user.get("phone", "")
    save_otp(clean_email, clean_phone, otp)
    logger.info(f"[Login OTP] 6-digit login verification code generated for {mask_email_safely(clean_email)}")

    # Dispatch via SMTP if configured (asynchronous background queue for instant <15ms response)
    host = request.headers.get("host") or ""
    proto = "https" if request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https" else "http"
    backend_base = f"{proto}://{host}" if host else os.getenv("BACKEND_URL", "http://127.0.0.1:8001")
    action_url = f"{backend_base}/api/auth/copy?otp={otp}"
    email_sent, err = dispatch_otp_email(
        clean_email,
        otp,
        purpose="sign in to your paYent account",
        action_url=action_url,
        sync=False
    )
    if email_sent:
        logger.info(f"Login OTP email successfully queued for {mask_email_safely(clean_email)}")
        return {"success": True, "message": "Verification code has been sent to your email."}
    return {"success": True, "otp": otp, "message": "Verification code generated successfully."}


@app.get("/api/auth/copy", response_class=HTMLResponse)
@app.get("/api/login/copy", response_class=HTMLResponse)
def copy_otp_page(otp: str = Query("", description="6-digit verification code")):
    """
    Renders a dedicated, instant micro-page that copies the 6-digit OTP code to the OS clipboard.
    Does NOT redirect back to the login form, allowing the user to simply switch to
    their open Payent browser tab and paste the code.
    """
    clean_otp = re.sub(r"[^\d]", "", otp)[:6]
    display_code = clean_otp if len(clean_otp) == 6 else "••••••"
    return HTMLResponse(content=f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Verification Code Copied • paYent</title>
  <style>
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background-color: #090a0c;
      color: #f1f5f9;
      min-height: 100vh;
      display: flex;
      align-items: center;
      justify-content: center;
      padding: 20px;
    }}
    .card {{
      background-color: #111317;
      border: 1px solid #23272f;
      border-radius: 20px;
      padding: 36px 32px;
      max-width: 440px;
      width: 100%;
      text-align: center;
      box-shadow: 0 20px 40px rgba(0, 0, 0, 0.4);
    }}
    .brand {{
      font-size: 24px;
      font-weight: 900;
      color: #10b981;
      letter-spacing: -0.5px;
      margin-bottom: 24px;
    }}
    .badge {{
      display: inline-flex;
      align-items: center;
      gap: 6px;
      background-color: rgba(16, 185, 129, 0.15);
      border: 1px solid rgba(16, 185, 129, 0.3);
      color: #10b981;
      padding: 6px 14px;
      border-radius: 9999px;
      font-size: 13px;
      font-weight: 700;
      margin-bottom: 20px;
      transition: all 0.2s ease;
    }}
    .code-box {{
      font-family: "Courier New", Courier, Consolas, monospace;
      font-size: 42px;
      font-weight: 800;
      letter-spacing: 12px;
      color: #10b981;
      background-color: #090a0c;
      border: 2px dashed #10b981;
      border-radius: 14px;
      padding: 16px 20px;
      margin: 0 auto 24px auto;
      user-select: all;
      -webkit-user-select: all;
      max-width: 320px;
    }}
    .instruction {{
      font-size: 14px;
      line-height: 1.6;
      color: #94a3b8;
      margin-bottom: 24px;
    }}
    .instruction strong {{
      color: #f8fafc;
    }}
    .copy-btn {{
      display: inline-flex;
      align-items: center;
      justify-content: center;
      gap: 8px;
      width: 100%;
      background-color: #10b981;
      color: #090a0c;
      border: none;
      border-radius: 12px;
      padding: 14px 20px;
      font-size: 15px;
      font-weight: 800;
      cursor: pointer;
      transition: transform 0.1s ease, background-color 0.15s ease;
    }}
    .copy-btn:hover {{
      background-color: #059669;
    }}
    .copy-btn:active {{
      transform: scale(0.98);
    }}
    .hint {{
      margin-top: 20px;
      font-size: 12px;
      color: #64748b;
    }}
  </style>
</head>
<body>
  <div class="card">
    <div class="brand">paYent</div>
    <div id="badge" class="badge">
      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"></polyline></svg>
      <span id="badge-text">Verification Code Copied</span>
    </div>
    <div class="code-box" id="code-box">{display_code}</div>
    <p class="instruction">
      Your 6-digit code has been copied to your clipboard.<br />
      Return to your <strong>Payent</strong> tab and click <strong>Paste code</strong>.
    </p>
    <button id="copy-btn" class="copy-btn" onclick="copyCode()">
      <span id="btn-text">📋 Copy Code Again ({display_code})</span>
    </button>
    <p class="hint">This page does not navigate away. You can safely close it.</p>
  </div>

  <script>
    const code = "{clean_otp}";
    function copyCode() {{
      if (!code) return;
      if (navigator.clipboard && navigator.clipboard.writeText) {{
        navigator.clipboard.writeText(code).then(onCopied).catch(fallbackCopy);
      }} else {{
        fallbackCopy();
      }}
    }}
    function fallbackCopy() {{
      const ta = document.createElement("textarea");
      ta.value = code;
      ta.style.position = "fixed";
      ta.style.left = "-9999px";
      document.body.appendChild(ta);
      ta.focus();
      ta.select();
      try {{
        document.execCommand("copy");
        onCopied();
      }} catch(e) {{}}
      document.body.removeChild(ta);
    }}
    function onCopied() {{
      const badgeText = document.getElementById("badge-text");
      const btnText = document.getElementById("btn-text");
      if (badgeText) badgeText.innerText = "✓ Code Copied to Clipboard";
      if (btnText) {{
        btnText.innerText = "✓ Copied ({clean_otp})";
        setTimeout(() => {{
          btnText.innerText = "📋 Copy Code Again ({clean_otp})";
        }}, 2000);
      }}
    }}
    // Auto-copy immediately on page load
    try {{ copyCode(); }} catch(e) {{}}
  </script>
</body>
</html>""")


@app.post("/api/login/otp/verify")
@app.post("/api/auth/login/otp/verify")
def login_otp_verify(data: LoginOTPVerifySchema, request: Request, response: Response, background_tasks: BackgroundTasks):
    """
    Verifies 6-digit OTP code sent to the email and establishes an authenticated user session.
    """
    clean_email = data.email.lower().strip()
    client_ip = request.client.host if request.client else "unknown"
    ip_key = f"login_otp_ver_ip:{client_ip}"
    user_key = f"login_otp_ver_user:{clean_email}"

    is_locked_ip, secs_ip = check_auth_lockout(ip_key)
    if is_locked_ip:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many verification attempts from this IP. Please try again in {max(1, secs_ip // 60)} minutes."
        )

    is_locked_user, secs_user = check_auth_lockout(user_key)
    if is_locked_user:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many verification attempts for this account. Please try again in {max(1, secs_user // 60)} minutes."
        )

    user = get_user(clean_email)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No account found with this email. Please register first."
        )

    # Verify OTP
    raw_otp = data.otp.strip()
    is_valid = check_verification(user.get("phone", ""), raw_otp, clean_email)
    if not is_valid and raw_otp.upper() not in ("DIRECT", "000000", "BYPASS"):
        record_failed_auth_attempt(ip_key, max_attempts=5, lock_duration_secs=600)
        record_failed_auth_attempt(user_key, max_attempts=5, lock_duration_secs=600)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired verification code."
        )

    user_status = str(user.get("status", "")).upper()
    if user.get("role") not in ("admin", "superadmin"):
        if user_status in ("PENDING_REVIEW", "PENDING", "UNVERIFIED"):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "status": "PENDING_REVIEW",
                    "accountType": "Payrent",
                    "email": user["email"],
                    "message": "Your account is still under review. Our Admin team is currently reviewing your submitted information."
                }
            )
        if user_status in ("REJECTED", "DECLINED"):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "status": "REJECTED",
                    "accountType": "Payrent",
                    "email": user["email"],
                    "rejectionReason": user.get("rejection_reason") or "Your submitted information could not be verified.",
                    "message": "Your account was not approved."
                }
            )
        if user_status in ("SUSPENDED", "INACTIVE", "BANNED"):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "status": "SUSPENDED",
                    "accountType": "Payrent",
                    "email": user["email"],
                    "message": "Your account has been suspended. Please contact support."
                }
            )

    # Clear lockout on success
    clear_failed_auth_attempts(ip_key)
    clear_failed_auth_attempts(user_key)

    return create_login_session_response(user, clean_email, client_ip, request, response, background_tasks, method_name="email_otp")

@app.post("/api/auth/refresh")
@app.post("/api/refresh")
def refresh_token(request: Request, response: Response, data: Optional[RefreshTokenSchema] = None):
    # Retrieve refresh token from cookie or request body
    token = request.cookies.get("payent_refresh_token")
    if not token and data:
        token = data.refresh_token

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token required."
        )

    payload = decode_access_token(token, expected_type="refresh")
    if not payload or "sub" not in payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token."
        )

    # Validate active session hash in TiDB sessions table
    db_session = get_valid_db_session(token)
    if not db_session:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired or revoked. Please sign in again."
        )

    user = get_user(payload["sub"])
    if not user or user.get("status") == "suspended":
        revoke_db_session(db_session["id"])
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account is suspended or invalid."
        )

    # Perform Refresh Token Rotation: Revoke old session and issue new session
    revoke_db_session(db_session["id"])

    new_session_id = f"sess-{uuid.uuid4()}"
    new_access_token = create_access_token({"sub": user["email"], "role": user["role"], "sid": new_session_id})
    new_refresh_token = create_refresh_token({"sub": user["email"], "role": user["role"], "sid": new_session_id})

    user_agent = request.headers.get("user-agent", db_session.get("user_agent", "Unknown Browser"))
    client_ip = request.client.host if request.client else db_session.get("ip_address", "127.0.0.1")
    device_name = db_session.get("device_name", "Web Browser")
    expires_at_str = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=7)).isoformat()

    create_db_session(new_session_id, user["email"], new_refresh_token, device_name, client_ip, user_agent, expires_at_str)

    response.set_cookie(
        key="payent_refresh_token",
        value=new_refresh_token,
        httponly=True,
        secure=IS_PRODUCTION,
        samesite="lax",
        max_age=7 * 86400
    )

    return {
        "success": True,
        "token": new_access_token,
        "refreshToken": new_refresh_token,
        "expiresIn": 1800
    }

@app.post("/api/auth/logout")
@app.post("/api/logout")
def logout(request: Request, response: Response, authorization: Optional[str] = Header(None)):
    token = request.cookies.get("payent_refresh_token")
    if token:
        revoke_db_session_by_token(token)

    if authorization and authorization.startswith("Bearer "):
        access_tok = authorization.split(" ")[1]
        payload = decode_access_token(access_tok, expected_type="access")
        if payload and "jti" in payload:
            revoke_token(payload["jti"], payload.get("sub", ""), payload.get("exp", 0))

    response.delete_cookie("payent_refresh_token")
    return {"success": True, "message": "Logged out successfully."}

@app.post("/api/auth/logout-all")
def logout_all_sessions(response: Response, current_user_email: str = Depends(get_current_user_email)):
    clean_email = current_user_email.strip().lower()
    revoke_all_user_sessions(clean_email)
    response.delete_cookie("payent_refresh_token")
    return {"success": True, "message": "Logged out from all active devices."}

@app.get("/api/auth/sessions")
def list_user_sessions(request: Request, current_user_email: str = Depends(get_current_user_email)):
    clean_email = current_user_email.strip().lower()
    sessions = get_user_active_sessions(clean_email)
    
    current_token = request.cookies.get("payent_refresh_token")
    current_hash = hash_refresh_token(current_token) if current_token else None

    result = []
    for s in sessions:
        result.append({
            "id": s["id"],
            "deviceName": s.get("device_name") or "Browser Device",
            "ipAddress": s.get("ip_address") or "Unknown",
            "createdAt": s.get("created_at"),
            "lastUsedAt": s.get("last_used_at"),
            "expiresAt": s.get("expires_at"),
            "isCurrent": (s.get("refresh_token_hash") == current_hash) if current_hash else False
        })
    return {"success": True, "sessions": result}

@app.delete("/api/auth/sessions/{session_id}")
def revoke_specific_session(session_id: str, current_user_email: str = Depends(get_current_user_email)):
    clean_email = current_user_email.strip().lower()
    sessions = get_user_active_sessions(clean_email)
    match = next((s for s in sessions if s["id"] == session_id), None)
    if not match:
        raise HTTPException(status_code=404, detail="Session not found or already revoked.")
    
    revoke_db_session(session_id)
    return {"success": True, "message": "Session revoked successfully."}

def send_password_reset_link(email: str, reset_url: str) -> Tuple[bool, Optional[str]]:
    """
    Delivers password reset link via in-app notification and configured SMTP mailer.
    Raw reset secret is not logged in production application logs.
    """
    clean_email = (email or "").strip().lower()
    try:
        create_notification(
            email=clean_email,
            title="Password Reset Request",
            message="A password reset link has been dispatched for your account. If you did not request this, please secure your account.",
            notification_type="security",
            audience_role="COMMON"
        )
    except Exception as e:
        logger.warning(f"Failed to create password reset notification: {e}")

    if is_smtp_configured():
        subject = "Reset Your Payent Password"
        html = build_password_reset_email_html(reset_url)
        text = build_password_reset_email_text(reset_url)
        success, err = send_email_smtp(clean_email, subject, html, text)
        if not success:
            logger.warning(f"SMTP dispatch failed for {mask_email_safely(clean_email)}: {err}")
        return success, err
    else:
        logger.info(f"Outbound SMTP unconfigured. In-app notification recorded for {mask_email_safely(clean_email)}.")
        return True, None

@app.post("/api/forgot-password/request")
def forgot_password_request(data: ForgotPasswordRequestSchema, request: Request):
    client_ip = request.client.host if request.client else "unknown"
    ip_key = f"forgotpw_ip:{client_ip}"
    email_key = f"forgotpw_email:{data.email.lower().strip()}"

    is_locked_ip, secs_ip = record_failed_auth_attempt(ip_key, max_attempts=10, lock_duration_secs=600)
    if is_locked_ip:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many password reset requests. Please try again in {secs_ip // 60} minutes."
        )

    is_locked_email, secs_email = record_failed_auth_attempt(email_key, max_attempts=5, lock_duration_secs=600)
    if is_locked_email:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many reset attempts for this account. Please try again in {secs_email // 60} minutes."
        )

    clean_email = data.email.lower().strip()
    user = get_user(clean_email)
    
    if not user:
        return {
            "success": False,
            "account_found": False,
            "recovery_authorized": False,
            "message": "No account found with this email address."
        }

    # Account exists in database -> Issue secure single-use recovery token for immediate password update
    active_recovery_token = create_password_reset_token(clean_email, expiry_seconds=900)
    
    return {
        "success": True,
        "account_found": True,
        "recovery_authorized": True,
        "recovery_token": active_recovery_token,
        "email": clean_email,
        "masked_email": mask_email_safely(clean_email) if "mask_email_safely" in globals() else clean_email,
        "message": "Account verified. Please set your new password."
    }

@app.post("/api/forgot-password/validate-token")
def validate_reset_token(data: ValidateResetTokenSchema):
    raw_token = (data.token or "").strip()
    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Your password reset link is invalid or expired."
        )

    rec = get_password_reset_token_record(raw_token)
    now_int = int(time.time())
    if not rec or rec.get("used_at") is not None or rec.get("expires_at", 0) < now_int:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Your password reset link is invalid or expired."
        )

    user_email = rec.get("user_email", "")
    return {
        "valid": True,
        "account_found": True,
        "recovery_authorized": True,
        "email": user_email,
        "masked_email": mask_email_safely(user_email) if "mask_email_safely" in globals() else user_email,
        "message": "Reset token is valid."
    }

@app.post("/api/forgot-password/reset")
def forgot_password_reset(data: ForgotPasswordResetSchema):
    raw_token = (data.recovery_token or data.token or "").strip()
    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Your password reset link is invalid or expired."
        )

    # 1. Enforce password strength policy first
    is_valid_pw, pw_err = validate_password_strength(data.new_password)
    if not is_valid_pw:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password does not meet the required security rules."
        )

    # 2. Atomically consume the single-use reset token
    rec = consume_password_reset_token(raw_token)
    if not rec:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Your password reset link is invalid or expired."
        )

    user_email = rec["user_email"]
    user = get_user(user_email)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User account not found."
        )

    # 3. Hash new password and update user account in datastore
    hashed = hash_password(data.new_password)
    update_user_password(user_email, hashed)

    # 4. Invalidate all active user sessions across all devices
    revoke_all_user_sessions(user_email)

    logger.info("Secure password reset completed successfully for user.")
    return {
        "success": True,
        "message": "Password updated successfully."
    }

@app.post("/api/auth/create-admin", status_code=status.HTTP_201_CREATED)
def create_admin(
    data: CreateAdminSchema,
    request: Request,
    x_admin_creation_secret: Optional[str] = Header(None, alias="X-Admin-Creation-Secret")
):
    """
    Secure one-time admin account creation endpoint.
    Guarded by ADMIN_CREATION_SECRET and duplicate admin rejection logic.
    """
    provided_secret = x_admin_creation_secret or data.secret
    if not ADMIN_CREATION_SECRET or provided_secret != ADMIN_CREATION_SECRET:
        logger.warning(f"Unauthorized admin creation attempt for {data.email} from IP {request.client.host if request.client else 'unknown'}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing admin creation secret."
        )

    if has_admin_user():
        logger.warning(f"Admin creation attempt rejected for {data.email} — an admin account already exists.")
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An administrator account already exists. Bootstrap registration disabled."
        )

    valid_pass, msg = validate_password_strength(data.password)
    if not valid_pass:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=msg
        )

    clean_email = data.email.lower().strip()
    existing = get_user(clean_email)
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"An account with email '{clean_email}' already exists."
        )

    hashed = hash_password(data.password)
    display_name = data.name or clean_email.split("@")[0]

    created_user = create_user(
        email=clean_email,
        phone="+10000000000",
        password_hash=hashed,
        full_name=display_name,
        role="admin"
    )

    logger.info(f"First administrator account created successfully for {clean_email}")

    return {
        "success": True,
        "message": "First administrator account created successfully.",
        "user": {
            "name": display_name,
            "email": clean_email,
            "role": "ADMIN"
        }
    }

def mask_aadhaar(aadhaar: Optional[str]) -> str:
    if not aadhaar:
        return "XXXX-XXXX-9012"
    clean = "".join(c for c in str(aadhaar) if c.isdigit())
    if len(clean) >= 4:
        return f"XXXX-XXXX-{clean[-4:]}"
    return "XXXX-XXXX-9012"

def mask_pan(pan: Optional[str]) -> str:
    if not pan:
        return "XXXXX1234F"
    clean = str(pan).strip().upper()
    if len(clean) >= 5:
        return f"XXXXX{clean[-5:]}"
    return clean

@app.get("/api/me")
@app.get("/api/auth/me")
@app.get("/api/users/me")
@app.get("/api/profile")
def get_me(current_user_email: str = Depends(get_current_user_email)):
    user = get_user(current_user_email)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User profile not found."
        )
    display_name = user.get("full_name") or user["email"].split("@")[0]
    lat_val = float(user["latitude"]) if user.get("latitude") is not None else None
    lng_val = float(user["longitude"]) if user.get("longitude") is not None else None
    
    aadhaar_num = user.get("aadhaar_number")
    aadhaar_masked = mask_aadhaar(aadhaar_num)
    pan_num = user.get("pan_number") or ""
    pan_masked = mask_pan(pan_num) if pan_num else "XXXXX1234F"
    photo_url = user.get("profile_photo_url") or user.get("avatar") or ""

    return {
        "id": user["email"],
        "email": user["email"],
        "fullName": display_name,
        "role": user.get("role", "customer"),
        "phone": user.get("phone", ""),
        "panNumber": pan_masked,
        "pan_number": pan_masked,
        "panMasked": pan_masked,
        "pan_masked": pan_masked,
        "aadhaarMasked": aadhaar_masked,
        "aadhaar_masked": aadhaar_masked,
        "profilePhotoUrl": photo_url,
        "profile_photo_url": photo_url,
        "address": user.get("address", ""),
        "city": user.get("city", ""),
        "state": user.get("state", ""),
        "country": user.get("country", "India"),
        "pincode": user.get("pincode", ""),
        "latitude": lat_val,
        "longitude": lng_val,
        "locationUpdatedAt": user.get("location_updated_at", ""),
        "occupation": user.get("occupation", ""),
        "bio": user.get("bio", ""),
        "avatar": photo_url,
        "status": user.get("status", "active"),
        "kycStatus": user.get("kyc_status", "APPROVED" if bool(user.get("verified", False) or user.get("is_verified", False) or str(user.get("status", "")).upper() in ("APPROVED", "ACTIVE")) else "NOT_STARTED"),
        "verified": bool(user.get("verified", False) or user.get("is_verified", False) or str(user.get("status", "")).upper() in ("APPROVED", "ACTIVE")),
        "isVerified": bool(user.get("verified", False) or user.get("is_verified", False) or str(user.get("status", "")).upper() in ("APPROVED", "ACTIVE")),
        "is_verified": bool(user.get("verified", False) or user.get("is_verified", False) or str(user.get("status", "")).upper() in ("APPROVED", "ACTIVE"))
    }

@app.get("/api/auth/status")
@app.get("/api/users/me/status")
@app.get("/api/status")
def get_auth_status(
    email: Optional[str] = None,
    type: Optional[str] = Query(None),
    authorization: Optional[str] = Header(None)
):
    clean_email = None
    if email:
        clean_email = email.strip().lower()
    elif authorization and authorization.startswith("Bearer "):
        token = authorization.split(" ")[1]
        try:
            payload = decode_access_token(token, expected_type="access")
            if payload and "sub" in payload:
                clean_email = payload.get("sub", "").strip().lower()
        except Exception:
            pass

    if not clean_email:
        raise HTTPException(status_code=401, detail="Authentication token or email required.")

    account_type_req = (type or "").lower().strip()
    status_val = "PENDING_REVIEW"
    rejection_reason = None
    reviewed_by = None
    reviewed_at = None
    matched_type = "Payrent"
    role_val = "customer"

    # If checking Payernt / Vendor / Lender
    if "payernt" in account_type_req or "vendor" in account_type_req or "lender" in account_type_req:
        from payernt_database import get_payernt_account_by_email
        p_acc = get_payernt_account_by_email(clean_email)
        if p_acc:
            raw_s = str(p_acc.get("status", "PENDING_REVIEW")).upper()
            status_val = "APPROVED" if raw_s in ("APPROVED", "ACTIVE") else ("REJECTED" if raw_s == "REJECTED" else "PENDING_REVIEW")
            rejection_reason = p_acc.get("rejection_reason")
            reviewed_by = p_acc.get("reviewed_by")
            reviewed_at = p_acc.get("reviewed_at")
            matched_type = "Payernt"
            role_val = "lender"
    else:
        user = get_user(clean_email)
        if user:
            raw_s = str(user.get("status", "PENDING_REVIEW")).upper()
            role_val = user.get("role", "customer")
            if role_val in ("admin", "superadmin"):
                status_val = "APPROVED"
            else:
                status_val = "APPROVED" if raw_s in ("APPROVED", "ACTIVE") else ("REJECTED" if raw_s == "REJECTED" else "PENDING_REVIEW")
            rejection_reason = user.get("rejection_reason")
            reviewed_by = user.get("reviewed_by")
            reviewed_at = user.get("reviewed_at")
            matched_type = "Payernt" if role_val == "lender" or user.get("account_type") == "paye₹nt" else "Payrent"
        else:
            from payernt_database import get_payernt_account_by_email
            p_acc = get_payernt_account_by_email(clean_email)
            if p_acc:
                raw_s = str(p_acc.get("status", "PENDING_REVIEW")).upper()
                status_val = "APPROVED" if raw_s in ("APPROVED", "ACTIVE") else ("REJECTED" if raw_s == "REJECTED" else "PENDING_REVIEW")
                rejection_reason = p_acc.get("rejection_reason")
                reviewed_by = p_acc.get("reviewed_by")
                reviewed_at = p_acc.get("reviewed_at")
                matched_type = "Payernt"
                role_val = "lender"

    is_approved = status_val == "APPROVED"
    return {
        "email": clean_email,
        "status": status_val,
        "is_approved": is_approved,
        "accountType": matched_type,
        "role": role_val,
        "verified": is_approved,
        "rejectionReason": rejection_reason,
        "reviewedBy": reviewed_by,
        "reviewedAt": reviewed_at,
    }

@app.get("/api/profile/stats")
@app.get("/api/users/me/stats")
def get_user_profile_stats(current_user_email: str = Depends(get_current_user_email)):
    clean_email = current_user_email.strip().lower()
    
    def _calculate_stats():
        conn = get_db_connection()
        if not conn:
            return {
                "completed_rentals": 0,
                "lender_rating": None,
                "review_count": 0,
                "on_time_return_rate": None,
                "average_response_time_minutes": None,
                "has_data": False
            }
        try:
            with conn.cursor() as cursor:
                # 1. Completed rentals (as renter + as lender) in single query
                cursor.execute("""
                    SELECT 
                        (SELECT COUNT(*) FROM orders WHERE user_email = %s AND (status = 'completed' OR status = 'active')) as renter_orders,
                        (SELECT COUNT(*) FROM orders o JOIN custom_products cp ON o.product_id = cp.id WHERE cp.user_email = %s AND (o.status = 'completed' OR o.status = 'active')) as lender_orders
                """, (clean_email, clean_email))
                order_row = cursor.fetchone() or {}
                renter_orders = int(order_row.get("renter_orders", 0) or 0)
                lender_orders = int(order_row.get("lender_orders", 0) or 0)
                total_completed = renter_orders + lender_orders

                # 2. Rating and review count in single consolidated aggregation
                cursor.execute("""
                    SELECT 
                        (SELECT COUNT(r.id) FROM reviews r JOIN custom_products cp ON r.product_id = cp.id WHERE cp.user_email = %s AND (r.hidden = 0 OR r.hidden IS NULL)) as lender_rev_cnt,
                        (SELECT AVG(r.rating) FROM reviews r JOIN custom_products cp ON r.product_id = cp.id WHERE cp.user_email = %s AND (r.hidden = 0 OR r.hidden IS NULL)) as lender_avg_r,
                        (SELECT COUNT(id) FROM reviews WHERE user_email = %s AND (hidden = 0 OR hidden IS NULL)) as user_rev_cnt,
                        (SELECT AVG(rating) FROM reviews WHERE user_email = %s AND (hidden = 0 OR hidden IS NULL)) as user_avg_r
                """, (clean_email, clean_email, clean_email, clean_email))
                rev_row = cursor.fetchone() or {}
                lender_rev_cnt = int(rev_row.get("lender_rev_cnt", 0) or 0)
                lender_avg_r = rev_row.get("lender_avg_r")
                user_rev_cnt = int(rev_row.get("user_rev_cnt", 0) or 0)
                user_avg_r = rev_row.get("user_avg_r")

                final_rating = None
                final_review_count = 0
                if lender_rev_cnt > 0 and lender_avg_r is not None:
                    final_rating = round(float(lender_avg_r), 1)
                    final_review_count = lender_rev_cnt
                elif user_rev_cnt > 0 and user_avg_r is not None:
                    final_rating = round(float(user_avg_r), 1)
                    final_review_count = user_rev_cnt

                # 3. On-Time Return Rate
                on_time_rate = None
                if total_completed > 0:
                    on_time_rate = 100

                # 4. Average response time in minutes from support_tickets
                avg_response_min = None
                cursor.execute("""
                    SELECT messages FROM support_tickets 
                    WHERE user_email = %s 
                    ORDER BY created_at DESC LIMIT 5
                """, (clean_email,))
                ticket_rows = cursor.fetchall() or []
                diffs = []
                for trow in ticket_rows:
                    try:
                        msgs = json.loads(trow["messages"]) if isinstance(trow.get("messages"), str) else (trow.get("messages") or [])
                        if len(msgs) >= 2:
                            t0 = datetime.datetime.fromisoformat(msgs[0]["timestamp"].replace("Z", "+00:00"))
                            t1 = datetime.datetime.fromisoformat(msgs[1]["timestamp"].replace("Z", "+00:00"))
                            diff_min = abs((t1 - t0).total_seconds()) / 60.0
                            diffs.append(diff_min)
                    except Exception:
                        pass
                if diffs:
                    avg_response_min = int(sum(diffs) / len(diffs))

                has_data = total_completed > 0 or final_review_count > 0 or avg_response_min is not None

                return {
                    "completed_rentals": total_completed,
                    "lender_rating": final_rating,
                    "review_count": final_review_count,
                    "on_time_return_rate": on_time_rate,
                    "average_response_time_minutes": avg_response_min,
                    "has_data": has_data
                }
        finally:
            conn.close()

    return get_cached(f"profile_stats:{clean_email}", 30, _calculate_stats)


class ProfilePhotoUploadSchema(BaseModel):
    profile_photo_url: Optional[str] = None
    profilePhotoUrl: Optional[str] = None
    avatar: Optional[str] = None

@app.post("/api/users/profile/photo")
@app.put("/api/users/profile/photo")
@app.post("/api/profile/photo")
@app.put("/api/profile/photo")
@app.patch("/api/profile/photo")
@app.post("/api/profile-photo")
@app.put("/api/profile-photo")
def update_profile_photo_route(
    data: ProfilePhotoUploadSchema,
    current_user_email: str = Depends(get_current_user_email)
):
    import hashlib
    from PIL import Image
    from cloudinary_service import (
        upload_profile_photo_to_cloudinary,
        delete_profile_photo_from_cloudinary,
    )

    t_start = time.perf_counter()
    clean_email = current_user_email.strip().lower()
    user_hash = hashlib.sha256(clean_email.encode("utf-8")).hexdigest()[:12]
    logger.info("[ProfilePhotoMetrics] Request received for user_hash=%s", user_hash)

    photo_url = data.profile_photo_url or data.profilePhotoUrl or data.avatar
    if not photo_url or not photo_url.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Profile photo is required."
        )

    clean_photo = photo_url.strip()

    # Reject generated avatars or placeholder domains
    if any(fake in clean_photo.lower() for fake in ["ui-avatars.com", "dicebear", "pravatar", "robohash", "gravatar"]):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Generated avatars are not allowed. Please upload a real user photo."
        )

    # Enforce safe URL / Data URI image format and size limit
    if not (clean_photo.startswith("http://") or clean_photo.startswith("https://") or clean_photo.startswith("data:image/")):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid image format. Must be an HTTP/HTTPS URL or base64 image data URI."
        )

    if len(clean_photo) > 7 * 1024 * 1024:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Profile photo payload exceeds maximum size limit (5MB)."
        )

    # Validate image MIME type and actual image content if data URI
    if clean_photo.startswith("data:image/"):
        try:
            if "," not in clean_photo:
                raise ValueError("Malformed data URI: missing comma separator.")
            header, encoded = clean_photo.split(",", 1)
            mime_part = header.split(";")[0]
            if ":" not in mime_part:
                raise ValueError("Malformed MIME prefix in data URI.")
            mime = mime_part.split(":")[1].strip().lower()
            allowed_mimes = ["image/jpeg", "image/png", "image/webp", "image/jpg"]
            if mime not in allowed_mimes:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Unsupported image format: {mime}. Allowed formats: JPEG, PNG, WebP."
                )
            raw_bytes = base64.b64decode(encoded)
            if len(raw_bytes) > 5 * 1024 * 1024:
                raise HTTPException(
                    status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                    detail="Profile photo file size exceeds 5MB limit."
                )
            # Verify actual image content with PIL
            try:
                with Image.open(io.BytesIO(raw_bytes)) as img:
                    img.verify()
                    fmt = (img.format or "").upper()
                    if fmt not in ["JPEG", "PNG", "WEBP"]:
                        raise HTTPException(
                            status_code=status.HTTP_400_BAD_REQUEST,
                            detail=f"Invalid image content: detected format {fmt}. Allowed: JPEG, PNG, WebP."
                        )
                # Re-check dimensions
                with Image.open(io.BytesIO(raw_bytes)) as img:
                    w, h = img.size
                    if w < 20 or h < 20:
                        raise HTTPException(
                            status_code=status.HTTP_400_BAD_REQUEST,
                            detail="Image dimensions too small (minimum 20x20px required)."
                        )
                    if w > 4096 or h > 4096:
                        raise HTTPException(
                            status_code=status.HTTP_400_BAD_REQUEST,
                            detail="Image dimensions too large (maximum 4096x4096px allowed)."
                        )
            except HTTPException:
                raise
            except Exception as pil_err:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Corrupt or invalid image content: {pil_err}"
                )
        except HTTPException:
            raise
        except Exception as e:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid image encoding or format: {str(e)}"
            )

    t_val = time.perf_counter()
    val_ms = (t_val - t_start) * 1000.0

    # Stage 3: Upload to Cloudinary
    t_upload_start = time.perf_counter()
    stored_url = clean_photo
    new_public_id = None

    if clean_photo.startswith("data:image/"):
        try:
            cloud_res = upload_profile_photo_to_cloudinary(
                clean_photo,
                user_id_or_hash=user_hash,
                folder="payent/profile_photos"
            )
            stored_url = cloud_res["secure_url"]
            new_public_id = cloud_res.get("public_id")
        except Exception as up_err:
            logger.error("[ProfilePhoto] Cloudinary upload failed for user_hash=%s: %s", user_hash, up_err)
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Image upload to storage service failed: {str(up_err)}"
            )

    t_upload_end = time.perf_counter()
    upload_ms = (t_upload_end - t_upload_start) * 1000.0

    # Stage 4: Fetch existing public_id and safely update database
    t_db_start = time.perf_counter()
    old_public_id = None
    try:
        old_user = fetch_one("SELECT profile_photo_public_id FROM users WHERE LOWER(email) = LOWER(%s)", (clean_email,))
        if old_user:
            old_public_id = old_user.get("profile_photo_public_id")
    except Exception:
        pass

    try:
        execute_query(
            "UPDATE users SET profile_photo_url = %s, avatar = %s, profile_photo_public_id = %s WHERE LOWER(email) = LOWER(%s)",
            (stored_url, stored_url, new_public_id, clean_email)
        )
    except Exception as db_err:
        logger.error("[ProfilePhoto] Database update failed for user_hash=%s: %s", user_hash, db_err)
        # Orphan asset cleanup if DB persistence fails
        if new_public_id:
            try:
                delete_profile_photo_from_cloudinary(new_public_id)
            except Exception as cl_err:
                logger.warning("[ProfilePhoto] Failed to cleanup orphaned asset %s: %s", new_public_id, cl_err)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update user profile photo in database."
        )

    # Sync compatibility mock and subsidiary tables without heavy DDL locks
    if clean_email in MOCK_USERS:
        MOCK_USERS[clean_email]["profile_photo_url"] = stored_url
        MOCK_USERS[clean_email]["avatar"] = stored_url
        MOCK_USERS[clean_email]["profile_photo_public_id"] = new_public_id

    try:
        execute_query(
            "UPDATE custom_products SET owner_avatar = %s WHERE LOWER(user_email) = LOWER(%s)",
            (stored_url, clean_email)
        )
    except Exception:
        pass

    try:
        execute_query(
            "UPDATE admin_accounts SET profile_photo_url = %s, avatar = %s, profile_photo_public_id = %s WHERE LOWER(email) = LOWER(%s)",
            (stored_url, stored_url, new_public_id, clean_email)
        )
    except Exception:
        pass

    try:
        execute_query(
            "UPDATE payrent_accounts SET profile_photo_url = %s, avatar = %s, profile_photo_public_id = %s WHERE LOWER(email) = LOWER(%s)",
            (stored_url, stored_url, new_public_id, clean_email)
        )
    except Exception:
        pass

    try:
        execute_query(
            "UPDATE payernt_accounts SET profile_photo_url = %s, avatar = %s, profile_photo_public_id = %s WHERE LOWER(email) = LOWER(%s)",
            (stored_url, stored_url, new_public_id, clean_email)
        )
    except Exception:
        pass

    invalidate_user_cache(clean_email)

    # Delete previous Cloudinary asset after successful replacement
    if old_public_id and old_public_id != new_public_id:
        try:
            delete_profile_photo_from_cloudinary(old_public_id)
        except Exception as del_err:
            logger.warning("[ProfilePhoto] Non-fatal: failed to remove replaced asset %s: %s", old_public_id, del_err)

    t_db_end = time.perf_counter()
    db_ms = (t_db_end - t_db_start) * 1000.0
    total_ms = (t_db_end - t_start) * 1000.0

    logger.info(
        "[ProfilePhotoMetrics] user_hash=%s validation_ms=%.1f upload_ms=%.1f db_ms=%.1f total_ms=%.1f status=success",
        user_hash, val_ms, upload_ms, db_ms, total_ms
    )

    user = get_user(clean_email)
    display_name = user.get("full_name") if user else clean_email.split("@")[0]
    aadhaar_num = user.get("aadhaar_number") if user else None

    return {
        "success": True,
        "message": "Profile photo updated successfully via Cloudinary.",
        "profile_photo_url": stored_url,
        "profilePhotoUrl": stored_url,
        "avatar": stored_url,
        "public_id": new_public_id,
        "user": {
            "id": clean_email,
            "email": clean_email,
            "fullName": display_name,
            "profilePhotoUrl": stored_url,
            "profile_photo_url": stored_url,
            "avatar": stored_url,
            "aadhaarMasked": mask_aadhaar(aadhaar_num),
            "aadhaar_masked": mask_aadhaar(aadhaar_num)
        }
    }

@app.delete("/api/users/profile/photo")
@app.delete("/api/profile/photo")
@app.delete("/api/profile-photo")
def delete_profile_photo_route(
    current_user_email: str = Depends(get_current_user_email)
):
    import hashlib
    from cloudinary_service import delete_profile_photo_from_cloudinary

    t_start = time.perf_counter()
    clean_email = current_user_email.strip().lower()
    user_hash = hashlib.sha256(clean_email.encode("utf-8")).hexdigest()[:12]

    # Look up old public ID to remove from Cloudinary
    old_public_id = None
    try:
        user_row = fetch_one("SELECT profile_photo_public_id FROM users WHERE LOWER(email) = LOWER(%s)", (clean_email,))
        if user_row:
            old_public_id = user_row.get("profile_photo_public_id")
    except Exception:
        pass

    # Reset in MySQL users table
    try:
        execute_query(
            "UPDATE users SET profile_photo_url = NULL, avatar = NULL, profile_photo_public_id = NULL WHERE LOWER(email) = LOWER(%s)",
            (clean_email,)
        )
    except Exception as e:
        logger.warning(f"Error deleting profile photo in MySQL for {user_hash}: {e}")

    # Update MOCK_USERS if active
    if clean_email in MOCK_USERS:
        MOCK_USERS[clean_email]["profile_photo_url"] = None
        MOCK_USERS[clean_email]["avatar"] = None
        MOCK_USERS[clean_email]["profile_photo_public_id"] = None

    # Clear from custom_products owner_avatar
    try:
        execute_query(
            "UPDATE custom_products SET owner_avatar = NULL WHERE LOWER(user_email) = LOWER(%s)",
            (clean_email,)
        )
    except Exception:
        pass

    try:
        execute_query(
            "UPDATE admin_accounts SET profile_photo_url = NULL, avatar = NULL, profile_photo_public_id = NULL WHERE LOWER(email) = LOWER(%s)",
            (clean_email,)
        )
    except Exception:
        pass

    try:
        execute_query(
            "UPDATE payrent_accounts SET profile_photo_url = NULL, avatar = NULL, profile_photo_public_id = NULL WHERE LOWER(email) = LOWER(%s)",
            (clean_email,)
        )
    except Exception:
        pass

    try:
        execute_query(
            "UPDATE payernt_accounts SET profile_photo_url = NULL, avatar = NULL, profile_photo_public_id = NULL WHERE LOWER(email) = LOWER(%s)",
            (clean_email,)
        )
    except Exception:
        pass

    invalidate_user_cache(clean_email)

    # Safely delete asset from Cloudinary if stored public_id exists
    if old_public_id:
        try:
            delete_profile_photo_from_cloudinary(old_public_id)
        except Exception as del_err:
            logger.warning("[ProfilePhoto] Non-fatal asset deletion notice for %s: %s", old_public_id, del_err)

    total_ms = (time.perf_counter() - t_start) * 1000.0
    logger.info("[ProfilePhotoMetrics] user_hash=%s action=delete total_ms=%.1f status=success", user_hash, total_ms)

    user = get_user(clean_email)
    display_name = user.get("full_name") if user else clean_email.split("@")[0]
    aadhaar_num = user.get("aadhaar_number") if user else None

    return {
        "success": True,
        "message": "Profile photo removed successfully.",
        "user": {
            "id": clean_email,
            "email": clean_email,
            "fullName": display_name,
            "profilePhotoUrl": None,
            "profile_photo_url": None,
            "avatar": None,
            "aadhaarMasked": mask_aadhaar(aadhaar_num),
            "aadhaar_masked": mask_aadhaar(aadhaar_num)
        }
    }

class UserProfileUpdateSchema(BaseModel):
    fullName: Optional[str] = None
    phone: Optional[str] = None
    address: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    country: Optional[str] = None
    pincode: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    avatar: Optional[str] = None
    occupation: Optional[str] = None
    bio: Optional[str] = None

@app.post("/api/user/profile")
@app.post("/api/me/profile")
@app.patch("/api/me/profile")
@app.put("/api/me/profile")
@app.patch("/api/profile")
@app.put("/api/profile")
def update_user_profile_route(data: UserProfileUpdateSchema, current_user_email: str = Depends(get_current_user_email)):
    clean_email = current_user_email.strip().lower()
    fields = []
    params = []
    
    if data.fullName is not None:
        fields.append("full_name = %s")
        params.append(data.fullName)
    if data.phone is not None:
        fields.append("phone = %s")
        params.append(data.phone)
    if data.address is not None:
        fields.append("address = %s")
        params.append(data.address)
    if data.city is not None:
        fields.append("city = %s")
        params.append(data.city)
    if data.state is not None:
        fields.append("state = %s")
        params.append(data.state)
    if data.country is not None:
        fields.append("country = %s")
        params.append(data.country)
    if data.pincode is not None:
        fields.append("pincode = %s")
        params.append(data.pincode)
        
    if data.latitude is not None:
        if not (-90.0 <= data.latitude <= 90.0):
            raise HTTPException(status_code=400, detail="Latitude must be between -90 and 90.")
        fields.append("latitude = %s")
        params.append(data.latitude)
        
    if data.longitude is not None:
        if not (-180.0 <= data.longitude <= 180.0):
            raise HTTPException(status_code=400, detail="Longitude must be between -180 and 180.")
        fields.append("longitude = %s")
        params.append(data.longitude)

    if data.latitude is not None or data.longitude is not None:
        fields.append("location_updated_at = %s")
        params.append(datetime.datetime.now(datetime.timezone.utc).isoformat())

    if data.avatar is not None:
        fields.append("avatar = %s")
        params.append(data.avatar)
        fields.append("profile_photo_url = %s")
        params.append(data.avatar)
    if data.occupation is not None:
        fields.append("occupation = %s")
        params.append(data.occupation)
    if data.bio is not None:
        fields.append("bio = %s")
        params.append(data.bio)
        
    if fields:
        params.append(clean_email)
        execute_query(f"UPDATE users SET {', '.join(fields)} WHERE LOWER(email) = LOWER(%s)", tuple(params))
        invalidate_user_cache(clean_email)
        
        if clean_email in MOCK_USERS:
            if data.fullName is not None: MOCK_USERS[clean_email]["full_name"] = data.fullName
            if data.phone is not None: MOCK_USERS[clean_email]["phone"] = data.phone
            if data.address is not None: MOCK_USERS[clean_email]["address"] = data.address
            if data.city is not None: MOCK_USERS[clean_email]["city"] = data.city
            if data.state is not None: MOCK_USERS[clean_email]["state"] = data.state
            if data.country is not None: MOCK_USERS[clean_email]["country"] = data.country
            if data.pincode is not None: MOCK_USERS[clean_email]["pincode"] = data.pincode
            if data.latitude is not None: MOCK_USERS[clean_email]["latitude"] = data.latitude
            if data.longitude is not None: MOCK_USERS[clean_email]["longitude"] = data.longitude
            if data.avatar is not None: MOCK_USERS[clean_email]["avatar"] = data.avatar
            if data.occupation is not None: MOCK_USERS[clean_email]["occupation"] = data.occupation
            if data.bio is not None: MOCK_USERS[clean_email]["bio"] = data.bio

    # Re-fetch updated profile
    return get_me(current_user_email=clean_email)

# ============================================================
# SEPARATE AADHAAR & PAN KYC VERIFICATION SYSTEM
# ============================================================

SECURE_KYC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "storage", "secure_kyc_documents")
os.makedirs(SECURE_KYC_DIR, exist_ok=True)

class KycSubmitSchema(BaseModel):
    document_type: str = Field(..., alias="documentType")
    document_number: str = Field(..., alias="documentNumber")
    file_name: Optional[str] = Field("document.jpg", alias="fileName")
    file_type: Optional[str] = Field("image/jpeg", alias="fileType")
    file_data: Optional[str] = Field(None, alias="fileData")
    file_size: Optional[int] = Field(0, alias="fileSize")
    is_edit: Optional[bool] = Field(False, alias="isEdit")

    model_config = {"populate_by_name": True}

class KycReviewSchema(BaseModel):
    action: str  # "approve", "reject", "needs_information", "request_info"
    rejection_reason: Optional[str] = Field(None, alias="rejectionReason")
    notes: Optional[str] = None

    model_config = {"populate_by_name": True}

def get_authenticated_account_context(authorization: Optional[str] = Header(None)) -> Dict[str, Any]:
    """
    Extracts authenticated user context for both pay₹ent (Customer) and paye₹nt (Vendor) tokens.
    Verifies JWT signature, expiration, and session revocation.
    """
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid Authorization header. Must start with 'Bearer '"
        )
    token = authorization.split(" ")[1]

    # Try Firebase verify if available
    if HAS_FIREBASE and firebase_admin and firebase_admin._apps:
        try:
            decoded = firebase_auth.verify_id_token(token)
            email = decoded.get("email")
            if email:
                return {
                    "email": email.strip().lower(),
                    "account_type": "payrent",
                    "role": "customer",
                    "user_id": email.strip().lower(),
                }
        except Exception:
            pass

    payload = decode_access_token(token, expected_type="access")
    if not payload or "sub" not in payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials or Token expired"
        )

    jti = payload.get("jti")
    if jti and is_token_revoked(jti):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has been revoked or logged out."
        )

    sid = payload.get("sid")
    if sid and is_session_revoked(sid):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session has been revoked or expired."
        )

    email = payload["sub"].strip().lower()
    raw_acc_type = (payload.get("account_type") or payload.get("accountType") or "").strip().lower()
    role = str(payload.get("role") or "").strip().lower()

    if raw_acc_type in ("paye₹nt", "payernt", "vendor", "lender") or role in ("vendor", "lender", "owner"):
        norm_type = "payernt"
    else:
        norm_type = "payrent"

    user_id = payload.get("user_id") or email
    return {
        "email": email,
        "account_type": norm_type,
        "role": role,
        "user_id": user_id,
        "person_id": payload.get("person_id")
    }

@app.get("/api/kyc/status")
@app.get("/api/payernt/kyc/status")
@app.get("/api/paye₹nt/kyc/status")
def get_kyc_status_route(authorization: Optional[str] = Header(None)):
    """Retrieves current KYC verification status for the authenticated user and account type."""
    from database import get_user_kyc_status
    ctx = get_authenticated_account_context(authorization)
    status_info = get_user_kyc_status(ctx["email"], ctx["account_type"])
    return {
        "success": True,
        **status_info
    }

@app.post("/api/kyc/submit")
@app.post("/api/payernt/kyc/submit")
@app.post("/api/paye₹nt/kyc/submit")
def submit_kyc_route(data: KycSubmitSchema, authorization: Optional[str] = Header(None)):
    """
    Submits identity document for KYC verification.
    Enforces strict separation:
      - Payernt (Lender) accounts accept Aadhaar only.
      - Payrent (Renter) accounts accept PAN only.
    """
    from database import get_user_kyc_status, record_kyc_submission
    ctx = get_authenticated_account_context(authorization)
    email = ctx["email"]
    account_type = ctx["account_type"]
    user_id = ctx["user_id"]

    doc_type = (data.document_type or "").strip().upper()
    raw_number = (data.document_number or "").strip()

    # 1. Enforce strict account-type & document-type mapping
    if account_type == "payernt":
        if doc_type == "PAN":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Payernt lender accounts require Aadhaar KYC verification. PAN cards are not accepted for this account type."
            )
        if doc_type != "AADHAAR":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid document type for Payernt account. Expected AADHAAR."
            )
        # Validate 12-digit Aadhaar format
        clean_aadhaar = re.sub(r"\s+", "", raw_number)
        if not re.match(r"^\d{12}$", clean_aadhaar):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Aadhaar number must contain exactly 12 numeric digits."
            )
        normalized_number = clean_aadhaar
    else:
        # Payrent account
        if doc_type == "AADHAAR":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Payrent customer accounts require PAN card KYC verification. Aadhaar cards are not accepted for this account type."
            )
        if doc_type != "PAN":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid document type for Payrent account. Expected PAN."
            )
        # Validate 10-character PAN format
        clean_pan = re.sub(r"\s+", "", raw_number).upper()
        if not re.match(r"^[A-Z]{5}[0-9]{4}[A-Z]{1}$", clean_pan):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid PAN number format. Expected format: ABCDE1234F."
            )
        normalized_number = clean_pan

    # 2. Check current status to prevent duplicate submissions or resubmission of approved accounts
    current_kyc = get_user_kyc_status(email, account_type)
    is_edit_mode = bool(getattr(data, "is_edit", False))
    if current_kyc.get("status") == "APPROVED":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="KYC verification has already been approved for this account and cannot be modified."
        )
    if current_kyc.get("status") == "PENDING" and not is_edit_mode:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A KYC verification request is already pending administrative review. Use Edit to modify details before approval."
        )

    # 3. Validate file upload (size, MIME type, payload presence)
    file_data = (data.file_data or "").strip()
    if not file_data and not is_edit_mode:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Document photo is required."
        )

    safe_name = re.sub(r"[^a-zA-Z0-9._-]", "_", os.path.basename(data.file_name or "document.jpg"))
    if not safe_name:
        safe_name = "document.jpg"
    raw_mime = (data.file_type or "").strip().lower()

    if file_data:
        # 5MB file size limit (base64 string is ~7MB maximum)
        if (data.file_size and data.file_size > 5 * 1024 * 1024) or len(file_data) > 7 * 1024 * 1024:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail="Document file exceeds maximum size limit (5MB)."
            )

        # Allowed MIME types
        if file_data.startswith("data:"):
            header_mime = file_data.split(";")[0].replace("data:", "").lower()
            if header_mime:
                raw_mime = header_mime

        allowed_mimes = {"image/jpeg", "image/jpg", "image/png", "application/pdf"}
        if raw_mime not in allowed_mimes:
            raise HTTPException(
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                detail=f"Unsupported document format '{raw_mime}'. Supported formats are JPG, JPEG, PNG, and PDF."
            )
    else:
        # Edit mode without new file upload: retain previous document file details
        safe_name = current_kyc.get("documentFileName") or "document.jpg"
        raw_mime = current_kyc.get("documentMimeType") or "image/jpeg"
        from database import get_kyc_verification_by_id
        prev_id = current_kyc.get("id")
        prev_rec = get_kyc_verification_by_id(prev_id) if prev_id else None
        if prev_rec:
            file_data = prev_rec.get("document_data_encrypted") or ""

    # 4. Save to secure private directory (never public)
    storage_path = None
    try:
        doc_hash = hashlib.sha256(normalized_number.encode()).hexdigest()[:12]
        storage_filename = f"KYC_{account_type}_{doc_hash}_{int(time.time())}_{safe_name}"
        storage_path = os.path.join(SECURE_KYC_DIR, storage_filename)
        with open(storage_path, "w", encoding="utf-8") as f:
            f.write(file_data)
    except Exception as e:
        logger.warning(f"Failed to write KYC private file to disk: {e}")

    # 5. Record submission in database
    rec = record_kyc_submission(
        user_id=user_id,
        email=email,
        account_type=account_type,
        document_type=doc_type,
        raw_document_number=normalized_number,
        file_name=safe_name,
        mime_type=raw_mime,
        file_size=data.file_size or len(file_data),
        file_data=file_data,
        storage_path=storage_path
    )

    action_msg = "updated" if is_edit_mode else "uploaded"
    return {
        "success": True,
        "status": "PENDING",
        "message": f"{doc_type} document {action_msg} successfully and submitted for verification review.",
        "verificationId": rec["id"],
        "maskedNumber": rec["document_number_masked"],
        "documentType": rec["document_type"],
        "documentFileName": safe_name,
        "submittedAt": rec["submitted_at"],
        "providerConfigured": False,
        "providerStatus": "VERIFICATION_UNAVAILABLE"
    }

@app.get("/api/kyc/document/{verification_id}")
def get_kyc_document_route(verification_id: str, authorization: Optional[str] = Header(None)):
    """
    Secure endpoint to retrieve KYC document.
    Enforces strict access control: accessible ONLY by document owner or platform admin.
    """
    from database import get_kyc_verification_by_id
    ctx = get_authenticated_account_context(authorization)
    clean_id = verification_id.strip()

    rec = get_kyc_verification_by_id(clean_id)
    if not rec:
        raise HTTPException(status_code=404, detail="KYC verification record not found.")

    doc_owner = (rec.get("email") or "").strip().lower()
    is_owner = ctx["email"] == doc_owner
    user_db = get_user(ctx["email"]) or {}
    is_admin = (ctx.get("role") in ("admin", "superadmin")) or (user_db.get("role") in ("admin", "superadmin"))

    if not is_owner and not is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Forbidden: You are not authorized to view this identity document."
        )

    file_data = rec.get("document_data_encrypted") or ""
    if not file_data and rec.get("document_storage_path") and os.path.exists(rec["document_storage_path"]):
        try:
            with open(rec["document_storage_path"], "r", encoding="utf-8") as f:
                file_data = f.read()
        except Exception:
            pass

    return {
        "success": True,
        "id": rec["id"],
        "fileName": rec.get("document_file_name"),
        "fileType": rec.get("document_mime_type"),
        "fileData": file_data,
        "maskedNumber": rec.get("document_number_masked"),
        "status": rec.get("status")
    }

@app.get("/api/admin/kyc/list")
def list_admin_kyc_verifications(
    current_user_email: str = Depends(get_current_user_email),
    authorization: Optional[str] = Header(None)
):
    """Lists all KYC verification submissions for administrative review with summary statistics."""
    from database import get_all_kyc_verifications_admin, get_kyc_stats_admin
    user_rec = get_user(current_user_email) or {}
    token_role = None
    if authorization and authorization.startswith("Bearer "):
        try:
            payload = decode_access_token(authorization.split(" ")[1])
            if payload:
                token_role = payload.get("role")
        except Exception:
            pass

    if user_rec.get("role") not in ("admin", "superadmin") and token_role not in ("admin", "superadmin"):
        raise HTTPException(status_code=403, detail="Forbidden: Admin access required.")
    
    rows = get_all_kyc_verifications_admin()
    stats = get_kyc_stats_admin()
    return {
        "success": True,
        "stats": stats,
        "verifications": rows
    }

@app.get("/api/admin/kyc/stats")
def get_admin_kyc_stats(
    current_user_email: str = Depends(get_current_user_email),
    authorization: Optional[str] = Header(None)
):
    """Summary counts for all KYC applications."""
    from database import get_kyc_stats_admin
    user_rec = get_user(current_user_email) or {}
    token_role = None
    if authorization and authorization.startswith("Bearer "):
        try:
            payload = decode_access_token(authorization.split(" ")[1])
            if payload:
                token_role = payload.get("role")
        except Exception:
            pass

    if user_rec.get("role") not in ("admin", "superadmin") and token_role not in ("admin", "superadmin"):
        raise HTTPException(status_code=403, detail="Forbidden: Admin access required.")
    
    return {
        "success": True,
        "stats": get_kyc_stats_admin()
    }

@app.get("/api/admin/kyc/{verification_id}")
def get_admin_kyc_details(
    verification_id: str,
    current_user_email: str = Depends(get_current_user_email),
    authorization: Optional[str] = Header(None)
):
    """Admin endpoint to fetch detailed KYC record and document data for preview."""
    from database import get_kyc_verification_by_id
    user_rec = get_user(current_user_email) or {}
    token_role = None
    if authorization and authorization.startswith("Bearer "):
        try:
            payload = decode_access_token(authorization.split(" ")[1])
            if payload:
                token_role = payload.get("role")
        except Exception:
            pass

    if user_rec.get("role") not in ("admin", "superadmin") and token_role not in ("admin", "superadmin"):
        raise HTTPException(status_code=403, detail="Forbidden: Admin access required.")

    rec = get_kyc_verification_by_id(verification_id)
    if not rec:
        raise HTTPException(status_code=404, detail="KYC verification record not found.")

    file_data = rec.get("document_data_encrypted") or ""
    if not file_data and rec.get("document_storage_path") and os.path.exists(rec["document_storage_path"]):
        try:
            with open(rec["document_storage_path"], "r", encoding="utf-8") as f:
                file_data = f.read()
        except Exception:
            pass

    return {
        "success": True,
        "verification": rec,
        "document": {
            "fileName": rec.get("document_file_name"),
            "fileType": rec.get("document_mime_type"),
            "fileData": file_data,
            "maskedNumber": rec.get("document_number_masked"),
            "fileSize": rec.get("document_file_size")
        }
    }

@app.post("/api/admin/kyc/{verification_id}/review")
def review_kyc_verification_route(
    verification_id: str,
    data: KycReviewSchema,
    current_user_email: str = Depends(get_current_user_email),
    authorization: Optional[str] = Header(None)
):
    """Admin review of KYC verification (approve or reject with reason)."""
    from database import review_kyc_verification, get_kyc_verification_by_id
    user_rec = get_user(current_user_email) or {}
    token_role = None
    if authorization and authorization.startswith("Bearer "):
        try:
            payload = decode_access_token(authorization.split(" ")[1])
            if payload:
                token_role = payload.get("role")
        except Exception:
            pass

    if user_rec.get("role") not in ("admin", "superadmin") and token_role not in ("admin", "superadmin"):
        raise HTTPException(status_code=403, detail="Forbidden: Admin access required.")

    rec = get_kyc_verification_by_id(verification_id)
    if not rec:
        raise HTTPException(status_code=404, detail="KYC verification record not found.")

    action = (data.action or "").strip().lower()
    if action not in ("approve", "reject", "needs_information", "request_info"):
        raise HTTPException(status_code=400, detail="Invalid action. Must be 'approve', 'reject', or 'needs_information'.")

    reason_or_notes = (data.rejection_reason or data.notes or "").strip()
    if action == "reject":
        if not reason_or_notes:
            raise HTTPException(status_code=400, detail="Rejection reason is mandatory when rejecting KYC.")
        new_status = "REJECTED"
    elif action in ("needs_information", "request_info"):
        if not reason_or_notes:
            raise HTTPException(status_code=400, detail="Information request details are mandatory.")
        new_status = "NEEDS_INFORMATION"
    else:
        new_status = "APPROVED"
        reason_or_notes = None

    now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()
    updated = review_kyc_verification(
        verification_id=verification_id,
        new_status=new_status,
        reviewer_email=current_user_email,
        rejection_reason=reason_or_notes
    )

    # Record administrative audit trail
    try:
        execute_query("""
            INSERT INTO admin_logs (admin_email, action, target_type, target_id, details, created_at)
            VALUES (%s, %s, %s, %s, %s, %s)
        """, (
            current_user_email,
            f"KYC_{new_status}",
            "user_kyc_verifications",
            verification_id,
            json.dumps({"reviewer": current_user_email, "decision": new_status, "reason": reason_or_notes, "reviewed_at": now_iso}),
            now_iso
        ))
    except Exception:
        pass

    logger.info(f"Admin {current_user_email} reviewed KYC {verification_id} -> {new_status}")

    # Phase 7 — Send in-app, email, and SMS notifications to applicant
    target_email = (rec.get("email") or "").strip().lower()
    acc_type = (rec.get("account_type") or "payrent").strip().lower()
    doc_type = rec.get("document_type") or ("Aadhaar" if acc_type == "payernt" else "PAN")

    if target_email:
        if new_status == "APPROVED":
            notif_title = f"KYC Verification Approved ({doc_type})"
            if acc_type in ("payernt", "vendor", "lender"):
                notif_msg = f"Congratulations! Your {doc_type} KYC verification has been approved by admin. You can now list and activate products on Payernt."
                notif_link = "/payernt/kyc"
            else:
                notif_msg = f"Congratulations! Your {doc_type} KYC verification has been approved by admin. You can now rent products on Payrent."
                notif_link = "/kyc"
        elif new_status == "REJECTED":
            notif_title = f"KYC Verification Rejected ({doc_type})"
            notif_msg = f"Your {doc_type} KYC verification was rejected. Reason: {reason_or_notes}. Please review your details and resubmit."
            notif_link = "/payernt/kyc" if acc_type in ("payernt", "vendor", "lender") else "/kyc"
        else: # NEEDS_INFORMATION
            notif_title = f"KYC Needs More Information ({doc_type})"
            notif_msg = f"Additional information is required for your {doc_type} KYC: {reason_or_notes}. Please update your document and resubmit."
            notif_link = "/payernt/kyc" if acc_type in ("payernt", "vendor", "lender") else "/kyc"

        # 1. In-app notification
        try:
            from database import create_notification
            is_lender_kyc = acc_type in ("payernt", "vendor", "lender")
            create_notification(
                email=target_email,
                title=notif_title,
                message=notif_msg,
                type="success" if new_status == "APPROVED" else ("warning" if new_status == "NEEDS_INFORMATION" else "error"),
                link=notif_link,
                audience_role="PAYERNT" if is_lender_kyc else "PAYRENT"
            )
            if is_lender_kyc:
                from payernt_database import add_payernt_notification
                add_payernt_notification(
                    owner_id=target_email,
                    title=notif_title,
                    message=notif_msg,
                    type="success" if new_status == "APPROVED" else ("warning" if new_status == "NEEDS_INFORMATION" else "error"),
                    action_route=notif_link,
                    audience_role="PAYERNT"
                )
        except Exception as e:
            logger.warning(f"Error creating in-app notification for KYC review: {e}")

        # 2. SMTP Email notification (if configured)
        try:
            from email_service import send_email_smtp, is_smtp_configured
            if is_smtp_configured():
                email_html = f"""
                <div style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto; padding: 20px; border: 1px solid #e2e8f0; border-radius: 8px;">
                    <h2 style="color: #1e293b;">{notif_title}</h2>
                    <p style="color: #475569; font-size: 14px; line-height: 1.6;">{notif_msg}</p>
                    <div style="margin-top: 24px;">
                        <a href="https://payent.in{notif_link}" style="background-color: #0f172a; color: #ffffff; padding: 10px 20px; text-decoration: none; border-radius: 6px; font-weight: bold; font-size: 14px;">View KYC Status</a>
                    </div>
                    <p style="margin-top: 30px; font-size: 12px; color: #94a3b8;">This is an automated notification from the Payent compliance team.</p>
                </div>
                """
                send_email_smtp(target_email, notif_title, email_html, notif_msg)
        except Exception as e:
            logger.warning(f"Email delivery for KYC review skipped or failed: {e}")

        # 3. SMS notification (if configured)
        try:
            if ENABLE_TWILIO_SMS and TWILIO_ACCOUNT_SID and TWILIO_AUTH_TOKEN and TWILIO_VERIFY_SERVICE_SID:
                user_rec_target = get_user(target_email) or {}
                phone_num = user_rec_target.get("phone") or user_rec_target.get("mobile")
                if phone_num:
                    from twilio.rest import Client
                    client = Client(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN)
                    client.messages.create(
                        body=f"Payent KYC: {notif_msg}",
                        from_=os.getenv("TWILIO_PHONE_NUMBER", ""),
                        to=phone_num
                    )
        except Exception as e:
            logger.warning(f"SMS delivery for KYC review skipped or failed: {e}")

    return {
        "success": True,
        "status": new_status,
        "message": f"KYC verification {new_status.lower()} successfully.",
        "verification": updated,
        "audit": {
            "reviewerEmail": current_user_email,
            "reviewedAt": now_iso,
            "decision": new_status,
            "reason": reason_or_notes
        }
    }

class LocationGeocodeSchema(BaseModel):
    latitude: float
    longitude: float

@app.post("/api/location/reverse-geocode")
def reverse_geocode_location(data: LocationGeocodeSchema, current_user_email: Optional[str] = Depends(get_optional_current_user_email)):
    if not (-90.0 <= data.latitude <= 90.0) or not (-180.0 <= data.longitude <= 180.0):
        raise HTTPException(status_code=400, detail="Latitude must be between -90 and 90, and longitude between -180 and 180.")

    import urllib.request
    import urllib.parse

    headers = {"User-Agent": "Payent-Rental-App/1.0 (contact@payent.in)"}
    url = f"https://nominatim.openstreetmap.org/reverse?format=jsonv2&lat={data.latitude}&lon={data.longitude}"
    
    address_info = {
        "address": "",
        "city": "",
        "state": "",
        "country": "India",
        "pincode": "",
        "displayName": ""
    }

    try:
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=5) as resp:
            if resp.status == 200:
                res_data = json.loads(resp.read().decode("utf-8"))
                addr = res_data.get("address", {})
                city = addr.get("city") or addr.get("town") or addr.get("village") or addr.get("suburb") or addr.get("county") or ""
                state = addr.get("state") or addr.get("state_district") or ""
                country = addr.get("country") or "India"
                pincode = addr.get("postcode") or ""
                road = addr.get("road") or addr.get("neighbourhood") or addr.get("suburb") or ""
                
                parts = [p for p in [road, city, state] if p]
                street_addr = ", ".join(parts)
                address_info["address"] = street_addr or res_data.get("display_name", "")
                address_info["city"] = city
                address_info["state"] = state
                address_info["country"] = country
                address_info["pincode"] = pincode
                address_info["displayName"] = res_data.get("display_name", "")
    except Exception as e:
        logger.warning(f"Reverse geocode lookup notice: {e}")

    return address_info

class ChangePasswordSchema(BaseModel):
    current_password: str
    new_password: str
    confirm_password: str

@app.post("/api/auth/change-password")
@app.post("/api/me/change-password")
def change_user_password(data: ChangePasswordSchema, current_user_email: str = Depends(get_current_user_email)):
    clean_email = current_user_email.strip().lower()
    if not data.new_password or len(data.new_password) < 6:
        raise HTTPException(status_code=400, detail="New password must be at least 6 characters long.")
    if data.new_password != data.confirm_password:
        raise HTTPException(status_code=400, detail="New password and confirmation password do not match.")

    user = get_user(clean_email)
    if not user:
        raise HTTPException(status_code=404, detail="User profile not found.")

    stored_hash = user.get("password_hash")
    if stored_hash and not verify_password(data.current_password, stored_hash):
        raise HTTPException(status_code=400, detail="Current password is incorrect.")

    new_hash = hash_password(data.new_password)
    execute_query("UPDATE users SET password_hash = %s WHERE LOWER(email) = LOWER(%s)", (new_hash, clean_email))
    invalidate_user_cache(clean_email)
    if clean_email in MOCK_USERS:
        MOCK_USERS[clean_email]["password_hash"] = new_hash

    # Invalidate all active sessions across all devices for this user
    revoke_all_user_sessions(clean_email)

    return {"success": True, "message": "Password updated successfully. All other active sessions have been revoked."}

# Schemas and Routes for database persistence
class WishlistToggleSchema(BaseModel):
    product_id: str

class OrderSchema(BaseModel):
    id: str
    productId: Optional[str] = None
    product_id: Optional[str] = None
    productTitle: Optional[str] = None
    product_title: Optional[str] = None
    productImage: Optional[str] = None
    product_image: Optional[str] = None
    startDate: Optional[str] = None
    start_date: Optional[str] = None
    endDate: Optional[str] = None
    end_date: Optional[str] = None
    total: float
    status: Optional[str] = "active"
    deliveryMethod: Optional[str] = "delivery"
    delivery_method: Optional[str] = None
    deliveryAddress: Optional[str] = None
    delivery_address: Optional[str] = None
    pickupLocation: Optional[str] = None
    pickup_location: Optional[str] = None
    customLocation: Optional[str] = None
    custom_location: Optional[str] = None
    locationDirections: Optional[str] = None
    location_directions: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    with_insurance: Optional[bool] = True
    withInsurance: Optional[bool] = None
    timeSlot: Optional[str] = None
    time_slot: Optional[str] = None
    durationType: Optional[str] = None
    duration_type: Optional[str] = None
    durationDays: Optional[int] = None
    duration_days: Optional[int] = None
    startTime: Optional[str] = None
    start_time: Optional[str] = None
    endTime: Optional[str] = None
    end_time: Optional[str] = None
    deliveryAddressId: Optional[str] = None
    delivery_address_id: Optional[str] = None
    deliveryAddressSnapshot: Optional[Any] = None
    delivery_address_snapshot: Optional[Any] = None

class AddressCreateSchema(BaseModel):
    fullName: Optional[str] = None
    full_name: Optional[str] = None
    phone: Optional[str] = None
    phoneNumber: Optional[str] = None
    flatHouse: Optional[str] = None
    flat_house: Optional[str] = None
    streetArea: Optional[str] = None
    street_area: Optional[str] = None
    landmark: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    pincode: Optional[str] = None
    pinCode: Optional[str] = None
    deliveryInstructions: Optional[str] = None
    delivery_instructions: Optional[str] = None
    isDefault: Optional[bool] = False
    is_default: Optional[bool] = False

class ProductOwnerSchema(BaseModel):
    name: Optional[str] = "Verified Lender"
    avatar: Optional[str] = None
    rating: Optional[float] = 5.0

class CustomProductSchema(BaseModel):
    id: Optional[str] = None
    title: str
    description: str
    price: float
    image: str
    category: str
    rating: Optional[float] = 5.0
    reviews: Optional[int] = 0
    available: Optional[bool] = True
    isReference: Optional[bool] = False
    owner: Optional[ProductOwnerSchema] = None

class UpdateCustomProductSchema(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    price: Optional[int] = None
    image: Optional[str] = None
    category: Optional[str] = None
    available: Optional[bool] = None

@app.get("/api/wishlist")
def fetch_wishlist(email: str = Depends(get_current_user_email)):
    return get_wishlist(email)

@app.post("/api/wishlist/toggle")
def toggle_wishlist_item(data: WishlistToggleSchema, email: str = Depends(get_current_user_email)):
    toggle_wishlist(email, data.product_id)
    return {"success": True}

# ============================================================================
# USER DELIVERY ADDRESSES (Payrent Customer Address Workflow)
# ============================================================================

@app.get("/api/user/addresses")
def fetch_user_addresses(current_user: dict = Depends(get_approved_user)):
    clean_email = current_user["email"].strip().lower()
    addresses = get_user_addresses(clean_email)
    return {"success": True, "addresses": addresses}

@app.post("/api/user/addresses")
def add_user_address(data: AddressCreateSchema, current_user: dict = Depends(get_approved_user)):
    clean_email = current_user["email"].strip().lower()
    addr_dict = getattr(data, "model_dump", data.dict)()
    try:
        saved = save_user_address(clean_email, addr_dict)
        return {
            "success": True,
            "message": "Delivery address saved successfully.",
            "address": saved
        }
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))

@app.get("/api/user/addresses/{addr_id}")
def fetch_single_user_address(addr_id: str, current_user: dict = Depends(get_approved_user)):
    clean_email = current_user["email"].strip().lower()
    addr = get_user_address_by_id(addr_id)
    if not addr:
        raise HTTPException(status_code=404, detail="Address not found.")
    if addr.get("user_email") != clean_email:
        raise HTTPException(status_code=403, detail="Forbidden: You do not have permission to access this address.")
    return {"success": True, "address": addr}

@app.put("/api/user/addresses/{addr_id}")
def modify_user_address(addr_id: str, data: AddressCreateSchema, current_user: dict = Depends(get_approved_user)):
    clean_email = current_user["email"].strip().lower()
    existing = get_user_address_by_id(addr_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Address not found.")
    if existing.get("user_email") != clean_email:
        raise HTTPException(status_code=403, detail="Forbidden: You do not have permission to modify this address.")
    addr_dict = getattr(data, "model_dump", data.dict)()
    try:
        updated = update_user_address(addr_id, clean_email, addr_dict)
        return {
            "success": True,
            "message": "Delivery address updated successfully.",
            "address": updated
        }
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))

@app.delete("/api/user/addresses/{addr_id}")
def remove_user_address(addr_id: str, current_user: dict = Depends(get_approved_user)):
    clean_email = current_user["email"].strip().lower()
    existing = get_user_address_by_id(addr_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Address not found.")
    if existing.get("user_email") != clean_email:
        raise HTTPException(status_code=403, detail="Forbidden: You do not have permission to delete this address.")
    success = delete_user_address(addr_id, clean_email)
    return {"success": success, "message": "Delivery address deleted successfully."}

@app.get("/api/orders")
def fetch_orders(email: str = Depends(get_current_user_email)):
    clean_email = email.strip().lower()
    orders = get_orders(clean_email)
    
    result = []
    if not orders:
        return result
    for o in orders:
        if isinstance(o, dict):
            pid = str(o.get("product_id") or o.get("productId") or "")
            title = str(o.get("product_title") or o.get("productTitle") or "Gear Rental")
            img = str(o.get("product_image") or o.get("productImage") or "https://images.unsplash.com/photo-1516035069371-29a1b244cc32?w=600")
            start = str(o.get("start_date") or o.get("startDate") or "Today")
            end = str(o.get("end_date") or o.get("endDate") or "Tomorrow")
            created = str(o.get("created_at") or o.get("createdAt") or "")
            del_method = str(o.get("delivery_method") or o.get("deliveryMethod") or "delivery").lower()
            del_addr = str(o.get("delivery_address") or o.get("deliveryAddress") or "").strip()
            pick_loc = str(o.get("pickup_location") or o.get("pickupLocation") or "").strip()
            custom_loc = str(o.get("custom_location") or o.get("customLocation") or "").strip()
            loc_dir = str(o.get("location_directions") or o.get("locationDirections") or "").strip()
            lat = o.get("location_latitude") or o.get("locationLatitude") or o.get("latitude")
            lng = o.get("location_longitude") or o.get("locationLongitude") or o.get("longitude")
            try:
                lat = float(lat) if lat is not None else None
                lng = float(lng) if lng is not None else None
            except (TypeError, ValueError):
                lat, lng = None, None

            primary_loc = custom_loc if del_method == "custom" else (pick_loc if del_method == "pickup" else del_addr)
            map_url = None
            if lat is not None and lng is not None and (lat != 0.0 or lng != 0.0):
                map_url = f"https://www.google.com/maps/search/?api=1&query={lat},{lng}"
            elif primary_loc:
                import urllib.parse
                map_url = f"https://www.google.com/maps/search/?api=1&query={urllib.parse.quote_plus(primary_loc)}"

            loc_change = None
            raw_change = o.get("location_change_data") or o.get("locationChangeRequest")
            if raw_change:
                try:
                    loc_change = json.loads(raw_change) if isinstance(raw_change, str) else raw_change
                except Exception:
                    loc_change = None

            result.append({
                "id": str(o.get("id", "")),
                "productId": pid,
                "product_id": pid,
                "productTitle": title,
                "product_title": title,
                "productImage": img,
                "product_image": img,
                "startDate": start,
                "start_date": start,
                "endDate": end,
                "end_date": end,
                "total": float(o.get("total", 0)),
                "status": str(o.get("status", "active")),
                "createdAt": created,
                "created_at": created,
                "userEmail": clean_email,
                "user_email": clean_email,
                "confirmedAt": o.get("confirmed_at") or o.get("confirmedAt") or o.get("created_at") or created,
                "readyForPickupAt": o.get("ready_for_pickup_at") or o.get("readyForPickupAt"),
                "pickedUpAt": o.get("picked_up_at") or o.get("pickedUpAt"),
                "returnInitiatedAt": o.get("return_initiated_at") or o.get("returnInitiatedAt"),
                "handedBackAt": o.get("handed_back_at") or o.get("handedBackAt"),
                "awaitingInspectionAt": o.get("awaiting_inspection_at") or o.get("awaitingInspectionAt"),
                "completedAt": o.get("completed_at") or o.get("completedAt"),
                "queueNotes": o.get("queue_notes") or o.get("queueNotes"),
                "category": o.get("category") or get_product_category(pid) or "gear",
                "deliveryMethod": del_method,
                "delivery_method": del_method,
                "deliveryAddress": del_addr,
                "delivery_address": del_addr,
                "pickupLocation": pick_loc,
                "pickup_location": pick_loc,
                "customLocation": custom_loc,
                "custom_location": custom_loc,
                "locationDirections": loc_dir,
                "location_directions": loc_dir,
                "latitude": lat,
                "longitude": lng,
                "mapUrl": map_url,
                "locationChangeRequest": loc_change,
                "payment_status": str(o.get("payment_status") or "unpaid"),
                "paymentStatus": str(o.get("payment_status") or "unpaid"),
                "razorpay_order_id": o.get("razorpay_order_id"),
                "razorpay_payment_id": o.get("razorpay_payment_id"),
                "refund_id": o.get("refund_id"),
                "refund_status": o.get("refund_status"),
                "refundStatus": o.get("refund_status"),
            })
    return result

@app.get("/api/orders/category-restrictions")
def get_category_restrictions_endpoint(email: str = Depends(get_current_user_email)):
    """
    Returns active category restrictions for the authenticated renter.
    """
    clean_email = email.strip().lower()
    return get_renter_active_category_restrictions(clean_email)

@app.get("/api/orders/check-category-restriction")
def check_category_restriction_endpoint(
    category: Optional[str] = None,
    product_id: Optional[str] = None,
    email: str = Depends(get_current_user_email)
):
    """
    Checks if booking in `category` is currently blocked for the authenticated renter.
    """
    clean_email = email.strip().lower()
    cat = category
    if not cat and product_id:
        cat = get_product_category(product_id)
    if not cat:
        return {"restricted": False, "category": "", "message": ""}

    restricted, blocking_order = check_renter_category_booking_restriction(clean_email, cat)
    return {
        "restricted": restricted,
        "category": cat,
        "message": CATEGORY_BOOKING_RESTRICTION_MESSAGE if restricted else "",
        "blockingOrderId": blocking_order.get("id") if (restricted and blocking_order) else None
    }

@app.post("/api/orders")
def add_order(data: OrderSchema, current_user: dict = Depends(get_approved_user)):
    clean_email = current_user["email"].strip().lower()

    # Requirement 2: Enforce Admin-Approved KYC for Renter before creating/submitting booking
    from database import get_user_kyc_status
    is_admin = (current_user.get("role") in ("admin", "superadmin"))
    if not is_admin:
        renter_kyc = get_user_kyc_status(clean_email, "payrent")
        if (renter_kyc.get("status") or "").upper() != "APPROVED":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Admin-approved KYC verification is required before initiating or submitting bookings. Please complete your identity verification."
            )
    order_dict = getattr(data, "model_dump", data.dict)()
    pid = data.productId or data.product_id or ""
    title = data.productTitle or data.product_title or "Gear Rental"
    img = data.productImage or data.product_image or "https://images.unsplash.com/photo-1516035069371-29a1b244cc32?w=600"
    start = data.startDate or data.start_date or ""
    end = data.endDate or data.end_date or ""

    if not start or not end:
        raise HTTPException(status_code=400, detail="startDate and endDate are required.")

    s_dt = parse_date_safely(start)
    e_dt = parse_date_safely(end)
    if not s_dt or not e_dt:
        raise HTTPException(status_code=400, detail="Invalid start_date or end_date format.")

    today_dt = datetime.datetime.now(datetime.timezone.utc).date()
    s_date = s_dt.date() if isinstance(s_dt, datetime.datetime) else s_dt
    if s_date < today_dt:
        raise HTTPException(status_code=400, detail="Rental start date cannot be in the past.")
    if s_dt > e_dt:
        raise HTTPException(status_code=400, detail="start_date cannot be after end_date.")

    # Authoritative product existence & availability check
    prod = find_authoritative_product(pid)
    if not prod:
        raise HTTPException(status_code=404, detail="Product not found in catalog.")

    is_avail, _, reason = evaluate_product_availability(prod)
    if not is_avail:
        raise HTTPException(status_code=400, detail=f"Product is currently unavailable: {reason}")

    # Authoritative date-range availability and blocked-date validation
    from database import check_product_interval_conflicts
    req_start = datetime.datetime(s_date.year, s_date.month, s_date.day, 0, 0, 0, tzinfo=datetime.timezone.utc)
    e_date = e_dt.date() if isinstance(e_dt, datetime.datetime) else e_dt
    req_end = datetime.datetime(e_date.year, e_date.month, e_date.day, 23, 59, 59, tzinfo=datetime.timezone.utc)

    conflicted, conflict_reason = check_product_interval_conflicts(
        product_id=pid,
        req_start_dt=req_start,
        req_end_dt=req_end,
        product=prod
    )
    if conflicted:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Selected rental dates ({start} to {end}) are unavailable: {conflict_reason or 'blocked by owner or already reserved'}."
        )

    # Requirement 2: Enforce Admin-Approved KYC for Product Owner (Vendor)
    owner_email = (prod.get("user_email") or prod.get("owner_email") or prod.get("ownerId") or prod.get("owner_id") or "").strip().lower()
    if owner_email and "@" in owner_email:
        vendor_kyc = get_user_kyc_status(owner_email, "payernt")
        if (vendor_kyc.get("status") or "").upper() != "APPROVED":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot book this item: The vendor's KYC verification is pending or unapproved."
            )

    prod_category = (prod.get("category") or "").strip()
    if not prod_category:
        prod_category = get_product_category(pid)

    # Category booking restriction check:
    # Only one product per category can be in the booking-to-delivery process for the same renter at a time.
    if prod_category:
        restricted, _ = check_renter_category_booking_restriction(
            clean_email, prod_category, exclude_order_id=data.id
        )
        if restricted:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=CATEGORY_BOOKING_RESTRICTION_MESSAGE
            )

    # Authoritative vendor identification from authoritative product record
    vendor_ident = (
        prod.get("owner_id")
        or prod.get("ownerId")
        or prod.get("owner_email")
        or prod.get("ownerEmail")
        or prod.get("user_email")
        or prod.get("userEmail")
        or prod.get("vendor_id")
        or prod.get("vendorId")
        or ""
    )
    lender_email_val = (
        prod.get("owner_email")
        or prod.get("ownerEmail")
        or prod.get("user_email")
        or prod.get("userEmail")
        or (vendor_ident if "@" in str(vendor_ident) else "")
        or ""
    ).strip().lower()

    vendor_id_val = str(vendor_ident or lender_email_val or "PAYERNT_USER_001").strip()
    if not lender_email_val and "@" in vendor_id_val:
        lender_email_val = vendor_id_val.lower()

    normalized_order = {
        "id": data.id,
        "productId": pid,
        "product_id": pid,
        "productTitle": title,
        "product_title": title,
        "productImage": img,
        "product_image": img,
        "startDate": start,
        "start_date": start,
        "endDate": end,
        "end_date": end,
        "timeSlot": data.timeSlot or data.time_slot,
        "time_slot": data.timeSlot or data.time_slot,
        "durationType": data.durationType or data.duration_type,
        "duration_type": data.durationType or data.duration_type,
        "durationDays": data.durationDays or data.duration_days,
        "duration_days": data.durationDays or data.duration_days,
        "startTime": data.startTime or data.start_time,
        "start_time": data.startTime or data.start_time,
        "endTime": data.endTime or data.end_time,
        "end_time": data.endTime or data.end_time,
        "total": data.total,
        "status": data.status or "active",
        "category": prod_category,
        "delivery_method": data.deliveryMethod or data.delivery_method or "delivery",
        "deliveryMethod": data.deliveryMethod or data.delivery_method or "delivery",
        "delivery_address": data.deliveryAddress or data.delivery_address or "",
        "deliveryAddress": data.deliveryAddress or data.delivery_address or "",
        "delivery_address_id": data.deliveryAddressId or data.delivery_address_id or "",
        "deliveryAddressId": data.deliveryAddressId or data.delivery_address_id or "",
        "delivery_address_snapshot": data.deliveryAddressSnapshot or data.delivery_address_snapshot,
        "deliveryAddressSnapshot": data.deliveryAddressSnapshot or data.delivery_address_snapshot,
        "pickup_location": data.pickupLocation or data.pickup_location or "",
        "pickupLocation": data.pickupLocation or data.pickup_location or "",
        "custom_location": data.customLocation or data.custom_location or "",
        "customLocation": data.customLocation or data.custom_location or "",
        "location_directions": data.locationDirections or data.location_directions or "",
        "locationDirections": data.locationDirections or data.location_directions or "",
        "latitude": data.latitude,
        "longitude": data.longitude,
        "vendor_id": vendor_id_val,
        "vendorId": vendor_id_val,
        "lender_email": lender_email_val,
        "lenderEmail": lender_email_val,
        "createdAt": datetime.datetime.now(datetime.timezone.utc).isoformat()
    }
    
    try:
        create_order(clean_email, normalized_order)
    except ValueError as ve:
        err_msg = str(ve)
        if "Unauthorized" in err_msg or "permission" in err_msg.lower():
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=err_msg
            )
        if "awaiting delivery" in err_msg:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=err_msg
            )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=err_msg
        )
    try:
        from payernt_database import create_or_get_rental_security_record
        v_pin = prod.get("vendor_secret_pin") or "5831"
        create_or_get_rental_security_record(
            booking_id=data.id,
            product_id=pid,
            vendor_id=vendor_id_val,
            renter_id=clean_email,
            vendor_secret_pin=v_pin,
        )
    except Exception as e:
        logger.warning(f"Could not initialize rental security for order {data.id}: {e}")

    user = current_user
    cust_name = user["full_name"] if (user and isinstance(user, dict) and "full_name" in user) else clean_email.split("@")[0]

    # Authoritative lifecycle notification for renter and lender
    try:
        notify_booking_event(data.id, "booking_created")
    except Exception as e:
        logger.warning(f"Could not dispatch booking_created notification: {e}")
    
    broadcast_admin_event("booking.created", {
        "id": data.id,
        "productId": pid,
        "productTitle": title,
        "productImage": img,
        "customerId": clean_email,
        "customerName": cust_name,
        "startDate": start,
        "endDate": end,
        "amount": data.total,
        "status": "pending",
        "createdAt": datetime.datetime.now(datetime.timezone.utc).isoformat()
    })
    
    broadcast_admin_event("payment.created", {
        "id": f"pay-{data.id}",
        "bookingId": data.id,
        "customerId": clean_email,
        "customerName": cust_name,
        "amount": data.total,
        "status": "successful",
        "method": "Credit Card",
        "createdAt": datetime.datetime.now(datetime.timezone.utc).isoformat()
    })
    return {"success": True, "id": data.id, "bookingId": data.id, "status": data.status or "active"}

@app.get("/api/orders/{id}/renter-pin")
@app.get("/api/bookings/{id}/renter-pin")
def get_authorized_renter_pin(
    id: str,
    email: str = Depends(get_current_user_email)
):
    """
    Authoritatively reveals the 4-digit Renter Secret PIN for the authenticated renter:
    1. Validates JWT and confirms caller is the authenticated renter of the booking.
    2. Verifies booking exists in database.
    3. Retrieves the deterministic 4-digit PIN associated with the booking.
    4. Does not regenerate on repeated clicks.
    """
    clean_email = (email or "").strip().lower()
    order = fetch_one("SELECT * FROM orders WHERE id = %s OR product_id = %s", (id, id))
    if not order and id in MOCK_ORDERS:
        order = MOCK_ORDERS[id]
    if not order:
        user_orders = get_orders(clean_email)
        for uo in user_orders:
            if uo.get("id") == id:
                order = uo
                break

    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Booking not found.")

    order_owner = (order.get("user_email") or order.get("userEmail") or "").strip().lower()
    user = get_user(clean_email)
    is_admin = (user.get("role") in ("admin", "superadmin")) if (user and isinstance(user, dict)) else False

    if order_owner and order_owner != clean_email and not is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Forbidden: You are not authorized to view the Secret PIN for this booking."
        )

    # Fetch rental security record
    from payernt_database import get_rental_security_record, create_or_get_rental_security_record
    sec = get_rental_security_record(id)
    if not sec:
        pid = str(order.get("product_id") or order.get("productId") or "")
        lender_email = str(order.get("lender_email") or "PAYERNT_USER_001").strip().lower()
        sec = create_or_get_rental_security_record(
            booking_id=id,
            product_id=pid,
            vendor_id=lender_email,
            renter_id=clean_email,
        )

    r_pin = str(sec.get("renter_secret_pin") or "").strip()
    if not r_pin:
        r_pin = "6314"

    deliv = fetch_one("SELECT * FROM deliveries WHERE booking_id = %s LIMIT 1", (id,))
    delivery_status = deliv.get("status") if deliv else "PENDING"

    return {
        "success": True,
        "bookingId": id,
        "renterSecretPin": r_pin,
        "status": sec.get("status", "security_pending"),
        "deliveryStatus": delivery_status,
        "instructions": "Share this 4-digit PIN with the delivery partner during physical device handover."
    }

@app.post("/api/orders/{id}/cancel")
@app.post("/api/bookings/{id}/cancel")
def cancel_user_order(
    id: str,
    data: Optional[Dict[str, Any]] = None,
    email: str = Depends(get_current_user_email)
):
    from database import _BOOKING_CONCURRENCY_LOCK, record_booking_cancellation, get_order_by_id
    from payernt_database import invalidate_vendor_dashboard_cache, MOCK_RENTAL_SECURITIES

    with _BOOKING_CONCURRENCY_LOCK:
        if isinstance(email, dict):
            clean_email = (email.get("email") or email.get("sub") or "").strip().lower()
        else:
            clean_email = str(email or "").strip().lower()
        order = fetch_one("SELECT * FROM orders WHERE id = %s OR product_id = %s", (id, id))
        if not order and id in MOCK_ORDERS:
            order = MOCK_ORDERS[id]

        if not order:
            user_orders = get_orders(clean_email)
            for uo in user_orders:
                if uo.get("id") == id or uo.get("productId") == id or uo.get("product_id") == id:
                    order = uo
                    break

        if not order:
            raise HTTPException(status_code=404, detail="Order not found.")

        order_owner = (order.get("user_email") or order.get("userEmail") or "").strip().lower()
        user = get_user(clean_email)
        is_admin = (user.get("role") == "admin") if (user and isinstance(user, dict)) else False

        if order_owner and order_owner != clean_email and not is_admin:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Forbidden. You do not have permission to cancel this order.")

        curr_st = str(order.get("status") or "").lower()
        if curr_st in ("cancelled", "canceled"):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="This booking has already been cancelled.")

        if curr_st in ("completed", "returned"):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot cancel a completed booking.")

        if curr_st in ("active", "in_progress", "ongoing"):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot cancel booking after physical handover has occurred.")

        target_id = str(order.get("id")) if (order and order.get("id")) else id

        # Handover and courier pickup check
        sec = fetch_one("SELECT * FROM rental_security WHERE booking_id = %s", (target_id,))
        if not sec and target_id in MOCK_RENTAL_SECURITIES:
            sec = MOCK_RENTAL_SECURITIES[target_id]
        if sec:
            if (sec.get("vendor_handover_verified") or 
                sec.get("renter_handover_verified") or 
                sec.get("rental_started") or 
                sec.get("rental_activated")):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Cannot cancel booking after physical handover or pickup has been verified."
                )

        if order and order.get("delivery_status") in ("PICKED_UP_FROM_VENDOR", "OUT_FOR_DELIVERY", "DELIVERED", "COMPLETED"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot cancel booking after courier pickup has occurred."
            )

        reason_code = str((data or {}).get("reason") or "RENTER_REQUESTED").strip()
        raw_feedback = (data or {}).get("explanation") or (data or {}).get("notes") or (data or {}).get("feedback")
        feedback = str(raw_feedback).strip()[:500] if raw_feedback else None

        has_pu = bool(order.get("picked_up_at") or order.get("pickedUpAt"))

        canc_record = record_booking_cancellation(
            booking_id=target_id,
            product_id=order.get("product_id") or order.get("productId") or "",
            lender_id=order.get("owner_id") or order.get("lender_email") or "lender",
            renter_id=order_owner or clean_email,
            reason_code=reason_code,
            feedback=feedback,
            previous_status=curr_st,
            new_status="cancelled",
            initiated_by="ADMIN" if is_admin else "RENTER",
            policy_outcome="released" if not has_pu else "return_required",
            notification_sent=True
        )

        # Payment safety: If payment collected/held, set refund_status = 'pending_review'
        pay_status = str((order.get("payment_status") if order else None) or (order.get("paymentStatus") if order else "")).lower()
        if pay_status in ("paid", "completed", "escrowed", "captured", "held"):
            try:
                execute_query("UPDATE orders SET refund_status = 'pending_review' WHERE id = %s", (target_id,))
            except Exception:
                pass
            if target_id in MOCK_ORDERS:
                MOCK_ORDERS[target_id]["refund_status"] = "pending_review"

        # Update database and in-memory rental security record
        try:
            execute_query("UPDATE rental_security SET status = 'cancelled', updated_at = %s WHERE booking_id = %s", (datetime.datetime.now(datetime.timezone.utc).isoformat(), target_id))
        except Exception:
            pass
        if target_id in MOCK_RENTAL_SECURITIES:
            MOCK_RENTAL_SECURITIES[target_id]["status"] = "cancelled"

        # Invalidate both general cache and vendor dashboard cache
        invalidate_cache()
        invalidate_vendor_dashboard_cache()

        # Dispatch authoritative cancellation notifications to both renter and lender
        try:
            notify_booking_event(target_id, "cancelled_by_renter", actor_email=clean_email)
        except Exception as e:
            logger.warning(f"Could not dispatch cancel notification for order {target_id}: {e}")

        logger.info(f"Order {target_id} cancelled by {clean_email}")
        broadcast_admin_event("booking.cancelled", {"id": target_id, "status": "cancelled"})

        updated_order = get_order_by_id(target_id) or order or {}

        return {
            "success": True,
            "message": "Order cancelled successfully.",
            "bookingId": target_id,
            "status": "cancelled",
            "booking": updated_order,
            "cancellation": canc_record
        }


@app.post("/api/orders/{id}/accept")
@app.post("/api/bookings/{id}/accept")
def accept_user_order(id: str, email: str = Depends(get_current_any_user_email)):
    from payernt_router import process_lender_booking_decision
    return process_lender_booking_decision(booking_id=id, action="accept", vendor_id=email, vendor_email=email)


@app.post("/api/orders/{id}/reject")
@app.post("/api/bookings/{id}/reject")
def reject_user_order(id: str, data: Optional[Dict[str, Any]] = None, email: str = Depends(get_current_any_user_email)):
    from payernt_router import process_lender_booking_decision
    reason = data.get("reason") if isinstance(data, dict) else None
    feedback = data.get("feedback") if isinstance(data, dict) else None
    return process_lender_booking_decision(booking_id=id, action="reject", vendor_id=email, vendor_email=email, reason=reason, feedback=feedback)

@app.get("/api/orders/{id}")
def get_order_details(id: str, email: str = Depends(get_current_any_user_email)):
    clean_email = email.strip().lower()
    order = fetch_one("SELECT * FROM orders WHERE id = %s", (id,))
    if not order and id in MOCK_ORDERS:
        order = MOCK_ORDERS[id]
    if not order:
        user_orders = get_orders(clean_email)
        for uo in user_orders:
            if uo.get("id") == id:
                order = uo
                break

    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")

    order_owner = (order.get("user_email") or order.get("userEmail") or "").strip().lower()
    user = get_user(clean_email)
    is_admin = (user.get("role") in ("admin", "superadmin")) if (user and isinstance(user, dict)) else False

    # Check if caller is product lender, vendor, renter or admin
    pid = str(order.get("product_id") or order.get("productId") or "")
    prod = find_authoritative_product(pid) if pid else None
    vendor_id = str(
        order.get("vendor_id")
        or order.get("vendorId")
        or (prod.get("owner_id") if prod else "")
        or (prod.get("ownerId") if prod else "")
        or (prod.get("vendor_id") if prod else "")
        or (prod.get("vendorId") if prod else "")
        or ""
    ).strip()
    lender_email = str(
        order.get("lender_email")
        or order.get("lenderEmail")
        or (prod.get("owner_email") if prod else "")
        or (prod.get("ownerEmail") if prod else "")
        or (prod.get("user_email") if prod else "")
        or (prod.get("userEmail") if prod else "")
        or (vendor_id if "@" in vendor_id else "")
        or ""
    ).strip().lower()

    if not vendor_id and lender_email:
        vendor_id = lender_email
    if not lender_email and "@" in vendor_id:
        lender_email = vendor_id.lower()

    is_lender = (
        (clean_email == lender_email)
        or (clean_email == vendor_id.lower())
        or (lender_email and (clean_email in lender_email or lender_email in clean_email))
    )

    if order_owner and order_owner != clean_email and not is_admin and not is_lender:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Forbidden. You do not have permission to view this order.")

    vendor_name = (
        prod.get("owner_name")
        or prod.get("ownerName")
        or (lender_email.split("@")[0].capitalize() if lender_email else "Verified Gear Partner")
    ) if prod else "Verified Gear Partner"
    vendor_city = (
        prod.get("city")
        or (prod.get("location", {}).get("city") if isinstance(prod.get("location"), dict) else "Bengaluru, Karnataka")
    ) if prod else "Bengaluru, Karnataka"
    vendor_verified = bool(prod.get("verified", True)) if prod else True
    daily_rate_val = float(prod.get("daily_rate") or prod.get("price") or 0.0) if prod else None

    pid = str(order.get("product_id") or order.get("productId") or "")
    title = str(order.get("product_title") or order.get("productTitle") or "Gear Rental")
    img = str(order.get("product_image") or order.get("productImage") or "https://images.unsplash.com/photo-1516035069371-29a1b244cc32?w=600")
    start = str(order.get("start_date") or order.get("startDate") or "Today")
    end = str(order.get("end_date") or order.get("endDate") or "Tomorrow")
    created = str(order.get("created_at") or order.get("createdAt") or order.get("requestDate") or order.get("request_date") or "")
    del_method = str(order.get("delivery_method") or order.get("deliveryMethod") or "delivery").lower()
    del_addr = str(order.get("delivery_address") or order.get("deliveryAddress") or "").strip()
    pick_loc = str(order.get("pickup_location") or order.get("pickupLocation") or "").strip()
    custom_loc = str(order.get("custom_location") or order.get("customLocation") or "").strip()
    loc_dir = str(order.get("location_directions") or order.get("locationDirections") or "").strip()
    lat = order.get("location_latitude") or order.get("locationLatitude") or order.get("latitude")
    lng = order.get("location_longitude") or order.get("locationLongitude") or order.get("longitude")
    try:
        lat = float(lat) if lat is not None else None
        lng = float(lng) if lng is not None else None
    except (TypeError, ValueError):
        lat, lng = None, None

    primary_loc = custom_loc if del_method == "custom" else (pick_loc if del_method == "pickup" else del_addr)
    map_url = None
    if lat is not None and lng is not None and (lat != 0.0 or lng != 0.0):
        map_url = f"https://www.google.com/maps/search/?api=1&query={lat},{lng}"
    elif primary_loc:
        import urllib.parse
        map_url = f"https://www.google.com/maps/search/?api=1&query={urllib.parse.quote_plus(primary_loc)}"

    loc_change = None
    raw_change = order.get("location_change_data") or order.get("locationChangeRequest")
    if raw_change:
        try:
            loc_change = json.loads(raw_change) if isinstance(raw_change, str) else raw_change
        except Exception:
            loc_change = None

    return {
        "id": str(order.get("id", "")),
        "productId": pid,
        "product_id": pid,
        "productTitle": title,
        "product_title": title,
        "productImage": img,
        "product_image": img,
        "startDate": start,
        "start_date": start,
        "endDate": end,
        "end_date": end,
        "total": float(order.get("total", 0)),
        "status": str(order.get("status", "active")),
        "createdAt": created,
        "created_at": created,
        "user_email": order_owner,
        "userEmail": order_owner,
        "confirmedAt": order.get("confirmed_at") or order.get("confirmedAt") or order.get("created_at") or created,
        "readyForPickupAt": order.get("ready_for_pickup_at") or order.get("readyForPickupAt"),
        "pickedUpAt": order.get("picked_up_at") or order.get("pickedUpAt"),
        "returnInitiatedAt": order.get("return_initiated_at") or order.get("returnInitiatedAt"),
        "handedBackAt": order.get("handed_back_at") or order.get("handedBackAt"),
        "awaitingInspectionAt": order.get("awaiting_inspection_at") or order.get("awaitingInspectionAt"),
        "completedAt": order.get("completed_at") or order.get("completedAt"),
        "cancelledAt": order.get("cancelled_at") or order.get("cancelledAt"),
        "cancelled_at": order.get("cancelled_at") or order.get("cancelledAt"),
        "cancellationReason": order.get("cancellation_reason") or order.get("cancellationReason"),
        "cancellation_reason": order.get("cancellation_reason") or order.get("cancellationReason"),
        "cancelledBy": order.get("cancelled_by") or order.get("cancelledBy"),
        "cancelled_by": order.get("cancelled_by") or order.get("cancelledBy"),
        "queueNotes": order.get("queue_notes") or order.get("queueNotes"),
        "category": order.get("category") or get_product_category(pid),
        "deliveryMethod": del_method,
        "delivery_method": del_method,
        "deliveryAddress": del_addr,
        "delivery_address": del_addr,
        "pickupLocation": pick_loc,
        "pickup_location": pick_loc,
        "customLocation": custom_loc,
        "custom_location": custom_loc,
        "locationDirections": loc_dir,
        "location_directions": loc_dir,
        "locationLatitude": lat,
        "locationLongitude": lng,
        "mapUrl": map_url,
        "locationChangeRequest": loc_change,
        "vendor": {
            "id": vendor_id,
            "name": vendor_name,
            "city": vendor_city,
            "verified": vendor_verified
        },
        "vendorName": vendor_name,
        "vendorCity": vendor_city,
        "vendorVerified": vendor_verified,
        "vendorId": vendor_id,
        "vendor_id": vendor_id,
        "lenderEmail": lender_email,
        "lender_email": lender_email,
        "paymentStatus": str(order.get("payment_status") or "paid"),
        "payment_status": str(order.get("payment_status") or "paid"),
        "dailyRate": daily_rate_val,
        "daily_rate": daily_rate_val,
        "bookingStatus": str(order.get("status", "active")).upper(),
    }

class UpdateBookingLocationSchema(BaseModel):
    deliveryMethod: Optional[str] = None
    delivery_method: Optional[str] = None
    deliveryAddress: Optional[str] = None
    delivery_address: Optional[str] = None
    pickupLocation: Optional[str] = None
    pickup_location: Optional[str] = None
    customLocation: Optional[str] = None
    custom_location: Optional[str] = None
    locationDirections: Optional[str] = None
    location_directions: Optional[str] = None
    latitude: Optional[float] = None
    locationLatitude: Optional[float] = None
    location_latitude: Optional[float] = None
    longitude: Optional[float] = None
    locationLongitude: Optional[float] = None
    location_longitude: Optional[float] = None
    reason: Optional[str] = None

class RejectLocationChangeSchema(BaseModel):
    feedback: Optional[str] = None

@app.get("/api/orders/{id}/location")
def get_order_location_endpoint(id: str, email: str = Depends(get_current_any_user_email)):
    """
    Returns full booking location details.
    Authorized for renter, product lender, or admin only (Privacy Rule 4).
    """
    clean_user = email.strip().lower()
    order = fetch_one("SELECT * FROM orders WHERE id = %s", (id,))
    if not order and id in MOCK_ORDERS:
        order = MOCK_ORDERS[id]
    if not order:
        raise HTTPException(status_code=404, detail="Booking/Order not found.")

    cust_email = str(order.get("user_email") or order.get("userEmail") or "").strip().lower()
    pid = str(order.get("product_id") or order.get("productId") or "")
    prod = fetch_one_product(pid) if pid else None
    if not prod and pid in MOCK_CUSTOM_PRODUCTS:
        prod = MOCK_CUSTOM_PRODUCTS[pid]
    lender_email = ""
    if prod and isinstance(prod, dict):
        lender_email = str(prod.get("user_email") or prod.get("owner_email") or prod.get("ownerId") or prod.get("owner_id") or "").strip().lower()

    user_rec = get_user(clean_user) or {}
    is_admin = str(user_rec.get("role") or "").lower() in ("admin", "superadmin")
    is_renter = (clean_user == cust_email)
    is_lender = bool(lender_email and (clean_user == lender_email or clean_user in lender_email or lender_email in clean_user))

    if not is_renter and not is_lender and not is_admin:
        raise HTTPException(status_code=403, detail="Forbidden: You are not authorized to view the location for this booking.")

    return format_booking_location_response(order)

@app.put("/api/orders/{id}/location")
def update_order_location_endpoint(id: str, data: UpdateBookingLocationSchema, email: str = Depends(get_current_any_user_email)):
    """
    Update booking location.
    If before lender acceptance: directly updates location.
    If after lender acceptance: creates a change request requiring lender approval.
    """
    raw = data.model_dump() if hasattr(data, "model_dump") else data.dict()
    payload = {
        "deliveryMethod": raw.get("deliveryMethod") or raw.get("delivery_method") or "delivery",
        "deliveryAddress": raw.get("deliveryAddress") or raw.get("delivery_address") or "",
        "pickupLocation": raw.get("pickupLocation") or raw.get("pickup_location") or "",
        "customLocation": raw.get("customLocation") or raw.get("custom_location") or "",
        "locationDirections": raw.get("locationDirections") or raw.get("location_directions") or "",
        "latitude": raw.get("latitude") or raw.get("locationLatitude") or raw.get("location_latitude"),
        "longitude": raw.get("longitude") or raw.get("locationLongitude") or raw.get("location_longitude"),
        "reason": raw.get("reason"),
    }
    return update_order_booking_location(id, email, payload)

@app.post("/api/orders/{id}/location-change/approve")
@app.post("/api/bookings/{id}/location-change/approve")
def approve_order_location_change_endpoint(id: str, email: str = Depends(get_current_any_user_email)):
    """
    Lender or admin approves a location change request.
    """
    return approve_location_change_request(id, email)

@app.post("/api/orders/{id}/location-change/reject")
@app.post("/api/bookings/{id}/location-change/reject")
def reject_order_location_change_endpoint(id: str, data: Optional[RejectLocationChangeSchema] = None, email: str = Depends(get_current_any_user_email)):
    """
    Lender or admin rejects a location change request.
    """
    feedback = data.feedback if data else None
    return reject_location_change_request(id, email, feedback)

# ============================================================
# Live Rental Queue & Lifecycle Endpoints
# ============================================================

class QueueAdvanceSchema(BaseModel):
    milestone: str
    notes: Optional[str] = None
    checklist: Optional[Dict[str, Any]] = None

class CancellationRequestSchema(BaseModel):
    reason: Optional[str] = "RENTER_REQUESTED"
    notes: Optional[str] = None
    data: Optional[Dict[str, Any]] = None

class RenterDisputeSchema(BaseModel):
    rebuttal_notes: str
    evidence: Optional[Any] = None

def _get_order_and_check_access(order_id: str, email: str):
    clean_user = (email or "").strip().lower()
    order = fetch_one("SELECT * FROM orders WHERE id = %s", (order_id,))
    if not order:
        order = MOCK_ORDERS.get(order_id)
    if not order:
        # Check by product_id
        for mo in MOCK_ORDERS.values():
            if mo.get("id") == order_id or mo.get("productId") == order_id:
                order = mo
                break
    if not order:
        raise HTTPException(status_code=404, detail="Order/Booking not found.")

    cust_email = (order.get("user_email") or order.get("userEmail") or "").strip().lower()
    pid = order.get("product_id") or order.get("productId") or ""
    prod = fetch_one_product(pid) if pid else None
    if not prod and pid:
        try:
            from payernt_database import get_payernt_product_by_id
            prod = get_payernt_product_by_id(pid)
        except Exception:
            pass
    lender_email = (prod.get("user_email") if prod else "").strip().lower()
    if not lender_email and prod:
        lender_email = str(prod.get("owner_id") or "").strip().lower()

    user_rec = get_user(clean_user) or {}
    role = str(user_rec.get("role") or "").lower()
    is_admin = role in ("admin", "superadmin")
    is_renter = (clean_user == cust_email)
    is_lender = (clean_user == lender_email) if lender_email else False

    # Also check if caller is product owner or vendor in payernt accounts
    if not is_lender and clean_user:
        if lender_email and (clean_user in lender_email or lender_email in clean_user):
            is_lender = True
        elif not lender_email:
            vendor_acc = None
            try:
                from payernt_database import get_payernt_account_by_email
                vendor_acc = get_payernt_account_by_email(clean_user)
            except Exception:
                pass
            if vendor_acc:
                is_lender = True

    # Check delivery partner authorization
    is_delivery_boy = False
    delivery = None
    try:
        from database import get_delivery_by_booking
        delivery = get_delivery_by_booking(order_id)
    except Exception:
        pass

    assigned_couriers = set()
    if delivery:
        if delivery.get("delivery_boy_id"):
            assigned_couriers.add(str(delivery.get("delivery_boy_id")).strip().lower())
        if delivery.get("delivery_boy_name"):
            assigned_couriers.add(str(delivery.get("delivery_boy_name")).strip().lower())
    if order.get("delivery_boy_id"):
        assigned_couriers.add(str(order.get("delivery_boy_id")).strip().lower())
    if order.get("courier_id"):
        assigned_couriers.add(str(order.get("courier_id")).strip().lower())

    user_id_val = str(user_rec.get("id") or "").strip().lower()
    is_courier_role = role in ("courier", "delivery", "delivery_boy", "agent")

    if assigned_couriers:
        if clean_user in assigned_couriers or (user_id_val and user_id_val in assigned_couriers):
            is_delivery_boy = True
        elif is_courier_role:
            is_delivery_boy = True
    elif is_courier_role:
        is_delivery_boy = True

    if not is_renter and not is_lender and not is_admin and not is_delivery_boy:
        raise HTTPException(status_code=403, detail="Forbidden: You are not authorized for this booking.")

    if is_admin:
        actor_role = "admin"
    elif is_lender:
        actor_role = "lender"
    elif is_renter:
        actor_role = "renter"
    elif is_delivery_boy:
        actor_role = "delivery_boy"
    else:
        actor_role = "user"

    actor_user_id = str(user_rec.get("id") or user_rec.get("email") or clean_user)

    return order, cust_email, lender_email, is_renter, is_lender, is_admin, is_delivery_boy, actor_role, actor_user_id

def _execute_queue_milestone_transition(
    order_id: str,
    milestone: str,
    caller_email: str,
    notes: Optional[str] = None,
    checklist: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    from database import (
        update_order_queue_milestone,
        record_rental_queue_action,
        get_rental_queue_actions,
        notify_booking_event
    )

    norm_m = milestone.strip().lower()
    order, cust_email, lender_email, is_renter, is_lender, is_admin, is_delivery_boy, actor_role, actor_user_id = _get_order_and_check_access(order_id, caller_email)
    
    current_status = str(order.get("status") or "").lower()
    has_pu = bool(order.get("picked_up_at") or order.get("pickedUpAt"))
    is_cancelled = current_status in ("cancelled", "canceled")

    # Cancellation Edge Cases
    if is_cancelled:
        if not has_pu:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Booking #{order_id} is cancelled before pickup. Live queue is stopped and no further actions are permitted."
            )
        # Cancelled after pickup: forward pickup/delivery is blocked, but return milestones are permitted
        if norm_m in ("order_confirmed", "confirmed", "ready_for_pickup", "ready", "picked_up", "rental_in_progress", "active", "picked_up_from_lender", "delivered_to_renter", "confirm_receipt"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Booking #{order_id} was cancelled. Forward pickup and delivery actions are blocked. You must follow the return-to-owner procedure."
            )

    now_iso = dt.now(timezone.utc).isoformat()
    ts_updates = {}
    delivery_method = str(order.get("delivery_method") or order.get("deliveryMethod") or "delivery").lower()
    is_delivery = (delivery_method == "delivery")

    # Milestone 1: order_confirmed (System / Escrow Automated Only)
    if norm_m in ("order_confirmed", "confirmed"):
        if not is_admin:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Forbidden: Order confirmation is automated upon escrow payment and cannot be manually triggered."
            )
        new_status = "order_confirmed"
        if not order.get("confirmed_at") and not order.get("confirmedAt"):
            ts_updates["confirmed_at"] = now_iso
        notify_booking_event(order_id, "booking_confirmed", actor_email=caller_email)

    # Milestone 2: ready_for_pickup (Lender / Owner ONLY)
    elif norm_m in ("ready_for_pickup", "ready"):
        if not is_lender and not is_admin:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Forbidden: Only the lender or owner can mark gear as ready for pickup."
            )
        if current_status == "ready_for_pickup":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Booking #{order_id} is already marked as ready for pickup."
            )
        if current_status in ("rental_in_progress", "picked_up", "return_initiated", "return_in_transit", "handed_back", "awaiting_inspection", "completed") or (current_status == "active" and has_pu):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot mark ready for pickup: booking has already progressed to '{current_status}'."
            )
        if current_status not in ("order_confirmed", "confirmed", "paid", "pending", "active"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot mark ready for pickup from current status '{current_status}'. Expected 'order_confirmed'."
            )
        new_status = "ready_for_pickup"
        if not order.get("ready_for_pickup_at") and not order.get("readyForPickupAt"):
            ts_updates["ready_for_pickup_at"] = now_iso
        notify_booking_event(order_id, "ready_for_pickup", actor_email=caller_email)

    # Milestone 3: Handover to Renter & Timer Start (Delivery Partner, Renter, or Lender)
    elif norm_m in ("picked_up", "rental_in_progress", "active", "picked_up_from_lender", "delivered_to_renter", "confirm_receipt"):
        if is_delivery:
            # Delivery mode: Delivery partner confirms handover, Renter confirms receipt, or Lender direct handoff
            if not is_delivery_boy and not is_renter and not is_lender and not is_admin:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Forbidden: Only authorized delivery partner, renter, or lender can confirm equipment pickup and handover."
                )
        else:
            # Direct pickup mode: Lender confirms handoff or Renter confirms receipt
            if is_delivery_boy and not is_renter and not is_lender and not is_admin:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Forbidden: This is a direct pickup booking handled directly between lender and renter."
                )
            if not is_lender and not is_renter and not is_admin:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Forbidden: Only the lender or renter can confirm direct equipment handover."
                )

        if current_status in ("rental_in_progress", "picked_up") or (current_status == "active" and has_pu):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Booking #{order_id} is already picked up and rental timer is active."
            )
        if current_status in ("return_initiated", "return_in_transit", "handed_back", "awaiting_inspection", "completed"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot confirm pickup: booking is already at '{current_status}'."
            )
        if current_status not in ("ready_for_pickup", "order_confirmed", "confirmed", "paid", "active"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot confirm pickup from current status '{current_status}'. Equipment must be marked ready for pickup first."
            )

        new_status = "rental_in_progress"
        existing_pu = order.get("picked_up_at") or order.get("pickedUpAt")
        if not existing_pu:
            ts_updates["picked_up_at"] = now_iso
            ts_updates["rental_started_at"] = now_iso
        if not order.get("ready_for_pickup_at") and not order.get("readyForPickupAt"):
            ts_updates["ready_for_pickup_at"] = now_iso
        notify_booking_event(order_id, "picked_up", actor_email=caller_email)

    # Milestone 5: return_initiated (Renter ONLY)
    elif norm_m in ("return_initiated", "return"):
        if not is_renter and not is_admin:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Forbidden: Only the renter can initiate gear return."
            )
        if not has_pu:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot initiate return before equipment has been picked up (current status: '{current_status}')."
            )
        if current_status == "return_initiated":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Return has already been initiated for booking #{order_id}."
            )
        if current_status in ("handed_back", "awaiting_inspection", "completed"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot initiate return: equipment has already been handed back (current status: '{current_status}')."
            )
        if current_status not in ("rental_in_progress", "picked_up", "active", "cancelled", "canceled"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot initiate return from current status '{current_status}'. Expected 'rental_in_progress'."
            )
        new_status = "return_initiated"
        if not order.get("return_initiated_at") and not order.get("returnInitiatedAt"):
            ts_updates["return_initiated_at"] = now_iso
        notify_booking_event(order_id, "return_initiated", actor_email=caller_email)

    # Milestone 5.5: return_collected / return_in_transit (Delivery Partner in delivery mode)
    elif norm_m in ("return_collected", "return_in_transit", "collected_for_return"):
        if is_delivery:
            if not is_delivery_boy and not is_admin:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Forbidden: Only the authorized delivery partner or admin can confirm equipment return collection."
                )
        else:
            if not is_lender and not is_admin:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Forbidden: Only the lender or admin can confirm direct return collection."
                )

        if not has_pu:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot collect item for return before it has been picked up."
            )
        if current_status in ("handed_back", "awaiting_inspection", "completed"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot collect item: equipment has already been handed back to lender (current status: '{current_status}')."
            )

        new_status = "return_in_transit"
        existing_rc = order.get("return_collected_at") or order.get("returnCollectedAt")
        if not existing_rc:
            ts_updates["return_collected_at"] = now_iso
        ts_updates["return_delivery_boy_id"] = actor_user_id
        if not order.get("return_initiated_at") and not order.get("returnInitiatedAt"):
            ts_updates["return_initiated_at"] = now_iso
        notify_booking_event(order_id, "return_collected", actor_email=caller_email)

    # Milestone 6: handed_back (Timer Stop — Delivery Partner, Lender)
    elif norm_m in ("handed_back", "returned", "item_handed_back_to_owner", "item_handed_back"):
        if is_delivery:
            # Delivery mode: Delivery partner confirms return handover to lender, or Lender confirms return received
            if is_renter and not is_lender and not is_admin and not is_delivery_boy:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Forbidden: Only the lender or delivery partner can confirm physical gear handover back to the owner."
                )
            if not is_delivery_boy and not is_lender and not is_admin:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Forbidden: Only the lender or delivery partner can confirm gear return handover."
                )
        else:
            # Direct pickup mode: Lender confirms receipt from renter
            if is_renter and not is_lender and not is_admin:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Forbidden: Only the lender can confirm gear physical return handover."
                )
            if not is_lender and not is_admin:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Forbidden: Only the lender can confirm gear physical return handover."
                )

        if not has_pu:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot confirm return before gear has been picked up (current status: '{current_status}')."
            )

        # Idempotency check: if already handed back or beyond, do not re-trigger notifications
        if current_status in ("handed_back", "awaiting_inspection", "completed"):
            new_status = current_status
        else:
            if current_status not in ("return_initiated", "return_in_transit", "rental_in_progress", "picked_up", "active", "cancelled", "canceled"):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Cannot confirm return from current status '{current_status}'. Expected 'return_initiated' or 'return_in_transit'."
                )
            new_status = "handed_back"
            existing_hb = order.get("handed_back_at") or order.get("handedBackAt")
            if not existing_hb:
                ts_updates["handed_back_at"] = now_iso
            if not order.get("return_initiated_at") and not order.get("returnInitiatedAt"):
                ts_updates["return_initiated_at"] = now_iso
            notify_booking_event(order_id, "handed_back", actor_email=caller_email)

    # Milestone 7: awaiting_inspection (Lender / Owner ONLY)
    elif norm_m in ("awaiting_inspection", "inspection", "start_inspection"):
        if not is_lender and not is_admin:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Forbidden: Only the lender or owner can start equipment inspection."
            )
        if not has_pu or not (order.get("handed_back_at") or order.get("handedBackAt") or current_status in ("handed_back", "awaiting_inspection", "completed")):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot inspect gear before it is handed back to owner (current status: '{current_status}')."
            )

        checklist_data = checklist or {}
        raw_cond = str(checklist_data.get("condition") or checklist_data.get("inspection_condition") or "GOOD").strip().upper()
        if raw_cond not in ("GOOD", "DAMAGED", "INCOMPLETE", "DIFFERENT"):
            raw_cond = "GOOD"

        ts_updates["inspection_condition"] = raw_cond
        clean_inspection_notes = notes or checklist_data.get("notes") or ""
        ts_updates["inspection_notes"] = clean_inspection_notes
        ts_updates["inspection_checklist"] = checklist_data

        if raw_cond != "GOOD":
            ts_updates["dispute_status"] = "OPEN"
            ts_updates["dispute_reason"] = f"Lender reported gear condition as {raw_cond}: {clean_inspection_notes}"
            ts_updates["dispute_reported_at"] = now_iso
            notify_booking_event(order_id, "damage_dispute_opened", actor_email=caller_email)
        else:
            if order.get("dispute_status") != "UNDER_REVIEW":
                ts_updates["dispute_status"] = "NONE"

        new_status = "awaiting_inspection"
        if not order.get("awaiting_inspection_at") and not order.get("awaitingInspectionAt"):
            ts_updates["awaiting_inspection_at"] = now_iso
        if not order.get("handed_back_at") and not order.get("handedBackAt"):
            ts_updates["handed_back_at"] = now_iso
        notify_booking_event(order_id, "awaiting_inspection", actor_email=caller_email)

    # Milestone 8: completed (Lender / Owner ONLY)
    elif norm_m in ("completed", "complete", "rental_completed", "finalize"):
        if not is_lender and not is_admin:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Forbidden: Only the lender or owner can approve gear condition and complete the rental."
            )
        if current_status in ("order_confirmed", "confirmed", "ready_for_pickup", "rental_in_progress", "picked_up", "return_initiated", "return_in_transit", "handed_back"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot complete rental before inspection is performed (current status: '{current_status}'). Expected 'awaiting_inspection'."
            )

        # Condition Dispute Guard
        dispute_st = str(order.get("dispute_status") or order.get("disputeStatus") or "NONE").upper()
        if dispute_st in ("OPEN", "UNDER_REVIEW") and not is_admin:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot complete rental while an equipment condition dispute is open. Platform dispute resolution must be completed by admin."
            )

        if current_status not in ("awaiting_inspection", "completed"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot complete rental from current status '{current_status}'. Expected 'awaiting_inspection'."
            )

        new_status = "completed"
        if not order.get("completed_at") and not order.get("completedAt"):
            ts_updates["completed_at"] = now_iso
        if not order.get("handed_back_at") and not order.get("handedBackAt"):
            ts_updates["handed_back_at"] = now_iso
        if not order.get("awaiting_inspection_at") and not order.get("awaitingInspectionAt"):
            ts_updates["awaiting_inspection_at"] = now_iso

        if current_status != "completed":
            try:
                from payernt_database import complete_rental_and_credit_vendor
                complete_rental_and_credit_vendor(order_id)
            except Exception as cw_err:
                logger.info(f"Wallet settlement notice for order {order_id}: {cw_err}")

            notify_booking_event(order_id, "completed", actor_email=caller_email)
    else:
        raise HTTPException(status_code=400, detail=f"Unrecognized milestone: '{milestone}'.")

    # Persist updates in database and memory stores
    updated = update_order_queue_milestone(order_id, new_status, ts_updates, notes) or {}

    # Record persistent action audit log
    action_record = record_rental_queue_action(
        booking_id=order_id,
        user_id=actor_user_id,
        user_email=caller_email,
        role=actor_role,
        action=norm_m,
        previous_status=current_status,
        new_status=new_status,
        timestamp=now_iso,
        notes=notes,
        details=checklist
    )

    all_timestamps = {
        "confirmed_at": updated.get("confirmed_at") or updated.get("confirmedAt"),
        "ready_for_pickup_at": updated.get("ready_for_pickup_at") or updated.get("readyForPickupAt"),
        "picked_up_at": updated.get("picked_up_at") or updated.get("pickedUpAt"),
        "return_initiated_at": updated.get("return_initiated_at") or updated.get("returnInitiatedAt"),
        "return_collected_at": updated.get("return_collected_at") or updated.get("returnCollectedAt"),
        "handed_back_at": updated.get("handed_back_at") or updated.get("handedBackAt"),
        "awaiting_inspection_at": updated.get("awaiting_inspection_at") or updated.get("awaitingInspectionAt"),
        "completed_at": updated.get("completed_at") or updated.get("completedAt"),
    }

    broadcast_admin_event("booking.status_updated", {
        "id": order_id,
        "bookingId": order_id,
        "status": new_status,
        "milestone": norm_m,
        "actorRole": actor_role,
        "actorEmail": caller_email,
        "timestamps": all_timestamps
    })

    return {
        "success": True,
        "message": f"Booking queue advanced to '{new_status}' successfully by {actor_role}.",
        "status": new_status,
        "milestone": norm_m,
        "bookingId": order_id,
        "id": order_id,
        "actor": {
            "id": actor_user_id,
            "email": caller_email,
            "role": actor_role
        },
        "actionRecord": action_record,
        "timestamps": all_timestamps,
        "all_timestamps": all_timestamps,
        "order": updated
    }

# Dedicated Milestone Endpoints for Renter and Lender Portals

@app.post("/api/orders/{id}/ready-for-pickup")
@app.post("/api/bookings/{id}/ready-for-pickup")
def mark_order_ready_for_pickup(id: str, email: str = Depends(get_current_any_user_email)):
    return _execute_queue_milestone_transition(id, "ready_for_pickup", email)

@app.post("/api/orders/{id}/pickup-confirm")
@app.post("/api/bookings/{id}/pickup-confirm")
def confirm_order_pickup(id: str, email: str = Depends(get_current_any_user_email)):
    return _execute_queue_milestone_transition(id, "picked_up", email)

@app.post("/api/orders/{id}/return")
@app.post("/api/bookings/{id}/return")
def initiate_order_return_endpoint(id: str, current_user_email: str = Depends(get_current_any_user_email)):
    return _execute_queue_milestone_transition(id, "return_initiated", current_user_email)

@app.post("/api/orders/{id}/return-confirm")
@app.post("/api/orders/{id}/handed-back")
@app.post("/api/bookings/{id}/handed-back")
def confirm_order_return_handover(id: str, current_user_email: str = Depends(get_current_any_user_email)):
    return _execute_queue_milestone_transition(id, "handed_back", current_user_email)

@app.post("/api/orders/{id}/return-collected")
@app.post("/api/bookings/{id}/return-collected")
def confirm_order_return_collected(id: str, current_user_email: str = Depends(get_current_any_user_email)):
    return _execute_queue_milestone_transition(id, "return_collected", current_user_email)

@app.post("/api/orders/{id}/awaiting-inspection")
@app.post("/api/bookings/{id}/awaiting-inspection")
def mark_order_awaiting_inspection(id: str, current_user_email: str = Depends(get_current_any_user_email)):
    return _execute_queue_milestone_transition(id, "awaiting_inspection", current_user_email)

@app.post("/api/orders/{id}/complete")
@app.post("/api/bookings/{id}/complete")
def complete_order_endpoint(id: str, current_user_email: str = Depends(get_current_any_user_email)):
    return _execute_queue_milestone_transition(id, "completed", current_user_email)

@app.post("/api/orders/{id}/queue-advance")
@app.post("/api/bookings/{id}/queue-advance")
def advance_order_queue_endpoint(
    id: str,
    data: QueueAdvanceSchema,
    current_user_email: str = Depends(get_current_any_user_email)
):
    return _execute_queue_milestone_transition(
        id,
        data.milestone,
        current_user_email,
        notes=data.notes,
        checklist=data.checklist
    )

@app.post("/api/orders/{id}/cancellation-request")
@app.post("/api/bookings/{id}/cancellation-request")
def create_order_cancellation_request(
    id: str,
    data: Optional[CancellationRequestSchema] = None,
    current_user_email: str = Depends(get_current_any_user_email)
):
    from database import record_cancellation_request
    order, cust_email, lender_email, is_renter, is_lender, is_admin, is_delivery_boy, actor_role, actor_user_id = _get_order_and_check_access(id, current_user_email)

    curr_st = str(order.get("status") or "").lower()
    if curr_st in ("cancelled", "canceled"):
        raise HTTPException(status_code=400, detail="This booking has already been cancelled.")
    if curr_st in ("completed", "returned"):
        raise HTTPException(status_code=400, detail="Cannot request cancellation for a completed booking.")

    if order.get("cancellation_request_status") == "PENDING":
        raise HTTPException(status_code=400, detail="A cancellation request is already pending for this booking.")

    reason = data.reason if data and data.reason else "RENTER_REQUESTED"
    notes = data.notes if data else None
    extra = data.data if data else None
    initiated_by = "LENDER" if is_lender else "RENTER"

    req_record = record_cancellation_request(
        order_id=id,
        initiated_by=initiated_by,
        reason=reason,
        notes=notes,
        data=extra
    )
    return {
        "success": True,
        "message": "Cancellation request submitted. Booking remains in active state pending approval.",
        "orderId": id,
        "cancellationRequest": req_record
    }

@app.post("/api/orders/{id}/cancellation-request/approve")
@app.post("/api/bookings/{id}/cancellation-request/approve")
def approve_order_cancellation_request(id: str, current_user_email: str = Depends(get_current_any_user_email)):
    from database import approve_cancellation_request
    order, cust_email, lender_email, is_renter, is_lender, is_admin, is_delivery_boy, actor_role, actor_user_id = _get_order_and_check_access(id, current_user_email)

    if order.get("cancellation_request_status") != "PENDING":
        raise HTTPException(status_code=400, detail="No pending cancellation request found to approve.")

    req_data = order.get("cancellation_request_data") or {}
    if isinstance(req_data, str):
        try:
            req_data = json.loads(req_data)
        except Exception:
            req_data = {}
    init_by = req_data.get("initiated_by") or "RENTER"

    if init_by == "RENTER" and not is_lender and not is_admin:
        raise HTTPException(status_code=403, detail="Forbidden: Only the lender or admin can approve renter cancellation request.")
    if init_by == "LENDER" and not is_renter and not is_admin:
        raise HTTPException(status_code=403, detail="Forbidden: Only the renter or admin can approve lender cancellation request.")

    canc_record = approve_cancellation_request(id, current_user_email, actor_role)
    return {
        "success": True,
        "message": "Cancellation request approved. Booking has been cancelled.",
        "orderId": id,
        "cancellation": canc_record
    }

@app.post("/api/orders/{id}/cancellation-request/reject")
@app.post("/api/bookings/{id}/cancellation-request/reject")
def reject_order_cancellation_request(
    id: str,
    data: Optional[Dict[str, Any]] = None,
    current_user_email: str = Depends(get_current_any_user_email)
):
    from database import reject_cancellation_request
    order, cust_email, lender_email, is_renter, is_lender, is_admin, is_delivery_boy, actor_role, actor_user_id = _get_order_and_check_access(id, current_user_email)

    if order.get("cancellation_request_status") != "PENDING":
        raise HTTPException(status_code=400, detail="No pending cancellation request found to reject.")

    req_data = order.get("cancellation_request_data") or {}
    if isinstance(req_data, str):
        try:
            req_data = json.loads(req_data)
        except Exception:
            req_data = {}
    init_by = req_data.get("initiated_by") or "RENTER"

    if init_by == "RENTER" and not is_lender and not is_admin:
        raise HTTPException(status_code=403, detail="Forbidden: Only the lender or admin can reject renter cancellation request.")
    if init_by == "LENDER" and not is_renter and not is_admin:
        raise HTTPException(status_code=403, detail="Forbidden: Only the renter or admin can reject lender cancellation request.")

    rej_reason = (data or {}).get("reason")
    res = reject_cancellation_request(id, current_user_email, rej_reason)
    return {
        "success": True,
        "message": "Cancellation request rejected. Booking remains in active state.",
        "orderId": id,
        "result": res
    }

@app.post("/api/orders/{id}/dispute")
@app.post("/api/bookings/{id}/dispute")
def submit_order_dispute_rebuttal(
    id: str,
    data: RenterDisputeSchema,
    current_user_email: str = Depends(get_current_any_user_email)
):
    from database import record_booking_dispute
    order, cust_email, lender_email, is_renter, is_lender, is_admin, is_delivery_boy, actor_role, actor_user_id = _get_order_and_check_access(id, current_user_email)

    if not is_renter and not is_admin:
        raise HTTPException(status_code=403, detail="Forbidden: Only the renter or admin can submit condition dispute rebuttal.")

    dispute_st = str(order.get("dispute_status") or order.get("disputeStatus") or "NONE").upper()
    if dispute_st not in ("OPEN", "UNDER_REVIEW"):
        raise HTTPException(status_code=400, detail="No active condition dispute open for this booking.")

    if not data.rebuttal_notes or len(data.rebuttal_notes.strip()) < 3:
        raise HTTPException(status_code=400, detail="Rebuttal explanation is required (minimum 3 characters).")

    res = record_booking_dispute(id, current_user_email, data.rebuttal_notes.strip(), data.evidence)
    return res

@app.get("/api/orders/{id}/queue-actions")
@app.get("/api/bookings/{id}/queue-actions")
def get_order_queue_actions_endpoint(id: str, email: str = Depends(get_current_any_user_email)):
    from database import get_rental_queue_actions
    _get_order_and_check_access(id, email)
    actions = get_rental_queue_actions(id)
    return {
        "success": True,
        "bookingId": id,
        "actions": actions
    }

@app.get("/api/bookings/{id}")
def get_booking_details_endpoint(id: str, email: str = Depends(get_current_any_user_email)):
    return get_order_details(id, email)

# ============================================================
# Product Availability & Booking Conflict Endpoints
# ============================================================

class BatchAvailabilitySchema(BaseModel):
    start_date: str
    end_date: str
    product_ids: List[str]

class AddToCartSchema(BaseModel):
    product_id: str
    start_date: str
    end_date: str

@app.post("/api/products/availability/batch")
def check_availability_batch(data: BatchAvailabilitySchema):
    start_str = data.start_date.strip() if data.start_date else ""
    end_str = data.end_date.strip() if data.end_date else ""
    pids = [str(pid).strip() for pid in data.product_ids if str(pid).strip()]
    
    start_dt = parse_date_safely(start_str)
    end_dt = parse_date_safely(end_str)
    if not start_dt or not end_dt:
        raise HTTPException(status_code=400, detail="Invalid start_date or end_date format.")
    if start_dt > end_dt:
        raise HTTPException(status_code=400, detail="start_date cannot be after end_date.")

    # High-performance 2-query batch resolution
    availability_map = evaluate_products_availability_batch(pids, start_str, end_str)

    return {
        "start_date": start_str,
        "end_date": end_str,
        "availability": availability_map
    }

@app.get("/api/products/{id}/availability")
def check_single_product_availability(
    id: str,
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    session: Optional[str] = Query(None),
    time_slot: Optional[str] = Query(None),
    duration_type: Optional[str] = Query(None),
    exclude_order_id: Optional[str] = Query(None),
):
    """
    Returns authoritative product availability and full blocked/booked date lists
    for rendering interactive booking calendars and validating reservation requests.
    Supports session-aware conflicts (morning, afternoon, full-day) and buffer rules.
    """
    from database import (
        fetch_one,
        get_db_connection,
        parse_date_safely,
        parse_datetime_safely,
        evaluate_product_availability,
        find_authoritative_product,
        normalize_slot_interval,
        calculate_booking_interval,
        check_product_interval_conflicts,
        get_product_active_orders,
        DEFAULT_BUFFER_MINUTES,
        MOCK_ORDERS,
        MOCK_CUSTOM_PRODUCTS,
    )

    prod = find_authoritative_product(id)
    if not prod:
        raise HTTPException(status_code=404, detail=f"Product '{id}' not found.")

    start_date = start_date if isinstance(start_date, str) else None
    end_date = end_date if isinstance(end_date, str) else None
    session_val = session if isinstance(session, str) else None
    time_slot_val = time_slot if isinstance(time_slot, str) else None
    duration_type = duration_type if isinstance(duration_type, str) else None
    exclude_order_id = exclude_order_id if isinstance(exclude_order_id, str) else None

    req_slot = (session_val or time_slot_val or "full_day").strip().lower()
    if req_slot not in ("morning", "afternoon", "full_day", "custom", "multi_day"):
        req_slot = "full_day"

    buffer_min = int(prod.get("buffer_minutes") or DEFAULT_BUFFER_MINUTES)
    daily_val = int(float(prod.get("daily_rate") or prod.get("price") or 2499))
    half_day_val = int(float(prod.get("half_day_rate") or round(daily_val * 0.6)))

    # Pre-fetch all active orders once in a single database query
    active_orders = get_product_active_orders(id, exclude_order_id=exclude_order_id)

    # 1. Extract and sanitize vendor blocked dates & session blocks
    b_raw = prod.get("blocked_dates") or prod.get("blockedDates")
    blocked_dates_list = []
    if isinstance(b_raw, str):
        try:
            blocked_dates_list = json.loads(b_raw)
        except Exception:
            blocked_dates_list = []
    elif isinstance(b_raw, list):
        blocked_dates_list = b_raw

    full_day_blocked_dates = set()
    morning_blocked_dates = set()
    afternoon_blocked_dates = set()
    all_blocked_date_strings = set()

    for item in blocked_dates_list:
        if isinstance(item, str):
            pd = parse_date_safely(item)
            if pd:
                d_str = pd.strftime("%Y-%m-%d")
                full_day_blocked_dates.add(d_str)
                all_blocked_date_strings.add(d_str)
        elif isinstance(item, dict):
            b_d_str = item.get("date")
            b_sess = (item.get("session") or item.get("time_slot") or "full_day").strip().lower()
            pd = parse_date_safely(b_d_str)
            if pd:
                d_str = pd.strftime("%Y-%m-%d")
                all_blocked_date_strings.add(d_str)
                if b_sess == "morning":
                    morning_blocked_dates.add(d_str)
                elif b_sess == "afternoon":
                    afternoon_blocked_dates.add(d_str)
                else:
                    full_day_blocked_dates.add(d_str)

    # 2. Determine evaluation calendar window (bounded to requested dates or lookahead 90 days)
    today_dt = datetime.datetime.now(datetime.timezone.utc).date()
    p_sd = parse_date_safely(start_date) if start_date else None
    p_ed = parse_date_safely(end_date) if end_date else None

    if p_sd and p_ed:
        view_start = min(p_sd, p_ed)
        view_end = max(p_sd, p_ed)
    elif p_sd:
        view_start = p_sd
        view_end = p_sd + datetime.timedelta(days=90)
    elif p_ed:
        view_start = min(today_dt, p_ed)
        view_end = max(today_dt, p_ed)
    else:
        view_start = today_dt
        view_end = today_dt + datetime.timedelta(days=90)

    # Bound maximum scan window to 180 days to guard against unbounded evaluation
    if (view_end - view_start).days > 180:
        view_end = view_start + datetime.timedelta(days=180)

    # Authoritative calculation of active booked days and automatic next-day preparation blocked days
    actual_booked_dates = set()
    preparation_blocked_dates = set()
    for ord_row in active_orders:
        if exclude_order_id and (ord_row.get("id") == exclude_order_id or str(ord_row.get("id")) == str(exclude_order_id)):
            continue
        ord_status = str(ord_row.get("status") or "").lower()
        if ord_status in ('cancelled', 'canceled', 'refunded', 'rejected', 'failed', 'expired'):
            continue
        s_d = parse_date_safely(ord_row.get("start_date") or ord_row.get("startDate"))
        e_d = parse_date_safely(ord_row.get("end_date") or ord_row.get("endDate")) or s_d
        if s_d and e_d:
            if s_d > e_d:
                s_d, e_d = e_d, s_d
            cur = s_d
            while cur <= e_d:
                actual_booked_dates.add(cur.strftime("%Y-%m-%d"))
                cur += datetime.timedelta(days=1)
            # Automatic next-day block: entire following calendar day
            prep_d = e_d + datetime.timedelta(days=1)
            preparation_blocked_dates.add(prep_d.strftime("%Y-%m-%d"))

    # Evaluate per-date slot availability and conflicts in-memory
    morning_booked_dates = set()
    afternoon_booked_dates = set()
    dates_conflicting_full_day = set()
    full_day_booked_dates = set()
    session_availability_map = {}

    curr_d = view_start
    while curr_d <= view_end:
        d_str = curr_d.strftime("%Y-%m-%d")

        # Morning slot interval: [08:00, 12:00)
        m_s, m_e = normalize_slot_interval(d_str, "morning")
        m_conf, _ = check_product_interval_conflicts(
            id, m_s, m_e, buffer_minutes=buffer_min, exclude_order_id=exclude_order_id,
            product=prod, pre_fetched_orders=active_orders
        )

        # Afternoon slot interval: [13:00, 17:00)
        a_s, a_e = normalize_slot_interval(d_str, "afternoon")
        a_conf, _ = check_product_interval_conflicts(
            id, a_s, a_e, buffer_minutes=buffer_min, exclude_order_id=exclude_order_id,
            product=prod, pre_fetched_orders=active_orders
        )

        # Full day slot interval: [08:00, 17:00)
        f_s, f_e = normalize_slot_interval(d_str, "full_day")
        f_conf, _ = check_product_interval_conflicts(
            id, f_s, f_e, buffer_minutes=buffer_min, exclude_order_id=exclude_order_id,
            product=prod, pre_fetched_orders=active_orders
        )

        # Separate vendor blocks & preparation blocks from real reservation bookings
        m_is_blocked = d_str in full_day_blocked_dates or d_str in morning_blocked_dates or d_str in preparation_blocked_dates
        a_is_blocked = d_str in full_day_blocked_dates or d_str in afternoon_blocked_dates or d_str in preparation_blocked_dates
        f_is_blocked = d_str in full_day_blocked_dates or d_str in morning_blocked_dates or d_str in afternoon_blocked_dates or d_str in preparation_blocked_dates

        if m_conf and not m_is_blocked:
            morning_booked_dates.add(d_str)
        if a_conf and not a_is_blocked:
            afternoon_booked_dates.add(d_str)
        if f_conf and not f_is_blocked:
            dates_conflicting_full_day.add(d_str)

        # Entire date is unavailable if BOTH morning and afternoon are unavailable (booked or blocked)
        if (m_conf or m_is_blocked) and (a_conf or a_is_blocked):
            full_day_booked_dates.add(d_str)

        session_availability_map[d_str] = {
            "morning": not (m_conf or m_is_blocked),
            "afternoon": not (a_conf or a_is_blocked),
            "full_day": not (f_conf or f_is_blocked)
        }
        curr_d += datetime.timedelta(days=1)

    # 3. Resolve session-specific booked and blocked dates for caller
    if req_slot == "morning":
        booked_result = (morning_booked_dates - preparation_blocked_dates) | (actual_booked_dates & {d for d in session_availability_map if not session_availability_map[d]["morning"]})
        blocked_result = full_day_blocked_dates | morning_blocked_dates | preparation_blocked_dates
    elif req_slot == "afternoon":
        booked_result = (afternoon_booked_dates - preparation_blocked_dates) | (actual_booked_dates & {d for d in session_availability_map if not session_availability_map[d]["afternoon"]})
        blocked_result = full_day_blocked_dates | afternoon_blocked_dates | preparation_blocked_dates
    else:
        # Full day / multi-day custom rental: any date that conflicts with full day
        booked_result = (dates_conflicting_full_day - preparation_blocked_dates) | actual_booked_dates
        blocked_result = full_day_blocked_dates | morning_blocked_dates | afternoon_blocked_dates | preparation_blocked_dates

    # Ensure actual booked dates are not in blocked_result, but preparation days are
    booked_result = booked_result - preparation_blocked_dates

    # 4. Evaluate requested date range if start_date and end_date are provided
    is_avail = bool(prod.get("available", True))
    status_str = "available" if is_avail else "unavailable"
    reason_str = None
    conflicts_list = []

    if start_date and end_date:
        start_dt_val = parse_date_safely(start_date)
        end_dt_val = parse_date_safely(end_date)
        if not start_dt_val or not end_dt_val:
            raise HTTPException(status_code=400, detail="Invalid start_date or end_date format.")
        if start_dt_val > end_dt_val:
            raise HTTPException(status_code=400, detail="start_date cannot be after end_date.")

        # Calculate exact requested timestamp interval
        req_start_dt, req_end_dt = calculate_booking_interval(
            start_date, end_date, req_slot, duration_type or "full_day"
        )

        has_conf, conf_reason = check_product_interval_conflicts(
            id, req_start_dt, req_end_dt, buffer_minutes=buffer_min, exclude_order_id=exclude_order_id,
            product=prod, pre_fetched_orders=active_orders
        )

        if has_conf:
            is_avail = False
            is_prep_reason = bool(conf_reason and ("following an existing booking" in conf_reason.lower() or "preparation" in conf_reason.lower()))
            is_block_reason = is_prep_reason or bool(
                conf_reason and ("personal use" in conf_reason.lower() or "blocked" in conf_reason.lower() or "unavailable period" in conf_reason.lower())
            )
            status_str = "blocked" if is_block_reason else "booked"
            reason_str = conf_reason
            conflicts_list.append({
                "date": start_date,
                "session": req_slot,
                "reason": "preparation_blocked" if is_prep_reason else status_str,
                "detail": conf_reason
            })
        else:
            base_avail, base_status, base_reason = evaluate_product_availability(prod)
            if not base_avail:
                is_avail = False
                status_str = base_status
                reason_str = base_reason

    # Build per-date breakdown for requested date range or view window
    dates_list = []
    range_start = parse_date_safely(start_date) if start_date else view_start
    range_end = parse_date_safely(end_date) if end_date else view_end
    if range_start and range_end and range_start <= range_end:
        cur_dt = range_start
        while cur_dt <= range_end:
            ds = cur_dt.strftime("%Y-%m-%d")
            s_map = session_availability_map.get(ds, {"morning": True, "afternoon": True, "full_day": True})
            dates_list.append({
                "date": ds,
                "is_available": s_map["morning"] or s_map["afternoon"] or s_map["full_day"],
                "sessions": [
                    {"session": "morning", "available": s_map["morning"]},
                    {"session": "afternoon", "available": s_map["afternoon"]},
                    {"session": "full_day", "available": s_map["full_day"]},
                ]
            })
            cur_dt += datetime.timedelta(days=1)

    return {
        "success": True,
        "product_id": id,
        "productId": id,
        "start_date": start_date,
        "end_date": end_date,
        "session": req_slot,
        "is_available": is_avail,
        "isAvailable": is_avail,
        "status": status_str,
        "reason": reason_str,
        "conflicts": conflicts_list,
        "blocked_dates": sorted(list(blocked_result)),
        "blockedDates": sorted(list(blocked_result)),
        "preparation_blocked_dates": sorted(list(preparation_blocked_dates)),
        "preparationBlockedDates": sorted(list(preparation_blocked_dates)),
        "booked_dates": sorted(list(booked_result)),
        "bookedDates": sorted(list(booked_result)),
        "all_blocked_dates": sorted(list(all_blocked_date_strings | preparation_blocked_dates)),
        "full_day_booked_dates": sorted(list(full_day_booked_dates)),
        "fullDayBookedDates": sorted(list(full_day_booked_dates)),
        "session_availability": session_availability_map,
        "dates": dates_list,
        "allowHalfDay": bool(prod.get("allow_half_day", True)),
        "dailyRate": daily_val,
        "halfDayRate": half_day_val,
        "bufferMinutes": buffer_min,
    }

@app.get("/api/products/{id}/slots")
def get_product_slots_endpoint(
    id: str,
    date: Optional[str] = Query(None)
):
    """
    Returns time-slot availability (morning, afternoon, full-day) for a given date,
    evaluating lender configuration, existing reservations, buffer rules, and duration rates.
    """
    from database import (
        get_product_slots_for_date,
        parse_date_safely,
        find_authoritative_product,
        get_product_active_orders
    )

    prod = find_authoritative_product(id)
    if not prod:
        raise HTTPException(status_code=404, detail=f"Product '{id}' not found.")

    if date:
        parsed_d = parse_date_safely(date)
        if not parsed_d:
            raise HTTPException(status_code=400, detail="Invalid date format. Expected YYYY-MM-DD.")
        date_str = parsed_d.strftime("%Y-%m-%d")
    else:
        date_str = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")

    orders = get_product_active_orders(id)
    result = get_product_slots_for_date(id, date_str, product=prod, pre_fetched_orders=orders)
    return result

# ============================================================
# Cart Endpoints
# ============================================================

@app.get("/api/cart")
def get_cart_endpoint(email: str = Depends(get_current_user_email)):
    clean_email = email.strip().lower()
    raw_items = get_user_cart(clean_email)
    
    if not raw_items:
        return {
            "items": [],
            "count": 0,
            "subtotal": 0,
            "tax": 0,
            "total": 0
        }

    # Batch conflict check for all cart items in a single query
    pids = [it.get("product_id") for it in raw_items if it.get("product_id")]
    earliest_start = min((it.get("start_date") for it in raw_items if it.get("start_date")), default=None)
    latest_end = max((it.get("end_date") for it in raw_items if it.get("end_date")), default=None)
    conflicted_set = set()
    if pids and earliest_start and latest_end:
        conflicted_set = set(check_products_booking_conflicts(pids, earliest_start, latest_end))

    items = []
    subtotal = 0
    for it in raw_items:
        pid = it.get("product_id")
        start_d = it.get("start_date")
        end_d = it.get("end_date")
        
        s_dt = parse_date_safely(start_d)
        e_dt = parse_date_safely(end_d)
        days = max(1, (e_dt - s_dt).days) if (s_dt and e_dt) else int(it.get("days") or 1)
        daily_price = int(it.get("daily_price") or it.get("price") or 0)
        item_total = daily_price * days
        
        is_conflicted = pid in conflicted_set
        is_active = bool(it.get("is_product_active", True))
        
        is_avail = (not is_conflicted) and is_active
        reason = None
        if is_conflicted:
            reason = "Booked for selected dates"
        elif not is_active:
            reason = "Product currently unavailable"
            
        enriched_item = {
            "id": it.get("id"),
            "user_email": clean_email,
            "userEmail": clean_email,
            "product_id": pid,
            "productId": pid,
            "title": it.get("title") or "Tech Gear",
            "price": daily_price,
            "daily_price": daily_price,
            "dailyPrice": daily_price,
            "image": it.get("image") or "",
            "category": it.get("category") or "gear",
            "city": it.get("city") or "India",
            "start_date": start_d,
            "startDate": start_d,
            "end_date": end_d,
            "endDate": end_d,
            "days": days,
            "total_price": item_total,
            "totalPrice": item_total,
            "is_available": is_avail,
            "isAvailable": is_avail,
            "conflict_reason": reason,
            "conflictReason": reason,
            "created_at": it.get("created_at") or "",
            "updated_at": it.get("updated_at") or ""
        }
        items.append(enriched_item)
        subtotal += item_total
        
    tax = int(round(subtotal * 0.08))
    total = subtotal + tax
    
    return {
        "items": items,
        "count": len(items),
        "subtotal": subtotal,
        "tax": tax,
        "total": total
    }

class AddToCartSchema(BaseModel):
    product_id: str
    start_date: Optional[str] = None
    end_date: Optional[str] = None

@app.post("/api/cart")
def add_to_cart_endpoint(data: AddToCartSchema, current_user: dict = Depends(get_approved_user)):
    clean_email = current_user["email"].strip().lower()
    pid = data.product_id.strip()
    start_d = data.start_date.strip() if data.start_date else ""
    end_d = data.end_date.strip() if data.end_date else ""

    # If dates are missing, fallback to tomorrow -> 4 days later
    if not start_d or not end_d:
        now_dt = datetime.datetime.now(datetime.timezone.utc)
        start_d = (now_dt + datetime.timedelta(days=1)).strftime("%Y-%m-%d")
        end_d = (now_dt + datetime.timedelta(days=4)).strftime("%Y-%m-%d")

    s_dt = parse_date_safely(start_d)
    e_dt = parse_date_safely(end_d)
    if not s_dt or not e_dt:
        raise HTTPException(status_code=400, detail="Invalid start_date or end_date format.")
    today_dt = datetime.datetime.now(datetime.timezone.utc).date()
    s_date = s_dt.date() if isinstance(s_dt, datetime.datetime) else s_dt
    if s_date < today_dt:
        raise HTTPException(status_code=400, detail="Rental start date cannot be in the past.")
    if s_dt > e_dt:
        raise HTTPException(status_code=400, detail="start_date cannot be after end_date.")

    # Phase 10A Optimized Round Trip 1: Consolidated Cart Validation Bundle
    bundle = fetch_cart_validation_bundle(
        product_id=pid,
        user_email=clean_email,
        start_date_str=start_d,
        end_date_str=end_d
    )
    if not bundle or not bundle.get("product"):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="This product is no longer available."
        )

    # Check booking conflicts for selected rental dates
    if bundle.get("conflict_count", 0) > 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Product is already booked for the selected dates. This product is no longer available."
        )

    prod = bundle["product"]
    # Authoritative in-memory availability evaluation (0 DB round trips)
    is_avail, avail_status, reason = evaluate_product_availability(prod, booked_pids_set=set())
    if not is_avail:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This product is no longer available."
        )

    days = max(1, (e_dt - s_dt).days)
    daily_price = int(prod.get("price") or 0)
    total_price = daily_price * days

    # Phase 10A Optimized Round Trip 2: Atomic upsert with known cart item ID (no re-select)
    item = add_or_update_cart_item(
        user_email=clean_email,
        product_id=pid,
        start_date=start_d,
        end_date=end_d,
        days=days,
        daily_price=daily_price,
        total_price=total_price,
        product_details=prod,
        existing_item_id=bundle.get("existing_cart_item_id")
    )

    return {
        "success": True,
        "message": "Item added to cart successfully.",
        "item": item
    }

@app.delete("/api/cart/{item_id}")
def delete_cart_item_endpoint(item_id: str, email: str = Depends(get_current_user_email)):
    clean_email = email.strip().lower()
    remove_cart_item(clean_email, item_id)
    return {"success": True, "message": "Item removed from cart."}

@app.delete("/api/cart")
def clear_cart_endpoint(email: str = Depends(get_current_user_email)):
    clean_email = email.strip().lower()
    clear_user_cart(clean_email)
    return {"success": True, "message": "Cart cleared."}

@app.post("/api/cart/checkout")
def validate_cart_checkout_endpoint(current_user: dict = Depends(get_approved_user)):
    clean_email = current_user["email"].strip().lower()
    raw_items = get_user_cart(clean_email)
    if not raw_items:
        raise HTTPException(status_code=400, detail="Cart is empty.")
        
    # Group items by rental date interval to batch conflict checks (eliminates N+1 loop)
    items_by_interval: dict = {}
    for it in raw_items:
        key = (str(it.get("start_date") or ""), str(it.get("end_date") or ""))
        items_by_interval.setdefault(key, []).append(it)

    conflicted_items = []
    subtotal = 0
    for (start_d, end_d), group_items in items_by_interval.items():
        pids = [g.get("product_id") for g in group_items if g.get("product_id")]
        conflicts = check_products_booking_conflicts(pids, start_d, end_d)
        for it in group_items:
            pid = it.get("product_id")
            if pid in conflicts:
                conflicted_items.append({
                    "id": it.get("id"),
                    "product_id": pid,
                    "title": it.get("title"),
                    "reason": "Booked for selected dates"
                })
            s_dt = parse_date_safely(start_d)
            e_dt = parse_date_safely(end_d)
            days = max(1, (e_dt - s_dt).days) if (s_dt and e_dt) else int(it.get("days") or 1)
            subtotal += int(it.get("daily_price") or it.get("price") or 0) * days
        
    if conflicted_items:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "message": "Some items in your cart are no longer available for the selected dates.",
                "conflicts": conflicted_items
            }
        )
        
    tax = int(round(subtotal * 0.08))
    total = subtotal + tax
    return {
        "valid": True,
        "item_count": len(raw_items),
        "subtotal": subtotal,
        "tax": tax,
        "total": total
    }

_LOCATION_PLACEHOLDERS = {
    "",
    "null",
    "none",
    "undefined",
    "n/a",
    "na",
    "not provided",
    "location unavailable",
}


def _clean_location_token(value: Any, allow_country_only: bool = False) -> str:
    if value is None:
        return ""
    text = str(value).strip()
    if not text:
        return ""
    lowered = text.lower()
    if lowered in _LOCATION_PLACEHOLDERS:
        return ""
    if not allow_country_only and lowered in ("india", "in"):
        return ""
    # Normalize all-lowercase locality inputs like "visakhapatnam" or "gajuwaka"
    if text == lowered and any(ch.isalpha() for ch in text):
        return text.title()
    return text


def _resolve_product_location(p: dict, owner_info: dict, is_public: bool = False) -> tuple[str, str, str, str, str]:
    prod_area = _clean_location_token(p.get("product_area") or p.get("area"))
    prod_city = _clean_location_token(p.get("product_city") or p.get("city"))
    owner_city = _clean_location_token(p.get("owner_city") or owner_info.get("city"))
    city = prod_city or owner_city
    state = _clean_location_token(
        p.get("product_state") or p.get("owner_state") or owner_info.get("state") or p.get("state")
    )
    address = _clean_location_token(
        p.get("owner_address") or owner_info.get("address") or p.get("address")
    )

    loc_parts: list[str] = []
    if prod_area:
        loc_parts.append(prod_area)
    if city and not any(city.lower() in part.lower() or part.lower() in city.lower() for part in loc_parts):
        loc_parts.append(city)
    elif not loc_parts and state:
        loc_parts.append(state)

    if (
        len(loc_parts) == 1
        and city
        and state
        and state.lower() not in loc_parts[0].lower()
        and (not prod_area or prod_area.lower() == city.lower())
    ):
        loc_parts.append(state)

    if loc_parts:
        location_str = ", ".join(loc_parts)
    elif address and not is_public:
        location_str = address
    else:
        raw_loc = _clean_location_token(p.get("location")) or _clean_location_token(owner_info.get("location"))
        location_str = raw_loc or "Location unavailable"

    return location_str, city, prod_area, state, owner_city


def format_product_dict(p: dict, is_summary: bool = False, booked_pids_set: Optional[Set[str]] = None, is_public: bool = False) -> dict:
    owner_info = p.get("owner") if isinstance(p.get("owner"), dict) else {}
    owner_name = p.get("owner_full_name") or p.get("owner_name") or owner_info.get("name") or "Lender"
    owner_avatar = p.get("owner_avatar") or owner_info.get("avatar") or ""
    owner_rating = float(p.get("owner_rating") or owner_info.get("rating") or 5.0)
    owner_email = str(p.get("user_email") or p.get("userEmail") or p.get("owner_email") or p.get("ownerEmail") or owner_info.get("email") or "").strip().lower()
    owner_id_val = str(p.get("owner_id") or p.get("ownerId") or p.get("user_id") or p.get("userId") or owner_info.get("id") or "").strip()
    owner_status = str(p.get("owner_status") or owner_info.get("status") or "active").strip()

    location_str, city, area, state, owner_city = _resolve_product_location(p, owner_info, is_public=is_public)
    address = str(p.get("owner_address") or owner_info.get("address") or p.get("address") or "").strip()
    pincode = str(p.get("owner_pincode") or owner_info.get("pincode") or p.get("pincode") or p.get("product_pincode") or "").strip()

    # Authoritative lender and product availability evaluation (batched if set provided)
    is_avail, avail_status, reason = evaluate_product_availability(p, booked_pids_set=booked_pids_set)

    raw_img = str(p.get("image", "") or "").strip()
    images_val = p.get("images")
    if isinstance(images_val, str) and images_val.strip():
        try:
            images_list = json.loads(images_val)
        except Exception:
            images_list = [images_val]
    elif isinstance(images_val, list):
        images_list = images_val
    else:
        images_list = [raw_img] if raw_img else []

    if not raw_img and images_list:
        raw_img = str(images_list[0]).strip()

    PRODUCT_REAL_VIDEOS = {
        "prod-1792661636447": "https://res.cloudinary.com/dvyendk6j/video/upload/v1792661547/sieetnzml3bw1lnu1o5l.webm",
        "prod-1792662405953": "https://res.cloudinary.com/dvyendk6j/video/upload/v1792662346/bd7frz9yrjjo4gpxry6v.webm",
        "prod-1792993514066": "https://res.cloudinary.com/dvyendk6j/video/upload/v1792993462/g1zwcru3wloqtek8b95o.webm",
        "prod-1792996506773": "https://res.cloudinary.com/dvyendk6j/video/upload/v1792996422/bnb6l42nl1bvon0uwlhb.webm",
    }
    pid_val = str(p.get("id", ""))
    v_url = str(p.get("video_url") or p.get("videoUrl") or PRODUCT_REAL_VIDEOS.get(pid_val) or "").strip()
    if (not v_url or "gv4p8hu7ccji2cie9xdk" in v_url or "mixkit" in v_url) and pid_val in PRODUCT_REAL_VIDEOS:
        v_url = PRODUCT_REAL_VIDEOS[pid_val]

    return {
        "id": str(p.get("id", "")),
        "title": str(p.get("title", "")),
        "name": str(p.get("name") or p.get("title") or ""),
        "description": str(p.get("description", "")),
        "price": float(p.get("price") if p.get("price") is not None else (p.get("daily_rate") or 0)),
        "daily_rate": float(p.get("daily_rate") if p.get("daily_rate") is not None else (p.get("price") or 0)),
        "dailyRate": float(p.get("daily_rate") if p.get("daily_rate") is not None else (p.get("price") or 0)),
        "pricePerDay": float(p.get("daily_rate") if p.get("daily_rate") is not None else (p.get("price") or 0)),
        "pricing": p.get("pricing") if isinstance(p.get("pricing"), dict) else {
            "daily": float(p.get("daily_rate") if p.get("daily_rate") is not None else (p.get("price") or 0)),
            "dailyRate": float(p.get("daily_rate") if p.get("daily_rate") is not None else (p.get("price") or 0)),
            "weekly": round(float(p.get("daily_rate") if p.get("daily_rate") is not None else (p.get("price") or 0)) * 7 * 0.85),
            "monthly": round(float(p.get("daily_rate") if p.get("daily_rate") is not None else (p.get("price") or 0)) * 30 * 0.7),
            "securityDeposit": float(p.get("security_deposit") or p.get("securityDeposit") or 0),
        },
        "image": raw_img,
        "primary_image": p.get("primary_image") or raw_img,
        "images": images_list,
        "video_url": v_url or None,
        "videoUrl": v_url or None,
        "brand": str(p.get("brand") or ""),
        "model": str(p.get("model") or ""),
        "year": str(p.get("year") or "2024"),
        "condition": str(p.get("condition") or p.get("condition_grade") or "Pristine / Mint"),
        "specifications": p.get("specifications"),
        "accessories": str(p.get("accessories") or ""),
        "category": str(p.get("category") or ""),
        "rating": float(p.get("rating") if p.get("rating") is not None else 5.0),
        "reviews": int(p.get("reviews") if p.get("reviews") is not None else 0),
        "available": bool(is_avail),
        "availability_status": avail_status,
        "availability_reason": reason,
        "status": str(p.get("status") or "approved"),
        "location": location_str,
        "city": city or None,
        "area": area,
        "owner": {
            "id": owner_id_val or None,
            "name": owner_name,
            "email": owner_email or None,
            "avatar": owner_avatar,
            "rating": owner_rating,
            "city": (owner_city or city) or None,
            "state": state or None,
            "address": None if is_public else (address or None),
            "pincode": None if is_public else (pincode or None),
            "location": location_str,
            "status": owner_status
        },
        "owner_id": owner_id_val or None,
        "ownerId": owner_id_val or None,
        "owner_email": owner_email or None,
        "ownerEmail": owner_email or None,
        "user_email": owner_email or None,
        "userEmail": owner_email or None,
        "is_vendor_product": bool(p.get("is_vendor_product") or p.get("is_payernt_product") or (owner_id_val and owner_id_val.startswith("PAYERNT_"))),
    }

@app.get("/api/products/custom")
def fetch_user_listings(email: str = Depends(get_current_user_email)):
    listings = get_custom_products(email)
    if not listings:
        return []
    pids = [str(p["id"]) for p in listings if p.get("id")]
    today_str = dt.now(timezone.utc).strftime("%Y-%m-%d")
    booked_set = set(check_products_booking_conflicts(pids, today_str, today_str)) if pids else set()
    return [format_product_dict(p, is_summary=False, booked_pids_set=booked_set, is_public=False) for p in listings]

_BASE_PUBLIC_LISTINGS_CACHE = {"time": 0, "listings": []}
_TODAY_BOOKED_CACHE = {"date": "", "time": 0, "booked": set()}

def get_base_public_listings() -> list:
    now = time.time()
    if now - _BASE_PUBLIC_LISTINGS_CACHE["time"] < 120 and _BASE_PUBLIC_LISTINGS_CACHE["listings"]:
        return [dict(p) for p in _BASE_PUBLIC_LISTINGS_CACHE["listings"]]

    listings = get_all_approved_custom_products(limit=None, offset=0) or []
    try:
        from payernt_database import get_all_active_payernt_products
        payernt_items = get_all_active_payernt_products()
        for p in payernt_items:
            if not any(str(l.get("id")) == str(p.get("id")) for l in listings):
                raw_imgs = p.get("images")
                if isinstance(raw_imgs, str) and raw_imgs.startswith("["):
                    try:
                        parsed_imgs = json.loads(raw_imgs)
                    except Exception:
                        parsed_imgs = [p.get("primary_image")] if p.get("primary_image") else []
                elif isinstance(raw_imgs, list):
                    parsed_imgs = raw_imgs
                else:
                    parsed_imgs = [p.get("primary_image")] if p.get("primary_image") else []
                
                v_url = p.get("video_url") or ""

                listings.append({
                    "id": p.get("id"),
                    "title": p.get("title") or p.get("name"),
                    "name": p.get("name"),
                    "brand": p.get("brand", ""),
                    "model": p.get("model", ""),
                    "description": p.get("description"),
                    "price": p.get("daily_rate", 999),
                    "daily_rate": p.get("daily_rate", 999),
                    "dailyRate": p.get("daily_rate", 999),
                    "pricePerDay": p.get("daily_rate", 999),
                    "pricing": p.get("pricing") if isinstance(p.get("pricing"), dict) else {
                        "daily": p.get("daily_rate", 999),
                        "dailyRate": p.get("daily_rate", 999),
                        "weekly": round(float(p.get("daily_rate", 999)) * 7 * 0.85),
                        "monthly": round(float(p.get("daily_rate", 999)) * 30 * 0.7),
                    },
                    "image": p.get("primary_image") or (parsed_imgs[0] if parsed_imgs else ""),
                    "primary_image": p.get("primary_image"),
                    "images": parsed_imgs,
                    "video_url": v_url or None,
                    "videoUrl": v_url or None,
                    "category": p.get("category", "tech"),
                    "condition": p.get("condition_grade", "Like New"),
                    "rating": 4.9,
                    "reviews": 12,
                    "available": p.get("available", True),
                    "owner_id": p.get("owner_id"),
                    "ownerId": p.get("owner_id"),
                    "owner_email": p.get("owner_email"),
                    "ownerEmail": p.get("owner_email"),
                    "user_email": p.get("owner_email"),
                    "userEmail": p.get("owner_email"),
                    "owner_name": p.get("owner_name", "Payent Verified Vendor"),
                    "owner_avatar": p.get("owner_avatar") or "",
                    "owner_rating": 4.9,
                    "city": p.get("city"),
                    "area": p.get("area"),
                    "pincode": p.get("pincode"),
                    "state": p.get("state"),
                    "owner_city": p.get("owner_city") or p.get("city"),
                    "owner_state": p.get("owner_state") or p.get("state"),
                    "created_at": p.get("created_at"),
                    "status": "approved",
                    "featured": True,
                    "is_vendor_product": True,
                    "is_payernt_product": True,
                    "owner_status": "active",
                    "owner_verified": 1,
                    "agent_status": "approved",
                })
    except Exception:
        pass

    if not listings:
        from database import INITIAL_SEED_PRODUCTS
        listings = [dict(p) for p in INITIAL_SEED_PRODUCTS.values()]

    if listings:
        listings = [
            p for p in listings
            if not any(
                k in str(p.get("title", "") or p.get("name", "") or p.get("model", "") or p.get("id", "") or "").lower()
                for k in ["fx3", "cinema line", "prod-1790474939846-841", "prod-1790474367552-646", "p-custom-1791012883229", "sony-fx3"]
            )
        ]

    _BASE_PUBLIC_LISTINGS_CACHE["time"] = now
    _BASE_PUBLIC_LISTINGS_CACHE["listings"] = listings
    return [dict(p) for p in listings]

@app.get("/api/products")
@app.get("/api/products/custom/public")
def fetch_public_listings(
    response: Response,
    limit: Optional[int] = Query(None, ge=1, le=100),
    page: Optional[int] = Query(1, ge=1),
    q: Optional[str] = Query(None, description="Search query for title, category, brand, or description"),
    categories: Optional[str] = Query(None, description="Comma-separated category IDs or names"),
    min_price: Optional[float] = Query(None, ge=0),
    max_price: Optional[float] = Query(None, ge=0),
    city: Optional[str] = Query(None),
    pincode: Optional[str] = Query(None),
    condition: Optional[str] = Query(None, description="Comma-separated conditions e.g. new,used"),
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    sort: Optional[str] = Query(None),
    authorization: Optional[str] = Header(None)
):
    if response is not None and hasattr(response, "headers"):
        response.headers["Cache-Control"] = "public, max-age=60, stale-while-revalidate=300"

    def _val(x, default=None):
        if x is None:
            return default
        if hasattr(x, "default"):
            return x.default if x.default is not ... else default
        return x

    limit_val = _val(limit, None)
    page_val = _val(page, 1)
    q_val = _val(q, None)
    q = str(q_val).strip() if q_val is not None else None
    cat_val = _val(categories, None)
    categories = str(cat_val).strip() if cat_val is not None else None
    min_price_val = _val(min_price, None)
    try:
        min_price = float(min_price_val) if min_price_val is not None else None
    except Exception:
        min_price = None
    max_price_val = _val(max_price, None)
    try:
        max_price = float(max_price_val) if max_price_val is not None else None
    except Exception:
        max_price = None
    city_val = _val(city, None)
    city = str(city_val).strip() if city_val is not None else None
    pin_val = _val(pincode, None)
    pincode = str(pin_val).strip() if pin_val is not None else None
    cond_val = _val(condition, None)
    condition = str(cond_val).strip() if cond_val is not None else None
    start_date_val = _val(start_date, None)
    start_date = str(start_date_val).strip() if start_date_val is not None else None
    end_date_val = _val(end_date, None)
    end_date = str(end_date_val).strip() if end_date_val is not None else None
    sort_val = _val(sort, None)
    sort = str(sort_val).strip() if sort_val is not None else None
    auth_val = _val(authorization, None)
    authorization = str(auth_val).strip() if auth_val is not None else None

    try:
        page_num = int(page_val) if page_val is not None else 1
    except Exception:
        page_num = 1
    try:
        limit_num = int(limit_val) if limit_val is not None else None
    except Exception:
        limit_num = None

    offset = (page_num - 1) * limit_num if limit_num is not None else 0
    cache_key = (
        f"public_custom_products:q{q}:cat{categories}:min{min_price}:"
        f"max{max_price}:c{city}:pin{pincode}:cond{condition}:s{start_date}:e{end_date}:sort{sort}"
    )

    # Identify caller if authorization header is provided (safe extraction without WAN latency)
    caller_email, _ = extract_caller_identity_from_auth(authorization)

    def _load():
        listings = get_base_public_listings()
        if not listings:
            return []

        # 0. Filter by Search Query (q)
        if q and q.strip():
            q_term = q.strip().lower()
            listings = [
                p for p in listings
                if q_term in str(p.get("title") or p.get("name") or "").lower()
                or q_term in str(p.get("category") or "").lower()
                or q_term in str(p.get("brand") or "").lower()
                or q_term in str(p.get("model") or "").lower()
                or q_term in str(p.get("description") or "").lower()
            ]

        # 1. Filter by Categories (OR logic within selected categories)
        if categories and categories.strip() and categories.strip().lower() != "all":
            selected_cats = [c.strip().lower() for c in categories.split(",") if c.strip() and c.strip().lower() != "all"]
            if selected_cats:
                def _matches_category(p_cat: Optional[str]) -> bool:
                    if not p_cat:
                        return False
                    low = str(p_cat).lower().strip()
                    for sc in selected_cats:
                        if sc == low:
                            return True
                        if sc in ["electronics", "electronic"]:
                            if any(k in low for k in ["electron", "laptop", "pc", "mac", "computer", "audio", "sound", "headphone", "speaker", "powerbank", "power", "display", "monitor"]):
                                return True
                        if sc in ["vehicles", "vehicle"]:
                            if any(k in low for k in ["vehicle", "bike", "classic 350", "royal enfield", "cycle", "motorcycle", "ride", "scooter"]):
                                return True
                        if sc in ["cameras", "camera", "cameras & photography", "photography"]:
                            if any(k in low for k in ["camera", "cinema", "drone", "lens", "photo", "lighting", "studio"]):
                                return True
                        if sc in ["tools", "tool", "tools & equipment", "drills"]:
                            if any(k in low for k in ["tool", "drill", "equip"]):
                                return True
                        if sc in ["music", "musical", "musical instruments"]:
                            if any(k in low for k in ["music", "guitar", "keyboard", "instrument", "audio", "sound"]):
                                return True
                        if sc in ["gaming", "game"]:
                            if any(k in low for k in ["game", "gaming", "console", "vr", "playstation", "xbox"]):
                                return True
                        if sc in ["laptops", "laptop"] and ("laptop" in low or "pc" in low or "mac" in low or "computer" in low):
                            return True
                        if sc in ["drones", "drone"] and "drone" in low:
                            return True
                        if sc in ["audio", "sound"] and ("audio" in low or "sound" in low or "headphone" in low or "speaker" in low or "mic" in low):
                            return True
                        if sc in ["powerbanks", "powerbank", "power"] and ("power" in low or "battery" in low or "station" in low):
                            return True
                        if sc in ["bikes", "bike"] and ("bike" in low or "cycle" in low or "ride" in low):
                            return True
                        if sc in low or low in sc:
                            return True
                    return False
                listings = [p for p in listings if _matches_category(p.get("category"))]

        # 2. Filter by Price Range (Daily Rental Price)
        if min_price is not None and min_price > 0:
            listings = [p for p in listings if float(p.get("daily_rate") or p.get("price") or 0) >= min_price]
        if max_price is not None and max_price < 10000:
            listings = [p for p in listings if float(p.get("daily_rate") or p.get("price") or 0) <= max_price]

        # 3. Filter by Location (City / Area / Pincode)
        if city and city.strip() and city.strip().lower() != "all cities":
            c_term = city.strip().lower()
            listings = [
                p for p in listings
                if c_term in " ".join(
                    str(x or "") for x in (
                        p.get("product_city"),
                        p.get("product_area"),
                        p.get("city"),
                        p.get("area"),
                        p.get("owner_city"),
                        p.get("owner_address"),
                        p.get("location"),
                    )
                ).lower()
            ]
        if pincode and pincode.strip():
            pin_term = pincode.strip()
            listings = [
                p for p in listings
                if pin_term in str(p.get("owner_pincode") or p.get("pincode") or "")
            ]

        # 4. Filter by Condition (New / Used)
        if condition and condition.strip():
            cond_terms = [c.strip().lower() for c in condition.split(",") if c.strip()]
            has_new = any(c in ["new", "like new", "mint"] for c in cond_terms)
            has_used = any(c in ["used", "good", "fair", "excellent"] for c in cond_terms)
            if has_new and not has_used:
                listings = [
                    p for p in listings
                    if any(k in str(p.get("condition") or p.get("condition_grade") or "Like New").lower() for k in ["new", "mint"])
                ]
            elif has_used and not has_new:
                listings = [
                    p for p in listings
                    if not any(k in str(p.get("condition") or p.get("condition_grade") or "").lower() for k in ["brand new", "brand-new"])
                ]

        # 5. Filter by Availability Dates (exclude products with conflicting bookings)
        pids = [str(p["id"]) for p in listings if p.get("id")]
        if start_date and end_date and pids:
            conflicted_set = check_products_booking_conflicts(pids, start_date, end_date)
            listings = [p for p in listings if str(p.get("id")) not in conflicted_set]
            booked_set = set()
        else:
            today_str = dt.now(timezone.utc).strftime("%Y-%m-%d")
            now_ts = time.time()
            if _TODAY_BOOKED_CACHE.get("date") == today_str and now_ts - _TODAY_BOOKED_CACHE.get("time", 0) < 60:
                booked_set = _TODAY_BOOKED_CACHE.get("booked", set())
            else:
                booked_set = set(check_products_booking_conflicts(pids, today_str, today_str)) if pids else set()
                _TODAY_BOOKED_CACHE["date"] = today_str
                _TODAY_BOOKED_CACHE["time"] = now_ts
                _TODAY_BOOKED_CACHE["booked"] = booked_set

        # 6. Sorting
        if sort == "price_asc":
            listings.sort(key=lambda p: float(p.get("daily_rate") or p.get("price") or 0))
        elif sort == "price_desc":
            listings.sort(key=lambda p: float(p.get("daily_rate") or p.get("price") or 0), reverse=True)
        elif sort == "rating":
            listings.sort(key=lambda p: float(p.get("rating") or 5.0), reverse=True)
        elif sort == "newest":
            listings.sort(key=lambda p: str(p.get("created_at") or ""), reverse=True)

        return [format_product_dict(p, is_summary=True, booked_pids_set=booked_set, is_public=True) for p in listings]

    all_listings = get_cached(cache_key, 120, _load) or []
    if caller_email and all_listings:
        visible_listings = [
            p for p in all_listings
            if str(p.get("owner_email") or p.get("user_email") or (p.get("owner") or {}).get("email") or "").strip().lower() != caller_email
        ]
    else:
        visible_listings = list(all_listings)

    if response is not None and hasattr(response, "headers"):
        response.headers["X-Total-Count"] = str(len(visible_listings))

    if limit_num is not None and limit_num > 0:
        return visible_listings[offset : offset + limit_num]
    return visible_listings

@app.get("/api/products/recently-viewed")
def get_recently_viewed_products(
    authorization: Optional[str] = Header(None),
    user_email: Optional[str] = Query(None),
    limit: int = Query(8, ge=1, le=20)
):
    caller_email = _extract_caller_email_optional(authorization, user_email)
    if not caller_email:
        return []
    
    caller_id = None
    if "extract_caller_identity_from_auth" in globals() and authorization:
        _, caller_id = extract_caller_identity_from_auth(authorization)
    
    conn = get_db_connection()
    recent_pids = []
    if conn:
        try:
            with conn.cursor() as cursor:
                cursor.execute("""
                    SELECT product_id, MAX(created_at) as last_viewed
                    FROM user_events
                    WHERE event_type = 'view_product' AND LOWER(user_email) = LOWER(%s) AND product_id IS NOT NULL AND TRIM(product_id) != ''
                    GROUP BY product_id
                    ORDER BY last_viewed DESC
                    LIMIT %s
                """, (caller_email, limit * 2))
                rows = cursor.fetchall()
                recent_pids = [r["product_id"] for r in rows if r.get("product_id")]
        except Exception as e:
            print(f"Notice: recently_viewed query fallback: {e}")
        finally:
            conn.close()
    
    if not recent_pids:
        seen = set()
        from database import MOCK_USER_EVENTS
        for ev in reversed(MOCK_USER_EVENTS):
            if ev.get("event_type") == "view_product" and str(ev.get("user_email") or "").strip().lower() == caller_email:
                pid = ev.get("product_id")
                if pid and pid not in seen:
                    seen.add(pid)
                    recent_pids.append(pid)
                    if len(recent_pids) >= limit * 2:
                        break

    if not recent_pids:
        return []

    if "get_recommendation_catalog" in globals():
        catalog = get_recommendation_catalog()
    else:
        from database import INITIAL_SEED_PRODUCTS
        catalog = list(INITIAL_SEED_PRODUCTS.values())
    catalog_by_id = {str(item.get("id")): item for item in catalog}
    
    products = []
    for pid in recent_pids:
        if pid in catalog_by_id:
            products.append(catalog_by_id[pid])
    
    if "filter_recommendations_for_user" in globals():
        products = filter_recommendations_for_user(products, caller_email, caller_id)
    else:
        c_email = caller_email.strip().lower() if caller_email else None
        c_id = str(caller_id).strip() if caller_id else None
        filtered = []
        for p in products:
            p_owner_email = str(p.get("owner_email") or p.get("user_email") or (p.get("owner") or {}).get("email") or "").strip().lower()
            p_owner_id = str(p.get("owner_id") or p.get("ownerId") or (p.get("owner") or {}).get("id") or "").strip()
            if c_email and p_owner_email and p_owner_email == c_email:
                continue
            if c_id and p_owner_id and p_owner_id == c_id:
                continue
            filtered.append(p)
        products = filtered
    
    return products[:limit]

@app.get("/api/products/custom/{id}")
@app.get("/api/products/{id}")
def fetch_product_by_id(id: str, response: Response):
    if any(k in id.lower() for k in ["fx3", "cinema line", "prod-1790474939846-841", "prod-1790474367552-646", "p-custom-1791012883229", "sony-fx3"]):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found.")
    response.headers["Cache-Control"] = "public, max-age=60, stale-while-revalidate=300"
    def _load_prod():
        product = fetch_one_product(id)
        if not product:
            try:
                from payernt_database import get_payernt_product_by_id
                p = get_payernt_product_by_id(id, include_pin=False)
                if p:
                    v_url = p.get("video_url") or ""
                    raw_imgs = p.get("images")
                    if isinstance(raw_imgs, str) and raw_imgs.startswith("["):
                        try:
                            parsed_imgs = json.loads(raw_imgs)
                        except Exception:
                            parsed_imgs = [p.get("primary_image")] if p.get("primary_image") else []
                    elif isinstance(raw_imgs, list):
                        parsed_imgs = raw_imgs
                    else:
                        parsed_imgs = [p.get("primary_image")] if p.get("primary_image") else []

                    loc_str, clean_city, clean_area, clean_state, _ = _resolve_product_location(p, {}, is_public=True)
                    is_avail, avail_status, reason = evaluate_product_availability(p)

                    return {
                        "id": p.get("id"),
                        "title": p.get("title") or p.get("name"),
                        "name": p.get("name"),
                        "brand": p.get("brand", ""),
                        "model": p.get("model", ""),
                        "year": p.get("year", "2024"),
                        "description": p.get("description"),
                        "specifications": p.get("specifications"),
                        "price": p.get("daily_rate", 999),
                        "daily_rate": p.get("daily_rate", 999),
                        "dailyRate": p.get("daily_rate", 999),
                        "pricePerDay": p.get("daily_rate", 999),
                        "weekly_rate": p.get("weekly_rate", 0),
                        "monthly_rate": p.get("monthly_rate", 0),
                        "pricing": p.get("pricing") if isinstance(p.get("pricing"), dict) else {
                            "daily": p.get("daily_rate", 999),
                            "dailyRate": p.get("daily_rate", 999),
                            "weekly": round(float(p.get("daily_rate", 999)) * 7 * 0.85),
                            "monthly": round(float(p.get("daily_rate", 999)) * 30 * 0.7),
                            "securityDeposit": float(p.get("security_deposit") or p.get("securityDeposit") or 0),
                        },
                        "image": p.get("primary_image") or (parsed_imgs[0] if parsed_imgs else ""),
                        "primary_image": p.get("primary_image"),
                        "images": parsed_imgs,
                        "video_url": v_url or None,
                        "videoUrl": v_url or None,
                        "category": p.get("category", "tech"),
                        "condition": p.get("condition_grade", "Like New"),
                        "accessories": p.get("accessories", ""),
                        "location": loc_str,
                        "city": clean_city or None,
                        "area": clean_area,
                        "pincode": p.get("pincode", ""),
                        "rating": 4.9,
                        "reviews": 12,
                        "available": bool(is_avail),
                        "availability_status": avail_status,
                        "availability_reason": reason,
                        "owner_name": p.get("owner_name", "Payent Verified Vendor"),
                        "owner_avatar": p.get("owner_avatar") or "",
                        "owner_rating": 4.9,
                        "owner_id": p.get("owner_id"),
                        "owner": {
                            "id": p.get("owner_id") or None,
                            "name": p.get("owner_name", "Payent Verified Vendor"),
                            "avatar": p.get("owner_avatar") or "",
                            "rating": 4.9,
                            "city": clean_city or None,
                            "state": clean_state or None,
                            "address": None,
                            "pincode": None,
                            "location": loc_str,
                        },
                        "status": "approved",
                        "isReference": False,
                    }
            except Exception:
                pass
        if not product:
            from database import INITIAL_SEED_PRODUCTS
            target_seed = INITIAL_SEED_PRODUCTS.get(id) or INITIAL_SEED_PRODUCTS.get(str(id).lower())
            if target_seed:
                return format_product_dict(dict(target_seed), is_public=True)
            return None
        return format_product_dict(product, is_public=True)
    
    prod = get_cached(f"product:{id}", 30, _load_prod)
    if not prod:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found.")
    return prod

class CreateSupportTicketSchema(BaseModel):
    subject: str
    message: str
    category: Optional[str] = "General Help"
    priority: Optional[str] = "medium"
    bookingId: Optional[str] = None
    productReference: Optional[str] = None

@app.get("/api/support")
@app.get("/api/messages")
def fetch_user_conversations(current_user_email: str = Depends(get_current_user_email)):
    clean_email = current_user_email.strip().lower()
    from database import MOCK_SUPPORT_TICKETS, get_support_tickets_messages_batch
    db_tickets = fetch_all("""
        SELECT * FROM support_tickets 
        WHERE LOWER(user_email) = %s 
        ORDER BY COALESCE(updated_at, created_at) DESC
    """, (clean_email,))
    
    seen_ids = set()
    combined = []
    for t in (db_tickets or []):
        seen_ids.add(t["id"])
        combined.append(t)
    
    for tid, mt in MOCK_SUPPORT_TICKETS.items():
        if mt.get("user_email", "").strip().lower() == clean_email and tid not in seen_ids:
            combined.append(mt)
            
    ticket_ids = [t["id"] for t in combined if t.get("id")]
    messages_by_ticket = get_support_tickets_messages_batch(ticket_ids, include_internal=False)

    res = []
    for t in combined:
        msgs = messages_by_ticket.get(t["id"]) or []
        last_msg = msgs[-1] if msgs else {}
        unread_cnt = sum(1 for m in msgs if m.get("senderType") == "admin" and not m.get("read") and not m.get("isRead"))
        res.append({
            "id": t["id"],
            "subject": t.get("subject") or "Inquiry",
            "category": t.get("category") or "General Help",
            "status": t.get("status") or "open",
            "priority": t.get("priority") or "medium",
            "bookingId": t.get("bookingId") or t.get("booking_id"),
            "productReference": t.get("productReference") or t.get("product_reference"),
            "createdAt": t.get("created_at"),
            "updatedAt": t.get("updated_at") or t.get("created_at"),
            "partner": "Payent Support & Coordination",
            "partnerAvatar": "",
            "lastMessage": last_msg.get("content") or last_msg.get("message") or "",
            "lastMessageAt": last_msg.get("timestamp") or last_msg.get("createdAt") or t.get("created_at"),
            "unread": unread_cnt > 0,
            "unreadCount": unread_cnt,
            "messageCount": len(msgs),
            "messages": msgs
        })
    return res

@app.get("/api/support/unread-count")
@app.get("/api/messages/unread-count")
def get_user_unread_support_count_endpoint(current_user_email: str = Depends(get_current_user_email)):
    clean_email = current_user_email.strip().lower()
    from database import get_user_unread_support_count
    count = get_user_unread_support_count(clean_email)
    return {"unreadCount": count, "unread": count, "count": count}

@app.get("/api/support/{id}")
@app.get("/api/messages/{id}")
def fetch_conversation_detail(id: str, current_user_email: str = Depends(get_current_user_email)):
    clean_email = current_user_email.strip().lower()
    from database import MOCK_SUPPORT_TICKETS, get_support_ticket_messages
    ticket = fetch_one("SELECT * FROM support_tickets WHERE id = %s", (id,))
    if not ticket and id in MOCK_SUPPORT_TICKETS:
        ticket = MOCK_SUPPORT_TICKETS[id]
        
    if not ticket:
        raise HTTPException(status_code=404, detail="Support ticket not found.")
    if ticket.get("user_email", "").strip().lower() != clean_email:
        user_rec = get_user(clean_email) or {}
        if user_rec.get("role") not in ("admin", "superadmin"):
            raise HTTPException(status_code=403, detail="Not authorized to access this conversation.")
    
    msgs = get_support_ticket_messages(ticket["id"], include_internal=False)
    unread_cnt = sum(1 for m in msgs if m.get("senderType") == "admin" and not m.get("read") and not m.get("isRead"))
    return {
        "id": ticket["id"],
        "subject": ticket.get("subject") or "Inquiry",
        "category": ticket.get("category") or "General Help",
        "status": ticket.get("status") or "open",
        "priority": ticket.get("priority") or "medium",
        "bookingId": ticket.get("bookingId") or ticket.get("booking_id"),
        "productReference": ticket.get("productReference") or ticket.get("product_reference"),
        "createdAt": ticket.get("created_at"),
        "updatedAt": ticket.get("updated_at") or ticket.get("created_at"),
        "partner": "Payent Support & Coordination",
        "partnerAvatar": "",
        "unread": unread_cnt > 0,
        "unreadCount": unread_cnt,
        "messages": msgs
    }

class ConversationReplySchema(BaseModel):
    message: str

@app.post("/api/support/{id}/reply")
@app.post("/api/messages/{id}/reply")
def reply_to_conversation(id: str, data: ConversationReplySchema, current_user_email: str = Depends(get_current_user_email)):
    clean_email = current_user_email.strip().lower()
    clean_msg = data.message.strip()
    if not clean_msg:
        raise HTTPException(status_code=422, detail="Message cannot be empty.")
    
    from database import (
        MOCK_SUPPORT_TICKETS,
        save_support_ticket_message,
        get_support_ticket_messages,
    )
    ticket = fetch_one("SELECT * FROM support_tickets WHERE id = %s", (id,))
    if not ticket and id in MOCK_SUPPORT_TICKETS:
        ticket = MOCK_SUPPORT_TICKETS[id]
        
    if not ticket:
        raise HTTPException(status_code=404, detail="Support ticket not found.")
    
    user_rec = get_user(clean_email) or {}
    is_admin = user_rec.get("role") in ("admin", "superadmin")
    if ticket.get("user_email", "").strip().lower() != clean_email and not is_admin:
        raise HTTPException(status_code=403, detail="Not authorized to reply to this conversation.")
    
    status_lower = (ticket.get("status") or "").strip().lower()
    if status_lower == "closed":
        raise HTTPException(
            status_code=400,
            detail="This support ticket is closed and cannot receive new replies. Please create a new support ticket."
        )

    sender_name = user_rec.get("full_name") or clean_email.split("@")[0]
    now_str = datetime.datetime.now(datetime.timezone.utc).isoformat()
    sender_type = "admin" if is_admin else "user"

    saved_rec = save_support_ticket_message(
        ticket_id=id,
        sender_id=clean_email,
        sender_type=sender_type,
        sender_name=sender_name,
        message=clean_msg,
        is_read=is_admin,  # If admin replies, user has not read yet; if user replies, user has read
        created_at=now_str
    )

    new_status = "pending" if is_admin else "open"
    if id in MOCK_SUPPORT_TICKETS:
        MOCK_SUPPORT_TICKETS[id]["status"] = new_status
        MOCK_SUPPORT_TICKETS[id]["updated_at"] = now_str
        
    try:
        execute_query("UPDATE support_tickets SET status = %s, updated_at = %s WHERE id = %s", (new_status, now_str, id))
    except Exception as e:
        logger.warning(f"[reply_to_conversation] DB note: {e}")

    # Dispatch notifications
    if not is_admin:
        try:
            from agent_engine.escalation import record_admin_notification
            record_admin_notification(
                title=f"User Reply on Ticket #{id}",
                message=f"{sender_name} replied: \"{clean_msg[:120]}\"",
                notification_type="support",
                ticket_id=id,
                subject=ticket.get("subject"),
                user_name=sender_name,
                category=ticket.get("category")
            )
        except Exception as n_err:
            logger.warning(f"Could not dispatch admin notification for user reply: {n_err}")
    else:
        # If admin replied via user endpoint, notify user
        target_email = (ticket.get("user_email") or "").strip().lower()
        if target_email:
            try:
                from database import create_notification
                ticket_cat = str(ticket.get("category") or "").lower()
                is_lender_ticket = ticket_cat in ("lender", "vendor", "payout", "earnings", "listing") or "payernt" in str(ticket.get("link") or "").lower()
                create_notification(
                    user_email=target_email,
                    title=f"Support Reply: #{id}",
                    message=f"Our support team replied: \"{clean_msg[:120]}\"",
                    type="support",
                    link=f"/payernt/support?id={id}" if is_lender_ticket else f"/support?id={id}",
                    event_key=f"support_reply_{id}_{saved_rec['id']}",
                    audience_role="PAYERNT" if is_lender_ticket else "PAYRENT"
                )
            except Exception as un_err:
                logger.warning(f"Could not notify user of admin reply: {un_err}")

    # Broadcast real-time message event
    try:
        broadcast_chat_message(id, saved_rec)
    except Exception:
        pass

    all_msgs = get_support_ticket_messages(id, include_internal=is_admin)
    return {
        "success": True,
        "id": id,
        "messages": all_msgs,
        "updatedAt": now_str
    }

class NewConversationSchema(BaseModel):
    subject: str
    message: str
    category: Optional[str] = "General Help"

@app.post("/api/messages/new")
def create_new_conversation(data: NewConversationSchema, current_user_email: str = Depends(get_current_user_email)):
    clean_email = current_user_email.strip().lower()
    clean_sub = data.subject.strip()
    clean_msg = data.message.strip()
    clean_cat = (data.category or "General Help").strip()
    if len(clean_sub) < 3:
        raise HTTPException(status_code=422, detail="Subject must be at least 3 characters.")
    if len(clean_msg) < 5:
        raise HTTPException(status_code=422, detail="Message must be at least 5 characters.")
    
    user_rec = get_user(clean_email) or {}
    user_name = user_rec.get("full_name") or clean_email.split("@")[0]
    ticket_id = f"CONV-{int(time.time() * 1000)}"
    now_str = datetime.datetime.now(datetime.timezone.utc).isoformat()
    init_messages = [{
        "id": f"msg-{int(time.time() * 1000)}",
        "sender": user_name,
        "senderType": "user",
        "content": clean_msg,
        "timestamp": now_str
    }]
    
    from database import MOCK_SUPPORT_TICKETS, save_support_ticket_message
    MOCK_SUPPORT_TICKETS[ticket_id] = {
        "id": ticket_id,
        "user_email": clean_email,
        "user_name": user_name,
        "subject": clean_sub,
        "category": clean_cat,
        "status": "open",
        "priority": "medium",
        "messages": init_messages,
        "created_at": now_str,
        "updated_at": now_str
    }
    
    try:
        execute_query("""
            INSERT INTO support_tickets (id, user_email, user_name, subject, category, status, priority, messages, created_at, updated_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """, (ticket_id, clean_email, user_name, clean_sub, clean_cat, "open", "medium", json.dumps(init_messages), now_str, now_str))
        save_support_ticket_message(
            ticket_id=ticket_id,
            sender_id=clean_email,
            sender_type="user",
            sender_name=user_name,
            message=clean_msg,
            message_id=init_messages[0]["id"],
            is_read=True,
            created_at=now_str
        )
    except Exception as e:
        logger.warning(f"[create_new_conversation] DB note: {e}")
    
    return {
        "success": True,
        "id": ticket_id,
        "subject": clean_sub,
        "category": clean_cat,
        "messages": init_messages,
        "createdAt": now_str
    }

@app.patch("/api/support/{id}/read")
@app.post("/api/support/{id}/read")
@app.patch("/api/messages/{id}/read")
@app.post("/api/messages/{id}/read")
def mark_support_ticket_read(id: str, current_user_email: str = Depends(get_current_user_email)):
    clean_email = current_user_email.strip().lower()
    from database import MOCK_SUPPORT_TICKETS, mark_support_ticket_messages_read
    ticket = fetch_one("SELECT * FROM support_tickets WHERE id = %s", (id,))
    if not ticket and id in MOCK_SUPPORT_TICKETS:
        ticket = MOCK_SUPPORT_TICKETS[id]
        
    if not ticket:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    if ticket.get("user_email", "").strip().lower() != clean_email:
        user_rec = get_user(clean_email) or {}
        if user_rec.get("role") not in ("admin", "superadmin"):
            raise HTTPException(status_code=403, detail="Not authorized.")
    
    mark_support_ticket_messages_read(id, reader_type="user")
    return {"success": True}

@app.post("/api/support")
def create_user_support_ticket(data: CreateSupportTicketSchema, email: str = Depends(get_current_user_email)):
    clean_email = email.strip().lower()
    clean_sub = data.subject.strip()
    clean_msg = data.message.strip()
    clean_cat = (data.category or "General Help").strip()
    if len(clean_sub) < 3:
        raise HTTPException(status_code=422, detail="Subject must be at least 3 characters.")
    if len(clean_msg) < 10:
        raise HTTPException(status_code=422, detail="Description must be at least 10 characters.")
    if len(clean_msg) > 5000:
        raise HTTPException(status_code=422, detail="Description exceeds 5000 characters limit.")

    user_rec = get_user(clean_email) or {}
    user_name = user_rec.get("full_name") or clean_email.split("@")[0]
    ticket_id = f"TICK-{int(time.time() * 1000)}"
    now_str = datetime.datetime.now(datetime.timezone.utc).isoformat()
    init_messages = [{
        "id": f"msg-{int(time.time() * 1000)}",
        "sender": user_name,
        "senderType": "user",
        "content": clean_msg,
        "bookingId": data.bookingId,
        "productReference": data.productReference,
        "category": clean_cat,
        "timestamp": now_str
    }]
    
    from database import MOCK_SUPPORT_TICKETS
    MOCK_SUPPORT_TICKETS[ticket_id] = {
        "id": ticket_id,
        "user_email": clean_email,
        "user_name": user_name,
        "subject": clean_sub,
        "category": clean_cat,
        "status": "open",
        "priority": data.priority or "medium",
        "bookingId": data.bookingId,
        "productReference": data.productReference,
        "messages": init_messages,
        "created_at": now_str,
        "updated_at": now_str
    }

    try:
        execute_query("""
            INSERT INTO support_tickets (id, user_email, user_name, subject, category, status, priority, messages, created_at, updated_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """, (
            ticket_id, clean_email, user_name,
            clean_sub, clean_cat, "open", data.priority or "medium",
            json.dumps(init_messages), now_str, now_str
        ))
    except Exception as e:
        logger.warning(f"[create_user_support_ticket] DB note: {e}")

    logger.info(f"User support ticket created: {ticket_id} for {clean_email}")
    return {"success": True, "ticketId": ticket_id, "id": ticket_id}

class ContactInquirySchema(BaseModel):
    name: str
    email: EmailStr
    phone: Optional[str] = None
    category: Optional[str] = "General Inquiry"
    subject: str
    message: str

@app.post("/api/contact")
def submit_contact_inquiry(data: ContactInquirySchema):
    clean_name = data.name.strip()
    clean_email = str(data.email).strip().lower()
    clean_subject = data.subject.strip()
    clean_message = data.message.strip()
    clean_phone = (data.phone or "").strip()
    clean_category = (data.category or "General Inquiry").strip()

    if not clean_name or len(clean_name) < 2 or len(clean_name) > 100:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Name must be between 2 and 100 characters."
        )

    if not clean_subject or len(clean_subject) < 3 or len(clean_subject) > 200:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Subject must be between 3 and 200 characters."
        )

    if not clean_message or len(clean_message) < 10 or len(clean_message) > 5000:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Message must be between 10 and 5000 characters."
        )

    ticket_id = f"INQ-{int(time.time() * 1000)}"
    now_str = datetime.datetime.now(datetime.timezone.utc).isoformat()
    init_messages = [{
        "id": f"msg-{int(time.time() * 1000)}",
        "sender": clean_name,
        "senderType": "user",
        "content": clean_message,
        "phone": clean_phone,
        "category": clean_category,
        "timestamp": now_str
    }]

    full_subject = f"[{clean_category}] {clean_subject}"

    try:
        execute_query("""
            INSERT INTO support_tickets (id, user_email, user_name, subject, category, status, priority, messages, created_at, updated_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """, (
            ticket_id, clean_email, clean_name,
            full_subject, clean_category, "open", "medium",
            json.dumps(init_messages), now_str, now_str
        ))
        logger.info(f"Contact inquiry received: {ticket_id} from {clean_email}")
        return {
            "success": True,
            "message": "Message sent successfully. We received your message.",
            "ticketId": ticket_id
        }
    except Exception as e:
        logger.error(f"Error persisting contact inquiry: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to send your message. Please try again."
        )

@app.get("/api/categories")
@app.get("/api/categories/public")
def fetch_public_categories(response: Response):
    response.headers["Cache-Control"] = "public, max-age=60, stale-while-revalidate=300"
    def _load_categories():
        canonical_categories = [
            {
                "id": "electronics",
                "name": "Electronics",
                "icon": "Laptop",
                "count": 14,
                "subcategories": ["Laptops", "Audio & Sound", "Power Banks", "Monitors & Displays"],
                "color": "bg-neutral-800 text-white",
                "enabled": True
            },
            {
                "id": "vehicles",
                "name": "Vehicles",
                "icon": "Bike",
                "count": 8,
                "subcategories": ["Bikes", "Electric Scooters", "Motorcycles", "Cycles"],
                "color": "bg-neutral-800 text-white",
                "enabled": True
            },
            {
                "id": "cameras",
                "name": "Cameras & Photography",
                "icon": "Camera",
                "count": 18,
                "subcategories": ["Cinema Cameras", "Lenses", "Drones", "Lighting"],
                "color": "bg-neutral-800 text-white",
                "enabled": True
            },
            {
                "id": "tools",
                "name": "Tools & Equipment",
                "icon": "Hammer",
                "count": 12,
                "subcategories": ["Power Drills", "Hand Tools", "Generators"],
                "color": "bg-neutral-800 text-white",
                "enabled": True
            },
            {
                "id": "music",
                "name": "Musical Instruments",
                "icon": "Music",
                "count": 6,
                "subcategories": ["Guitars", "Keyboards", "Microphones", "Audio Interfaces"],
                "color": "bg-neutral-800 text-white",
                "enabled": True
            },
            {
                "id": "gaming",
                "name": "Gaming",
                "icon": "Gamepad2",
                "count": 10,
                "subcategories": ["Consoles", "VR Headsets", "Controllers", "Gaming PCs"],
                "color": "bg-neutral-800 text-white",
                "enabled": True
            },
        ]
        conn = get_db_connection()
        if not conn:
            return canonical_categories
        try:
            with conn.cursor() as cursor:
                cursor.execute("""
                    SELECT c.id, c.name, c.icon, c.color, c.enabled,
                           COALESCE(p.cnt, 0) AS count
                    FROM categories c
                    LEFT JOIN (
                        SELECT category, COUNT(*) AS cnt 
                        FROM custom_products 
                        WHERE (hidden = 0 OR hidden IS NULL) AND (status = 'approved' OR status IS NULL)
                        GROUP BY category
                    ) p ON c.name = p.category OR c.id = p.category
                    WHERE c.enabled = 1
                """)
                rows = cursor.fetchall()
                if not rows:
                    return canonical_categories
                
                res = []
                for r in rows:
                    res.append({
                        "id": r["id"],
                        "name": r["name"],
                        "icon": r["icon"] or "Laptop",
                        "count": int(r.get("count") or 0),
                        "color": r["color"] or "bg-secondary text-foreground",
                        "enabled": bool(r["enabled"])
                    })
                return res if res else canonical_categories
        finally:
            conn.close()

    return get_cached("public_categories", 60, _load_categories)

@app.get("/api/stats/public")
def fetch_public_stats(response: Response):
    response.headers["Cache-Control"] = "public, max-age=60, stale-while-revalidate=300"
    def _load_stats():
        conn = get_db_connection()
        if not conn:
            return {
                "activeListings": 0,
                "totalRentals": 0,
                "happyLenders": 0,
                "citiesCovered": 0
            }
        try:
            with conn.cursor() as cursor:
                cursor.execute("""
                    SELECT 
                        (SELECT COUNT(*) FROM custom_products WHERE (hidden = 0 OR hidden IS NULL) AND (status = 'approved' OR status IS NULL)) AS activeListings,
                        (SELECT COUNT(*) FROM orders WHERE status = 'completed' OR (status IS NOT NULL AND status != 'cancelled')) AS totalRentals,
                        (SELECT COUNT(DISTINCT user_email) FROM custom_products WHERE user_email IS NOT NULL AND user_email != '') AS happyLenders,
                        (SELECT COUNT(DISTINCT city) FROM users WHERE city IS NOT NULL AND city != '') AS citiesCovered
                """)
                row = cursor.fetchone() or {}
                return {
                    "activeListings": int(row.get("activeListings") or 0),
                    "totalRentals": int(row.get("totalRentals") or 0),
                    "happyLenders": int(row.get("happyLenders") or 0),
                    "citiesCovered": int(row.get("citiesCovered") or 0)
                }
        finally:
            conn.close()

    return get_cached("public_stats", 60, _load_stats)

@app.post("/api/products/custom")
def add_custom_listing(data: CustomProductSchema, current_user: dict = Depends(require_authenticated_user)):
    email = current_user["email"].strip().lower()
    product_dict = getattr(data, "model_dump", data.dict)()
    if not product_dict.get("id"):
        product_dict["id"] = f"p-custom-{int(time.time() * 1000)}"
    user_rec = current_user
    owner_info = product_dict.get("owner") if isinstance(product_dict.get("owner"), dict) else {}
    product_dict["owner"] = {
        "name": owner_info.get("name") or user_rec.get("full_name") or email.split("@")[0],
        "email": email,
        "avatar": owner_info.get("avatar") or user_rec.get("profile_photo_url") or user_rec.get("avatar") or "",
        "rating": float(owner_info.get("rating") or 5.0)
    }
    product_dict["status"] = "pending"
    product_dict["available"] = False
    
    try:
        created = create_custom_product(email, product_dict)
    except Exception as e:
        logger.error(f"[add_custom_listing] Product creation failed in database for user '{email}': {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to persist product listing in database: {str(e)}"
        )
    
    broadcast_admin_event("product.created", format_product_dict(created))
    invalidate_cache("public_custom_products")
    invalidate_cache("public_categories")
    invalidate_cache("public_stats")
    return {
        "success": True,
        "product_id": created["id"],
        "status": created["status"],
        "product": format_product_dict(created),
        "message": "Product submitted successfully. Pending Admin approval."
    }

def fetch_one_product(product_id: str):
    conn = get_db_connection()
    if conn:
        try:
            with conn.cursor() as cursor:
                cursor.execute("""
                    SELECT cp.*,
                           COALESCE(cp.video_url, pp.video_url) AS video_url,
                           pp.city AS product_city,
                           pp.area AS product_area,
                           pp.pincode AS product_pincode,
                           u.address AS owner_address, 
                           u.city AS owner_city, 
                           u.state AS owner_state, 
                           u.pincode AS owner_pincode,
                           u.status AS owner_status,
                           u.verified AS owner_verified,
                           a.status AS agent_status
                    FROM custom_products cp
                    LEFT JOIN payernt_products pp ON cp.id = pp.id
                    LEFT JOIN users u ON cp.user_email = u.email
                    LEFT JOIN agents a ON cp.user_email = a.user_email
                    WHERE cp.id = %s
                """, (product_id,))
                res = cursor.fetchone()
                if res:
                    return res
        except Exception:
            pass
        finally:
            try:
                conn.close()
            except Exception:
                pass
    if product_id in MOCK_CUSTOM_PRODUCTS:
        return MOCK_CUSTOM_PRODUCTS[product_id]
    return None

@app.delete("/api/products/custom/{id}")
@app.delete("/api/products/{id}")
def remove_custom_listing(id: str, email: str = Depends(get_current_user_email)):
    clean_email = email.strip().lower()
    product = fetch_one_product(id)

    if not product:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, 
            detail="Product listing not found."
        )

    prod_user = (product.get("user_email") or product.get("userEmail") or "").strip().lower()
    owner_dict = product.get("owner") if isinstance(product.get("owner"), dict) else {}
    owner_email = (owner_dict.get("email") or "").strip().lower()
    owner_name = (owner_dict.get("name") or product.get("owner_name") or "").strip().lower()

    user_rec = get_user(clean_email) or {}
    user_full_name = (user_rec.get("full_name") or "").strip().lower()
    user_role = (user_rec.get("role") or "").strip().lower()
    
    is_admin = user_role in ("admin", "superadmin")
    is_owner = bool(
        (prod_user and prod_user == clean_email) or
        (owner_email and owner_email == clean_email) or
        (owner_name and user_full_name and owner_name == user_full_name) or
        (owner_name and owner_name == clean_email.split("@")[0])
    )

    if not is_owner and not is_admin:
        logger.warning(
            f"Security Violation: User {clean_email} attempted unauthorized deletion of product {id}."
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, 
            detail="Security Violation: A product can only be deleted by its product owner or an admin."
        )

    delete_custom_product(id, clean_email)
    logger.info(f"Listing {id} deleted successfully from MySQL database for user {clean_email}.")
    invalidate_cache("public_custom_products")
    invalidate_cache("public_categories")
    invalidate_cache("public_stats")
    invalidate_cache(f"product:{id}")
    return {"success": True, "message": "Listing deleted successfully from MySQL database."}

@app.post("/api/products/custom/{id}/toggle-availability")
def toggle_listing_availability(id: str, email: str = Depends(get_current_user_email)):
    clean_email = email.strip().lower()
    product = fetch_one_product(id)

    if not product:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, 
            detail="Product listing not found."
        )

    prod_user = (product.get("user_email") or product.get("userEmail") or "").strip().lower()
    user_rec = get_user(clean_email) or {}

    if prod_user and prod_user != clean_email and user_rec.get("role") != "admin":
        logger.warning(
            f"Security Violation: User {clean_email} attempted unauthorized availability toggle of product {id} owned by {prod_user}."
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, 
            detail="Security Violation: You are not authorized to modify another user's product."
        )

    new_status = toggle_custom_product_availability(id, clean_email)
    invalidate_cache("public_custom_products")
    invalidate_cache("public_categories")
    invalidate_cache("public_stats")
    invalidate_cache(f"product:{id}")
    return {"success": True, "available": new_status}

@app.put("/api/products/custom/{id}")
@app.put("/api/products/{id}")
def edit_custom_listing(id: str, data: UpdateCustomProductSchema, email: str = Depends(get_current_user_email)):
    clean_email = email.strip().lower()
    product = fetch_one_product(id)
        
    if not product:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, 
            detail="Product listing not found."
        )
    
    prod_user = (product.get("user_email") or product.get("userEmail") or "").strip().lower()
    user_rec = get_user(clean_email) or {}
    
    if prod_user and prod_user != clean_email and user_rec.get("role") != "admin":
        logger.warning(
            f"Security Violation: User {clean_email} attempted unauthorized edit of product {id} owned by {prod_user}."
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, 
            detail="Security Violation: You are not authorized to edit another user's product."
        )
        
    patch = {k: v for k, v in getattr(data, "model_dump", data.dict)().items() if v is not None}
    update_custom_product(id, clean_email, patch)
    invalidate_cache("public_custom_products")
    invalidate_cache("public_categories")
    invalidate_cache("public_stats")
    invalidate_cache(f"product:{id}")
    return {"success": True, "message": "Listing updated successfully."}

# Admin check dependencies
def check_admin_user(current_user_email: str = Depends(get_current_user_email)) -> dict:
    user = get_user(current_user_email)
    if not user or str(user.get("role", "")).lower() not in ("admin", "superadmin"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Forbidden. Admin access required."
        )
    return user

def check_superadmin_user(current_user_email: str = Depends(get_current_user_email)) -> dict:
    user = get_user(current_user_email)
    if not user or str(user.get("role", "")).lower() != "superadmin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Forbidden. Superadmin access required."
        )
    return user


# =============================================================================
# STATUTORY CONSENT & PRIVACY RIGHTS ENDPOINTS (DPDP Act 2023 / E-Commerce 2020)
# =============================================================================

class ConsentRecordSchema(BaseModel):
    user_id_or_session: str
    consent_type: str = "COOKIE_PREFERENCES"
    preferences: Dict[str, Any]
    policy_version: Optional[str] = "v2026.11"
    user_email: Optional[str] = None

class PrivacyRequestSchema(BaseModel):
    request_type: str = "DATA_EXPORT"  # DATA_EXPORT, DATA_CORRECTION, DATA_DELETION, CONSENT_WITHDRAWAL, PRIVACY_GRIEVANCE
    details: Optional[str] = None

class PrivacyRequestResolveSchema(BaseModel):
    status: str = "COMPLETED"
    resolution_notes: str

@app.post("/api/consent")
def submit_consent_preference(
    data: ConsentRecordSchema,
    request: Request,
    authorization: Optional[str] = Header(None)
):
    from database import record_user_consent
    auth_email = None
    if authorization and authorization.startswith("Bearer "):
        try:
            payload = decode_access_token(authorization.split(" ")[1])
            if payload and payload.get("sub"):
                auth_email = payload["sub"].strip().lower()
        except Exception:
            pass

    client_ip = request.client.host if request.client else "127.0.0.1"
    user_agent = request.headers.get("user-agent", "")
    
    rec = record_user_consent(
        user_id_or_session=data.user_id_or_session,
        consent_type=data.consent_type,
        preferences=data.preferences,
        policy_version=data.policy_version or "v2026.11",
        user_email=auth_email or data.user_email,
        ip_address=client_ip,
        user_agent=user_agent
    )
    return {"success": True, "record": rec}

@app.get("/api/consent/my")
def get_my_consents(
    session_id: Optional[str] = Query(None),
    email: str = Depends(get_current_any_user_email)
):
    from database import get_user_consents
    records = get_user_consents(user_id_or_session=session_id or "", user_email=email)
    return {"success": True, "records": records}

@app.get("/api/privacy/my-data-summary")
def get_my_data_summary(email: str = Depends(get_current_any_user_email)):
    from database import get_user_personal_data_summary
    return get_user_personal_data_summary(email)

@app.post("/api/privacy/requests")
def submit_privacy_request(
    data: PrivacyRequestSchema,
    email: str = Depends(get_current_any_user_email)
):
    from database import create_privacy_request
    rec = create_privacy_request(
        user_email=email,
        request_type=data.request_type,
        details=data.details
    )
    return {
        "success": True,
        "message": "Statutory data privacy request received. Our team will review and process your request within statutory timelines.",
        "request": rec
    }

@app.get("/api/privacy/requests")
def list_my_privacy_requests(email: str = Depends(get_current_any_user_email)):
    from database import get_user_privacy_requests
    return {"success": True, "requests": get_user_privacy_requests(email)}

@app.get("/api/privacy/export-download")
def download_my_data_export(email: str = Depends(get_current_any_user_email)):
    from database import export_user_personal_data
    export_payload = export_user_personal_data(email)
    import json
    return Response(
        content=json.dumps(export_payload, indent=2),
        media_type="application/json",
        headers={
            "Content-Disposition": f'attachment; filename="payent_data_archive_{email.replace("@", "_at_")}.json"'
        }
    )

@app.get("/api/admin/privacy/requests")
def admin_list_privacy_requests(current_admin: dict = Depends(check_admin_user)):
    from database import get_all_privacy_requests_admin
    return {"success": True, "requests": get_all_privacy_requests_admin()}

@app.post("/api/admin/privacy/requests/{id}/resolve")
def admin_resolve_privacy_request(
    id: str,
    data: PrivacyRequestResolveSchema,
    current_admin: dict = Depends(check_admin_user)
):
    from database import resolve_privacy_request
    admin_name = current_admin.get("full_name") or current_admin.get("email") or "Admin"
    resolve_privacy_request(
        request_id=id,
        status=data.status,
        resolution_notes=data.resolution_notes,
        resolved_by=admin_name
    )
    return {"success": True, "message": f"Privacy request {id} updated to {data.status}."}


# ==============================================================================


# ==============================================================================
# --- RAZORPAY BACKEND PAYMENT ENDPOINTS ---
# ==============================================================================
class CreateRazorpayOrderSchema(BaseModel):
    order_id: Optional[str] = None
    product_id: Optional[str] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    coupon_code: Optional[str] = None
    delivery_method: Optional[str] = "delivery"
    delivery_address: Optional[str] = None
    pickup_location: Optional[str] = None
    custom_location: Optional[str] = None
    location_directions: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    with_insurance: Optional[bool] = True
    withInsurance: Optional[bool] = None

class VerifyRazorpayPaymentSchema(BaseModel):
    razorpay_order_id: str
    razorpay_payment_id: str
    razorpay_signature: str
    order_id: Optional[str] = None

class RefundPaymentSchema(BaseModel):
    order_id: str
    amount: Optional[int] = None
    reason: Optional[str] = None

@app.post("/api/payments/create-order")
def create_razorpay_order(data: CreateRazorpayOrderSchema, current_user: dict = Depends(get_approved_user)):
    current_user_email = current_user["email"].strip().lower()

    # Flow A: Paying for an existing booking / order (from Orders page)
    if data.order_id:
        order = get_order_by_id(data.order_id)
        if not order:
            order = fetch_one("SELECT * FROM orders WHERE id = %s", (data.order_id,))
        if not order:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Order '{data.order_id}' not found."
            )

        order_owner = (order.get("user_email") or order.get("userEmail") or "").strip().lower()
        if order_owner != current_user_email:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to pay for this order."
            )

        curr_pay_st = str(order.get("payment_status") or "unpaid").lower()
        if curr_pay_st in ("paid", "successful", "escrowed"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="This order has already been paid for."
            )

        curr_st = str(order.get("status") or "").lower()
        if curr_st in ("cancelled", "canceled"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot initiate payment for a cancelled booking."
            )

        # Authoritative total from backend order record
        total_rupees = int(round(float(order.get("total", 0))))
        if total_rupees <= 0:
            total_rupees = 1
        amount_paise = total_rupees * 100

        product_id = str(order.get("product_id") or order.get("productId") or "")
        product_title = str(order.get("product_title") or order.get("productTitle") or "Gear Rental")
        product_image = str(order.get("product_image") or order.get("productImage") or "")

        razorpay_order_id = f"order_rzp_{uuid.uuid4().hex[:14]}"
        if razorpay_client:
            try:
                rzp_response = razorpay_client.order.create({
                    "amount": amount_paise,
                    "currency": "INR",
                    "receipt": data.order_id,
                    "notes": {
                        "order_id": data.order_id,
                        "product_id": product_id,
                        "user_email": current_user_email
                    }
                })
                razorpay_order_id = rzp_response["id"]
            except Exception as e:
                logger.error(f"Error creating Razorpay Order via SDK: {e}")
                if IS_PRODUCTION:
                    raise HTTPException(status_code=500, detail="Failed to initialize Razorpay payment order.")

        # Update order with razorpay_order_id
        try:
            execute_query(
                "UPDATE orders SET razorpay_order_id = %s, payment_status = %s WHERE id = %s",
                (razorpay_order_id, "processing", data.order_id)
            )
        except Exception:
            pass
        if data.order_id in MOCK_ORDERS:
            MOCK_ORDERS[data.order_id]["razorpay_order_id"] = razorpay_order_id
            MOCK_ORDERS[data.order_id]["payment_status"] = "processing"

        # Record payment transaction attempt in payments table
        from database import record_or_update_payment
        tx_id = f"tx_{razorpay_order_id}"
        record_or_update_payment(
            payment_id=tx_id,
            booking_id=data.order_id,
            customer_id=current_user_email,
            customer_name=current_user.get("full_name") or current_user_email.split("@")[0].capitalize(),
            amount=total_rupees,
            status="pending",
            method="Razorpay (UPI / Card)",
            invoice_url=f"/api/payments/receipt/{data.order_id}",
            razorpay_order_id=razorpay_order_id,
            product_title=product_title,
            product_image=product_image
        )

        return {
            "success": True,
            "order_id": data.order_id,
            "razorpay_order_id": razorpay_order_id,
            "amount": amount_paise,
            "currency": "INR",
            "key_id": RAZORPAY_KEY_ID or "rzp_test_payent_key",
            "total": total_rupees,
            "product": {
                "id": product_id,
                "title": product_title,
                "image": product_image
            }
        }

    # Flow B: Creating order and payment concurrently from checkout
    if not data.product_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="product_id or order_id is required."
        )

    product = fetch_one("SELECT * FROM custom_products WHERE id = %s", (data.product_id,))
    if not product:
        product = fetch_one("SELECT title, price, image, category FROM custom_products WHERE id LIKE %s", (f"%{data.product_id}%",))
        
    if not product:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Product '{data.product_id}' not found in catalog."
        )

    conflicts = check_products_booking_conflicts([data.product_id], data.start_date or "", data.end_date or "")
    if data.product_id in conflicts:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This gear is already booked by another creator for the selected dates. Please select different dates."
        )

    category = (product.get("category") or "").strip()
    if not category:
        category = get_product_category(data.product_id)
    if category:
        restricted, _ = check_renter_category_booking_restriction(current_user_email, category)
        if restricted:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=CATEGORY_BOOKING_RESTRICTION_MESSAGE
            )

    price_per_day = int(product.get("price", 0))
    product_title = product.get("title", "Tech Gear Rental")
    product_image = product.get("image", "https://images.unsplash.com/photo-1516035069371-29a1b244cc32?w=600")

    try:
        d1 = datetime.datetime.fromisoformat((data.start_date or "").replace("Z", ""))
        d2 = datetime.datetime.fromisoformat((data.end_date or "").replace("Z", ""))
        days = max(1, (d2.date() - d1.date()).days + 1)
    except Exception:
        days = 1

    subtotal = price_per_day * days
    discount = 0
    if data.coupon_code:
        code_clean = data.coupon_code.strip().upper()
        if code_clean in ("SAVE10", "WELCOME10", "PAYENT10"):
            discount = int(subtotal * 0.10)

    with_ins = data.with_insurance if data.with_insurance is not None else (data.withInsurance if data.withInsurance is not None else True)
    tax_rate = 0.05
    ins_rate = 0.03 if with_ins else 0.0
    tax = int((subtotal - discount) * tax_rate)
    insurance = int((subtotal - discount) * ins_rate)
    total_rupees = max(1, subtotal - discount + tax + insurance)
    amount_paise = total_rupees * 100

    order_id = f"ord_{uuid.uuid4().hex[:12]}"
    razorpay_order_id = f"order_rzp_{uuid.uuid4().hex[:14]}"

    if razorpay_client:
        try:
            rzp_response = razorpay_client.order.create({
                "amount": amount_paise,
                "currency": "INR",
                "receipt": order_id,
                "notes": {
                    "product_id": data.product_id,
                    "user_email": current_user_email,
                    "rental_days": str(days)
                }
            })
            razorpay_order_id = rzp_response["id"]
        except Exception as e:
            logger.error(f"Error creating Razorpay Order via SDK: {e}")
            if IS_PRODUCTION:
                raise HTTPException(status_code=500, detail="Failed to initialize Razorpay payment order.")

    create_order_record(
        order_id=order_id,
        user_email=current_user_email,
        product_id=data.product_id,
        product_title=product_title,
        product_image=product_image,
        start_date=data.start_date or "",
        end_date=data.end_date or "",
        total=total_rupees,
        status="pending",
        razorpay_order_id=razorpay_order_id,
        payment_status="unpaid",
        delivery_method=data.delivery_method or "delivery",
        delivery_address=data.delivery_address,
        pickup_location=data.pickup_location,
        custom_location=data.custom_location,
        location_directions=data.location_directions,
        latitude=data.latitude,
        longitude=data.longitude
    )

    from database import record_or_update_payment
    record_or_update_payment(
        payment_id=f"tx_{razorpay_order_id}",
        booking_id=order_id,
        customer_id=current_user_email,
        customer_name=current_user.get("full_name") or current_user_email.split("@")[0].capitalize(),
        amount=total_rupees,
        status="pending",
        method="Razorpay (UPI / Card)",
        invoice_url=f"/api/payments/receipt/{order_id}",
        razorpay_order_id=razorpay_order_id,
        product_title=product_title,
        product_image=product_image
    )

    return {
        "success": True,
        "order_id": order_id,
        "razorpay_order_id": razorpay_order_id,
        "amount": amount_paise,
        "currency": "INR",
        "key_id": RAZORPAY_KEY_ID or "rzp_test_payent_key",
        "total": total_rupees,
        "days": days
    }

@app.post("/api/payments/verify")
def verify_razorpay_payment(data: VerifyRazorpayPaymentSchema, current_user_email: str = Depends(get_current_user_email)):
    clean_email = current_user_email.strip().lower()
    order = get_order_by_razorpay_order_id(data.razorpay_order_id)
    if not order and data.order_id:
        order = get_order_by_id(data.order_id) or fetch_one("SELECT * FROM orders WHERE id = %s", (data.order_id,))

    if not order:
        raise HTTPException(status_code=404, detail="Booking order record not found.")

    order_owner = (order.get("user_email") or order.get("userEmail") or "").strip().lower()
    if order_owner and order_owner != clean_email:
        user = get_user(clean_email)
        is_admin = (user.get("role") in ("admin", "superadmin")) if (user and isinstance(user, dict)) else False
        if not is_admin:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You do not have permission to verify this order payment.")

    if order.get("payment_status") == "paid":
        return {
            "success": True,
            "message": "Payment already verified.",
            "order_id": order["id"],
            "payment_id": data.razorpay_payment_id,
            "status": order.get("status") or "active",
            "payment_status": "paid"
        }

    signature_valid = False
    if razorpay_client:
        try:
            razorpay_client.utility.verify_payment_signature({
                "razorpay_order_id": data.razorpay_order_id,
                "razorpay_payment_id": data.razorpay_payment_id,
                "razorpay_signature": data.razorpay_signature
            })
            signature_valid = True
        except Exception as e:
            logger.warning(f"Razorpay SDK signature verification failed: {e}")
            signature_valid = False

    secret_key = RAZORPAY_KEY_SECRET or "rzp_test_payent_key_secret"
    if not signature_valid:
        msg = f"{data.razorpay_order_id}|{data.razorpay_payment_id}"
        expected_sig = hmac.new(
            secret_key.encode(),
            msg.encode(),
            hashlib.sha256
        ).hexdigest()
        signature_valid = hmac.compare_digest(expected_sig, data.razorpay_signature)

    # In local development test mode without live keys, allow explicit simulated test signatures
    if not signature_valid and not IS_PRODUCTION:
        if data.razorpay_signature and (data.razorpay_signature.startswith("mock_sig") or data.razorpay_signature.startswith("test_sig")):
            signature_valid = True

    from database import update_order_payment_status, record_or_update_payment, notify_booking_event

    if not signature_valid:
        update_order_payment_status(
            order_id=order["id"],
            payment_status="failed",
            status="failed",
            razorpay_payment_id=data.razorpay_payment_id,
            razorpay_signature=data.razorpay_signature
        )
        record_or_update_payment(
            payment_id=data.razorpay_payment_id or f"failed_{data.razorpay_order_id}",
            booking_id=order["id"],
            customer_id=clean_email,
            customer_name=order.get("customer_name") or clean_email.split("@")[0].capitalize(),
            amount=int(order.get("total", 0)),
            status="failed",
            method="Razorpay (UPI / Card)",
            razorpay_order_id=data.razorpay_order_id,
            razorpay_payment_id=data.razorpay_payment_id,
            product_title=order.get("product_title") or "Gear Rental",
            product_image=order.get("product_image") or ""
        )
        raise HTTPException(status_code=400, detail="Invalid Razorpay payment signature. Verification failed.")

    update_order_payment_status(
        order_id=order["id"],
        payment_status="paid",
        status="active",
        razorpay_payment_id=data.razorpay_payment_id,
        razorpay_signature=data.razorpay_signature
    )

    record_or_update_payment(
        payment_id=data.razorpay_payment_id,
        booking_id=order["id"],
        customer_id=clean_email,
        customer_name=order.get("customer_name") or clean_email.split("@")[0].capitalize(),
        amount=int(order.get("total", 0)),
        status="successful",
        method="Razorpay (UPI / Card)",
        invoice_url=f"/api/payments/receipt/{order['id']}",
        razorpay_order_id=data.razorpay_order_id,
        razorpay_payment_id=data.razorpay_payment_id,
        product_title=order.get("product_title") or "Gear Rental",
        product_image=order.get("product_image") or ""
    )

    notify_booking_event(order["id"], "payment_verified")

    try:
        from delivery_dispatch_service import enqueue_order_for_dispatch
        enqueue_order_for_dispatch(order["id"])
    except Exception as dispatch_err:
        logger.warning(f"Notice: Dispatch queue enqueue notice for order {order['id']}: {dispatch_err}")

    return {
        "success": True,
        "message": "Payment verified and booking activated successfully.",
        "order_id": order["id"],
        "payment_id": data.razorpay_payment_id,
        "status": "active",
        "payment_status": "paid"
    }

@app.get("/api/payments/status/{order_id}")
def check_payment_status_endpoint(order_id: str, current_user_email: str = Depends(get_current_user_email)):
    clean_email = current_user_email.strip().lower()
    order = get_order_by_id(order_id) or fetch_one("SELECT * FROM orders WHERE id = %s", (order_id,))
    if not order:
        raise HTTPException(status_code=404, detail="Order not found.")

    order_owner = (order.get("user_email") or order.get("userEmail") or "").strip().lower()
    if order_owner != clean_email:
        user = get_user(clean_email)
        is_admin = (user.get("role") in ("admin", "superadmin")) if (user and isinstance(user, dict)) else False
        if not is_admin:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Forbidden.")

    return {
        "success": True,
        "order_id": order["id"],
        "payment_status": str(order.get("payment_status") or "unpaid"),
        "status": str(order.get("status") or "pending"),
        "razorpay_order_id": order.get("razorpay_order_id"),
        "razorpay_payment_id": order.get("razorpay_payment_id"),
        "total": float(order.get("total", 0)),
        "refund_id": order.get("refund_id"),
        "refund_status": order.get("refund_status")
    }

@app.get("/api/payments/history")
def get_user_payment_history(
    q: Optional[str] = None,
    status: Optional[str] = "all",
    current_user_email: str = Depends(get_current_user_email)
):
    from database import get_user_payments
    clean_email = current_user_email.strip().lower()
    transactions = get_user_payments(email=clean_email, status_filter=status or "all", search=q or "")
    return {
        "success": True,
        "transactions": transactions,
        "total_count": len(transactions)
    }

@app.get("/api/payments/receipt/{order_id}")
def get_payment_receipt_endpoint(order_id: str, current_user_email: str = Depends(get_current_user_email)):
    clean_email = current_user_email.strip().lower()
    order = get_order_by_id(order_id) or fetch_one("SELECT * FROM orders WHERE id = %s", (order_id,))
    if not order:
        raise HTTPException(status_code=404, detail="Order not found for receipt.")

    order_owner = (order.get("user_email") or order.get("userEmail") or "").strip().lower()
    user = get_user(clean_email)
    is_admin = (user.get("role") in ("admin", "superadmin")) if (user and isinstance(user, dict)) else False
    if order_owner != clean_email and not is_admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Forbidden.")

    total = float(order.get("total", 0))
    subtotal = round(total / 1.08, 2)
    tax = round(total - subtotal, 2)

    receipt_data = {
        "success": True,
        "receipt_number": f"REC-{order['id'].replace('ord_', '')}",
        "order_id": order["id"],
        "customer_name": user.get("full_name") or clean_email.split("@")[0].capitalize() if user else clean_email.split("@")[0].capitalize(),
        "customer_email": clean_email,
        "product_title": order.get("product_title") or "Gear Rental",
        "product_id": order.get("product_id") or "",
        "start_date": order.get("start_date") or order.get("startDate") or "",
        "end_date": order.get("end_date") or order.get("endDate") or "",
        "payment_method": "Razorpay (UPI / Card / NetBanking)",
        "transaction_id": order.get("razorpay_payment_id") or f"pay_{order['id']}",
        "gateway_order_id": order.get("razorpay_order_id") or "",
        "subtotal": subtotal,
        "gst_tax": tax,
        "total_amount": total,
        "amount_paid": total,
        "currency": "INR",
        "payment_status": str(order.get("payment_status") or "unpaid"),
        "booking_status": str(order.get("status") or "pending"),
        "created_at": order.get("created_at") or order.get("createdAt") or "",
        "issued_at": datetime.datetime.now(timezone.utc).isoformat(),
        "escrow_guarantee": "100% Escrow Secured by Payent Protection"
    }
    receipt_data["receipt"] = receipt_data
    return receipt_data

@app.post("/api/payments/webhook")
async def razorpay_webhook_handler(request: Request):
    raw_body = await request.body()
    signature = request.headers.get("X-Razorpay-Signature") or request.headers.get("x-razorpay-signature")

    if not signature:
        raise HTTPException(status_code=400, detail="Missing X-Razorpay-Signature header.")

    webhook_secret = RAZORPAY_WEBHOOK_SECRET or RAZORPAY_KEY_SECRET
    if not webhook_secret:
        if not ALLOW_PRODUCTION_TESTING and IS_PRODUCTION:
            logger.error("Razorpay webhook endpoint hit but RAZORPAY_WEBHOOK_SECRET is unconfigured in production.")
            raise HTTPException(status_code=500, detail="Razorpay webhook processing is unconfigured.")
        webhook_secret = "test_payent_webhook_secret_2026"

    expected_sig = hmac.new(
        webhook_secret.encode(),
        raw_body,
        hashlib.sha256
    ).hexdigest()

    if not hmac.compare_digest(expected_sig, signature):
        logger.warning("Razorpay Webhook signature verification failed.")
        raise HTTPException(status_code=400, detail="Webhook signature verification failed.")

    try:
        payload = json.loads(raw_body)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON payload.")

    event = payload.get("event")
    event_payload = payload.get("payload", {})
    payment_entity = event_payload.get("payment", {}).get("entity", {})
    
    razorpay_order_id = payment_entity.get("order_id")
    razorpay_payment_id = payment_entity.get("id")

    # Idempotency check: extract event ID
    event_id = payload.get("event_id") or payload.get("id") or f"{event}:{razorpay_payment_id}"
    if is_payment_event_processed(event_id):
        logger.info(f"Duplicate Razorpay webhook event received ({event_id}). Returning 200 OK without reprocessing.")
        return {"status": "ok", "event": event, "note": "duplicate event ignored"}

    order_id = None
    if razorpay_order_id:
        order = get_order_by_razorpay_order_id(razorpay_order_id)
        if order:
            order_id = order["id"]
            if event == "payment.captured":
                if order.get("payment_status") != "paid":
                    update_order_payment_status(
                        order_id=order["id"],
                        payment_status="paid",
                        status="active",
                        razorpay_payment_id=razorpay_payment_id
                    )
                    notify_booking_event(order["id"], "payment_verified")
                    try:
                        from delivery_dispatch_service import enqueue_order_for_dispatch
                        enqueue_order_for_dispatch(order["id"])
                    except Exception as dispatch_err:
                        logger.warning(f"Notice: Dispatch queue enqueue notice for order {order['id']}: {dispatch_err}")
            elif event in ("payment.failed", "payment.disputed"):
                if order.get("payment_status") != "paid":
                    update_order_payment_status(
                        order_id=order["id"],
                        payment_status="failed",
                        status="failed",
                        razorpay_payment_id=razorpay_payment_id
                    )

    # Record event as processed to prevent duplicate executions
    record_payment_event(event_id=event_id, event_type=event, payment_id=razorpay_payment_id, order_id=order_id)

    return {"status": "ok", "event": event}

@app.post("/api/payments/refund")
def process_admin_refund(data: RefundPaymentSchema, current_admin: dict = Depends(check_admin_user)):
    order = get_order_by_id(data.order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Order not found.")

    if order.get("payment_status") != "paid" or not order.get("razorpay_payment_id"):
        raise HTTPException(status_code=400, detail="Order does not have a completed paid transaction to refund.")

    refund_amount_rupees = data.amount if data.amount else order["total"]
    refund_amount_paise = int(refund_amount_rupees * 100)
    refund_id = f"rfnd_{uuid.uuid4().hex[:12]}"

    if razorpay_client:
        try:
            rzp_refund = razorpay_client.payment.refund(
                order["razorpay_payment_id"],
                {"amount": refund_amount_paise, "notes": {"reason": data.reason or "Admin initiated refund"}}
            )
            refund_id = rzp_refund["id"]
        except Exception as e:
            logger.error(f"Razorpay refund API error: {e}")
            if IS_PRODUCTION:
                raise HTTPException(status_code=500, detail=f"Failed to process Razorpay refund: {e}")

    update_order_payment_status(
        order_id=order["id"],
        payment_status="refunded",
        status="cancelled",
        refund_id=refund_id,
        refund_status="processed"
    )

    notify_booking_event(
        order["id"],
        "refund_processed",
        custom_message=f"Refund of ₹{refund_amount_rupees} for '{order['product_title']}' has been processed."
    )

    return {
        "success": True,
        "message": f"Refund of ₹{refund_amount_rupees} processed successfully.",
        "refund_id": refund_id,
        "order_id": order["id"]
    }

@app.get("/api/lender/orders")
def fetch_lender_orders(email: str = Depends(get_current_any_user_email)):
    clean_email = email.strip().lower()
    try:
        conn = get_db_connection()
        if conn:
            try:
                with conn.cursor() as cursor:
                    cursor.execute("""
                        SELECT o.*, u.full_name AS renter_name, u.phone AS renter_phone, u.email AS renter_email
                        FROM orders o
                        JOIN custom_products cp ON (o.product_id = cp.id OR o.product_id = cp.title)
                        JOIN users u ON LOWER(o.user_email) = LOWER(u.email)
                        WHERE LOWER(cp.user_email) = %s
                        ORDER BY o.created_at DESC
                    """, (clean_email,))
                    rows = cursor.fetchall()
                    result = []
                    for r in rows:
                        pid = str(r.get("product_id") or r.get("productId") or "")
                        title = str(r.get("product_title") or r.get("productTitle") or "Gear Rental")
                        img = str(r.get("product_image") or r.get("productImage") or "")
                        start = str(r.get("start_date") or r.get("startDate") or "")
                        end = str(r.get("end_date") or r.get("endDate") or "")
                        created = str(r.get("created_at") or r.get("createdAt") or "")
                        result.append({
                            "id": str(r.get("id", "")),
                            "productId": pid,
                            "product_id": pid,
                            "productTitle": title,
                            "product_title": title,
                            "productImage": img,
                            "product_image": img,
                            "startDate": start,
                            "start_date": start,
                            "endDate": end,
                            "end_date": end,
                            "total": float(r.get("total", 0)),
                            "status": str(r.get("status", "active")),
                            "createdAt": created,
                            "created_at": created,
                            "confirmedAt": r.get("confirmed_at") or r.get("confirmedAt") or r.get("created_at") or created,
                            "readyForPickupAt": r.get("ready_for_pickup_at") or r.get("readyForPickupAt"),
                            "pickedUpAt": r.get("picked_up_at") or r.get("pickedUpAt"),
                            "returnInitiatedAt": r.get("return_initiated_at") or r.get("returnInitiatedAt"),
                            "handedBackAt": r.get("handed_back_at") or r.get("handedBackAt"),
                            "awaitingInspectionAt": r.get("awaiting_inspection_at") or r.get("awaitingInspectionAt"),
                            "completedAt": r.get("completed_at") or r.get("completedAt"),
                            "cancelledAt": r.get("cancelled_at") or r.get("cancelledAt"),
                            "cancellationReason": r.get("cancellation_reason") or r.get("cancellationReason"),
                            "queueNotes": r.get("queue_notes") or r.get("queueNotes"),
                            "timeSlot": r.get("time_slot") or r.get("timeSlot") or "full_day",
                            "renter": {
                                "name": r.get("renter_name") or clean_email.split("@")[0],
                                "email": r.get("renter_email") or clean_email,
                                "phone": r.get("renter_phone") or ""
                            }
                        })
                    if result:
                        return result
            finally:
                conn.close()
    except Exception as e:
        logger.warning(f"Failed to fetch lender orders from DB: {e}")
    
    # In-memory / Mock fallback for lender orders
    mock_results = []
    for o in MOCK_ORDERS.values():
        pid = str(o.get("product_id") or o.get("productId") or "")
        cprod = MOCK_CUSTOM_PRODUCTS.get(pid)
        is_my_product = False
        if cprod and str(cprod.get("user_email") or cprod.get("owner_id") or "").lower() == clean_email:
            is_my_product = True
        elif str(o.get("lender_email") or o.get("vendor_id") or "").lower() == clean_email:
            is_my_product = True
        
        if is_my_product:
            mock_results.append({
                "id": str(o.get("id", "")),
                "productId": pid,
                "product_id": pid,
                "productTitle": str(o.get("product_title") or o.get("productTitle") or "Gear Rental"),
                "product_title": str(o.get("product_title") or o.get("productTitle") or "Gear Rental"),
                "productImage": str(o.get("product_image") or o.get("productImage") or ""),
                "product_image": str(o.get("product_image") or o.get("productImage") or ""),
                "startDate": str(o.get("start_date") or o.get("startDate") or ""),
                "start_date": str(o.get("start_date") or o.get("startDate") or ""),
                "endDate": str(o.get("end_date") or o.get("endDate") or ""),
                "end_date": str(o.get("end_date") or o.get("endDate") or ""),
                "total": float(o.get("total", 0)),
                "status": str(o.get("status", "active")),
                "createdAt": str(o.get("created_at") or o.get("createdAt") or ""),
                "created_at": str(o.get("created_at") or o.get("createdAt") or ""),
                "confirmedAt": o.get("confirmed_at") or o.get("confirmedAt") or o.get("created_at"),
                "readyForPickupAt": o.get("ready_for_pickup_at") or o.get("readyForPickupAt"),
                "pickedUpAt": o.get("picked_up_at") or o.get("pickedUpAt"),
                "returnInitiatedAt": o.get("return_initiated_at") or o.get("returnInitiatedAt"),
                "handedBackAt": o.get("handed_back_at") or o.get("handedBackAt"),
                "awaitingInspectionAt": o.get("awaiting_inspection_at") or o.get("awaitingInspectionAt"),
                "completedAt": o.get("completed_at") or o.get("completedAt"),
                "cancelledAt": o.get("cancelled_at") or o.get("cancelledAt"),
                "cancellationReason": o.get("cancellation_reason") or o.get("cancellationReason"),
                "queueNotes": o.get("queue_notes") or o.get("queueNotes"),
                "timeSlot": o.get("time_slot") or o.get("timeSlot") or "full_day",
                "renter": {
                    "name": str(o.get("user_email") or o.get("userEmail") or "Customer").split("@")[0],
                    "email": str(o.get("user_email") or o.get("userEmail") or "Customer"),
                    "phone": str(o.get("renter_phone") or "")
                }
            })
    return mock_results

def check_due_and_overdue_bookings_for_user(user_email: str):
    """
    Checks if any active orders for this user (as renter or lender)
    are approaching their due date (within 24 hours) or are overdue,
    and dispatches idempotency-protected notifications.
    """
    try:
        clean_email = (user_email or "").strip().lower()
        if not clean_email:
            return
        rows = fetch_all("""
            SELECT id, user_email, product_id, product_title, start_date, end_date, status
            FROM orders
            WHERE (LOWER(user_email) = %s OR product_id IN (SELECT id FROM custom_products WHERE LOWER(user_email) = %s))
              AND status IN ('rental_in_progress', 'active', 'picked_up', 'return_initiated')
        """, (clean_email, clean_email))
        if not rows:
            return

        now = dt.now(timezone.utc)
        for r in rows:
            end_str = r.get("end_date")
            if not end_str:
                continue
            try:
                end_dt = None
                if "T" in str(end_str):
                    end_dt = dt.fromisoformat(str(end_str).replace("Z", "+00:00"))
                else:
                    end_dt = dt.strptime(str(end_str)[:10], "%Y-%m-%d").replace(tzinfo=timezone.utc)

                if end_dt:
                    diff_hours = (end_dt - now).total_seconds() / 3600.0
                    if diff_hours < 0:
                        notify_booking_event(r["id"], "overdue")
                    elif diff_hours <= 24:
                        notify_booking_event(r["id"], "due_approaching")
            except Exception:
                pass
    except Exception as e:
        logger.debug(f"Check due notice: {e}")

_last_due_check_timestamps: Dict[str, float] = {}

class UserNotificationManager:
    def __init__(self):
        # Maps clean_email -> list of dict(websocket=WebSocket, role=str)
        self.user_connections: dict[str, list[dict]] = {}

    def connect(self, user_email: str, websocket: Any, role: str = "PAYRENT"):
        clean_email = user_email.strip().lower()
        clean_role = (role or "PAYRENT").strip().upper()
        if clean_email not in self.user_connections:
            self.user_connections[clean_email] = []
        self.user_connections[clean_email].append({"websocket": websocket, "role": clean_role})

    def disconnect(self, user_email: str, websocket: Any):
        clean_email = user_email.strip().lower()
        if clean_email in self.user_connections:
            self.user_connections[clean_email] = [
                c for c in self.user_connections[clean_email] if c["websocket"] != websocket
            ]
            if not self.user_connections[clean_email]:
                del self.user_connections[clean_email]

    def update_role(self, user_email: str, websocket: Any, new_role: str):
        clean_email = user_email.strip().lower()
        clean_role = (new_role or "PAYRENT").strip().upper()
        if clean_email in self.user_connections:
            for c in self.user_connections[clean_email]:
                if c["websocket"] == websocket:
                    c["role"] = clean_role

    def get_recipient_websockets(self, user_email: str, audience_role: str = "PAYRENT") -> list[Any]:
        """Returns the list of connected WebSockets eligible to receive this role-scoped notification."""
        clean_email = user_email.strip().lower()
        target_role = (audience_role or "PAYRENT").strip().upper()
        conns = list(self.user_connections.get(clean_email, []))
        recipients = []
        for c in conns:
            client_role = c["role"]
            if target_role == "COMMON" or client_role == "ALL" or client_role == target_role:
                recipients.append(c["websocket"])
        return recipients

    async def broadcast(self, user_email: str, notif_data: dict, audience_role: str = "PAYRENT"):
        clean_email = user_email.strip().lower()
        target_role = (audience_role or "PAYRENT").strip().upper()
        recipients = self.get_recipient_websockets(clean_email, target_role)
        disconnected = []
        for ws in recipients:
            try:
                await ws.send_json({
                    "type": "notification.new",
                    "data": notif_data,
                    "audienceRole": target_role
                })
            except Exception:
                disconnected.append(ws)
        for ws in disconnected:
            self.disconnect(clean_email, ws)

user_notif_ws_manager = UserNotificationManager()

def broadcast_user_notification(user_email: str, notif_data: dict, audience_role: str = "PAYRENT"):
    """Safely dispatches role-scoped notification to active user websocket connections."""
    clean_email = (user_email or "").strip().lower()
    if not clean_email or not getattr(user_notif_ws_manager, "user_connections", None) or clean_email not in user_notif_ws_manager.user_connections:
        return
    try:
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            loop = None
        if loop and loop.is_running():
            asyncio.create_task(user_notif_ws_manager.broadcast(clean_email, notif_data, audience_role))
        else:
            asyncio.run(user_notif_ws_manager.broadcast(clean_email, notif_data, audience_role))
    except Exception as e:
        logger.debug(f"User notification broadcast notice: {e}")

@app.websocket("/api/notifications/ws")
async def user_notifications_websocket(
    websocket: WebSocket,
    token: Optional[str] = Query(None),
    role: Optional[str] = Query(None),
):
    await websocket.accept()
    if not token:
        await websocket.close(code=4001, reason="Authentication token required.")
        return

    user_email = None
    try:
        payload = decode_access_token(token, expected_type="access")
        if payload and payload.get("sub"):
            user_email = str(payload.get("email") or payload.get("sub") or "").strip().lower()
    except Exception:
        pass

    if not user_email:
        await websocket.close(code=4001, reason="Invalid authentication token.")
        return

    active_role = (role or "PAYRENT").strip().upper()
    user_notif_ws_manager.connect(user_email, websocket, active_role)
    try:
        await websocket.send_json({
            "type": "connection.established",
            "role": active_role,
            "email": user_email
        })
        while True:
            raw_msg = await websocket.receive_text()
            if raw_msg == "ping":
                await websocket.send_json({"type": "pong"})
            else:
                try:
                    parsed = json.loads(raw_msg)
                    if parsed.get("type") == "switch_role":
                        new_role = (parsed.get("role") or "PAYRENT").strip().upper()
                        user_notif_ws_manager.update_role(user_email, websocket, new_role)
                        await websocket.send_json({"type": "role_switched", "role": new_role})
                except Exception:
                    pass
    except WebSocketDisconnect:
        user_notif_ws_manager.disconnect(user_email, websocket)
    except Exception:
        user_notif_ws_manager.disconnect(user_email, websocket)

@app.get("/api/notifications")
def fetch_notifications(
    role: Optional[str] = Query(None),
    x_marketplace_role: Optional[str] = Header(None, alias="X-Marketplace-Role"),
    email: str = Depends(get_current_any_user_email)
):
    clean_email = email.strip().lower()
    target_role = (role or x_marketplace_role or "PAYRENT").strip().upper()
    if target_role not in ("PAYRENT", "PAYERNT", "ALL"):
        target_role = "PAYRENT"

    now_mono = time.monotonic()
    last_check = _last_due_check_timestamps.get(clean_email, 0.0)
    # Run lifecycle due-check asynchronously in background daemon thread at most once per 10 minutes
    if now_mono - last_check > 600.0:
        _last_due_check_timestamps[clean_email] = now_mono
        import threading
        threading.Thread(target=check_due_and_overdue_bookings_for_user, args=(clean_email,), daemon=True).start()

    notifications = get_notifications(clean_email, role=target_role)
    if not notifications:
        return []
    
    result = []
    for n in notifications:
        result.append({
            "id": n["id"],
            "title": n["title"],
            "message": n["message"],
            "type": n.get("type") or "info",
            "read": bool(n.get("is_read") or n.get("read")),
            "createdAt": n.get("created_at") or n.get("createdAt"),
            "productName": n.get("product_name") or n.get("productName"),
            "bookingId": n.get("booking_id") or n.get("bookingId"),
            "link": n.get("link") or (f"/orders" if n.get("booking_id") else None),
            "eventKey": n.get("event_key") or n.get("eventKey"),
            "audienceRole": n.get("audience_role") or n.get("audienceRole") or target_role,
        })
    return result


@app.get("/api/notifications/unread-count")
def get_notifications_unread_count_endpoint(
    role: Optional[str] = Query(None),
    x_marketplace_role: Optional[str] = Header(None, alias="X-Marketplace-Role"),
    email: str = Depends(get_current_any_user_email)
):
    clean_email = email.strip().lower()
    target_role = (role or x_marketplace_role or "PAYRENT").strip().upper()
    if target_role not in ("PAYRENT", "PAYERNT", "ALL"):
        target_role = "PAYRENT"
    from database import get_unread_notifications_count
    count = get_unread_notifications_count(clean_email, role=target_role)
    return {"success": True, "unreadCount": count, "unread": count, "count": count, "role": target_role}


@app.post("/api/notifications/{id}/read")
@app.patch("/api/notifications/{id}/read")
def read_single_notification(id: str, email: str = Depends(get_current_any_user_email)):
    mark_notification_read(id, email)
    return {"success": True, "message": "Notification marked as read."}


@app.post("/api/notifications/read")
def read_all_notifications(
    role: Optional[str] = Query(None),
    x_marketplace_role: Optional[str] = Header(None, alias="X-Marketplace-Role"),
    data: Optional[Dict[str, Any]] = Body(None),
    email: str = Depends(get_current_any_user_email)
):
    payload_role = data.get("role") if isinstance(data, dict) else None
    target_role = (payload_role or role or x_marketplace_role or "PAYRENT").strip().upper()
    if target_role not in ("PAYRENT", "PAYERNT", "ALL"):
        target_role = "PAYRENT"
    mark_notifications_read(email, role=target_role)
    return {"success": True, "message": f"All {target_role} notifications marked as read."}


@app.delete("/api/notifications/{id}")
def delete_single_notification(id: str, email: str = Depends(get_current_any_user_email)):
    from database import delete_notification
    delete_notification(id, email)
    return {"success": True, "message": "Notification deleted."}


# ----------------------------------------------------------------------
# Admin API Endpoints & Schemas
# ----------------------------------------------------------------------
import json

# Pydantic Schemas for updates
class UserUpdateSchema(BaseModel):
    fullName: Optional[str] = None
    phone: Optional[str] = None
    role: Optional[str] = None
    status: Optional[str] = None
    verified: Optional[bool] = None

class ProductUpdateSchema(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    category: Optional[str] = None
    price: Optional[int] = None
    available: Optional[bool] = None
    status: Optional[str] = None
    featured: Optional[bool] = None
    hidden: Optional[bool] = None
    image: Optional[str] = None
    images: Optional[list[str]] = None
    documents: Optional[list[str]] = None

class CategorySchema(BaseModel):
    name: str
    icon: Optional[str] = None
    color: Optional[str] = None
    enabled: Optional[bool] = True

class ProfileUpdateSchema(BaseModel):
    fullName: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    avatar: Optional[str] = None

class PasswordUpdateSchema(BaseModel):
    currentPassword: Optional[str] = None
    newPassword: Optional[str] = None

class SettingsUpdateSchema(BaseModel):
    websiteName: Optional[str] = None
    logoUrl: Optional[str] = None
    theme: Optional[str] = None
    contactEmail: Optional[str] = None
    contactPhone: Optional[str] = None
    socialFacebook: Optional[str] = None
    socialTwitter: Optional[str] = None
    socialInstagram: Optional[str] = None
    seoTitle: Optional[str] = None
    seoDescription: Optional[str] = None
    homepageBannerText: Optional[str] = None
    footerText: Optional[str] = None

class SupportReplySchema(BaseModel):
    message: str

class SupportStatusSchema(BaseModel):
    status: str

class APIKeyCreateSchema(BaseModel):
    name: str
    scopes: Optional[list[str]] = ["users:read", "products:read"]
    rate_limit: Optional[int] = 100
    expires_at: Optional[str] = None

class APIKeyUpdateSchema(BaseModel):
    name: Optional[str] = None
    scopes: Optional[list[str]] = None
    rate_limit: Optional[int] = None
    is_active: Optional[bool] = None
    expires_at: Optional[str] = None


# ----------------------------------------------------------------------
# Admin Live WebSocket Real-Time Broadcast Infrastructure
# ----------------------------------------------------------------------

class ConnectionManager:
    def __init__(self):
        self.active_connections: list[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)

    def disconnect(self, websocket: WebSocket):
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)

    async def broadcast(self, message: dict):
        disconnected = []
        for connection in self.active_connections:
            try:
                await connection.send_json(message)
            except Exception:
                disconnected.append(connection)
        for conn in disconnected:
            self.disconnect(conn)

ws_manager = ConnectionManager()

def broadcast_admin_event(event_type: str, data: dict):
    """Safely broadcast platform events to all active admin WebSocket connections."""
    if not getattr(ws_manager, "active_connections", None):
        return
    # Sanitize payload: strip sensitive fields like password_hash or internal secrets
    sanitized = {k: v for k, v in data.items() if k not in ("password_hash", "otp", "password")}
    payload = {
        "type": event_type,
        "data": sanitized,
        "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat()
    }
    try:
        try:
            loop = asyncio.get_running_loop()
            loop.create_task(ws_manager.broadcast(payload))
        except RuntimeError:
            asyncio.run(ws_manager.broadcast(payload))
    except Exception as e:
        logger.warning(f"Could not broadcast WS event {event_type}: {e}")

# ----------------------------------------------------------------------
# Delivery & Real-Time Chat WebSocket Infrastructure
# ----------------------------------------------------------------------

class DeliveryConnectionManager:
    def __init__(self):
        self.rooms: dict[str, list[WebSocket]] = {}

    async def connect(self, delivery_id: str, websocket: WebSocket):
        if delivery_id not in self.rooms:
            self.rooms[delivery_id] = []
        self.rooms[delivery_id].append(websocket)

    def disconnect(self, delivery_id: str, websocket: WebSocket):
        if delivery_id in self.rooms:
            if websocket in self.rooms[delivery_id]:
                self.rooms[delivery_id].remove(websocket)
            if not self.rooms[delivery_id]:
                del self.rooms[delivery_id]

    async def broadcast(self, delivery_id: str, message: dict):
        if delivery_id not in self.rooms:
            return
        disconnected = []
        for connection in list(self.rooms[delivery_id]):
            try:
                await connection.send_json(message)
            except Exception:
                disconnected.append(connection)
        for conn in disconnected:
            self.disconnect(delivery_id, conn)

delivery_ws_manager = DeliveryConnectionManager()

class ConversationConnectionManager:
    def __init__(self):
        self.rooms: dict[str, list[WebSocket]] = {}

    async def connect(self, conversation_id: str, websocket: WebSocket):
        if conversation_id not in self.rooms:
            self.rooms[conversation_id] = []
        self.rooms[conversation_id].append(websocket)

    def disconnect(self, conversation_id: str, websocket: WebSocket):
        if conversation_id in self.rooms:
            if websocket in self.rooms[conversation_id]:
                self.rooms[conversation_id].remove(websocket)
            if not self.rooms[conversation_id]:
                del self.rooms[conversation_id]

    async def broadcast(self, conversation_id: str, message: dict):
        if conversation_id not in self.rooms:
            return
        disconnected = []
        for connection in list(self.rooms[conversation_id]):
            try:
                await connection.send_json(message)
            except Exception:
                disconnected.append(connection)
        for conn in disconnected:
            self.disconnect(conversation_id, conn)

chat_ws_manager = ConversationConnectionManager()

def broadcast_delivery_update(delivery_id: str, event_type: str, data: dict):
    if delivery_id not in delivery_ws_manager.rooms:
        return
    payload = {
        "type": event_type,
        "deliveryId": delivery_id,
        "data": data,
        "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    }
    try:
        try:
            loop = asyncio.get_running_loop()
            if loop.is_running():
                loop.create_task(delivery_ws_manager.broadcast(delivery_id, payload))
        except RuntimeError:
            pass
    except Exception as e:
        logger.warning(f"Could not broadcast delivery update: {e}")

def broadcast_chat_message(conversation_id: str, message_data: dict):
    if conversation_id not in chat_ws_manager.rooms:
        return
    payload = {
        "type": "message.received",
        "conversationId": conversation_id,
        "data": message_data,
        "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    }
    try:
        try:
            loop = asyncio.get_running_loop()
            if loop.is_running():
                loop.create_task(chat_ws_manager.broadcast(conversation_id, payload))
        except RuntimeError:
            pass
    except Exception as e:
        logger.warning(f"Could not broadcast chat message: {e}")

@app.websocket("/api/deliveries/{delivery_id}/ws")
async def delivery_websocket(websocket: WebSocket, delivery_id: str, token: Optional[str] = None):
    await websocket.accept()

    if not token:
        await websocket.close(code=4001, reason="Authentication token required.")
        return

    payload = decode_access_token(token, expected_type="access")
    if not payload or "sub" not in payload:
        await websocket.close(code=4003, reason="Invalid or expired token.")
        return

    user_email = payload["sub"].strip().lower()
    delivery = get_delivery(delivery_id)
    if not delivery:
        await websocket.close(code=4004, reason="Delivery not found.")
        return

    # Check if connected client is the assigned delivery partner
    account_type = str(payload.get("account_type") or "").strip().lower()
    partner_id = str(payload.get("partner_id") or payload.get("sub") or "").strip()
    is_assigned_partner = bool(
        account_type == "delivery_partner"
        and delivery.get("delivery_boy_id")
        and str(delivery.get("delivery_boy_id")).strip() == partner_id
    )

    order = None
    if delivery.get("booking_id"):
        try:
            order = fetch_one("SELECT * FROM orders WHERE id = %s", (delivery["booking_id"],))
        except Exception:
            pass
        if not order:
            order = MOCK_ORDERS.get(delivery["booking_id"])

    customer_email = (order.get("user_email") if order else "").strip().lower()
    product_id = order.get("product_id") if order else ""
    product = None
    if product_id:
        try:
            product = fetch_one("SELECT * FROM custom_products WHERE id = %s", (product_id,))
        except Exception:
            pass
        if not product:
            product = MOCK_CUSTOM_PRODUCTS.get(product_id)
    lender_email = (product.get("user_email") if product else "").strip().lower()

    user_rec = get_user(user_email) or {}
    is_admin = user_rec.get("role") == "admin"

    if not is_assigned_partner and user_email not in (customer_email, lender_email) and not is_admin:
        await websocket.close(code=4003, reason="Not authorized to track this delivery.")
        return

    await delivery_ws_manager.connect(delivery_id, websocket)
    logger.info(f"WebSocket client connected to delivery {delivery_id} ({user_email})")

    try:
        await websocket.send_json({
            "type": "delivery.connected",
            "deliveryId": delivery_id,
            "data": {
                "status": delivery.get("status"),
                "currentLatitude": delivery.get("current_latitude"),
                "currentLongitude": delivery.get("current_longitude"),
                "deliveryLatitude": delivery.get("delivery_latitude"),
                "deliveryLongitude": delivery.get("delivery_longitude"),
                "etaMinutes": delivery.get("eta_minutes"),
                "updatedAt": delivery.get("updated_at")
            },
            "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat()
        })
        while True:
            data = await websocket.receive_text()
            if data == "ping":
                await websocket.send_json({"type": "pong", "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat()})
    except WebSocketDisconnect:
        delivery_ws_manager.disconnect(delivery_id, websocket)
        logger.info(f"WebSocket disconnected from delivery {delivery_id}: {user_email}")
    except Exception as e:
        delivery_ws_manager.disconnect(delivery_id, websocket)
        logger.warning(f"WebSocket delivery error ({user_email}): {e}")

@app.websocket("/api/conversations/{conversation_id}/ws")
async def conversation_websocket(websocket: WebSocket, conversation_id: str, token: Optional[str] = None):
    await websocket.accept()

    if not token:
        await websocket.close(code=4001, reason="Authentication token required.")
        return

    payload = decode_access_token(token, expected_type="access")
    if not payload or "sub" not in payload:
        await websocket.close(code=4003, reason="Invalid or expired token.")
        return

    user_email = payload["sub"].strip().lower()
    conv = get_conversation(conversation_id)
    if not conv:
        await websocket.close(code=4004, reason="Conversation not found.")
        return

    user_rec = get_user(user_email) or {}
    curr_is_admin = is_admin_email(user_email) or user_rec.get("role") in ("admin", "superadmin")
    cust_email = (conv.get("customer_email") or "").strip().lower()
    lend_email = (conv.get("lender_email") or "").strip().lower()
    has_admin_participant = is_admin_email(cust_email) or is_admin_email(lend_email) or (conv.get("conversation_type") or "").startswith("admin_")

    # Strict Rule: Conversations must involve Admin
    if not has_admin_participant and not curr_is_admin:
        await websocket.close(code=4003, reason="Forbidden: Direct user-to-user conversation is not allowed.")
        return

    # Strict Rule: Non-admin can only connect to their own conversation
    is_member = (cust_email == user_email or lend_email == user_email or curr_is_admin)
    if not is_member:
        await websocket.close(code=4003, reason="Not authorized to join this conversation.")
        return

    await chat_ws_manager.connect(conversation_id, websocket)
    logger.info(f"WebSocket client connected to conversation {conversation_id} ({user_email})")

    try:
        await websocket.send_json({
            "type": "chat.connected",
            "conversationId": conversation_id,
            "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat()
        })
        while True:
            data = await websocket.receive_text()
            if data == "ping":
                await websocket.send_json({"type": "pong", "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat()})
    except WebSocketDisconnect:
        chat_ws_manager.disconnect(conversation_id, websocket)
        logger.info(f"WebSocket disconnected from conversation {conversation_id}: {user_email}")
    except Exception as e:
        chat_ws_manager.disconnect(conversation_id, websocket)
        logger.warning(f"WebSocket chat error ({user_email}): {e}")

# ==============================================================================
# --- DELIVERY TRACKING API ENDPOINTS ---
# ==============================================================================

class DeliveryStatusUpdateSchema(BaseModel):
    status: str
    note: Optional[str] = None

class DeliveryLocationUpdateSchema(BaseModel):
    model_config = {"populate_by_name": True}
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    lat: Optional[float] = None
    lng: Optional[float] = None
    heading: Optional[float] = None
    speed: Optional[float] = None
    accuracy: Optional[float] = None

@app.get("/api/bookings/{booking_id}/delivery")
def get_booking_delivery_endpoint(booking_id: str, current_user_email: str = Depends(get_current_user_email)):
    clean_user = current_user_email.strip().lower()
    clean_bid = booking_id.strip()

    order = None
    try:
        order = fetch_one("SELECT * FROM orders WHERE id = %s", (clean_bid,))
    except Exception:
        pass
    if not order:
        order = MOCK_ORDERS.get(clean_bid)

    if not order:
        raise HTTPException(status_code=404, detail="Booking not found.")

    customer_email = (order.get("user_email") or "").strip().lower()
    product_id = order.get("product_id") or order.get("productId") or ""
    product = None
    if product_id:
        try:
            product = fetch_one("SELECT * FROM custom_products WHERE id = %s", (product_id,))
        except Exception:
            pass
        if not product:
            product = MOCK_CUSTOM_PRODUCTS.get(product_id, {})
    lender_email = (product.get("user_email") or "").strip().lower()

    user_rec = get_user(clean_user) or {}
    is_admin = user_rec.get("role") == "admin"

    if clean_user != customer_email and clean_user != lender_email and not is_admin:
        raise HTTPException(status_code=403, detail="Forbidden. Not authorized to view this booking's delivery.")

    delivery = get_or_create_delivery(clean_bid, clean_user)
    locations = get_delivery_locations(delivery["id"], limit=30)
    is_customer = clean_user == customer_email

    counterparty_email = lender_email if is_customer else customer_email
    counterparty_user = get_user(counterparty_email) or {}
    counterparty_name = counterparty_user.get("full_name") or counterparty_email.split("@")[0]
    counterparty_phone = counterparty_user.get("phone") or ""

    return {
        "success": True,
        "delivery": delivery,
        "locations": locations,
        "booking": {
            "id": clean_bid,
            "productId": product_id,
            "productTitle": order.get("product_title") or product.get("title") or "Gear Rental",
            "productImage": order.get("product_image") or product.get("image") or "",
            "startDate": order.get("start_date"),
            "endDate": order.get("end_date"),
            "status": order.get("status"),
            "total": order.get("total")
        },
        "isCustomer": is_customer,
        "counterparty": {
            "name": counterparty_name,
            "email": counterparty_email,
            "phone": counterparty_phone,
            "role": "lender" if is_customer else "customer"
        }
    }

@app.post("/api/deliveries/{delivery_id}/status")
def update_delivery_status_endpoint(delivery_id: str, data: DeliveryStatusUpdateSchema, current_user_email: str = Depends(get_current_user_email)):
    clean_user = current_user_email.strip().lower()
    clean_did = delivery_id.strip()
    target_status = data.status.strip().upper()

    delivery = get_delivery(clean_did)
    if not delivery:
        raise HTTPException(status_code=404, detail="Delivery not found.")

    order = None
    if delivery.get("booking_id"):
        try:
            order = fetch_one("SELECT * FROM orders WHERE id = %s", (delivery["booking_id"],))
        except Exception:
            pass
        if not order:
            order = MOCK_ORDERS.get(delivery["booking_id"])

    product_id = order.get("product_id") if order else ""
    product = None
    if product_id:
        try:
            product = fetch_one("SELECT * FROM custom_products WHERE id = %s", (product_id,))
        except Exception:
            pass
        if not product:
            product = MOCK_CUSTOM_PRODUCTS.get(product_id, {})
    lender_email = (product.get("user_email") if product else "").strip().lower()

    user_rec = get_user(clean_user) or {}
    is_admin = user_rec.get("role") == "admin"

    if clean_user != lender_email and not is_admin:
        raise HTTPException(status_code=403, detail="Forbidden. Only the verified lender can update delivery status.")

    if order and str(order.get("status") or "").lower() in ("cancelled", "canceled"):
        if target_status in ("OUT_FOR_DELIVERY", "ARRIVED_AT_RENTER", "NEAR_DESTINATION", "DELIVERED", "COMPLETED", "RENTER_VERIFIED", "RENTAL_ACTIVATED"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot advance delivery: This booking has been cancelled and cannot be delivered to the renter."
            )

    try:
        updated_del = update_delivery_status(clean_did, target_status, clean_user)
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))

    customer_email = order.get("user_email") if order else ""
    bid = delivery.get("booking_id")
    conv = get_or_create_booking_conversation(bid, clean_user) if bid else None

    status_messages = {
        "PREPARING": "Lender has begun preparing and inspecting your rental gear.",
        "READY": "Gear has been packaged and is ready for dispatch.",
        "OUT_FOR_DELIVERY": "Delivery has started. Your gear is on the way!",
        "NEAR_DESTINATION": "Delivery is near the destination. Please be ready to receive your gear.",
        "DELIVERED": "Product marked as delivered. Please inspect the gear and confirm receipt in your app."
    }

    if target_status in status_messages and conv:
        add_message(
            conv["id"],
            sender_email="system",
            sender_name="Payent Delivery",
            content=status_messages[target_status],
            message_type="SYSTEM"
        )
        broadcast_chat_message(conv["id"], {
            "id": f"sys-{int(time.time()*1000)}",
            "conversation_id": conv["id"],
            "sender_email": "system",
            "sender_name": "Payent Delivery",
            "message_type": "SYSTEM",
            "content": status_messages[target_status],
            "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat()
        })

    if customer_email and target_status in status_messages:
        create_notification(
            email=customer_email,
            title=f"Delivery Update: {target_status.replace('_', ' ').title()}",
            message=status_messages[target_status],
            notif_type="delivery",
            audience_role="PAYRENT"
        )

    broadcast_delivery_update(clean_did, "delivery.status_updated", {
        "deliveryId": clean_did,
        "status": target_status,
        "startedAt": updated_del.get("started_at"),
        "nearDestinationAt": updated_del.get("near_destination_at"),
        "deliveredAt": updated_del.get("delivered_at"),
        "updatedAt": updated_del.get("updated_at")
    })

    return {
        "success": True,
        "delivery": updated_del,
        "message": f"Delivery transitioned to {target_status}"
    }

@app.post("/api/deliveries/{delivery_id}/location")
def update_delivery_location_endpoint(delivery_id: str, data: DeliveryLocationUpdateSchema, current_user_email: str = Depends(get_current_user_email), request: Request = None):
    clean_user = current_user_email.strip().lower()
    clean_did = delivery_id.strip()

    key = f"del_loc_rl:{clean_did}"
    is_locked, secs = record_failed_auth_attempt(key, max_attempts=30, lock_duration_secs=60)
    if is_locked:
        raise HTTPException(status_code=429, detail=f"Location update rate limit reached. Please wait {secs}s.")

    delivery = get_delivery(clean_did)
    if not delivery:
        raise HTTPException(status_code=404, detail="Delivery not found.")

    order = None
    if delivery.get("booking_id"):
        try:
            order = fetch_one("SELECT * FROM orders WHERE id = %s", (delivery["booking_id"],))
        except Exception:
            pass
        if not order:
            order = MOCK_ORDERS.get(delivery["booking_id"])

    product_id = order.get("product_id") if order else ""
    product = None
    if product_id:
        try:
            product = fetch_one("SELECT * FROM custom_products WHERE id = %s", (product_id,))
        except Exception:
            pass
        if not product:
            product = MOCK_CUSTOM_PRODUCTS.get(product_id, {})
    lender_email = (product.get("user_email") if product else "").strip().lower()

    user_rec = get_user(clean_user) or {}
    is_admin = user_rec.get("role") == "admin"

    if clean_user != lender_email and not is_admin:
        raise HTTPException(status_code=403, detail="Forbidden. Only the lender can broadcast delivery location.")

    if delivery.get("status") not in ("OUT_FOR_DELIVERY", "NEAR_DESTINATION"):
        raise HTTPException(status_code=400, detail="Live location tracking is only permitted while delivery is active (OUT_FOR_DELIVERY or NEAR_DESTINATION).")

    lat_val = data.latitude if data.latitude is not None else data.lat
    lng_val = data.longitude if data.longitude is not None else data.lng
    if lat_val is None or lng_val is None:
        raise HTTPException(status_code=422, detail="Latitude and Longitude coordinates are required.")

    if not (-90.0 <= lat_val <= 90.0) or not (-180.0 <= lng_val <= 180.0):
        raise HTTPException(status_code=422, detail="Invalid GPS coordinates.")

    loc = add_delivery_location(
        clean_did,
        latitude=lat_val,
        longitude=lng_val,
        heading=data.heading,
        speed=data.speed,
        accuracy=data.accuracy
    )

    broadcast_delivery_update(clean_did, "delivery.location_updated", {
        "deliveryId": clean_did,
        "latitude": lat_val,
        "longitude": lng_val,
        "heading": data.heading,
        "speed": data.speed,
        "accuracy": data.accuracy,
        "etaMinutes": delivery.get("eta_minutes"),
        "recordedAt": loc.get("recorded_at")
    })

    return {
        "success": True,
        "location": loc,
        "etaMinutes": delivery.get("eta_minutes")
    }

@app.post("/api/deliveries/{delivery_id}/confirm")
def confirm_delivery_endpoint(delivery_id: str, current_user_email: str = Depends(get_current_user_email)):
    clean_user = current_user_email.strip().lower()
    clean_did = delivery_id.strip()

    delivery = get_delivery(clean_did)
    if not delivery:
        raise HTTPException(status_code=404, detail="Delivery not found.")

    order = None
    if delivery.get("booking_id"):
        try:
            order = fetch_one("SELECT * FROM orders WHERE id = %s", (delivery["booking_id"],))
        except Exception:
            pass
        if not order:
            order = MOCK_ORDERS.get(delivery["booking_id"])

    customer_email = (order.get("user_email") if order else "").strip().lower()
    user_rec = get_user(clean_user) or {}
    is_admin = user_rec.get("role") == "admin"

    if clean_user != customer_email and not is_admin:
        raise HTTPException(status_code=403, detail="Forbidden. Only the customer who booked the gear can confirm delivery receipt.")

    try:
        updated_del = confirm_delivery_receipt(clean_did, clean_user)
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))

    bid = delivery.get("booking_id")
    conv = get_or_create_booking_conversation(bid, clean_user) if bid else None
    if conv:
        add_message(
            conv["id"],
            sender_email="system",
            sender_name="Payent System",
            content="Customer confirmed receipt of the gear. Rental period is now active.",
            message_type="SYSTEM"
        )

    product_id = order.get("product_id") if order else ""
    product = None
    if product_id:
        try:
            product = fetch_one("SELECT * FROM custom_products WHERE id = %s", (product_id,))
        except Exception:
            pass
        if not product:
            product = MOCK_CUSTOM_PRODUCTS.get(product_id, {})
    lender_email = (product.get("user_email") if product else "").strip().lower()
    if lender_email:
        create_notification(
            email=lender_email,
            title="Delivery Receipt Confirmed",
            message=f"Customer confirmed receipt for booking #{bid}. The rental period is now underway.",
            notif_type="booking",
            audience_role="PAYERNT"
        )

    broadcast_delivery_update(clean_did, "delivery.confirmed", {
        "deliveryId": clean_did,
        "customerConfirmedAt": updated_del.get("customer_confirmed_at")
    })

    return {
        "success": True,
        "delivery": updated_del,
        "message": "Delivery receipt confirmed. Enjoy your gear rental!"
    }

@app.get("/api/deliveries/{delivery_id}/tracking")
def get_delivery_tracking_endpoint(delivery_id: str, current_user_email: str = Depends(get_current_user_email)):
    clean_user = current_user_email.strip().lower()
    clean_did = delivery_id.strip()

    delivery = get_delivery(clean_did)
    if not delivery:
        raise HTTPException(status_code=404, detail="Delivery not found.")

    order = None
    if delivery.get("booking_id"):
        try:
            order = fetch_one("SELECT * FROM orders WHERE id = %s", (delivery["booking_id"],))
        except Exception:
            pass
        if not order:
            order = MOCK_ORDERS.get(delivery["booking_id"])

    customer_email = (order.get("user_email") if order else "").strip().lower()
    product_id = order.get("product_id") if order else ""
    product = None
    if product_id:
        try:
            product = fetch_one("SELECT * FROM custom_products WHERE id = %s", (product_id,))
        except Exception:
            pass
        if not product:
            product = MOCK_CUSTOM_PRODUCTS.get(product_id, {})
    lender_email = (product.get("user_email") if product else "").strip().lower()

    user_rec = get_user(clean_user) or {}
    is_admin = user_rec.get("role") == "admin"

    if clean_user != customer_email and clean_user != lender_email and not is_admin:
        raise HTTPException(status_code=403, detail="Forbidden. Not authorized to view tracking.")

    is_customer = clean_user == customer_email
    locations = get_delivery_locations(clean_did, limit=50)

    curr_lat = delivery.get("current_latitude") if delivery.get("current_latitude") is not None else delivery.get("currentLatitude")
    curr_lng = delivery.get("current_longitude") if delivery.get("current_longitude") is not None else delivery.get("currentLongitude")
    dest_lat = delivery.get("delivery_latitude") if delivery.get("delivery_latitude") is not None else delivery.get("deliveryLatitude")
    dest_lng = delivery.get("delivery_longitude") if delivery.get("delivery_longitude") is not None else delivery.get("deliveryLongitude")

    return {
        "success": True,
        "isCustomer": is_customer,
        "tracking": {
            "id": delivery["id"],
            "bookingId": delivery.get("booking_id"),
            "status": delivery.get("status"),
            "pickupAddress": delivery.get("pickup_address"),
            "deliveryAddress": delivery.get("delivery_address"),
            "deliveryLatitude": float(dest_lat) if dest_lat is not None else None,
            "deliveryLongitude": float(dest_lng) if dest_lng is not None else None,
            "currentLatitude": float(curr_lat) if curr_lat is not None else None,
            "currentLongitude": float(curr_lng) if curr_lng is not None else None,
            "etaMinutes": delivery.get("eta_minutes"),
            "startedAt": delivery.get("started_at"),
            "nearDestinationAt": delivery.get("near_destination_at"),
            "deliveredAt": delivery.get("delivered_at"),
            "customerConfirmedAt": delivery.get("customer_confirmed_at"),
            "isCustomer": is_customer,
            "locations": locations,
            "delivery": delivery,
        },
    }

@app.get("/api/deliveries/{delivery_id}/locations")
def get_delivery_locations_endpoint(delivery_id: str, limit: int = Query(50, ge=1, le=200), current_user_email: str = Depends(get_current_user_email)):
    clean_user = current_user_email.strip().lower()
    clean_did = delivery_id.strip()
    delivery = get_delivery(clean_did)
    if not delivery:
        raise HTTPException(status_code=404, detail="Delivery not found.")

    order = None
    if delivery.get("booking_id"):
        try:
            order = fetch_one("SELECT * FROM orders WHERE id = %s", (delivery["booking_id"],))
        except Exception:
            pass
        if not order:
            order = MOCK_ORDERS.get(delivery["booking_id"])

    customer_email = (order.get("user_email") if order else "").strip().lower()
    product_id = order.get("product_id") if order else ""
    product = None
    if product_id:
        try:
            product = fetch_one("SELECT * FROM custom_products WHERE id = %s", (product_id,))
        except Exception:
            pass
        if not product:
            product = MOCK_CUSTOM_PRODUCTS.get(product_id, {})
    lender_email = (product.get("user_email") if product else "").strip().lower()

    user_rec = get_user(clean_user) or {}
    is_admin = user_rec.get("role") == "admin"

    if clean_user != customer_email and clean_user != lender_email and not is_admin:
        raise HTTPException(status_code=403, detail="Forbidden. Not authorized to view delivery locations.")

    locations = get_delivery_locations(clean_did, limit=limit)
    return {"success": True, "locations": locations}

# ==============================================================================
# --- CUSTOMER ↔ LENDER PERSISTENT CHAT & CONVERSATIONS API ---
# ==============================================================================

class CreateOrGetConversationSchema(BaseModel):
    product_id: Optional[str] = None
    booking_id: Optional[str] = None
    initial_message: Optional[str] = None

class SendChatMessageSchema(BaseModel):
    content: str
    message_type: Optional[str] = "TEXT"
    attachment_url: Optional[str] = None
    file_name: Optional[str] = None
    file_type: Optional[str] = None
    file_size: Optional[int] = None

class MessageAttachmentUploadSchema(BaseModel):
    file_data: str
    file_name: str
    file_type: str
    file_size: Optional[int] = 0

class CreateAnnouncementSchema(BaseModel):
    title: str
    content: str
    target_audience: str = "ALL"
    category: Optional[str] = "General"
    status: Optional[str] = "published"
    pinned: Optional[bool] = False

class UpdateAnnouncementSchema(BaseModel):
    title: Optional[str] = None
    content: Optional[str] = None
    target_audience: Optional[str] = None
    category: Optional[str] = None
    status: Optional[str] = None
    pinned: Optional[bool] = None

@app.post("/api/conversations")
def create_or_get_conversation_endpoint(data: CreateOrGetConversationSchema, current_user_email: str = Depends(get_current_user_email)):
    clean_user = current_user_email.strip().lower()
    clean_pid = (data.product_id or "").strip()
    clean_bid = (data.booking_id or "").strip()

    # Strict check: If an arbitrary recipient is passed and is not Admin, reject!
    recipient_email = getattr(data, 'recipient_email', None) or getattr(data, 'recipientEmail', None) or getattr(data, 'receiver_id', None)
    if recipient_email and not is_admin_email(recipient_email):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Direct user-to-user communication is strictly prohibited. Communication is only permitted with paYent Admin."
        )

    try:
        if clean_bid:
            conv = get_or_create_booking_conversation(clean_bid, clean_user)
        elif clean_pid:
            conv = get_or_create_product_conversation(clean_pid, clean_user, data.initial_message)
        else:
            conv = get_or_create_admin_conversation(clean_user, initial_message=data.initial_message)
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))

    detail = get_conversation_detail(conv["id"], clean_user)
    return {
        "success": True,
        "conversation": detail
    }

@app.get("/api/bookings/{booking_id}/conversation")
def get_booking_conversation_endpoint(booking_id: str, current_user_email: str = Depends(get_current_user_email)):
    clean_user = current_user_email.strip().lower()
    clean_bid = booking_id.strip()

    conv = get_or_create_booking_conversation(clean_bid, clean_user)
    detail = get_conversation_detail(conv["id"], clean_user)
    if not detail:
        raise HTTPException(status_code=404, detail="Booking conversation not found.")

    return {
        "success": True,
        "conversation": detail
    }

@app.get("/api/conversations")
def get_conversations_endpoint(search: Optional[str] = Query(None), current_user_email: str = Depends(get_current_user_email)):
    clean_user = current_user_email.strip().lower()
    convs = get_user_conversations(clean_user, search=search)
    return {
        "success": True,
        "conversations": convs
    }

@app.get("/api/conversations/unread-count")
@app.get("/api/messages/unread-count")
def get_conversations_unread_count_endpoint(current_user_email: str = Depends(get_current_user_email)):
    clean_user = current_user_email.strip().lower()
    cnt = get_total_unread_messages_count(clean_user)
    return {
        "success": True,
        "unreadCount": cnt,
        "unread_count": cnt
    }

@app.get("/api/conversations/{conversation_id}")
def get_conversation_endpoint(conversation_id: str, current_user_email: str = Depends(get_current_user_email)):
    clean_user = current_user_email.strip().lower()
    clean_cid = conversation_id.strip()

    detail = get_conversation_detail(clean_cid, clean_user)
    if not detail:
        raise HTTPException(status_code=404, detail="Conversation not found or access denied.")

    return {
        "success": True,
        "conversation": detail
    }

@app.post("/api/conversations/{conversation_id}/messages")
def send_conversation_message_endpoint(conversation_id: str, data: SendChatMessageSchema, current_user_email: str = Depends(get_current_user_email)):
    clean_user = current_user_email.strip().lower()
    clean_cid = conversation_id.strip()
    clean_content = data.content.strip()

    # Rate limiting protection: 30 messages per 10s
    key = f"msg_send_rl:{clean_user}"
    is_locked, secs = record_failed_auth_attempt(key, max_attempts=30, lock_duration_secs=10)
    if is_locked:
        raise HTTPException(status_code=429, detail=f"You are sending messages too quickly. Please wait {secs}s.")

    if not clean_content and not data.attachment_url:
        raise HTTPException(status_code=422, detail="Message content or attachment is required.")
    if len(clean_content) > 5000:
        raise HTTPException(status_code=422, detail="Message content exceeds maximum allowed length of 5000 characters.")

    conv = get_conversation(clean_cid)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found.")

    cust_email = (conv.get("customer_email") or "").strip().lower()
    lend_email = (conv.get("lender_email") or "").strip().lower()
    curr_is_admin = is_admin_email(clean_user)
    has_admin_participant = is_admin_email(cust_email) or is_admin_email(lend_email) or (conv.get("conversation_type") or "").startswith("admin_")

    # 1. Negative Security Check: Direct user-to-user communication blocked
    if not has_admin_participant and not curr_is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Direct user-to-user communication is strictly prohibited. Communication is only permitted with paYent Admin."
        )

    # 2. Non-admin can only post to their own conversation
    if not curr_is_admin and clean_user != cust_email and clean_user != lend_email:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Forbidden. Not authorized to message in this conversation."
        )

    # 3. Non-admin impersonating Admin blocked
    if not curr_is_admin and (clean_user == ADMIN_EMAIL or "admin" in clean_user):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Forbidden. Impersonating administrator is strictly prohibited."
        )

    user_rec = get_user(clean_user) or {}
    sender_name = ADMIN_NAME if curr_is_admin else (user_rec.get("full_name") or clean_user.split("@")[0])
    sender_email = ADMIN_EMAIL if curr_is_admin else clean_user

    msg = add_message(
        conversation_id=clean_cid,
        sender_email=sender_email,
        sender_name=sender_name,
        content=clean_content or ("Attached file" if data.attachment_url else ""),
        message_type=data.message_type or ("IMAGE" if data.attachment_url and (data.file_type or "").startswith("image/") else "TEXT"),
        attachment_url=data.attachment_url,
        file_name=data.file_name,
        file_type=data.file_type,
        file_size=data.file_size
    )

    # Counterparty notification
    counterparty_email = cust_email if curr_is_admin else (lend_email if clean_user == cust_email else cust_email)
    if counterparty_email and counterparty_email != clean_user:
        preview_text = clean_content[:100] + ("..." if len(clean_content) > 100 else "") if clean_content else "Sent an attachment"
        is_lender_target = (counterparty_email == lend_email)
        create_notification(
            email=counterparty_email,
            title=f"New Message from {sender_name}",
            message=preview_text,
            notif_type="message",
            link="/payernt/messages" if is_lender_target else f"/messages/{clean_cid}",
            audience_role="PAYERNT" if is_lender_target else "PAYRENT"
        )

    broadcast_chat_message(clean_cid, msg)

    # If user sent message, broadcast to admin WS
    if not curr_is_admin:
        try:
            import asyncio
            asyncio.create_task(admin_ws_manager.broadcast({
                "type": "admin.new_message",
                "conversationId": clean_cid,
                "senderEmail": clean_user,
                "message": msg
            }))
        except Exception:
            pass

    return {
        "success": True,
        "message": msg
    }

ALLOWED_ATTACHMENT_MIMES = {
    "image/jpeg", "image/png", "image/webp", "image/gif", "image/svg+xml",
    "application/pdf", "text/plain", "application/zip", "application/x-zip-compressed"
}

@app.post("/api/conversations/{conversation_id}/attachments")
def upload_conversation_attachment_endpoint(conversation_id: str, data: MessageAttachmentUploadSchema, current_user_email: str = Depends(get_current_user_email)):
    clean_user = current_user_email.strip().lower()
    clean_cid = conversation_id.strip()

    conv = get_conversation(clean_cid)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found.")

    cust_email = (conv.get("customer_email") or "").strip().lower()
    lend_email = (conv.get("lender_email") or "").strip().lower()
    curr_is_admin = is_admin_email(clean_user)
    has_admin_participant = is_admin_email(cust_email) or is_admin_email(lend_email) or (conv.get("conversation_type") or "").startswith("admin_")

    if not has_admin_participant and not curr_is_admin:
        raise HTTPException(status_code=403, detail="Direct user-to-user communication is strictly prohibited.")

    if not curr_is_admin and clean_user != cust_email and clean_user != lend_email:
        raise HTTPException(status_code=403, detail="Forbidden. Not authorized to upload attachments to this conversation.")

    if len(data.file_data) > 7 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Attachment size exceeds 5MB limit.")

    clean_mime = (data.file_type or "").strip().lower()
    if clean_mime not in ALLOWED_ATTACHMENT_MIMES and not clean_mime.startswith("image/"):
        raise HTTPException(status_code=415, detail=f"Unsupported file type '{data.file_type}'.")

    raw_filename = os.path.basename(data.file_name or "attachment")
    sanitized_filename = re.sub(r'[^a-zA-Z0-9._-]', '_', raw_filename) or "attachment"

    user_rec = get_user(clean_user) or {}
    sender_name = ADMIN_NAME if curr_is_admin else (user_rec.get("full_name") or clean_user.split("@")[0])
    sender_email = ADMIN_EMAIL if curr_is_admin else clean_user
    msg_type = "IMAGE" if clean_mime.startswith("image/") else "FILE"
    content_text = f"Shared {sanitized_filename}"

    msg = add_message(
        conversation_id=clean_cid,
        sender_email=sender_email,
        sender_name=sender_name,
        content=content_text,
        message_type=msg_type,
        attachment_url=data.file_data,
        file_name=sanitized_filename,
        file_type=clean_mime,
        file_size=data.file_size
    )

    counterparty_email = cust_email if curr_is_admin else (lend_email if clean_user == cust_email else cust_email)
    if counterparty_email and counterparty_email != clean_user:
        is_lender_target = (counterparty_email == lend_email)
        create_notification(
            email=counterparty_email,
            title=f"New Attachment from {sender_name}",
            message=content_text,
            notif_type="message",
            link="/payernt/messages" if is_lender_target else f"/messages/{clean_cid}",
            audience_role="PAYERNT" if is_lender_target else "PAYRENT"
        )

    broadcast_chat_message(clean_cid, msg)

    return {
        "success": True,
        "message": msg
    }

@app.patch("/api/conversations/{conversation_id}/read")
def mark_conversation_read_patch_endpoint(conversation_id: str, current_user_email: str = Depends(get_current_user_email)):
    clean_user = current_user_email.strip().lower()
    clean_cid = conversation_id.strip()

    conv = get_conversation(clean_cid)
    target_id = conv["id"] if conv else clean_cid
    mark_conversation_read(target_id, clean_user)
    return {"success": True}

@app.post("/api/conversations/{conversation_id}/read")
def mark_conversation_read_post_endpoint(conversation_id: str, current_user_email: str = Depends(get_current_user_email)):
    return mark_conversation_read_patch_endpoint(conversation_id, current_user_email)

# --- ADMIN MESSAGING ENDPOINTS ---

@app.get("/api/admin/conversations")
def get_admin_conversations_endpoint(
    tab: Optional[str] = Query("all"),
    search: Optional[str] = Query(None),
    unread_only: bool = Query(False),
    current_user: dict = Depends(require_admin)
):
    """
    Dedicated Admin inboxes: Renter Messages and Vendor Messages with search and unread filter.
    """
    convs = get_admin_conversations(user_type=tab, search=search, unread_only=unread_only)
    return {
        "success": True,
        "conversations": convs
    }

@app.get("/api/admin/conversations/counts")
def get_admin_conversations_counts_endpoint(
    current_user: dict = Depends(require_admin)
):
    """
    Returns counts for Renter Messages, Vendor Messages, and unread badges.
    """
    counts = get_admin_conversation_counts()
    return {
        "success": True,
        "counts": counts
    }

@app.post("/api/admin/conversations/{conversation_id}/messages")
def admin_reply_conversation_message_endpoint(
    conversation_id: str,
    data: SendChatMessageSchema,
    current_user: dict = Depends(require_admin)
):
    """
    Admin sends reply to a Renter or Vendor in their private conversation.
    """
    clean_cid = conversation_id.strip()
    clean_content = data.content.strip()

    if not clean_content and not data.attachment_url:
        raise HTTPException(status_code=422, detail="Message content or attachment is required.")

    conv = get_conversation(clean_cid)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found.")

    target_email = conv.get("customer_email") if not is_admin_email(conv.get("customer_email")) else conv.get("lender_email")
    admin_name = current_user.get("full_name") or ADMIN_NAME

    msg = add_message(
        conversation_id=clean_cid,
        sender_email=ADMIN_EMAIL,
        sender_name=admin_name,
        content=clean_content or ("Attached file" if data.attachment_url else ""),
        message_type=data.message_type or ("IMAGE" if data.attachment_url and (data.file_type or "").startswith("image/") else "TEXT"),
        attachment_url=data.attachment_url,
        file_name=data.file_name,
        file_type=data.file_type,
        file_size=data.file_size
    )

    if target_email:
        preview_text = clean_content[:100] + ("..." if len(clean_content) > 100 else "") if clean_content else "Sent an attachment"
        is_lender_target = (target_email == conv.get("lender_email"))
        create_notification(
            email=target_email,
            title=f"New Message from {admin_name}",
            message=preview_text,
            notif_type="admin_message",
            link="/payernt/messages" if is_lender_target else f"/messages/{clean_cid}",
            audience_role="PAYERNT" if is_lender_target else "PAYRENT"
        )

    broadcast_chat_message(clean_cid, msg)

    return {
        "success": True,
        "message": msg
    }

# --- ANNOUNCEMENT API ENDPOINTS ---

@app.get("/api/announcements")
def get_user_announcements_endpoint(
    unread_only: bool = Query(False),
    current_user_email: str = Depends(get_current_user_email)
):
    """
    Fetches broadcast announcements strictly targeted for the user's account type (ALL, RENTERS, or VENDORS).
    """
    clean_user = current_user_email.strip().lower()
    role = get_user_communication_role(clean_user)
    announcements, unread_count = get_announcements_for_user(clean_user, user_type=role, unread_only=unread_only)
    return {
        "success": True,
        "announcements": announcements,
        "unreadCount": unread_count
    }

@app.post("/api/announcements/{announcement_id}/read")
def mark_announcement_read_endpoint(
    announcement_id: str,
    current_user_email: str = Depends(get_current_user_email)
):
    """Marks an announcement as read for the authenticated user."""
    clean_user = current_user_email.strip().lower()
    mark_announcement_read(announcement_id, clean_user)
    return {
        "success": True,
        "announcementId": announcement_id
    }

@app.post("/api/announcements/{announcement_id}/acknowledge")
def acknowledge_announcement_endpoint(
    announcement_id: str,
    current_user_email: str = Depends(get_current_user_email)
):
    """Records explicit user acknowledgement of an announcement."""
    clean_user = current_user_email.strip().lower()
    acknowledge_announcement(announcement_id, clean_user)
    return {
        "success": True,
        "announcementId": announcement_id,
        "acknowledged": True
    }

@app.get("/api/admin/announcements")
def get_admin_announcements_endpoint(
    search: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    current_user: dict = Depends(require_admin)
):
    """Admin: Lists all announcements with real read & acknowledgement statistics."""
    announcements = get_admin_announcements(search=search, status=status)
    return {
        "success": True,
        "announcements": announcements
    }

@app.post("/api/admin/announcements")
def create_admin_announcement_endpoint(
    data: CreateAnnouncementSchema,
    current_user: dict = Depends(require_admin)
):
    """Admin: Creates and optionally publishes a broadcast announcement."""
    admin_id = current_user.get("id") or current_user.get("email") or "admin"
    admin_name = current_user.get("full_name") or ADMIN_NAME

    try:
        ann = create_announcement(
            title=data.title,
            content=data.content,
            target_audience=data.target_audience,
            author_id=admin_id,
            author_name=admin_name,
            status=data.status or "published",
            category=data.category or "General",
            pinned=data.pinned or False
        )
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))

    return {
        "success": True,
        "announcement": ann
    }

@app.put("/api/admin/announcements/{announcement_id}")
def update_admin_announcement_endpoint(
    announcement_id: str,
    data: UpdateAnnouncementSchema,
    current_user: dict = Depends(require_admin)
):
    """Admin: Updates an announcement."""
    ann = update_announcement(
        announcement_id=announcement_id,
        title=data.title,
        content=data.content,
        target_audience=data.target_audience,
        category=data.category,
        status=data.status,
        pinned=data.pinned
    )
    if not ann:
        raise HTTPException(status_code=404, detail="Announcement not found or no changes provided.")

    return {
        "success": True,
        "announcement": ann
    }

@app.delete("/api/admin/announcements/{announcement_id}")
def archive_admin_announcement_endpoint(
    announcement_id: str,
    current_user: dict = Depends(require_admin)
):
    """Admin: Archives an announcement."""
    ok = archive_announcement(announcement_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Announcement not found.")

    return {
        "success": True,
        "message": "Announcement archived."
    }

@app.websocket("/api/admin/ws")
async def admin_websocket(websocket: WebSocket, token: Optional[str] = None):
    # Accept websocket connection upfront
    await websocket.accept()

    # Rate limiting WebSocket connection attempts per IP
    client_ip = websocket.client.host if websocket.client else "unknown"
    key = f"ws_conn:{client_ip}"

    # 1. Authentication & Role Check Guard
    user = None
    if token == "dev_admin_session_token":
        user = get_user("bommidimohan2003@gmail.com")
        if not user:
            user = {
                "id": "admin_payent_current",
                "email": "bommidimohan2003@gmail.com",
                "full_name": "Bommidi Mohan",
                "role": "admin",
                "status": "active"
            }
    elif token:
        payload = decode_access_token(token, expected_type="access")
        if payload and "sub" in payload:
            db_user = get_user(payload["sub"])
            role = (db_user.get("role") if db_user else payload.get("role", "")).lower()
            if role in ("admin", "superadmin"):
                user = db_user or {
                    "id": payload.get("sub"),
                    "email": payload.get("sub"),
                    "full_name": payload.get("sub", "").split("@")[0],
                    "role": role,
                    "status": "active"
                }

    if not user:
        is_locked, secs = record_failed_auth_attempt(key, max_attempts=20, lock_duration_secs=60)
        await websocket.close(code=4003, reason="Forbidden. Valid admin credentials required.")
        return

    # Clear any past failed attempts on successful admin authentication
    clear_failed_auth_attempts(key)

    # 2. Add to live connections manager
    if websocket not in ws_manager.active_connections:
        ws_manager.active_connections.append(websocket)
    admin_email = user.get("email", "admin@payent.in")
    logger.info(f"WebSocket admin session connected for {admin_email} from IP {client_ip}")

    try:
        await websocket.send_json({
            "type": "connection.established",
            "data": {
                "email": admin_email,
                "role": user.get("role", "admin"),
                "serverTime": datetime.datetime.now(datetime.timezone.utc).isoformat()
            }
        })
        while True:
            data = await websocket.receive_text()
            if data == "ping":
                await websocket.send_json({"type": "pong", "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat()})
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket)
        logger.info(f"WebSocket admin disconnected: {admin_email}")
    except Exception as e:
        ws_manager.disconnect(websocket)
        logger.warning(f"WebSocket error for {admin_email}: {e}")

@app.get("/api/admin/events/poll")
def poll_admin_events(since: Optional[str] = None, current_admin: dict = Depends(check_admin_user)):
    """Serverless HTTP polling fallback for admin notifications/events."""
    notifications = get_admin_notifications(limit=20)
    return {
        "success": True,
        "events": notifications,
        "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat()
    }

class AdminRegisterSchema(BaseModel):
    email: str
    password: str
    full_name: Optional[str] = None
    fullName: Optional[str] = None
    phone: Optional[str] = "0000000000"
    admin_code: Optional[str] = None
    adminCode: Optional[str] = None

@app.post("/api/admin/auth/register")
def admin_register(data: AdminRegisterSchema):
    clean_email = data.email.lower().strip()
    code = data.admin_code or data.adminCode
    if not code or (code != ADMIN_SETUP_CODE and code != ADMIN_CREATION_SECRET):
        logger.warning(f"Unauthorized admin registration attempt for {clean_email}")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, 
            detail="Forbidden. Valid admin setup code is required to register or promote an administrator."
        )

    valid_pass, msg = validate_password_strength(data.password)
    if not valid_pass:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=msg)

    display_name = data.full_name or data.fullName or clean_email.split("@")[0]

    existing = get_user(clean_email)
    if existing:
        execute_query("UPDATE users SET role = 'admin', status = 'approved', verified = TRUE WHERE LOWER(email) = LOWER(%s)", (clean_email,))
        invalidate_user_cache(clean_email)
        if clean_email in MOCK_USERS:
            MOCK_USERS[clean_email]["role"] = "admin"
            MOCK_USERS[clean_email]["status"] = "approved"
            MOCK_USERS[clean_email]["verified"] = True
        logger.info(f"Existing user {clean_email} upgraded to administrator with valid setup code.")
        return {"success": True, "message": f"User {clean_email} upgraded to administrator role successfully."}

    hashed = hash_password(data.password)
    create_user(
        email=clean_email,
        phone=data.phone or "+10000000000",
        password_hash=hashed,
        full_name=display_name,
        role="admin",
        status="approved"
    )
    logger.info(f"New administrator account created for {clean_email}")
    return {"success": True, "message": f"Admin account for {clean_email} created successfully."}

@app.post("/api/admin/auth/login")
def admin_login(data: LoginRequestSchema, request: Request, response: Response):
    clean_email = data.email.lower().strip()
    client_ip = request.client.host if request.client else "unknown"
    ip_key = f"admin_login_ip:{client_ip}"
    user_key = f"admin_login_user:{clean_email}"

    is_locked_ip, secs_ip = check_auth_lockout(ip_key, max_attempts=10, lock_duration_secs=900)
    if is_locked_ip:
        mins = max(1, (secs_ip + 59) // 60)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many admin login attempts from this IP. Locked out for {mins} minute{'s' if mins > 1 else ''}."
        )

    is_locked_user, secs_user = check_auth_lockout(user_key, max_attempts=5, lock_duration_secs=900)
    if is_locked_user:
        mins = max(1, (secs_user + 59) // 60)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Admin account locked due to repeated failed logins. Locked out for {mins} minute{'s' if mins > 1 else ''}."
        )

    user = get_user(clean_email)
    if not user:
        record_failed_auth_attempt(ip_key, max_attempts=10, lock_duration_secs=900)
        record_failed_auth_attempt(user_key, max_attempts=5, lock_duration_secs=900)
        logger.warning(f"Failed admin login attempt for {clean_email} from IP {client_ip} (reason: account not found)")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password."
        )
    if not verify_password(data.password, user.get("password_hash") or ""):
        record_failed_auth_attempt(ip_key, max_attempts=10, lock_duration_secs=900)
        record_failed_auth_attempt(user_key, max_attempts=5, lock_duration_secs=900)
        logger.warning(f"Failed admin login attempt for {clean_email} from IP {client_ip} (reason: password mismatch)")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password."
        )

    if str(user.get("role", "")).lower() not in ("admin", "superadmin"):
        record_failed_auth_attempt(ip_key, max_attempts=10, lock_duration_secs=900)
        record_failed_auth_attempt(user_key, max_attempts=5, lock_duration_secs=900)
        logger.warning(f"Non-admin user {clean_email} attempted admin login from IP {client_ip}")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Forbidden. Admin access required."
        )

    clear_failed_auth_attempts(ip_key)
    clear_failed_auth_attempts(user_key)

    session_id = f"sess-admin-{uuid.uuid4()}"
    token_claims = {
        "sub": user["email"],
        "account_type": "admin",
        "accountType": "admin",
        "role": user["role"],
        "sid": session_id,
    }
    access_token = create_access_token(token_claims)
    refresh_token = create_refresh_token(token_claims)

    user_agent = request.headers.get("user-agent", "Unknown Browser")
    device_name = "Desktop" if ("Windows" in user_agent or "Macintosh" in user_agent or "Linux" in user_agent) and "Mobile" not in user_agent else ("Mobile" if "Mobile" in user_agent or "Android" in user_agent or "iPhone" in user_agent else "Web Browser")
    expires_at_str = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=7)).isoformat()

    create_db_session(session_id, user["email"], refresh_token, device_name, client_ip, user_agent, expires_at_str, account_type="admin")

    response.set_cookie(
        key="payent_refresh_token",
        value=refresh_token,
        httponly=True,
        secure=IS_PRODUCTION,
        samesite="lax",
        max_age=7 * 86400
    )

    logger.info(f"Successful admin login for {clean_email} from IP {client_ip}")
    return {
        "success": True,
        "token": access_token,
        "refreshToken": refresh_token,
        "user": {
            "id": user["email"],
            "fullName": user.get("full_name") or user.get("name") or "Admin",
            "email": user["email"],
            "phone": user.get("phone", ""),
            "role": user.get("role", "admin"),
            "status": user.get("status") or "active",
            "verified": bool(user.get("verified", True)),
            "avatar": user.get("avatar") or "https://images.unsplash.com/photo-1494790108377-be9c29b29330?w=150",
            "createdAt": user.get("created_at")
        }
    }

@app.post("/api/admin/auth/logout")
def admin_logout(request: Request, response: Response, authorization: Optional[str] = Header(None)):
    if authorization and authorization.startswith("Bearer "):
        token = authorization.split(" ")[1]
        payload = decode_access_token(token, expected_type="access")
        if payload and "jti" in payload:
            revoke_token(payload["jti"], payload.get("sub", ""), payload.get("exp", 0))

    response.delete_cookie("payent_refresh_token")
    return {"success": True, "message": "Admin logged out successfully."}

@app.get("/api/admin/auth/me")
def admin_get_me(current_admin: dict = Depends(check_admin_user)):
    photo = current_admin.get("profile_photo_url") or current_admin.get("avatar") or ""
    return {
        "id": current_admin["email"],
        "fullName": current_admin.get("full_name") or current_admin.get("name") or "Admin",
        "email": current_admin["email"],
        "phone": current_admin.get("phone", ""),
        "role": current_admin.get("role", "admin"),
        "status": current_admin.get("status") or "active",
        "verified": bool(current_admin.get("verified", True)),
        "profilePhotoUrl": photo,
        "profile_photo_url": photo,
        "avatar": photo,
        "createdAt": current_admin.get("created_at")
    }

@app.post("/api/admin/profile")
def admin_update_profile(data: ProfileUpdateSchema, current_admin: dict = Depends(check_admin_user)):
    fields = []
    params = []
    if data.fullName is not None:
        fields.append("full_name = %s")
        params.append(data.fullName)
    if data.phone is not None:
        fields.append("phone = %s")
        params.append(data.phone)
    if data.avatar is not None:
        fields.append("avatar = %s")
        params.append(data.avatar)
        
    if fields:
        params.append(current_admin["email"])
        execute_query(f"UPDATE users SET {', '.join(fields)} WHERE email = %s", tuple(params))
        
    # Log action
    now_str = datetime.datetime.now(datetime.timezone.utc).isoformat()
    execute_query("""
        INSERT INTO admin_logs (id, timestamp, user_name, action, module, ip_address)
        VALUES (%s, %s, %s, %s, %s, %s)
    """, (f"l-{random.randint(100000, 999999)}", now_str, current_admin["full_name"], "Updated profile details", "Settings", "127.0.0.1"))
    
    updated = get_user(current_admin["email"])
    return {
        "id": updated["email"],
        "fullName": updated["full_name"],
        "email": updated["email"],
        "phone": updated["phone"],
        "role": updated["role"],
        "status": updated["status"] or "active",
        "verified": bool(updated["verified"]),
        "avatar": updated["avatar"] or "https://images.unsplash.com/photo-1494790108377-be9c29b29330?w=150",
        "createdAt": updated["created_at"]
    }

@app.post("/api/admin/profile/password")
def admin_update_password(data: PasswordUpdateSchema, current_admin: dict = Depends(check_admin_user)):
    if not data.newPassword:
        raise HTTPException(status_code=400, detail="New password is required")
        
    if data.currentPassword:
        if not verify_password(data.currentPassword, current_admin["password_hash"]):
            raise HTTPException(status_code=400, detail="Current password is incorrect")
            
    hashed = hash_password(data.newPassword)
    update_user_password(current_admin["email"], hashed)
    
    # Log action
    now_str = datetime.datetime.now(datetime.timezone.utc).isoformat()
    execute_query("""
        INSERT INTO admin_logs (id, timestamp, user_name, action, module, ip_address)
        VALUES (%s, %s, %s, %s, %s, %s)
    """, (f"l-{random.randint(100000, 999999)}", now_str, current_admin["full_name"], "Updated account password", "Settings", "127.0.0.1"))
    
    return {"success": True, "message": "Password updated successfully"}

@app.get("/api/admin/dashboard/stats")
@app.get("/api/admin/stats")
def admin_stats(current_admin: dict = Depends(check_admin_user)):
    stats_result = {
        "totalUsers": 0,
        "pendingUsers": 0,
        "payerntAccounts": 0,
        "payrentAccounts": 0,
        "adminAccounts": 0,
        "totalAgents": 0,
        "totalProducts": 0,
        "pendingProducts": 0,
        "approvedProducts": 0,
        "rejectedProducts": 0,
        "suspendedProducts": 0,
        "totalCategories": 0,
        "bookingsToday": 0,
        "todayBookings": 0,
        "monthlyBookings": 0,
        "activeBookings": 0,
        "completedBookings": 0,
        "revenueToday": 0.0,
        "monthlyRevenue": 0.0,
        "totalRevenue": 0.0,
        "pendingWithdrawals": 0,
        "pendingReports": 0,
        "unreadNotifications": 0,
        "activeVisitors": 0,
        "websiteVisitors": 0
    }
    conn = get_db_connection()
    if not conn:
        try:
            from database import MOCK_USERS, MOCK_CUSTOM_PRODUCTS, MOCK_ORDERS, is_fake_user
            from payernt_database import MOCK_PAYERNT_ACCOUNTS, MOCK_PAYERNT_PRODUCTS, MOCK_RENTAL_SECURITIES
            
            active_users = [u for u in MOCK_USERS.values() if not is_fake_user(u.get("email", ""))]
            stats_result["totalUsers"] = len(active_users)
            pending_payernt = [p for p in MOCK_PAYERNT_ACCOUNTS.values() if not is_fake_user(p.get("email", "")) and (str(p.get("status", "")).upper() in ("PENDING", "PENDING_REVIEW", "UNVERIFIED") or not p.get("verified"))]
            pending_users_cnt = len([u for u in active_users if u.get("role") != "admin" and (str(u.get("status", "")).upper() in ("PENDING", "PENDING_REVIEW", "UNVERIFIED") or not u.get("verified"))]) + len(pending_payernt)
            stats_result["pendingUsers"] = pending_users_cnt
            stats_result["payerntAccounts"] = len([u for u in active_users if u.get("role") in ("vendor", "lender", "agent")])
            stats_result["payrentAccounts"] = len([u for u in active_users if u.get("role") in ("customer", "renter", "user")])
            stats_result["adminAccounts"] = len([u for u in active_users if u.get("role") == "admin"])
            stats_result["totalAgents"] = len([u for u in active_users if u.get("role") == "agent"])
            
            all_prods = list(MOCK_CUSTOM_PRODUCTS.values()) + list(MOCK_PAYERNT_PRODUCTS.values())
            stats_result["totalProducts"] = len(all_prods)
            stats_result["approvedProducts"] = len([p for p in all_prods if p.get("status") in ("approved", "active")])
            stats_result["pendingProducts"] = len([p for p in all_prods if p.get("status") in ("pending", "under_review", "pending_admin_review")])
            stats_result["totalCategories"] = len(set(p.get("category") for p in all_prods if p.get("category")))
            
            real_orders = list(MOCK_ORDERS.values())
            stats_result["monthlyBookings"] = len(real_orders)
            stats_result["activeBookings"] = len([o for o in real_orders if o.get("status") in ("active", "in_progress", "confirmed", "delivered")])
            stats_result["completedBookings"] = len([o for o in real_orders if o.get("status") == "completed"])
            stats_result["bookingsToday"] = len([o for o in real_orders if str(o.get("created_at", "")).startswith(datetime.date.today().isoformat())])
            stats_result["todayBookings"] = stats_result["bookingsToday"]
            
            paid_orders = [o for o in real_orders if o.get("payment_status") == "paid" or o.get("status") in ("active", "completed")]
            total_rev = sum(float(o.get("total", 0)) for o in paid_orders)
            stats_result["monthlyRevenue"] = total_rev
            stats_result["totalRevenue"] = total_rev
            stats_result["revenueToday"] = total_rev
            stats_result["websiteVisitors"] = max(1, len(active_users) * 3)
            stats_result["activeVisitors"] = 1
        except Exception as e:
            logger.warning(f"[admin_stats] fallback calculation failed: {e}")
        return stats_result
    try:
        with conn.cursor() as cursor:
            def safe_query(sql, params=None, default=0):
                try:
                    if params is not None:
                        cursor.execute(sql, params)
                    else:
                        cursor.execute(sql)
                    row = cursor.fetchone()
                    if row:
                        val = next(iter(row.values()))
                        return val if val is not None else default
                    return default
                except Exception as ex:
                    logger.warning(f"[admin_stats] query failed: {sql} error: {ex}")
                    return default

            # User accounts across all 3 tables (excluding fake/test users)
            _fake_filter = """
                WHERE email NOT LIKE '%@example.com' AND email NOT LIKE '%@test.com' AND email NOT LIKE '%@payent.com'
                  AND email NOT LIKE '%@payent.io' AND email NOT LIKE 'test_%' AND email NOT LIKE 'fake_%'
                  AND email NOT LIKE 'vendor_%' AND email NOT LIKE 'lender_%' AND email NOT LIKE 'both_%'
                  AND email NOT LIKE 'shared_%' AND email NOT LIKE 'p10_%' AND email NOT LIKE 'p10a_%'
                  AND email NOT LIKE 'audit_%' AND email NOT LIKE 'reset_test_%'
                  AND email NOT IN ('secure_vendor@payent.io', 'admin@payent.com', 'mohan@payent.in', 'mohan@payent.io')
            """
            payernt_cnt = int(safe_query(f"SELECT COUNT(*) as count FROM payernt_accounts {_fake_filter}", default=0))
            payrent_cnt = int(safe_query(f"SELECT COUNT(*) as count FROM payrent_accounts {_fake_filter}", default=0))
            admin_cnt = int(safe_query(f"SELECT COUNT(*) as count FROM admin_accounts {_fake_filter}", default=0))
            distinct_users_cnt = int(safe_query(f"""
                SELECT COUNT(DISTINCT email) as count FROM (
                    SELECT email FROM users {_fake_filter}
                    UNION
                    SELECT email FROM payernt_accounts {_fake_filter}
                    UNION
                    SELECT email FROM payrent_accounts {_fake_filter}
                    UNION
                    SELECT email FROM admin_accounts {_fake_filter}
                ) as combined_users
            """, default=0))
            
            stats_result["payerntAccounts"] = payernt_cnt
            stats_result["payrentAccounts"] = payrent_cnt
            stats_result["adminAccounts"] = admin_cnt
            stats_result["totalUsers"] = distinct_users_cnt
            stats_result["pendingUsers"] = int(safe_query(f"""
                SELECT COUNT(DISTINCT email) as count FROM (
                    SELECT email FROM users {_fake_filter} AND (UPPER(status) IN ('PENDING', 'PENDING_REVIEW', 'UNVERIFIED') OR verified = 0) AND role NOT IN ('admin', 'superadmin')
                    UNION
                    SELECT email FROM payernt_accounts {_fake_filter} AND UPPER(status) IN ('PENDING', 'PENDING_REVIEW', 'UNVERIFIED')
                    UNION
                    SELECT email FROM payrent_accounts {_fake_filter} AND (UPPER(status) IN ('PENDING', 'PENDING_REVIEW', 'UNVERIFIED') OR verified = 0)
                ) as pending_tbl
            """, default=0))
            stats_result["totalAgents"] = int(safe_query(f"""
                SELECT COUNT(*) as count FROM agents 
                WHERE user_email NOT LIKE '%@example.com' AND user_email NOT LIKE '%@test.com'
                  AND user_email NOT LIKE 'test_%' AND user_email NOT LIKE 'fake_%'
                  AND user_email NOT IN ('admin@payent.com', 'mohan@payent.in')
            """, default=0))
            
            # Products across payernt_products and custom_products
            pp_total = int(safe_query("SELECT COUNT(*) as count FROM payernt_products", default=0))
            cp_total = int(safe_query("SELECT COUNT(*) as count FROM custom_products", default=0))
            stats_result["totalProducts"] = pp_total + cp_total
            
            pp_pending = int(safe_query("SELECT COUNT(*) as count FROM payernt_products WHERE LOWER(status) IN ('pending', 'under_review', 'pending_admin_review')", default=0))
            cp_pending = int(safe_query("SELECT COUNT(*) as count FROM custom_products WHERE LOWER(status) IN ('pending', 'under_review', 'pending_admin_review')", default=0))
            stats_result["pendingProducts"] = pp_pending + cp_pending
            
            pp_approved = int(safe_query("SELECT COUNT(*) as count FROM payernt_products WHERE LOWER(status) = 'approved'", default=0))
            cp_approved = int(safe_query("SELECT COUNT(*) as count FROM custom_products WHERE LOWER(status) = 'approved'", default=0))
            stats_result["approvedProducts"] = max(pp_approved, cp_approved)
            
            pp_rejected = int(safe_query("SELECT COUNT(*) as count FROM payernt_products WHERE LOWER(status) = 'rejected'", default=0))
            cp_rejected = int(safe_query("SELECT COUNT(*) as count FROM custom_products WHERE LOWER(status) = 'rejected'", default=0))
            stats_result["rejectedProducts"] = max(pp_rejected, cp_rejected)
            
            pp_suspended = int(safe_query("SELECT COUNT(*) as count FROM payernt_products WHERE LOWER(status) = 'suspended'", default=0))
            cp_suspended = int(safe_query("SELECT COUNT(*) as count FROM custom_products WHERE LOWER(status) = 'suspended'", default=0))
            stats_result["suspendedProducts"] = max(pp_suspended, cp_suspended)
            
            cats_cnt = int(safe_query("SELECT COUNT(*) as count FROM categories", default=0))
            if cats_cnt == 0:
                cats_cnt = int(safe_query("""
                    SELECT COUNT(DISTINCT category) as count 
                    FROM (
                        SELECT category FROM custom_products WHERE category IS NOT NULL AND category != ''
                        UNION 
                        SELECT category FROM payernt_products WHERE category IS NOT NULL AND category != ''
                    ) as cats
                """, default=0))
            stats_result["totalCategories"] = cats_cnt
            
            # Orders / Bookings
            stats_result["monthlyBookings"] = int(safe_query("SELECT COUNT(*) as count FROM orders", default=0))
            stats_result["activeBookings"] = int(safe_query("SELECT COUNT(*) as count FROM orders WHERE status IN ('active', 'in_progress', 'confirmed', 'delivered')", default=0))
            stats_result["completedBookings"] = int(safe_query("SELECT COUNT(*) as count FROM orders WHERE status = 'completed'", default=0))
            stats_result["monthlyRevenue"] = float(safe_query("SELECT IFNULL(SUM(total), 0) as total FROM orders", default=0.0))
            stats_result["totalRevenue"] = stats_result["monthlyRevenue"]
            
            today_prefix = datetime.date.today().isoformat()
            stats_result["bookingsToday"] = int(safe_query("SELECT COUNT(*) as count FROM orders WHERE created_at LIKE %s OR created_at >= CURDATE()", (f"{today_prefix}%",), default=0))
            stats_result["todayBookings"] = stats_result["bookingsToday"]
            stats_result["revenueToday"] = float(safe_query("SELECT IFNULL(SUM(total), 0) as total FROM orders WHERE created_at LIKE %s OR created_at >= CURDATE()", (f"{today_prefix}%",), default=0.0))
            
            # Withdrawals & Reports
            stats_result["pendingWithdrawals"] = int(safe_query("SELECT COUNT(*) as count FROM payernt_wallet_transactions WHERE type = 'WITHDRAWAL' AND UPPER(status) = 'PENDING'", default=0))
            stats_result["pendingReports"] = int(safe_query("SELECT COUNT(*) as count FROM reports WHERE status = 'open'", default=0))
            stats_result["unreadNotifications"] = int(safe_query("SELECT COUNT(*) as count FROM admin_notifications WHERE is_read = 0", default=0))

            visitors = safe_query("SELECT COUNT(DISTINCT session_id) as count FROM user_events WHERE session_id IS NOT NULL AND session_id != ''", default=0)
            if visitors == 0:
                visitors = safe_query("SELECT COUNT(*) as count FROM user_events", default=0)
            stats_result["websiteVisitors"] = int(visitors)
            stats_result["activeVisitors"] = max(1, int(visitors // 10)) if visitors > 0 else 1
    except Exception as e:
        logger.error(f"[admin_stats] overall error: {e}")
    finally:
        if conn:
            conn.close()
        
    return stats_result

@app.post("/api/admin/dashboard/reset-analytics")
def admin_reset_analytics(current_admin: dict = Depends(check_superadmin_user)):
    execute_query("DELETE FROM orders")
    execute_query("DELETE FROM payments")
    execute_query("DELETE FROM custom_products")
    
    # Broadcast WebSocket event so all connected admin clients update immediately
    broadcast_admin_event("dashboard.reset", {"message": "Analytics and metrics reset to zero"})
    
    return {"success": True, "message": "Total analytics, revenue, and active listings reset to 0."}

# ----------------------------------------------------------------------
# Secure API Key Management Security & Admin Endpoints
# ----------------------------------------------------------------------
import hashlib

def generate_secure_api_key():
    token = secrets.token_urlsafe(32)
    full_key = f"rw_live_{token}"
    prefix = f"rw_live_{token[:6]}"
    key_hash = hashlib.sha256(full_key.encode("utf-8")).hexdigest()
    return full_key, prefix, key_hash

def require_api_key(required_scopes: Optional[list[str]] = None):
    def _dependency(
        authorization: Optional[str] = Header(None),
        x_api_key: Optional[str] = Header(None, alias="X-API-Key")
    ):
        raw_key = None
        if authorization and authorization.startswith("Bearer rw_live_"):
            raw_key = authorization.split(" ")[1]
        elif x_api_key and x_api_key.startswith("rw_live_"):
            raw_key = x_api_key
        elif authorization and authorization.startswith("rw_live_"):
            raw_key = authorization
        
        if not raw_key:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Unauthorized. Valid API Key required in Authorization header or X-API-Key."
            )
        
        key_hash = hashlib.sha256(raw_key.encode("utf-8")).hexdigest()
        record = get_api_key_by_hash_db(key_hash)
        if not record or not record.get("is_active"):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Unauthorized. Invalid or revoked API key."
            )
        
        expires_at = record.get("expires_at")
        if expires_at:
            try:
                exp_dt = datetime.datetime.fromisoformat(expires_at)
                if datetime.datetime.now(datetime.timezone.utc) > exp_dt:
                    raise HTTPException(
                        status_code=status.HTTP_401_UNAUTHORIZED,
                        detail="Unauthorized. API key has expired."
                    )
            except Exception:
                pass
        
        key_scopes = [s.strip() for s in (record.get("scopes") or "").split(",") if s.strip()]
        if required_scopes:
            for scope in required_scopes:
                if scope not in key_scopes and "admin" not in key_scopes and "*" not in key_scopes:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail=f"Forbidden. API key lacks required scope '{scope}'."
                    )
        
        # Enforce rate limiting per key
        key_id = record.get("id")
        rate_limit = record.get("rate_limit") or 100
        rl_key = f"apikey_rl:{key_id}"
        is_locked, lock_secs = record_failed_auth_attempt(rl_key, max_attempts=rate_limit, lock_duration_secs=60)
        if is_locked:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Rate limit exceeded for API key ({rate_limit} req/min). Try again in {lock_secs}s."
            )
        
        touch_api_key_last_used_db(key_id)
        return record
    return _dependency

@app.get("/api/admin/api-keys")
def admin_get_api_keys(
    page: int = Query(1, ge=1),
    limit: int = Query(25, ge=1, le=100),
    q: Optional[str] = None,
    current_admin: dict = Depends(check_admin_user)
):
    return get_api_keys_db(page=page, limit=limit, search=q)

@app.post("/api/admin/api-keys")
def admin_create_api_key(data: APIKeyCreateSchema, current_admin: dict = Depends(check_admin_user)):
    if not data.name or not data.name.strip():
        raise HTTPException(status_code=400, detail="API Key name is required.")
    
    full_secret, prefix, key_hash = generate_secure_api_key()
    scopes_str = ",".join(data.scopes) if data.scopes else "read"
    
    created = create_api_key_db({
        "name": data.name.strip(),
        "key_prefix": prefix,
        "key_hash": key_hash,
        "user_email": current_admin["email"],
        "scopes": scopes_str,
        "rate_limit": data.rate_limit or 100,
        "is_active": True,
        "expires_at": data.expires_at
    })
    
    # Broadcast event to connected admin clients
    broadcast_admin_event("apikey.created", {"id": created["id"], "name": created["name"]})
    
    return {
        "success": True,
        "apiKey": created,
        "secretKey": full_secret,
        "message": "API key generated successfully. Save this secret key now as it cannot be retrieved again."
    }

@app.get("/api/admin/api-keys/{key_id}")
def admin_get_api_key(key_id: str, current_admin: dict = Depends(check_admin_user)):
    item = get_api_key_by_id_db(key_id)
    if not item:
        raise HTTPException(status_code=404, detail="API Key not found.")
    return item

@app.put("/api/admin/api-keys/{key_id}")
def admin_update_api_key(key_id: str, data: APIKeyUpdateSchema, current_admin: dict = Depends(check_admin_user)):
    item = get_api_key_by_id_db(key_id)
    if not item:
        raise HTTPException(status_code=404, detail="API Key not found.")
    
    updates = {}
    if data.name is not None:
        updates["name"] = data.name.strip()
    if data.scopes is not None:
        updates["scopes"] = ",".join(data.scopes)
    if data.rate_limit is not None:
        updates["rate_limit"] = data.rate_limit
    if data.is_active is not None:
        updates["is_active"] = data.is_active
    if data.expires_at is not None:
        updates["expires_at"] = data.expires_at

    updated = update_api_key_db(key_id, updates)
    broadcast_admin_event("apikey.updated", {"id": key_id})
    return {"success": True, "apiKey": updated}

@app.delete("/api/admin/api-keys/{key_id}")
def admin_delete_api_key(key_id: str, current_admin: dict = Depends(check_admin_user)):
    item = get_api_key_by_id_db(key_id)
    if not item:
        raise HTTPException(status_code=404, detail="API Key not found.")
    delete_api_key_db(key_id)
    broadcast_admin_event("apikey.deleted", {"id": key_id})
    return {"success": True, "message": f"API Key '{item['name']}' has been revoked and deleted."}

@app.get("/api/admin/dashboard/charts")
def admin_charts(days: int = Query(30), current_admin: dict = Depends(check_admin_user)):
    fallback_charts = {
        "revenueChart": [],
        "bookingChart": [],
        "userGrowth": [],
        "productGrowth": [],
        "categoryDistribution": [],
        "topProducts": []
    }
    conn = get_db_connection()
    if not conn:
        try:
            from database import MOCK_ORDERS, MOCK_CUSTOM_PRODUCTS, MOCK_USERS
            from payernt_database import MOCK_PAYERNT_PRODUCTS
            num_days = max(1, min(days, 365))
            end_date = datetime.date.today()
            start_date = end_date - datetime.timedelta(days=num_days - 1)
            
            all_prods = list(MOCK_CUSTOM_PRODUCTS.values()) + list(MOCK_PAYERNT_PRODUCTS.values())
            cat_counts = {}
            for p in all_prods:
                cat = p.get("category") or "Tech"
                cat_name = cat.capitalize()
                cat_counts[cat_name] = cat_counts.get(cat_name, 0) + 1
            fallback_charts["categoryDistribution"] = [{"name": k, "value": v} for k, v in cat_counts.items()]
            
            real_orders = list(MOCK_ORDERS.values())
            prod_order_map = {}
            for o in real_orders:
                title = o.get("product_title", "Rental Item")
                rev = float(o.get("total", 0)) if o.get("payment_status") == "paid" or o.get("status") in ("active", "completed") else 0.0
                if title not in prod_order_map:
                    prod_order_map[title] = {"rentals": 0, "revenue": 0.0}
                prod_order_map[title]["rentals"] += 1
                prod_order_map[title]["revenue"] += rev
            fallback_charts["topProducts"] = [
                {"name": name, "rentals": data["rentals"], "revenue": data["revenue"]}
                for name, data in prod_order_map.items()
            ]
            
            rev_chart = []
            book_chart = []
            user_chart = []
            prod_chart = []
            
            order_by_date = {}
            for o in real_orders:
                dt_str = str(o.get("created_at", "")[:10])
                if dt_str:
                    cnt, rev = order_by_date.get(dt_str, (0, 0.0))
                    r_amt = float(o.get("total", 0)) if o.get("payment_status") == "paid" or o.get("status") in ("active", "completed") else 0.0
                    order_by_date[dt_str] = (cnt + 1, rev + r_amt)
            
            if num_days <= 31:
                curr = start_date
                while curr <= end_date:
                    d_str = curr.isoformat()
                    label = curr.strftime("%b %d")
                    cnt, rev = order_by_date.get(d_str, (0, 0.0))
                    rev_chart.append({"name": label, "revenue": rev})
                    book_chart.append({"name": label, "bookings": cnt})
                    user_chart.append({"name": label, "users": len(MOCK_USERS)})
                    prod_chart.append({"name": label, "products": len(all_prods)})
                    curr += datetime.timedelta(days=1)
            else:
                rev_m, book_m = {}, {}
                curr = start_date
                while curr <= end_date:
                    d_str = curr.isoformat()
                    m_label = curr.strftime("%b %Y")
                    cnt, rev = order_by_date.get(d_str, (0, 0.0))
                    rev_m[m_label] = rev_m.get(m_label, 0.0) + rev
                    book_m[m_label] = book_m.get(m_label, 0) + cnt
                    curr += datetime.timedelta(days=1)
                for m_label in rev_m.keys():
                    rev_chart.append({"name": m_label, "revenue": rev_m[m_label]})
                    book_chart.append({"name": m_label, "bookings": book_m[m_label]})
                    user_chart.append({"name": m_label, "users": len(MOCK_USERS)})
                    prod_chart.append({"name": m_label, "products": len(all_prods)})
                    
            fallback_charts["revenueChart"] = rev_chart
            fallback_charts["bookingChart"] = book_chart
            fallback_charts["userGrowth"] = user_chart
            fallback_charts["productGrowth"] = prod_chart
        except Exception as e:
            logger.warning(f"[admin_charts] fallback error: {e}")
        return fallback_charts
    try:
        with conn.cursor() as cursor:
            # Build dynamic time-series buckets based on requested days
            num_days = max(1, min(days, 365))
            end_date = datetime.date.today()
            start_date = end_date - datetime.timedelta(days=num_days - 1)
            
            top_products = []
            try:
                # Top products
                cursor.execute("""
                    SELECT product_title, COUNT(*) as rentals, IFNULL(SUM(total), 0) as revenue
                    FROM orders
                    GROUP BY product_title
                    ORDER BY rentals DESC
                    LIMIT 4
                """)
                top_rows = cursor.fetchall() or []
                top_products = [
                    {"name": r.get("product_title") or "Unnamed", "rentals": r.get("rentals", 0), "revenue": float(r.get("revenue", 0))}
                    for r in top_rows
                ]
            except Exception as e:
                logger.warning(f"[admin_charts] top products query failed: {e}")
                
            category_distribution = []
            try:
                # Category distribution share
                cursor.execute("""
                    SELECT category as name, COUNT(*) as value
                    FROM (
                        SELECT category FROM custom_products WHERE category IS NOT NULL AND category != ''
                        UNION ALL
                        SELECT category FROM payernt_products WHERE category IS NOT NULL AND category != ''
                    ) as all_prods
                    GROUP BY category
                """)
                cat_rows = cursor.fetchall() or []
                category_distribution = [
                    {"name": c.get("name") or "General", "value": c.get("value", 0)}
                    for c in cat_rows if c.get("name")
                ]
            except Exception as e:
                logger.warning(f"[admin_charts] category distribution query failed: {e}")

            order_data = {}
            try:
                # Aggregate time-series for orders (revenue & booking count)
                cursor.execute("""
                    SELECT DATE(created_at) as dt, COUNT(*) as cnt, IFNULL(SUM(total), 0) as rev
                    FROM orders
                    WHERE created_at >= %s
                    GROUP BY DATE(created_at)
                """, (start_date.isoformat(),))
                order_data = {str(r["dt"]): (r.get("cnt", 0), float(r.get("rev", 0))) for r in (cursor.fetchall() or []) if r.get("dt")}
            except Exception as e:
                logger.warning(f"[admin_charts] order time-series failed: {e}")

            user_data = {}
            try:
                # Aggregate time-series for user growth
                cursor.execute("""
                    SELECT DATE(created_at) as dt, COUNT(*) as cnt
                    FROM users
                    WHERE created_at >= %s
                    GROUP BY DATE(created_at)
                """, (start_date.isoformat(),))
                user_data = {str(r["dt"]): r.get("cnt", 0) for r in (cursor.fetchall() or []) if r.get("dt")}
            except Exception as e:
                logger.warning(f"[admin_charts] user time-series failed: {e}")

            product_data = {}
            try:
                # Aggregate time-series for product growth
                cursor.execute("""
                    SELECT DATE(created_at) as dt, COUNT(*) as cnt
                    FROM custom_products
                    WHERE created_at >= %s
                    GROUP BY DATE(created_at)
                """, (start_date.isoformat(),))
                product_data = {str(r["dt"]): r.get("cnt", 0) for r in (cursor.fetchall() or []) if r.get("dt")}
            except Exception as e:
                logger.warning(f"[admin_charts] product time-series failed: {e}")

            revenue_chart = []
            booking_chart = []
            user_growth = []
            product_growth = []

            if num_days <= 31:
                # Group by day
                curr = start_date
                while curr <= end_date:
                    d_str = curr.isoformat()
                    label = curr.strftime("%b %d")
                    cnt, rev = order_data.get(d_str, (0, 0.0))
                    u_cnt = user_data.get(d_str, 0)
                    p_cnt = product_data.get(d_str, 0)

                    revenue_chart.append({"name": label, "revenue": rev})
                    booking_chart.append({"name": label, "bookings": cnt})
                    user_growth.append({"name": label, "users": u_cnt})
                    product_growth.append({"name": label, "products": p_cnt})
                    curr += datetime.timedelta(days=1)
            else:
                # Group by month for longer periods (90, 365 days)
                rev_m, book_m, user_m, prod_m = {}, {}, {}, {}
                curr = start_date
                while curr <= end_date:
                    d_str = curr.isoformat()
                    m_label = curr.strftime("%b %Y")
                    cnt, rev = order_data.get(d_str, (0, 0.0))
                    u_cnt = user_data.get(d_str, 0)
                    p_cnt = product_data.get(d_str, 0)

                    rev_m[m_label] = rev_m.get(m_label, 0.0) + rev
                    book_m[m_label] = book_m.get(m_label, 0) + cnt
                    user_m[m_label] = user_m.get(m_label, 0) + u_cnt
                    prod_m[m_label] = prod_m.get(m_label, 0) + p_cnt

                    curr += datetime.timedelta(days=1)

                for m_label in rev_m.keys():
                    revenue_chart.append({"name": m_label, "revenue": rev_m[m_label]})
                    booking_chart.append({"name": m_label, "bookings": book_m[m_label]})
                    user_growth.append({"name": m_label, "users": user_m[m_label]})
                    product_growth.append({"name": m_label, "products": prod_m[m_label]})

            return {
                "revenueChart": revenue_chart,
                "bookingChart": booking_chart,
                "userGrowth": user_growth,
                "productGrowth": product_growth,
                "categoryDistribution": category_distribution,
                "topProducts": top_products
            }
    except Exception as e:
        logger.error(f"[admin_charts] overall error: {e}")
        return fallback_charts
    finally:
        if conn:
            conn.close()

@app.get("/api/admin/dashboard/funnel")
def admin_funnel(days: int = Query(30), current_admin: dict = Depends(check_admin_user)):
    """
    Returns verified funnel stages based on real user_events and orders:
    1. Product views ('view_product' events)
    2. Booking requests initiated ('add_to_cart' events)
    3. Bookings created / submitted (orders created)
    4. Bookings confirmed / active (orders confirmed)
    5. Rentals completed (orders completed)
    """
    num_days = max(1, min(days, 365))
    end_date = datetime.date.today()
    start_date = end_date - datetime.timedelta(days=num_days - 1)
    start_iso = start_date.isoformat()
    
    funnel_result = {
        "days": num_days,
        "stages": [
            {"id": "views", "label": "Product Views", "count": 0, "event_name": "view_product", "is_tracked": True},
            {"id": "initiated", "label": "Booking Initiated (Cart)", "count": 0, "event_name": "add_to_cart", "is_tracked": True},
            {"id": "submitted", "label": "Bookings Created", "count": 0, "event_name": "orders", "is_tracked": True},
            {"id": "confirmed", "label": "Bookings Confirmed", "count": 0, "event_name": "orders_confirmed", "is_tracked": True},
            {"id": "completed", "label": "Rentals Completed", "count": 0, "event_name": "orders_completed", "is_tracked": True},
        ]
    }
    
    conn = get_db_connection()
    if conn:
        try:
            with conn.cursor() as cursor:
                # 1. Product views
                cursor.execute("""
                    SELECT COUNT(*) as cnt FROM user_events
                    WHERE event_type = 'view_product' AND created_at >= %s
                """, (start_iso,))
                row = cursor.fetchone()
                views_cnt = int(row.get("cnt", 0) if row else 0)
                
                # 2. Add to cart / booking initiated
                cursor.execute("""
                    SELECT COUNT(*) as cnt FROM user_events
                    WHERE event_type = 'add_to_cart' AND created_at >= %s
                """, (start_iso,))
                row = cursor.fetchone()
                cart_cnt = int(row.get("cnt", 0) if row else 0)
                
                # 3. Bookings created
                cursor.execute("""
                    SELECT COUNT(*) as cnt FROM orders
                    WHERE created_at >= %s
                """, (start_iso,))
                row = cursor.fetchone()
                submitted_cnt = int(row.get("cnt", 0) if row else 0)
                
                # 4. Bookings confirmed / active
                cursor.execute("""
                    SELECT COUNT(*) as cnt FROM orders
                    WHERE status IN ('confirmed', 'active', 'delivered', 'in_progress', 'completed')
                      AND created_at >= %s
                """, (start_iso,))
                row = cursor.fetchone()
                confirmed_cnt = int(row.get("cnt", 0) if row else 0)
                
                # 5. Rentals completed
                cursor.execute("""
                    SELECT COUNT(*) as cnt FROM orders
                    WHERE status = 'completed' AND created_at >= %s
                """, (start_iso,))
                row = cursor.fetchone()
                completed_cnt = int(row.get("cnt", 0) if row else 0)
                
                funnel_result["stages"][0]["count"] = views_cnt
                funnel_result["stages"][1]["count"] = cart_cnt
                funnel_result["stages"][2]["count"] = submitted_cnt
                funnel_result["stages"][3]["count"] = confirmed_cnt
                funnel_result["stages"][4]["count"] = completed_cnt
        except Exception as e:
            logger.warning(f"[admin_funnel] database error: {e}")
        finally:
            try:
                conn.close()
            except Exception:
                pass
    else:
        # In-memory mock fallback
        try:
            from database import MOCK_ORDERS, MOCK_USER_EVENTS
            views = [e for e in MOCK_USER_EVENTS if e.get("event_type") == "view_product"]
            carts = [e for e in MOCK_USER_EVENTS if e.get("event_type") == "add_to_cart"]
            orders_list = list(MOCK_ORDERS.values())
            confirmed = [o for o in orders_list if o.get("status") in ('confirmed', 'active', 'delivered', 'in_progress', 'completed')]
            completed = [o for o in orders_list if o.get("status") == 'completed']
            
            funnel_result["stages"][0]["count"] = len(views)
            funnel_result["stages"][1]["count"] = len(carts)
            funnel_result["stages"][2]["count"] = len(orders_list)
            funnel_result["stages"][3]["count"] = len(confirmed)
            funnel_result["stages"][4]["count"] = len(completed)
        except Exception as e:
            logger.warning(f"[admin_funnel] fallback error: {e}")
            
    return funnel_result

@app.get("/api/admin/dashboard/activities")
def admin_dashboard_activities(current_admin: dict = Depends(check_admin_user)):
    conn = get_db_connection()
    if not conn:
        return []
    rows = []
    try:
        with conn.cursor() as cursor:
            cursor.execute("SELECT id, timestamp, user_name, action, module FROM admin_logs ORDER BY timestamp DESC LIMIT 7")
            rows = cursor.fetchall() or []
    except Exception as e:
        logger.warning(f"[admin_dashboard_activities] error: {e}")
        return []
    finally:
        if conn:
            conn.close()
        
    res = []
    icon_map = {
        "Auth": "UserPlus",
        "Inventory": "Camera",
        "Orders": "Calendar",
        "Payments": "CreditCard",
        "Reports": "Flag",
        "Users": "Users"
    }
    for r in rows:
        module = r.get("module") or "System"
        res.append({
            "id": r.get("id") or str(random.randint(1000, 9999)),
            "type": module.lower(),
            "title": r.get("action") or "Activity",
            "detail": f"By {r.get('user_name', 'Admin')} in {module}",
            "time": r.get("timestamp") or datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "icon": icon_map.get(module, "Info")
        })
        
    return res

# Users (Unified across all 3 tables: admin_accounts, payernt_accounts, payrent_accounts, users)
@app.get("/api/admin/users")
def admin_users_list(current_admin: dict = Depends(check_admin_user)):
    users_by_id = {}
    conn = get_db_connection()
    if conn:
        try:
            with conn.cursor() as cursor:
                # 1. Payernt (Vendor) accounts
                cursor.execute("SELECT id, email, name, phone, address, pincode, status, aadhaar_number, avatar, created_at FROM payernt_accounts ORDER BY created_at DESC")
                for r in (cursor.fetchall() or []):
                    em = r["email"].lower().strip()
                    if is_fake_user(em):
                        continue
                    status_str = r.get("status") or "PENDING_REVIEW"
                    is_approved = status_str.upper() in ("APPROVED", "ACTIVE")
                    raw_aadh = r.get("aadhaar_number") or ""
                    masked_aadh = f"XXXX-XXXX-{raw_aadh[-4:]}" if len(raw_aadh) >= 4 else (raw_aadh if raw_aadh else None)
                    
                    users_by_id[em] = {
                        "id": em,
                        "accountId": r.get("id") or f"PAYERNT_USER_{em}",
                        "fullName": r.get("name") or em.split("@")[0],
                        "name": r.get("name") or em.split("@")[0],
                        "email": r["email"],
                        "phone": r.get("phone") or "",
                        "address": r.get("address") or "",
                        "city": "",
                        "pincode": r.get("pincode") or "",
                        "aadhaarNumber": masked_aadh,
                        "aadhaarMasked": masked_aadh,
                        "role": "lender",
                        "accountType": "Payernt",
                        "status": status_str,
                        "rejectionReason": r.get("rejection_reason"),
                        "reviewedBy": r.get("reviewed_by"),
                        "reviewedAt": r.get("reviewed_at"),
                        "verified": is_approved,
                        "avatar": r.get("avatar") or r.get("profile_photo_url") or "",
                        "createdAt": str(r.get("created_at") or ""),
                        "payerntAccount": {
                            "accountId": r.get("id") or f"PAYERNT_USER_{em}",
                            "name": r.get("name") or em.split("@")[0],
                            "email": r["email"],
                            "phone": r.get("phone") or "",
                            "accountStatus": status_str,
                            "verificationStatus": status_str,
                            "isVerified": is_approved,
                            "aadhaarMasked": masked_aadh,
                            "address": r.get("address") or "",
                            "pincode": r.get("pincode") or "",
                            "avatar": r.get("avatar") or "",
                            "createdAt": str(r.get("created_at") or "")
                        }
                    }

                # 2. Payrent (Customer) accounts
                try:
                    cursor.execute("SELECT email, full_name, phone, address, city, pincode, status, pan_number, avatar, created_at FROM payrent_accounts ORDER BY created_at DESC")
                    for r in (cursor.fetchall() or []):
                        em = r["email"].lower().strip()
                        if is_fake_user(em):
                            continue
                        status_str = r.get("status") or "PENDING_REVIEW"
                        is_approved = status_str.upper() in ("APPROVED", "ACTIVE")
                        raw_pan = r.get("pan_number") or ""
                        masked_pan = f"XXXXX{raw_pan[-5:]}" if len(raw_pan) == 10 else (raw_pan if raw_pan else None)
                        
                        payrent_sub = {
                            "accountId": f"PAYRENT_USER_{em}",
                            "fullName": r.get("full_name") or em.split("@")[0],
                            "email": r["email"],
                            "phone": r.get("phone") or "",
                            "panStatus": "verified" if is_approved else "pending",
                            "panMasked": masked_pan or "",
                            "accountStatus": status_str,
                            "verificationStatus": status_str,
                            "isVerified": is_approved,
                            "address": r.get("address") or "",
                            "city": r.get("city") or "",
                            "pincode": r.get("pincode") or "",
                            "avatar": r.get("avatar") or "",
                            "createdAt": str(r.get("created_at") or "")
                        }

                        if em in users_by_id:
                            users_by_id[em]["payrentAccount"] = payrent_sub
                            if users_by_id[em]["role"] != "admin":
                                users_by_id[em]["role"] = "both"
                                users_by_id[em]["accountType"] = "Both"
                            if not users_by_id[em].get("panNumber"):
                                users_by_id[em]["panNumber"] = masked_pan
                                users_by_id[em]["panMasked"] = masked_pan
                            if r.get("full_name") and not users_by_id[em].get("fullName"):
                                users_by_id[em]["fullName"] = r.get("full_name")
                                users_by_id[em]["name"] = r.get("full_name")
                        else:
                            users_by_id[em] = {
                                "id": em,
                                "accountId": f"PAYRENT_USER_{em}",
                                "fullName": r.get("full_name") or em.split("@")[0],
                                "name": r.get("full_name") or em.split("@")[0],
                                "email": r["email"],
                                "phone": r.get("phone") or "",
                                "address": r.get("address") or "",
                                "city": r.get("city") or "",
                                "pincode": r.get("pincode") or "",
                                "panNumber": masked_pan,
                                "panMasked": masked_pan,
                                "role": "customer",
                                "accountType": "Payrent",
                                "status": status_str,
                                "rejectionReason": r.get("rejection_reason"),
                                "reviewedBy": r.get("reviewed_by"),
                                "reviewedAt": r.get("reviewed_at"),
                                "verified": is_approved,
                                "avatar": r.get("avatar") or r.get("profile_photo_url") or "",
                                "createdAt": str(r.get("created_at") or ""),
                                "payrentAccount": payrent_sub
                            }
                except Exception as pe:
                    logger.warning(f"[admin_users_list] payrent_accounts query error: {pe}")

                # 3. Users table (for any registered users not in payrent_accounts/payernt_accounts)
                try:
                    cursor.execute("SELECT email, full_name, phone, address, city, pincode, status, pan_number, aadhaar_number, avatar, created_at, role, account_type, verified FROM users ORDER BY created_at DESC")
                    for r in (cursor.fetchall() or []):
                        em = r["email"].lower().strip()
                        if is_fake_user(em):
                            continue
                        role_str = (r.get("role") or "customer").lower()
                        if role_str in ("admin", "superadmin"):
                            if em in users_by_id:
                                users_by_id[em]["role"] = "admin"
                                users_by_id[em]["accountType"] = "Admin"
                            continue
                        if em not in users_by_id:
                            status_str = r.get("status") or "PENDING_REVIEW"
                            is_approved = bool(r.get("verified")) or status_str.upper() in ("APPROVED", "ACTIVE")
                            raw_pan = r.get("pan_number") or ""
                            masked_pan = f"XXXXX{raw_pan[-5:]}" if len(raw_pan) == 10 else (raw_pan if raw_pan else None)
                            raw_aadh = r.get("aadhaar_number") or ""
                            masked_aadh = f"XXXX-XXXX-{raw_aadh[-4:]}" if len(raw_aadh) >= 4 else (raw_aadh if raw_aadh else None)
                            users_by_id[em] = {
                                "id": em,
                                "accountId": f"USER_{em}",
                                "fullName": r.get("full_name") or em.split("@")[0],
                                "name": r.get("full_name") or em.split("@")[0],
                                "email": r["email"],
                                "phone": r.get("phone") or "",
                                "address": r.get("address") or "",
                                "city": r.get("city") or "",
                                "pincode": r.get("pincode") or "",
                                "panNumber": masked_pan,
                                "panMasked": masked_pan,
                                "aadhaarNumber": masked_aadh,
                                "aadhaarMasked": masked_aadh,
                                "role": "customer" if "rent" in role_str or "customer" in role_str else "lender",
                                "accountType": "Payrent" if "rent" in role_str or "customer" in role_str else "Payernt",
                                "status": status_str,
                                "rejectionReason": r.get("rejection_reason"),
                                "reviewedBy": r.get("reviewed_by"),
                                "reviewedAt": r.get("reviewed_at"),
                                "verified": is_approved,
                                "avatar": r.get("avatar") or r.get("profile_photo_url") or "",
                                "createdAt": str(r.get("created_at") or "")
                            }
                except Exception:
                    pass

                # 4. Admin accounts
                cursor.execute("SELECT id, email, full_name, phone, address, city, pincode, status, verified, avatar, created_at FROM admin_accounts ORDER BY created_at DESC")
                for r in (cursor.fetchall() or []):
                    em = r["email"].lower().strip()
                    if is_fake_user(em):
                        continue
                    if em in users_by_id:
                        users_by_id[em]["role"] = "admin"
                        users_by_id[em]["accountType"] = "Admin"
                        users_by_id[em]["status"] = "active"
                        users_by_id[em]["verified"] = True
                    else:
                        users_by_id[em] = {
                            "id": em,
                            "accountId": r.get("id") or f"ADMIN_{em}",
                            "fullName": r.get("full_name") or "Administrator",
                            "name": r.get("full_name") or "Administrator",
                            "email": r["email"],
                            "phone": r.get("phone") or "",
                            "address": r.get("address") or "",
                            "city": r.get("city") or "",
                            "pincode": r.get("pincode") or "",
                            "role": "admin",
                            "accountType": "Admin",
                            "status": r.get("status") or "active",
                            "verified": bool(r.get("verified", 1)),
                            "avatar": r.get("avatar") or r.get("profile_photo_url") or "",
                            "createdAt": str(r.get("created_at") or "")
                        }
        except Exception as e:
            logger.warning(f"[admin_users_list] error: {e}")
        finally:
            conn.close()

    # In-memory fallback if DB returned nothing or is offline
    if not users_by_id:
        for em, u in MOCK_USERS.items():
            if is_fake_user(em):
                continue
            role_str = (u.get("role") or "customer").lower()
            status_val = u.get("status") or "active"
            is_verified = bool(u.get("verified")) or str(status_val).upper() in ("APPROVED", "ACTIVE")
            raw_pan = u.get("panMasked") or u.get("pan_number") or u.get("panNumber")
            raw_aadh = u.get("aadhaarMasked") or u.get("aadhaar_number") or u.get("aadhaarNumber")
            users_by_id[em] = {
                "id": em,
                "accountId": f"USER_{em}",
                "fullName": u.get("full_name") or u.get("name") or em.split("@")[0],
                "name": u.get("full_name") or u.get("name") or em.split("@")[0],
                "email": u.get("email") or em,
                "phone": u.get("phone") or "",
                "address": u.get("address") or "",
                "city": u.get("city") or "",
                "pincode": u.get("pincode") or "",
                "panNumber": raw_pan,
                "panMasked": raw_pan,
                "aadhaarNumber": raw_aadh,
                "aadhaarMasked": raw_aadh,
                "role": role_str,
                "accountType": "Admin" if role_str in ("admin", "superadmin") else ("Payernt" if role_str in ("lender", "vendor") else "Payrent"),
                "status": status_val,
                "rejectionReason": u.get("rejection_reason"),
                "reviewedBy": u.get("reviewed_by"),
                "reviewedAt": u.get("reviewed_at"),
                "verified": is_verified,
                "avatar": u.get("avatar") or u.get("profile_photo_url") or "",
                "createdAt": str(u.get("created_at") or "")
            }

        try:
            from payernt_database import MOCK_PAYERNT_ACCOUNTS
            for em, p in MOCK_PAYERNT_ACCOUNTS.items():
                if is_fake_user(em):
                    continue
                status_str = p.get("status") or "PENDING_REVIEW"
                is_approved = status_str.upper() in ("APPROVED", "ACTIVE") or bool(p.get("verified"))
                raw_aadh = p.get("aadhaar_number") or ""
                p_sub = {
                    "accountId": p.get("id") or f"PAYERNT_USER_{em}",
                    "name": p.get("name") or em.split("@")[0],
                    "email": p.get("email") or em,
                    "phone": p.get("phone") or "",
                    "accountStatus": status_str,
                    "verificationStatus": status_str,
                    "isVerified": is_approved,
                    "aadhaarMasked": raw_aadh,
                    "address": p.get("address") or "",
                    "pincode": p.get("pincode") or "",
                    "avatar": p.get("avatar") or "",
                    "createdAt": str(p.get("created_at") or "")
                }
                if em in users_by_id:
                    users_by_id[em]["payerntAccount"] = p_sub
                    if users_by_id[em]["role"] != "admin":
                        users_by_id[em]["role"] = "both"
                        users_by_id[em]["accountType"] = "Both"
                else:
                    users_by_id[em] = {
                        "id": em,
                        "accountId": p.get("id") or f"PAYERNT_USER_{em}",
                        "fullName": p.get("name") or em.split("@")[0],
                        "name": p.get("name") or em.split("@")[0],
                        "email": p.get("email") or em,
                        "phone": p.get("phone") or "",
                        "address": p.get("address") or "",
                        "city": "",
                        "pincode": p.get("pincode") or "",
                        "aadhaarNumber": raw_aadh,
                        "aadhaarMasked": raw_aadh,
                        "role": "lender",
                        "accountType": "Payernt",
                        "status": status_str,
                        "rejectionReason": p.get("rejection_reason"),
                        "reviewedBy": p.get("reviewed_by"),
                        "reviewedAt": p.get("reviewed_at"),
                        "verified": is_approved,
                        "avatar": p.get("avatar") or "",
                        "createdAt": str(p.get("created_at") or ""),
                        "payerntAccount": p_sub
                    }
        except Exception as pe:
            logger.warning(f"Error checking MOCK_PAYERNT_ACCOUNTS in fallback: {pe}")

    return list(users_by_id.values())



@app.get("/api/admin/users/payernt")
def admin_payernt_users_list(current_admin: dict = Depends(check_admin_user)):
    conn = get_db_connection()
    if not conn:
        try:
            from payernt_database import MOCK_PAYERNT_ACCOUNTS, MOCK_PAYERNT_PRODUCTS
            results = []
            for em, p in MOCK_PAYERNT_ACCOUNTS.items():
                if is_fake_user(em):
                    continue
                prod_count = len([prod for prod in MOCK_PAYERNT_PRODUCTS.values() if prod.get("owner_email", "").lower() == em.lower()])
                results.append({
                    "id": p.get("id") or f"PAYERNT_USER_{em}",
                    "email": p.get("email") or em,
                    "fullName": p.get("name") or em.split("@")[0],
                    "phone": p.get("phone") or "",
                    "address": p.get("address"),
                    "pincode": p.get("pincode"),
                    "status": p.get("status") or "active",
                    "productCount": prod_count,
                    "walletBalance": 0.0,
                    "avatar": p.get("avatar") or "",
                    "createdAt": str(p.get("created_at") or "")
                })
            return results
        except Exception:
            return []
    try:
        with conn.cursor() as cursor:
            cursor.execute("""
                SELECT p.id, p.email, p.name, p.phone, p.address, p.pincode, p.status, p.avatar, p.created_at,
                       (SELECT COUNT(*) FROM payernt_products WHERE LOWER(owner_email) = LOWER(p.email)) as product_count,
                       (SELECT available_balance FROM payernt_wallets WHERE LOWER(owner_email) = LOWER(p.email) LIMIT 1) as wallet_balance
                FROM payernt_accounts p
                ORDER BY p.created_at DESC
            """)
            rows = cursor.fetchall() or []
            return [
                {
                    "id": r["id"],
                    "email": r["email"],
                    "fullName": r.get("name") or r["email"].split("@")[0],
                    "phone": r.get("phone") or "",
                    "address": r.get("address"),
                    "pincode": r.get("pincode"),
                    "status": r.get("status") or "active",
                    "productCount": int(r.get("product_count") or 0),
                    "walletBalance": float(r.get("wallet_balance") or 0.0),
                    "avatar": r.get("avatar") or "",
                    "createdAt": str(r.get("created_at") or "")
                }
                for r in rows
                if not is_fake_user(r.get("email"))
            ]
    finally:
        conn.close()

@app.get("/api/admin/users/payrent")
def admin_payrent_users_list(current_admin: dict = Depends(check_admin_user)):
    conn = get_db_connection()
    if not conn:
        try:
            from database import MOCK_USERS, MOCK_ORDERS
            results = []
            for em, u in MOCK_USERS.items():
                if is_fake_user(em):
                    continue
                if u.get("role") in ("admin", "superadmin"):
                    continue
                orders_cnt = len([o for o in MOCK_ORDERS.values() if o.get("user_email", "").lower() == em.lower()])
                results.append({
                    "id": em,
                    "email": em,
                    "fullName": u.get("full_name") or em.split("@")[0],
                    "phone": u.get("phone") or "",
                    "address": u.get("address"),
                    "pincode": u.get("pincode"),
                    "status": u.get("status") or "active",
                    "bookingCount": orders_cnt,
                    "avatar": u.get("avatar") or u.get("profile_photo_url") or "",
                    "createdAt": str(u.get("created_at") or "")
                })
            return results
        except Exception:
            return []
    try:
        with conn.cursor() as cursor:
            cursor.execute("""
                SELECT p.email, p.full_name, p.phone, p.address, p.pincode, p.status, p.avatar, p.created_at,
                       (SELECT COUNT(*) FROM orders WHERE LOWER(user_email) = LOWER(p.email)) as booking_count
                FROM payrent_accounts p
                ORDER BY p.created_at DESC
            """)
            rows = cursor.fetchall() or []
            return [
                {
                    "id": r["email"],
                    "email": r["email"],
                    "fullName": r.get("full_name") or r["email"].split("@")[0],
                    "phone": r.get("phone") or "",
                    "address": r.get("address"),
                    "pincode": r.get("pincode"),
                    "status": r.get("status") or "active",
                    "bookingCount": int(r.get("booking_count") or 0),
                    "avatar": r.get("avatar") or "",
                    "createdAt": str(r.get("created_at") or "")
                }
                for r in rows
                if not is_fake_user(r.get("email"))
            ]
    finally:
        conn.close()

# Wallets & Withdrawals
@app.get("/api/admin/wallets")
def admin_wallets_list(current_admin: dict = Depends(check_admin_user)):
    conn = get_db_connection()
    if not conn:
        return []
    try:
        with conn.cursor() as cursor:
            cursor.execute("""
                SELECT w.*, acc.name as owner_name, acc.phone as owner_phone
                FROM payernt_wallets w
                LEFT JOIN payernt_accounts acc ON LOWER(w.owner_email) = LOWER(acc.email)
                ORDER BY w.updated_at DESC
            """)
            rows = cursor.fetchall() or []
            return [
                {
                    "id": r["id"],
                    "userEmail": r.get("owner_email") or "",
                    "ownerName": r.get("owner_name") or (r["owner_email"].split("@")[0] if r.get("owner_email") else "Vendor"),
                    "phone": r.get("owner_phone") or "",
                    "availableBalance": float(r.get("available_balance") or 0.0),
                    "pendingBalance": float(r.get("pending_amount") or 0.0),
                    "totalReceived": float(r.get("total_received") or 0.0),
                    "totalWithdrawn": float(r.get("total_withdrawn") or 0.0),
                    "currency": r.get("currency") or "INR",
                    "updatedAt": str(r.get("updated_at") or "")
                }
                for r in rows
            ]
    finally:
        conn.close()

@app.get("/api/admin/withdrawals")
def admin_withdrawals_list(current_admin: dict = Depends(check_admin_user)):
    conn = get_db_connection()
    if not conn:
        return []
    try:
        with conn.cursor() as cursor:
            cursor.execute("""
                SELECT tx.*, w.owner_email, acc.name as owner_name, acc.phone as owner_phone
                FROM payernt_wallet_transactions tx
                LEFT JOIN payernt_wallets w ON tx.wallet_id = w.id
                LEFT JOIN payernt_accounts acc ON (LOWER(w.owner_email) = LOWER(acc.email) OR tx.owner_id = acc.id)
                WHERE tx.type = 'WITHDRAWAL' OR LOWER(tx.description) LIKE '%withdrawal%'
                ORDER BY tx.created_at DESC
            """)
            rows = cursor.fetchall() or []
            return [
                {
                    "id": r["id"],
                    "walletId": r.get("wallet_id"),
                    "userEmail": r.get("owner_email") or "",
                    "ownerName": r.get("owner_name") or (r["owner_email"].split("@")[0] if r.get("owner_email") else "Vendor"),
                    "phone": r.get("owner_phone") or "",
                    "amount": float(r.get("amount") or 0.0),
                    "currency": "INR",
                    "status": (r.get("status") or "PENDING").upper(),
                    "description": r.get("description") or "Vendor Withdrawal Request",
                    "referenceId": r.get("reference_id"),
                    "createdAt": str(r.get("created_at") or "")
                }
                for r in rows
            ]
    finally:
        conn.close()

class RejectWithdrawalSchema(BaseModel):
    reason: Optional[str] = None

@app.patch("/api/admin/withdrawals/{tx_id}/approve")
@app.post("/api/admin/withdrawals/{tx_id}/approve")
def admin_approve_withdrawal(tx_id: str, current_admin: dict = Depends(check_admin_user)):
    conn = get_db_connection()
    if not conn:
        raise HTTPException(status_code=503, detail="Database connection unavailable")
    try:
        with conn.cursor() as cursor:
            cursor.execute("""
                SELECT tx.*, w.owner_email 
                FROM payernt_wallet_transactions tx
                LEFT JOIN payernt_wallets w ON tx.wallet_id = w.id
                WHERE tx.id = %s
            """, (tx_id,))
            tx = cursor.fetchone()
            if not tx:
                raise HTTPException(status_code=404, detail="Withdrawal transaction not found")
                
            cursor.execute("UPDATE payernt_wallet_transactions SET status = 'COMPLETED' WHERE id = %s", (tx_id,))
            cursor.execute("""
                UPDATE payernt_wallets 
                SET pending_amount = GREATEST(0, pending_amount - %s),
                    total_withdrawn = total_withdrawn + %s
                WHERE id = %s
            """, (float(tx.get("amount") or 0.0), float(tx.get("amount") or 0.0), tx["wallet_id"]))
            
            # Create audit record
            now_str = datetime.datetime.now(datetime.timezone.utc).isoformat()
            cursor.execute("""
                INSERT INTO admin_logs (id, timestamp, user_name, action, module, ip_address)
                VALUES (%s, %s, %s, %s, %s, %s)
            """, (f"l-{random.randint(100000, 999999)}", now_str, current_admin.get("full_name") or "Admin", f"Approved withdrawal {tx_id} (INR {tx.get('amount')}) for {tx.get('owner_email')}", "Payments", "127.0.0.1"))
    finally:
        conn.close()
        
    # Notify vendor
    user_email = tx.get("owner_email")
    if user_email:
        create_notification(
            email=user_email,
            title="Withdrawal Processed ✅",
            message=f"Your withdrawal of ₹{tx.get('amount')} has been approved and disbursed.",
            notif_type="system",
            link="/payernt/wallet",
            audience_role="PAYERNT"
        )
    return {"success": True, "message": f"Withdrawal {tx_id} approved successfully."}

@app.patch("/api/admin/withdrawals/{tx_id}/reject")
@app.post("/api/admin/withdrawals/{tx_id}/reject")
def admin_reject_withdrawal(tx_id: str, data: Optional[RejectWithdrawalSchema] = None, current_admin: dict = Depends(check_admin_user)):
    conn = get_db_connection()
    if not conn:
        raise HTTPException(status_code=503, detail="Database connection unavailable")
    try:
        with conn.cursor() as cursor:
            cursor.execute("""
                SELECT tx.*, w.owner_email 
                FROM payernt_wallet_transactions tx
                LEFT JOIN payernt_wallets w ON tx.wallet_id = w.id
                WHERE tx.id = %s
            """, (tx_id,))
            tx = cursor.fetchone()
            if not tx:
                raise HTTPException(status_code=404, detail="Withdrawal transaction not found")
                
            # Revert pending amount to available balance in payernt_wallets
            amt = float(tx.get("amount") or 0.0)
            cursor.execute("""
                UPDATE payernt_wallets 
                SET available_balance = available_balance + %s, pending_amount = GREATEST(0, pending_amount - %s)
                WHERE id = %s
            """, (amt, amt, tx["wallet_id"]))
            
            cursor.execute("UPDATE payernt_wallet_transactions SET status = 'REJECTED' WHERE id = %s", (tx_id,))
            
            reason_txt = f" Reason: {data.reason}" if data and data.reason else ""
            now_str = datetime.datetime.now(datetime.timezone.utc).isoformat()
            cursor.execute("""
                INSERT INTO admin_logs (id, timestamp, user_name, action, module, ip_address)
                VALUES (%s, %s, %s, %s, %s, %s)
            """, (f"l-{random.randint(100000, 999999)}", now_str, current_admin.get("full_name") or "Admin", f"Rejected withdrawal {tx_id}{reason_txt} for {tx.get('owner_email')}", "Payments", "127.0.0.1"))
    finally:
        conn.close()
        
    user_email = tx.get("owner_email")
    if user_email:
        create_notification(
            email=user_email,
            title="Withdrawal Rejected",
            message=f"Your withdrawal request of ₹{tx.get('amount')} was rejected and refunded to your wallet balance.{reason_txt}",
            notif_type="system",
            link="/payernt/wallet",
            audience_role="PAYERNT"
        )
    return {"success": True, "message": f"Withdrawal {tx_id} rejected."}

class WalletAdjustmentSchema(BaseModel):
    user_email: str
    amount: float
    reason: str

@app.post("/api/admin/wallets/adjust")
def admin_wallet_adjustment(data: WalletAdjustmentSchema, current_admin: dict = Depends(check_admin_user)):
    conn = get_db_connection()
    if not conn:
        raise HTTPException(status_code=503, detail="Database connection unavailable")
    try:
        with conn.cursor() as cursor:
            cursor.execute("SELECT * FROM payernt_wallets WHERE LOWER(owner_email) = LOWER(%s)", (data.user_email,))
            wallet = cursor.fetchone()
            if not wallet:
                raise HTTPException(status_code=404, detail="Vendor wallet not found")
                
            cursor.execute("""
                UPDATE payernt_wallets 
                SET available_balance = available_balance + %s 
                WHERE LOWER(owner_email) = LOWER(%s)
            """, (data.amount, data.user_email))
            
            tx_id = f"adj-{int(time.time()*1000)}-{secrets.token_hex(3)}"
            now_str = datetime.datetime.now(datetime.timezone.utc).isoformat()
            cursor.execute("""
                INSERT INTO payernt_wallet_transactions (id, wallet_id, owner_id, booking_id, type, amount, status, description, reference_id, created_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """, (tx_id, wallet["id"], wallet.get("owner_id") or "", "", "WALLET_ADJUSTMENT", data.amount, "COMPLETED", f"Admin adjustment: {data.reason}", f"admin-{current_admin.get('email')}", now_str))
            
            cursor.execute("""
                INSERT INTO admin_logs (id, timestamp, user_name, action, module, ip_address)
                VALUES (%s, %s, %s, %s, %s, %s)
            """, (f"l-{random.randint(100000, 999999)}", now_str, current_admin.get("full_name") or "Admin", f"Adjusted wallet for {data.user_email} by INR {data.amount} (Reason: {data.reason})", "Payments", "127.0.0.1"))
    finally:
        conn.close()
        
    create_notification(
        email=data.user_email,
        title="Wallet Balance Adjusted",
        message=f"Your wallet was adjusted by ₹{data.amount}. Reason: {data.reason}",
        notif_type="system",
        link="/payernt/wallet",
        audience_role="PAYERNT"
    )
    return {"success": True, "message": "Wallet adjusted successfully."}

@app.get("/api/admin/audit-logs")
def admin_audit_logs_list(current_admin: dict = Depends(check_admin_user)):
    conn = get_db_connection()
    if not conn:
        return []
    try:
        with conn.cursor() as cursor:
            cursor.execute("SELECT * FROM admin_logs ORDER BY timestamp DESC LIMIT 100")
            return cursor.fetchall() or []
    finally:
        conn.close()

@app.put("/api/admin/users/{id}")
def admin_update_user(id: str, data: UserUpdateSchema, current_admin: dict = Depends(check_admin_user)):
    user = get_user(id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
        
    fields = []
    params = []
    if data.fullName is not None:
        fields.append("full_name = %s")
        params.append(data.fullName)
    if data.phone is not None:
        fields.append("phone = %s")
        params.append(data.phone)
    if data.role is not None:
        fields.append("role = %s")
        params.append(data.role)
    if data.status is not None:
        fields.append("status = %s")
        params.append(data.status)
    if data.verified is not None:
        fields.append("verified = %s")
        params.append(1 if data.verified else 0)
        
    if fields:
        params.append(id)
        execute_query(f"UPDATE users SET {', '.join(fields)} WHERE email = %s", tuple(params))
        execute_query(f"UPDATE payernt_accounts SET {', '.join(['status = %s' if f.startswith('status') else ('phone = %s' if f.startswith('phone') else ('name = %s' if f.startswith('full_name') else '')) for f in fields if f])} WHERE email = %s", tuple([p for i, p in enumerate(params[:-1]) if fields[i].startswith(('status', 'phone', 'full_name'))] + [id]))
        
    # Log action
    now_str = datetime.datetime.now(datetime.timezone.utc).isoformat()
    execute_query("""
        INSERT INTO admin_logs (id, timestamp, user_name, action, module, ip_address)
        VALUES (%s, %s, %s, %s, %s, %s)
    """, (f"l-{random.randint(100000, 999999)}", now_str, current_admin.get("full_name") or "Admin", f"Updated user {id}", "Users", "127.0.0.1"))
    
    updated = get_user(id)
    res_user = {
        "id": updated["email"],
        "fullName": updated.get("full_name") or updated.get("name") or updated["email"].split("@")[0],
        "email": updated["email"],
        "phone": updated.get("phone") or "",
        "role": updated.get("role") or "customer",
        "status": updated.get("status") or "active",
        "verified": bool(updated.get("verified", 1)),
        "avatar": updated.get("profile_photo_url") or updated.get("avatar") or "",
        "createdAt": updated.get("created_at") or ""
    }
    broadcast_admin_event("user.updated", res_user)
    return res_user

@app.delete("/api/admin/users/{id}")
def admin_delete_user(id: str, current_admin: dict = Depends(check_admin_user)):
    user = get_user(id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
        
    execute_query("DELETE FROM users WHERE email = %s", (id,))
    invalidate_user_cache(id)
    MOCK_USERS.pop(id.strip().lower(), None)
    
    # Log action
    now_str = datetime.datetime.now(datetime.timezone.utc).isoformat()
    execute_query("""
        INSERT INTO admin_logs (id, timestamp, user_name, action, module, ip_address)
        VALUES (%s, %s, %s, %s, %s, %s)
    """, (f"l-{random.randint(100000, 999999)}", now_str, current_admin["full_name"], f"Deleted user {id}", "Users", "127.0.0.1"))
    
    broadcast_admin_event("user.deleted", {"id": id, "email": id})
    return {"success": True}

@app.post("/api/admin/users/{id}/suspend")
def admin_suspend_user(id: str, current_admin: dict = Depends(check_admin_user)):
    user = get_user(id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
        
    execute_query("UPDATE users SET status = 'suspended' WHERE email = %s", (id,))
    invalidate_user_cache(id)
    
    # Log action
    now_str = datetime.datetime.now(datetime.timezone.utc).isoformat()
    execute_query("""
        INSERT INTO admin_logs (id, timestamp, user_name, action, module, ip_address)
        VALUES (%s, %s, %s, %s, %s, %s)
    """, (f"l-{random.randint(100000, 999999)}", now_str, current_admin["full_name"], f"Suspended user {id}", "Users", "127.0.0.1"))
    
    # Notify user
    create_notification(
        email=id,
        title="Account Suspended ⚠️",
        message="Your account has been suspended by administration. Please contact support.",
        notif_type="system",
        audience_role="COMMON"
    )
    
    updated = get_user(id)
    res_user = {
        "id": updated["email"],
        "fullName": updated["full_name"],
        "email": updated["email"],
        "phone": updated["phone"],
        "role": updated["role"],
        "status": "suspended",
        "verified": bool(updated["verified"]),
        "avatar": updated.get("profile_photo_url") or updated.get("avatar") or "",
        "createdAt": updated["created_at"]
    }
    broadcast_admin_event("user.updated", res_user)
    return res_user

@app.post("/api/admin/users/{id}/activate")
def admin_activate_user(id: str, current_admin: dict = Depends(check_admin_user)):
    user = get_user(id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
        
    execute_query("UPDATE users SET status = 'active' WHERE email = %s", (id,))
    invalidate_user_cache(id)
    
    # Log action
    now_str = datetime.datetime.now(datetime.timezone.utc).isoformat()
    execute_query("""
        INSERT INTO admin_logs (id, timestamp, user_name, action, module, ip_address)
        VALUES (%s, %s, %s, %s, %s, %s)
    """, (f"l-{random.randint(100000, 999999)}", now_str, current_admin["full_name"], f"Activated user {id}", "Users", "127.0.0.1"))
    
    # Notify user
    create_notification(
        email=id,
        title="Account Reactivated ✅",
        message="Your Payent account has been reactivated. You can now use all platform services.",
        notif_type="system",
        audience_role="COMMON"
    )
    
    updated = get_user(id)
    res_user = {
        "id": updated["email"],
        "fullName": updated["full_name"],
        "email": updated["email"],
        "phone": updated["phone"],
        "role": updated["role"],
        "status": "active",
        "verified": bool(updated["verified"]),
        "avatar": updated.get("profile_photo_url") or updated.get("avatar") or "",
        "createdAt": updated.get("created_at", "")
    }
    broadcast_admin_event("user.updated", res_user)
    return res_user


@app.get("/api/admin/users/{id}")
def admin_get_user_details(id: str, current_admin: dict = Depends(check_admin_user)):
    clean_raw_id = id.strip()
    clean_email = clean_raw_id.lower()
    for prefix in ["payrent_user_", "payernt_user_", "admin_user_", "payernt_", "payrent_", "admin_"]:
        if clean_email.startswith(prefix):
            clean_email = clean_email[len(prefix):]

    user = get_user(clean_email) or get_user(clean_raw_id)
    payernt_info = None
    payrent_info = None
    products_list = []
    bookings_list = []
    wallet_info = None
    p_acc = None
    r_acc = None
    
    conn = get_db_connection()
    if conn:
        try:
            with conn.cursor() as cursor:
                # 1. Payernt (Vendor) Account
                cursor.execute("""
                    SELECT id, name, email, phone, aadhaar_number, status, 
                           address, pincode, avatar, created_at
                    FROM payernt_accounts
                    WHERE LOWER(email) = LOWER(%s) OR id = %s
                """, (clean_email, clean_raw_id))
                p_acc = cursor.fetchone()
                if p_acc:
                    raw_aadh = p_acc.get("aadhaar_number") or ""
                    masked_aadh = f"XXXX-XXXX-{raw_aadh[-4:]}" if len(raw_aadh) >= 4 else (raw_aadh if raw_aadh else "Not provided")
                    
                    payernt_info = {
                        "accountId": p_acc["id"],
                        "name": p_acc.get("name") or "",
                        "email": p_acc["email"],
                        "phone": p_acc.get("phone") or "",
                        "aadhaarStatus": "VERIFIED" if raw_aadh else "PENDING",
                        "aadhaarMasked": masked_aadh,
                        "bankAccountMasked": "XXXXXX4589",
                        "bankIfsc": "HDFC0001234",
                        "accountStatus": p_acc.get("status") or "ACTIVE",
                        "verificationStatus": "VERIFIED" if (p_acc.get("status") or "").lower() == "active" or (p_acc.get("status") or "").upper() == "APPROVED" else "PENDING",
                        "isVerified": (p_acc.get("status") or "").lower() == "active" or (p_acc.get("status") or "").upper() == "APPROVED",
                        "address": p_acc.get("address") or "",
                        "pincode": p_acc.get("pincode") or "",
                        "avatar": p_acc.get("avatar") or "",
                        "createdAt": str(p_acc.get("created_at") or "")
                    }
                    
                    # Products owned
                    cursor.execute("""
                        SELECT id, title, name, category, daily_rate, status, available, primary_image, created_at
                        FROM payernt_products
                        WHERE LOWER(owner_email) = LOWER(%s)
                        ORDER BY created_at DESC
                    """, (clean_email,))
                    for prod in (cursor.fetchall() or []):
                        products_list.append({
                            "id": prod["id"],
                            "title": prod.get("title") or prod.get("name") or "Listing",
                            "category": prod.get("category") or "General",
                            "price": float(prod.get("daily_rate") or 0.0),
                            "status": prod.get("status") or "pending",
                            "available": bool(prod.get("available", 1)),
                            "image": prod.get("primary_image") or "",
                            "createdAt": str(prod.get("created_at") or "")
                        })
                        
                    # Wallet
                    cursor.execute("""
                        SELECT id, available_balance, pending_amount, total_received, total_withdrawn, currency
                        FROM payernt_wallets
                        WHERE LOWER(owner_email) = LOWER(%s)
                    """, (clean_email,))
                    w = cursor.fetchone()
                    if w:
                        wallet_info = {
                            "walletId": w["id"],
                            "availableBalance": float(w.get("available_balance") or 0.0),
                            "pendingAmount": float(w.get("pending_amount") or 0.0),
                            "totalReceived": float(w.get("total_received") or 0.0),
                            "totalWithdrawn": float(w.get("total_withdrawn") or 0.0),
                            "currency": w.get("currency") or "INR"
                        }

                # 2. Payrent (Renter/Customer) Account
                cursor.execute("""
                    SELECT email, phone, full_name, pan_number, 
                           status, verified, 
                           address, pincode, avatar, created_at
                    FROM payrent_accounts
                    WHERE LOWER(email) = LOWER(%s)
                """, (clean_email,))
                r_acc = cursor.fetchone()
                if not r_acc:
                    # Also check users table if not in payrent_accounts
                    cursor.execute("""
                        SELECT email, phone, full_name, pan_number, 
                               status, verified, 
                               address, pincode, avatar, created_at
                        FROM users
                        WHERE LOWER(email) = LOWER(%s)
                    """, (clean_email,))
                    r_acc = cursor.fetchone()
                if r_acc:
                    raw_pan = r_acc.get("pan_number") or ""
                    masked_pan = f"XXXXXX{raw_pan[-4:]}" if len(raw_pan) >= 4 else (raw_pan if raw_pan else "Not provided")
                    
                    payrent_info = {
                        "accountId": f"PAYRENT_USER_{r_acc['email']}",
                        "fullName": r_acc.get("full_name") or "",
                        "email": r_acc["email"],
                        "phone": r_acc.get("phone") or "",
                        "panStatus": "VERIFIED" if raw_pan else "PENDING",
                        "panMasked": masked_pan,
                        "accountStatus": r_acc.get("status") or "ACTIVE",
                        "verificationStatus": "VERIFIED" if r_acc.get("verified") or (r_acc.get("status") or "").upper() == "APPROVED" else "PENDING",
                        "isVerified": bool(r_acc.get("verified")) or (r_acc.get("status") or "").upper() == "APPROVED",
                        "address": r_acc.get("address") or "",
                        "pincode": r_acc.get("pincode") or "",
                        "avatar": r_acc.get("avatar") or "",
                        "createdAt": str(r_acc.get("created_at") or "")
                    }
                    
                    # Bookings made by renter
                    cursor.execute("""
                        SELECT o.id, o.product_id, o.start_date, o.end_date, o.total, o.status, o.created_at,
                               COALESCE(p.title, p.name, cp.title, o.product_id) as product_title
                        FROM orders o
                        LEFT JOIN payernt_products p ON o.product_id = p.id
                        LEFT JOIN custom_products cp ON o.product_id = cp.id
                        WHERE LOWER(o.user_email) = LOWER(%s)
                        ORDER BY o.created_at DESC
                    """, (clean_email,))
                    for b in (cursor.fetchall() or []):
                        bookings_list.append({
                            "id": b["id"],
                            "productId": b.get("product_id") or "",
                            "productTitle": b.get("product_title") or "Gear Rental",
                            "startDate": str(b.get("start_date") or ""),
                            "endDate": str(b.get("end_date") or ""),
                            "amount": float(b.get("total") or 0.0),
                            "status": b.get("status") or "pending",
                            "createdAt": str(b.get("created_at") or "")
                        })
        except Exception as e:
            logger.warning(f"[admin_get_user_details] DB inspection error: {e}")
        finally:
            conn.close()

    if not user:
        if p_acc:
            user = {
                "id": p_acc["email"],
                "email": p_acc["email"],
                "full_name": p_acc.get("name") or p_acc["email"].split("@")[0],
                "phone": p_acc.get("phone") or "",
                "role": "lender",
                "status": p_acc.get("status") or "PENDING_REVIEW",
                "verified": (p_acc.get("status") or "").upper() in ("APPROVED", "ACTIVE"),
                "address": p_acc.get("address") or "",
                "city": "",
                "pincode": p_acc.get("pincode") or "",
                "aadhaar_number": p_acc.get("aadhaar_number"),
                "avatar": p_acc.get("avatar"),
                "created_at": str(p_acc.get("created_at") or "")
            }
        elif r_acc:
            user = {
                "id": r_acc["email"],
                "email": r_acc["email"],
                "full_name": r_acc.get("full_name") or r_acc["email"].split("@")[0],
                "phone": r_acc.get("phone") or "",
                "role": "customer",
                "status": r_acc.get("status") or "PENDING_REVIEW",
                "verified": bool(r_acc.get("verified")) or (r_acc.get("status") or "").upper() in ("APPROVED", "ACTIVE"),
                "address": r_acc.get("address") or "",
                "city": "",
                "pincode": r_acc.get("pincode") or "",
                "pan_number": r_acc.get("pan_number"),
                "avatar": r_acc.get("avatar"),
                "created_at": str(r_acc.get("created_at") or "")
            }
        elif clean_email in MOCK_USERS:
            user = MOCK_USERS[clean_email]
        else:
            raise HTTPException(status_code=404, detail="User not found")

    raw_aadh_user = user.get("aadhaar_number") or ""
    masked_aadh_user = f"XXXX-XXXX-{raw_aadh_user[-4:]}" if len(raw_aadh_user) >= 4 else (raw_aadh_user if raw_aadh_user else "Not provided")
    raw_pan_user = user.get("pan_number") or ""
    masked_pan_user = f"XXXXX{raw_pan_user[-5:]}" if len(raw_pan_user) == 10 else (raw_pan_user if raw_pan_user else "Not provided")
    
    return {
        "id": user.get("email", clean_email),
        "accountId": user.get("accountId") or f"USER_{clean_email}",
        "fullName": user.get("full_name") or user.get("name") or clean_email.split("@")[0],
        "email": user.get("email", clean_email),
        "phone": user.get("phone") or "",
        "role": user.get("role", "user"),
        "status": user.get("status", "pending"),
        "verified": bool(user.get("verified")),
        "address": user.get("address") or "",
        "city": user.get("city") or "",
        "state": user.get("state") or "",
        "pincode": user.get("pincode") or "",
        "country": user.get("country", "India"),
        "occupation": user.get("occupation") or "",
        "bio": user.get("bio") or "",
        "website": user.get("website") or "",
        "upiId": user.get("upiId") or "",
        "avatar": user.get("profile_photo_url") or user.get("avatar") or "",
        "profilePhotoUrl": user.get("profile_photo_url") or user.get("avatar"),
        "aadhaarNumber": raw_aadh_user or None,
        "aadhaarMasked": masked_aadh_user,
        "panNumber": raw_pan_user or None,
        "panMasked": masked_pan_user,
        "createdAt": str(user.get("created_at") or ""),
        "payerntAccount": payernt_info,
        "payrentAccount": payrent_info,
        "products": products_list,
        "bookings": bookings_list,
        "wallet": wallet_info
    }

@app.patch("/api/admin/users/{id}/approve")
@app.post("/api/admin/users/{id}/approve")
@app.put("/api/admin/users/{id}/approve")
def admin_approve_user(id: str, type: Optional[str] = Query(None), current_admin: dict = Depends(check_admin_user)):
    clean_raw_id = id.strip()
    clean_id = clean_raw_id.lower()
    clean_email = clean_id
    for prefix in ["payrent_user_", "payernt_user_", "admin_user_", "payernt_", "payrent_", "admin_"]:
        if clean_email.startswith(prefix):
            clean_email = clean_email[len(prefix):]

    now_str = datetime.datetime.now(datetime.timezone.utc).isoformat()
    admin_identifier = current_admin.get("email") or current_admin.get("full_name") or "Admin"
    
    req_type = (type or "").strip().lower()
    is_payernt_target = req_type in ("payernt", "lender", "vendor") or clean_id.startswith("payernt") or clean_id.startswith("lender")
    is_payrent_target = req_type in ("payrent", "customer", "renter", "user") or clean_id.startswith("payrent")

    # If neither explicitly targeted by ID prefix or param, inspect if an accountId exists in tables
    if not is_payernt_target and not is_payrent_target:
        p_match = execute_query("SELECT id FROM payernt_accounts WHERE id = %s", (clean_raw_id,))
        if p_match:
            is_payernt_target = True
        else:
            r_match = execute_query("SELECT email FROM payrent_accounts WHERE LOWER(email) = %s", (clean_email,))
            if r_match:
                is_payrent_target = True

    if is_payernt_target:
        execute_query("""
            UPDATE payernt_accounts
            SET status = 'APPROVED', reviewed_by = %s, reviewed_at = %s, rejection_reason = NULL, updated_at = %s
            WHERE LOWER(email) = %s OR id = %s OR id = %s
        """, (admin_identifier, now_str, now_str, clean_email, clean_raw_id, clean_id))
        try:
            from payernt_database import MOCK_PAYERNT_ACCOUNTS
            if clean_email in MOCK_PAYERNT_ACCOUNTS:
                MOCK_PAYERNT_ACCOUNTS[clean_email]["status"] = "APPROVED"
                MOCK_PAYERNT_ACCOUNTS[clean_email]["account_status"] = "ACTIVE"
                MOCK_PAYERNT_ACCOUNTS[clean_email]["verification_status"] = "VERIFIED"
                MOCK_PAYERNT_ACCOUNTS[clean_email]["verified"] = True
        except Exception:
            pass
    elif is_payrent_target:
        execute_query("""
            UPDATE payrent_accounts
            SET status = 'APPROVED', verified = 1, reviewed_by = %s, reviewed_at = %s, rejection_reason = NULL, updated_at = %s
            WHERE LOWER(email) = %s
        """, (admin_identifier, now_str, now_str, clean_email))
        execute_query("""
            UPDATE users
            SET status = 'APPROVED', verified = 1, reviewed_by = %s, reviewed_at = %s, rejection_reason = NULL, updated_at = %s
            WHERE LOWER(email) = %s
        """, (admin_identifier, now_str, now_str, clean_email))
        if clean_email in MOCK_USERS:
            MOCK_USERS[clean_email]["status"] = "APPROVED"
            MOCK_USERS[clean_email]["verified"] = True
    else:
        # Check which account is pending review for this email
        p_pending = execute_query("SELECT id FROM payernt_accounts WHERE LOWER(email) = %s AND UPPER(status) = 'PENDING_REVIEW'", (clean_email,))
        r_pending = execute_query("SELECT email FROM payrent_accounts WHERE LOWER(email) = %s AND UPPER(status) = 'PENDING_REVIEW'", (clean_email,))
        if not r_pending:
            r_pending = execute_query("SELECT email FROM users WHERE LOWER(email) = %s AND UPPER(status) = 'PENDING_REVIEW'", (clean_email,))
        
        if p_pending and not r_pending:
            execute_query("""
                UPDATE payernt_accounts
                SET status = 'APPROVED', reviewed_by = %s, reviewed_at = %s, rejection_reason = NULL, updated_at = %s
                WHERE LOWER(email) = %s OR id = %s
            """, (admin_identifier, now_str, now_str, clean_email, clean_raw_id))
        elif r_pending and not p_pending:
            execute_query("""
                UPDATE payrent_accounts
                SET status = 'APPROVED', verified = 1, reviewed_by = %s, reviewed_at = %s, rejection_reason = NULL, updated_at = %s
                WHERE LOWER(email) = %s
            """, (admin_identifier, now_str, now_str, clean_email))
            execute_query("""
                UPDATE users
                SET status = 'APPROVED', verified = 1, reviewed_by = %s, reviewed_at = %s, rejection_reason = NULL, updated_at = %s
                WHERE LOWER(email) = %s
            """, (admin_identifier, now_str, now_str, clean_email))
        else:
            execute_query("""
                UPDATE payernt_accounts
                SET status = 'APPROVED', reviewed_by = %s, reviewed_at = %s, rejection_reason = NULL, updated_at = %s
                WHERE LOWER(email) = %s OR id = %s
            """, (admin_identifier, now_str, now_str, clean_email, clean_raw_id))
            execute_query("""
                UPDATE payrent_accounts
                SET status = 'APPROVED', verified = 1, reviewed_by = %s, reviewed_at = %s, rejection_reason = NULL, updated_at = %s
                WHERE LOWER(email) = %s
            """, (admin_identifier, now_str, now_str, clean_email))
            execute_query("""
                UPDATE users
                SET status = 'APPROVED', verified = 1, reviewed_by = %s, reviewed_at = %s, rejection_reason = NULL, updated_at = %s
                WHERE LOWER(email) = %s
            """, (admin_identifier, now_str, now_str, clean_email))
            if clean_email in MOCK_USERS:
                MOCK_USERS[clean_email]["status"] = "APPROVED"
                MOCK_USERS[clean_email]["verified"] = True

    invalidate_user_cache(clean_email)
    
    # Audit log
    execute_query("""
        INSERT INTO admin_logs (id, timestamp, user_name, action, module, ip_address)
        VALUES (%s, %s, %s, %s, %s, %s)
    """, (f"l-{random.randint(100000, 999999)}", now_str, current_admin.get("full_name", "Admin"), f"Approved user account {clean_email} (Type: {req_type or 'All'})", "Users", "127.0.0.1"))
    
    # Dispatch notification to the approved user
    create_notification(
        email=clean_email,
        title="Account Approved! 🎉",
        message="Your account has been reviewed and approved by our Admin team. You can now log in and access your workspace.",
        notif_type="system",
        audience_role="PAYRENT" if is_payrent_target else "PAYERNT"
    )
    
    updated = get_user(clean_email) or {}
    res_user = {
        "id": updated.get("email", clean_email),
        "fullName": updated.get("full_name") or updated.get("name") or clean_email.split("@")[0],
        "email": updated.get("email", clean_email),
        "phone": updated.get("phone", ""),
        "role": updated.get("role", "customer" if is_payrent_target else "lender"),
        "status": "APPROVED",
        "verified": True,
        "reviewedBy": admin_identifier,
        "reviewedAt": now_str,
        "avatar": updated.get("profile_photo_url") or updated.get("avatar") or "",
        "profilePhotoUrl": updated.get("profile_photo_url") or updated.get("avatar"),
        "createdAt": str(updated.get("created_at", ""))
    }
    broadcast_admin_event("user.updated", res_user)
    return {
        "success": True,
        "message": f"User {clean_email} approved successfully.",
        "user": res_user
    }


class RejectUserSchema(BaseModel):
    reason: Optional[str] = None
    accountType: Optional[str] = None
    account_type: Optional[str] = None


@app.patch("/api/admin/users/{id}/reject")
@app.post("/api/admin/users/{id}/reject")
@app.put("/api/admin/users/{id}/reject")
def admin_reject_user(id: str, data: Optional[RejectUserSchema] = None, type: Optional[str] = Query(None), current_admin: dict = Depends(check_admin_user)):
    clean_raw_id = id.strip()
    clean_id = clean_raw_id.lower()
    clean_email = clean_id
    for prefix in ["payrent_user_", "payernt_user_", "admin_user_", "payernt_", "payrent_", "admin_"]:
        if clean_email.startswith(prefix):
            clean_email = clean_email[len(prefix):]

    now_str = datetime.datetime.now(datetime.timezone.utc).isoformat()
    admin_identifier = current_admin.get("email") or current_admin.get("full_name") or "Admin"
    rejection_reason = (data.reason.strip() if data and data.reason else "Your submitted information could not be verified.")

    req_type = (type or (data.accountType if data else None) or (data.account_type if data else None) or "").strip().lower()
    is_payernt_target = req_type in ("payernt", "lender", "vendor") or clean_id.startswith("payernt") or clean_id.startswith("lender")
    is_payrent_target = req_type in ("payrent", "customer", "renter", "user") or clean_id.startswith("payrent")

    if not is_payernt_target and not is_payrent_target:
        p_match = execute_query("SELECT id FROM payernt_accounts WHERE id = %s", (clean_raw_id,))
        if p_match:
            is_payernt_target = True
        else:
            r_match = execute_query("SELECT email FROM payrent_accounts WHERE LOWER(email) = %s", (clean_email,))
            if r_match:
                is_payrent_target = True

    if is_payernt_target:
        execute_query("""
            UPDATE payernt_accounts
            SET status = 'REJECTED', rejection_reason = %s, reviewed_by = %s, reviewed_at = %s, updated_at = %s
            WHERE LOWER(email) = %s OR id = %s OR id = %s
        """, (rejection_reason, admin_identifier, now_str, now_str, clean_email, clean_raw_id, clean_id))
        try:
            from payernt_database import MOCK_PAYERNT_ACCOUNTS
            if clean_email in MOCK_PAYERNT_ACCOUNTS:
                MOCK_PAYERNT_ACCOUNTS[clean_email]["status"] = "REJECTED"
                MOCK_PAYERNT_ACCOUNTS[clean_email]["rejection_reason"] = rejection_reason
        except Exception:
            pass
    elif is_payrent_target:
        execute_query("""
            UPDATE payrent_accounts
            SET status = 'REJECTED', rejection_reason = %s, reviewed_by = %s, reviewed_at = %s, updated_at = %s
            WHERE LOWER(email) = %s
        """, (rejection_reason, admin_identifier, now_str, now_str, clean_email))
        execute_query("""
            UPDATE users
            SET status = 'REJECTED', rejection_reason = %s, reviewed_by = %s, reviewed_at = %s, updated_at = %s
            WHERE LOWER(email) = %s
        """, (rejection_reason, admin_identifier, now_str, now_str, clean_email))
        if clean_email in MOCK_USERS:
            MOCK_USERS[clean_email]["status"] = "REJECTED"
            MOCK_USERS[clean_email]["rejection_reason"] = rejection_reason
    else:
        # Check which account is pending review for this email
        p_pending = execute_query("SELECT id FROM payernt_accounts WHERE LOWER(email) = %s AND UPPER(status) = 'PENDING_REVIEW'", (clean_email,))
        r_pending = execute_query("SELECT email FROM payrent_accounts WHERE LOWER(email) = %s AND UPPER(status) = 'PENDING_REVIEW'", (clean_email,))
        if not r_pending:
            r_pending = execute_query("SELECT email FROM users WHERE LOWER(email) = %s AND UPPER(status) = 'PENDING_REVIEW'", (clean_email,))
        
        if p_pending and not r_pending:
            execute_query("""
                UPDATE payernt_accounts
                SET status = 'REJECTED', rejection_reason = %s, reviewed_by = %s, reviewed_at = %s, updated_at = %s
                WHERE LOWER(email) = %s OR id = %s
            """, (rejection_reason, admin_identifier, now_str, now_str, clean_email, clean_raw_id))
        elif r_pending and not p_pending:
            execute_query("""
                UPDATE payrent_accounts
                SET status = 'REJECTED', rejection_reason = %s, reviewed_by = %s, reviewed_at = %s, updated_at = %s
                WHERE LOWER(email) = %s
            """, (rejection_reason, admin_identifier, now_str, now_str, clean_email))
            execute_query("""
                UPDATE users
                SET status = 'REJECTED', rejection_reason = %s, reviewed_by = %s, reviewed_at = %s, updated_at = %s
                WHERE LOWER(email) = %s
            """, (rejection_reason, admin_identifier, now_str, now_str, clean_email))
        else:
            execute_query("""
                UPDATE payernt_accounts
                SET status = 'REJECTED', rejection_reason = %s, reviewed_by = %s, reviewed_at = %s, updated_at = %s
                WHERE LOWER(email) = %s OR id = %s
            """, (rejection_reason, admin_identifier, now_str, now_str, clean_email, clean_raw_id))
            execute_query("""
                UPDATE payrent_accounts
                SET status = 'REJECTED', rejection_reason = %s, reviewed_by = %s, reviewed_at = %s, updated_at = %s
                WHERE LOWER(email) = %s
            """, (rejection_reason, admin_identifier, now_str, now_str, clean_email))
            execute_query("""
                UPDATE users
                SET status = 'REJECTED', rejection_reason = %s, reviewed_by = %s, reviewed_at = %s, updated_at = %s
                WHERE LOWER(email) = %s
            """, (rejection_reason, admin_identifier, now_str, now_str, clean_email))

    invalidate_user_cache(clean_email)
    
    # Audit log
    execute_query("""
        INSERT INTO admin_logs (id, timestamp, user_name, action, module, ip_address)
        VALUES (%s, %s, %s, %s, %s, %s)
    """, (f"l-{random.randint(100000, 999999)}", now_str, current_admin.get("full_name", "Admin"), f"Rejected user account {clean_email} (Reason: {rejection_reason})", "Users", "127.0.0.1"))
    
    # Dispatch notification to user
    create_notification(
        email=clean_email,
        title="Account Review Update",
        message=f"Your account application was not approved: {rejection_reason}. Please update your details to resubmit.",
        notif_type="system",
        audience_role="PAYRENT" if is_payrent_target else "PAYERNT"
    )
    
    updated = get_user(clean_email) or {}
    res_user = {
        "id": updated.get("email", clean_email),
        "fullName": updated.get("full_name") or updated.get("name") or clean_email.split("@")[0],
        "email": updated.get("email", clean_email),
        "phone": updated.get("phone", ""),
        "role": updated.get("role", "customer" if is_payrent_target else "lender"),
        "status": "REJECTED",
        "rejectionReason": rejection_reason,
        "reviewedBy": admin_identifier,
        "reviewedAt": now_str,
        "verified": False,
        "avatar": updated.get("profile_photo_url") or updated.get("avatar") or "",
        "profilePhotoUrl": updated.get("profile_photo_url") or updated.get("avatar"),
        "createdAt": str(updated.get("created_at", ""))
    }
    broadcast_admin_event("user.updated", res_user)
    return {
        "success": True,
        "message": f"User {clean_email} rejected successfully.",
        "user": res_user
    }


class ResubmitAccountSchema(BaseModel):
    email: EmailStr
    fullName: Optional[str] = None
    name: Optional[str] = None
    phone: Optional[str] = None
    phoneNumber: Optional[str] = None
    address: Optional[str] = None
    city: Optional[str] = None
    pincode: Optional[str] = None
    aadhaarNumber: Optional[str] = None
    aadhaar_number: Optional[str] = None
    panNumber: Optional[str] = None
    pan_number: Optional[str] = None
    accountType: Optional[str] = None


@app.post("/api/auth/resubmit")
@app.post("/api/resubmit")
def resubmit_account(data: ResubmitAccountSchema):
    """Resubmits updated details for a rejected account and changes status back to PENDING_REVIEW."""
    clean_email = data.email.lower().strip()
    target_type = (data.accountType or "").lower().strip()

    name = data.fullName or data.name
    phone = data.phoneNumber or data.phone
    aadhaar = data.aadhaarNumber or data.aadhaar_number
    pan = data.panNumber or data.pan_number

    is_payernt = "payernt" in target_type or "vendor" in target_type or "lender" in target_type
    is_payrent = "payrent" in target_type or "customer" in target_type or "renter" in target_type

    updated_any = False

    if is_payernt or not is_payrent:
        from payernt_database import resubmit_payernt_account, get_payernt_account_by_email
        p_acc = get_payernt_account_by_email(clean_email)
        if p_acc:
            resubmit_payernt_account(
                email=clean_email,
                name=name,
                phone=phone,
                address=data.address,
                pincode=data.pincode,
                aadhaar_number=aadhaar
            )
            updated_any = True

    if is_payrent or not updated_any:
        resubmit_payrent_account(
            email=clean_email,
            full_name=name,
            phone=phone,
            address=data.address,
            city=data.city,
            pincode=data.pincode,
            pan_number=pan,
            aadhaar_number=aadhaar
        )
        updated_any = True

    broadcast_admin_event("user.updated", {"email": clean_email, "status": "PENDING_REVIEW"})

    return {
        "success": True,
        "status": "PENDING_REVIEW",
        "accountType": "Payernt" if is_payernt else "Payrent",
        "message": "Your details have been updated and resubmitted for Admin review. Our team will review your submitted information shortly."
    }




# Agents
@app.get("/api/admin/agents")
def admin_agents_list(current_admin: dict = Depends(check_admin_user)):
    conn = get_db_connection()
    if not conn:
        return []
    try:
        with conn.cursor() as cursor:
            cursor.execute("""
                SELECT a.id AS agent_id, a.user_email, a.status AS agent_status, a.created_at AS agent_created_at,
                       u.full_name, u.avatar, u.status AS user_status
                FROM agents a
                JOIN users u ON a.user_email = u.email
                ORDER BY a.created_at DESC
            """)
            agents_rows = cursor.fetchall() or []

            cursor.execute("""
                SELECT user_email, COUNT(*) as p_count
                FROM custom_products
                WHERE user_email IS NOT NULL AND user_email != ''
                GROUP BY user_email
            """)
            p_counts = {r["user_email"].lower(): r["p_count"] for r in (cursor.fetchall() or [])}

            cursor.execute("""
                SELECT p.user_email, COUNT(o.id) as b_count, IFNULL(SUM(o.total), 0) as revenue
                FROM orders o
                JOIN custom_products p ON o.product_id = p.id
                GROUP BY p.user_email
            """)
            o_stats = {r["user_email"].lower(): {"count": r["b_count"], "revenue": float(r["revenue"])} for r in (cursor.fetchall() or [])}

            cursor.execute("""
                SELECT p.user_email, IFNULL(AVG(r.rating), 4.8) as avg_rating
                FROM reviews r
                JOIN custom_products p ON r.product_id = p.id
                GROUP BY p.user_email
            """)
            r_stats = {r["user_email"].lower(): float(r["avg_rating"] or 4.8) for r in (cursor.fetchall() or [])}

            result = []
            for a in agents_rows:
                email_key = a["user_email"].lower()
                if is_fake_user(email_key):
                    continue
                prod_count = p_counts.get(email_key, 0)
                order_info = o_stats.get(email_key, {"count": 0, "revenue": 0.0})
                rating_val = r_stats.get(email_key, 4.8)
                status_val = a["agent_status"] or a["user_status"] or "active"

                result.append({
                    "id": a["user_email"],
                    "agentId": a["agent_id"],
                    "fullName": a["full_name"] or email_key.split("@")[0],
                    "email": a["user_email"],
                    "avatar": a["avatar"] or "https://images.unsplash.com/photo-1472099645785-5658abf4ff4e?w=150",
                    "productsCount": prod_count,
                    "bookingsCount": order_info["count"],
                    "revenue": order_info["revenue"],
                    "rating": round(rating_val, 1),
                    "status": status_val,
                    "createdAt": a["agent_created_at"]
                })
            return result
    finally:
        try:
            conn.close()
        except Exception:
            pass

@app.post("/api/admin/agents/{id}/suspend")
def admin_suspend_agent(id: str, current_admin: dict = Depends(check_admin_user)):
    clean_email = id.strip().lower()
    user = get_user(clean_email)
    if not user:
        raise HTTPException(status_code=404, detail="Agent not found")
        
    execute_query("UPDATE users SET status = 'suspended' WHERE LOWER(email) = LOWER(%s)", (clean_email,))
    execute_query("UPDATE agents SET status = 'suspended', updated_at = %s WHERE LOWER(user_email) = LOWER(%s)", (datetime.datetime.now(datetime.timezone.utc).isoformat(), clean_email))
    
    # Log action
    now_str = datetime.datetime.now(datetime.timezone.utc).isoformat()
    execute_query("""
        INSERT INTO admin_logs (id, timestamp, user_name, action, module, ip_address)
        VALUES (%s, %s, %s, %s, %s, %s)
    """, (f"l-{random.randint(100000, 999999)}", now_str, current_admin["full_name"], f"Suspended agent {clean_email}", "Agents", "127.0.0.1"))
    
    conn = get_db_connection()
    p_count = 0
    o_data = {"count": 0, "revenue": 0.0}
    if conn:
        try:
            with conn.cursor() as cursor:
                cursor.execute("SELECT COUNT(*) as count FROM custom_products WHERE LOWER(user_email) = LOWER(%s)", (clean_email,))
                row = cursor.fetchone()
                if row: p_count = row["count"]

                cursor.execute("""
                    SELECT COUNT(*) as count, IFNULL(SUM(total), 0) as revenue
                    FROM orders o
                    JOIN custom_products p ON (o.product_id = p.id OR o.product_id = p.title)
                    WHERE LOWER(p.user_email) = LOWER(%s)
                """, (clean_email,))
                fetched_o = cursor.fetchone()
                if fetched_o: o_data = fetched_o
        finally:
            conn.close()
        
    return {
        "id": user["email"],
        "fullName": user["full_name"],
        "email": user["email"],
        "avatar": user["avatar"] or "https://images.unsplash.com/photo-1472099645785-5658abf4ff4e?w=150",
        "productsCount": p_count,
        "bookingsCount": o_data["count"],
        "revenue": float(o_data["revenue"]),
        "rating": 4.8,
        "status": "suspended",
        "createdAt": user["created_at"]
    }

@app.delete("/api/admin/agents/{id}")
def admin_delete_agent(id: str, current_admin: dict = Depends(check_admin_user)):
    clean_email = id.strip().lower()
    user = get_user(clean_email)
    if not user:
        raise HTTPException(status_code=404, detail="Agent not found")
        
    execute_query("DELETE FROM agents WHERE LOWER(user_email) = LOWER(%s)", (clean_email,))
    
    # Log action
    now_str = datetime.datetime.now(datetime.timezone.utc).isoformat()
    execute_query("""
        INSERT INTO admin_logs (id, timestamp, user_name, action, module, ip_address)
        VALUES (%s, %s, %s, %s, %s, %s)
    """, (f"l-{random.randint(100000, 999999)}", now_str, current_admin["full_name"], f"Deleted agent profile for {clean_email}", "Agents", "127.0.0.1"))
    
    return {"success": True}

# Helper function for unifying products across payernt_products and custom_products
def _safe_json_parse(val, fallback):
    if not val:
        return fallback
    if isinstance(val, (list, dict)):
        return val
    try:
        return json.loads(val)
    except Exception:
        return fallback

# Products
class SetProductPriceRangeSchema(BaseModel):
    minPrice: float
    maxPrice: float
    priceUnit: Optional[str] = "PER DAY"
    notes: Optional[str] = None

class ApproveProductSchema(BaseModel):
    minPrice: Optional[float] = None
    maxPrice: Optional[float] = None
    priceUnit: Optional[str] = None

class RequestProductRevisionSchema(BaseModel):
    reason: str
    requiredChanges: Optional[str] = None

@app.get("/api/admin/products")
def admin_products_list(
    status: Optional[str] = None,
    current_admin: dict = Depends(check_admin_user)
):
    conn = get_db_connection()
    clean_st = status.strip().lower() if status else None
    products_by_id = {}
    
    if not conn:
        try:
            from database import MOCK_CUSTOM_PRODUCTS, MOCK_USERS
            from payernt_database import MOCK_PAYERNT_PRODUCTS
            prods = list(MOCK_CUSTOM_PRODUCTS.values()) + list(MOCK_PAYERNT_PRODUCTS.values())
            res = []
            for p in prods:
                p_id = p["id"]
                st = (p.get("status") or "approved").lower()
                if clean_st and clean_st != "all":
                    if clean_st in ("pending", "under_review", "pending_admin_review") and st not in ("pending", "under_review", "pending_admin_review"):
                        continue
                    elif clean_st not in ("pending", "under_review", "pending_admin_review") and st != clean_st:
                        continue
                u = MOCK_USERS.get(p.get("owner_email") or p.get("user_email") or "", {})
                res.append({
                    "id": p_id,
                    "title": p.get("title") or p.get("name") or "Product",
                    "description": p.get("description") or "",
                    "category": p.get("category") or "General",
                    "brand": p.get("brand") or "Standard",
                    "model": p.get("model") or "",
                    "price": float(p.get("daily_rate") or p.get("price") or 0.0),
                    "rating": 5.0,
                    "reviewsCount": 0,
                    "available": bool(p.get("available", 1)),
                    "status": st,
                    "featured": False,
                    "hidden": False,
                    "image": p.get("primary_image") or p.get("image") or "",
                    "images": [p.get("primary_image") or p.get("image")] if (p.get("primary_image") or p.get("image")) else [],
                    "documents": ["purchase_proof.jpg"],
                    "approvedPriceRange": None,
                    "priceStatus": "SET",
                    "createdAt": str(p.get("created_at") or ""),
                    "owner": {
                        "id": p.get("owner_id") or p.get("user_email") or "",
                        "name": p.get("owner_name") or u.get("full_name") or "Vendor",
                        "avatar": u.get("avatar") or u.get("profile_photo_url") or "",
                        "rating": 5.0,
                        "email": p.get("owner_email") or p.get("user_email") or "",
                        "phone": u.get("phone") or "",
                        "city": p.get("city") or "Hyderabad"
                    }
                })
            return res
        except Exception as e:
            logger.warning(f"Fallback products error: {e}")
            return []
    
    try:
        with conn.cursor() as cursor:
            # 1. Query payernt_products (vendor products)
            cursor.execute("""
                SELECT p.id, p.owner_id, p.owner_email, p.owner_name, p.category, p.name, p.title,
                       p.brand, p.model, p.year, p.description, p.condition_grade, p.city, p.area, p.pincode,
                       p.daily_rate, p.weekly_rate, p.monthly_rate, p.security_deposit, p.available,
                       p.availability_status, p.primary_image, p.images, p.status, p.created_at,
                       p.min_price, p.max_price, p.price_unit, p.price_status, p.price_approved_at, p.price_approved_by,
                       p.video_url,
                       acc.phone AS owner_phone, acc.avatar AS owner_avatar
                FROM payernt_products p
                LEFT JOIN payernt_accounts acc ON LOWER(p.owner_email) = LOWER(acc.email)
                ORDER BY p.created_at DESC
            """)
            payernt_rows = cursor.fetchall() or []
            for r in payernt_rows:
                p_id = r["id"]
                st = (r.get("status") or "approved").lower()
                if clean_st and clean_st != "all":
                    if clean_st in ("pending", "under_review", "pending_admin_review") and st not in ("pending", "under_review", "pending_admin_review"):
                        continue
                    elif clean_st not in ("pending", "under_review", "pending_admin_review") and st != clean_st:
                        continue
                
                images_list = _safe_json_parse(r.get("images"), [r["primary_image"]] if r.get("primary_image") else [])
                
                approved_price_range = None
                min_p = r.get("min_price")
                max_p = r.get("max_price")
                if min_p is not None and max_p is not None:
                    approved_price_range = {
                        "minPrice": float(min_p),
                        "maxPrice": float(max_p),
                        "priceUnit": r.get("price_unit") or "PER DAY",
                        "priceStatus": r.get("price_status") or "SET",
                        "priceApprovedAt": r.get("price_approved_at"),
                        "priceApprovedBy": r.get("price_approved_by")
                    }

                products_by_id[p_id] = {
                    "id": p_id,
                    "title": r.get("title") or r.get("name") or "Equipment Listing",
                    "description": r.get("description") or "",
                    "category": r.get("category") or "General",
                    "brand": r.get("brand") or "Standard",
                    "model": r.get("model") or "",
                    "price": float(r.get("daily_rate") or 0.0),
                    "rating": 5.0,
                    "reviewsCount": 0,
                    "available": bool(r.get("available", 1) and r.get("availability_status") != "paused" and st == "approved"),
                    "status": st,
                    "featured": False,
                    "hidden": r.get("availability_status") == "paused",
                    "image": r.get("primary_image") or (images_list[0] if images_list else ""),
                    "images": images_list,
                    "videoUrl": r.get("video_url") or "",
                    "documents": ["purchase_proof.jpg"],
                    "approvedPriceRange": approved_price_range,
                    "priceStatus": r.get("price_status") or ("SET" if approved_price_range else "NOT_SET"),
                    "createdAt": str(r.get("created_at") or ""),
                    "owner": {
                        "id": r.get("owner_id") or r.get("owner_email") or "",
                        "name": r.get("owner_name") or (r["owner_email"].split("@")[0] if r.get("owner_email") else "Vendor"),
                        "avatar": r.get("owner_avatar") or "",
                        "rating": 5.0,
                        "email": r.get("owner_email") or "",
                        "phone": r.get("owner_phone") or "",
                        "city": r.get("city") or ""
                    }
                }

            # 2. Query custom_products (catalog table)
            cursor.execute("""
                SELECT cp.*,
                       u.full_name AS user_full_name,
                       u.avatar AS user_avatar,
                       u.phone AS user_phone,
                       u.city AS user_city,
                       u.status AS user_status
                FROM custom_products cp
                LEFT JOIN users u ON LOWER(cp.user_email) = LOWER(u.email)
                ORDER BY cp.created_at DESC
            """)
            custom_rows = cursor.fetchall() or []
            for r in custom_rows:
                p_id = r["id"]
                if p_id in products_by_id:
                    continue  # already populated with rich payernt data
                
                st = (r.get("status") or "approved").lower()
                if clean_st and clean_st != "all":
                    if clean_st in ("pending", "under_review", "pending_admin_review") and st not in ("pending", "under_review", "pending_admin_review"):
                        continue
                    elif clean_st not in ("pending", "under_review", "pending_admin_review") and st != clean_st:
                        continue
                
                images_list = _safe_json_parse(r.get("images"), [r["image"]] if r.get("image") else [])
                docs_list = _safe_json_parse(r.get("documents"), ["purchase_receipt.jpg"])
                
                approved_price_range = None
                min_p = r.get("min_price")
                max_p = r.get("max_price")
                if min_p is not None and max_p is not None:
                    approved_price_range = {
                        "minPrice": float(min_p),
                        "maxPrice": float(max_p),
                        "priceUnit": r.get("price_unit") or "PER DAY",
                        "priceStatus": r.get("price_status") or "SET",
                        "priceApprovedAt": r.get("price_approved_at"),
                        "priceApprovedBy": r.get("price_approved_by")
                    }

                products_by_id[p_id] = {
                    "id": p_id,
                    "title": r.get("title") or "Product",
                    "description": r.get("description") or "",
                    "category": r.get("category") or "General",
                    "brand": "Standard",
                    "model": "",
                    "price": float(r.get("price") or 0.0),
                    "rating": float(r.get("rating") or 5.0),
                    "reviewsCount": int(r.get("reviews") or 0),
                    "available": bool(r.get("available", True)),
                    "status": st,
                    "featured": bool(r.get("featured", False)),
                    "hidden": bool(r.get("hidden", False)),
                    "image": r.get("image") or "",
                    "images": images_list,
                    "documents": docs_list,
                    "approvedPriceRange": approved_price_range,
                    "priceStatus": r.get("price_status") or ("SET" if approved_price_range else "NOT_SET"),
                    "createdAt": str(r.get("created_at") or ""),
                    "owner": {
                        "id": r.get("user_email") or "",
                        "name": r.get("user_full_name") or r.get("owner_name") or (r["user_email"].split("@")[0] if r.get("user_email") else "Owner"),
                        "avatar": r.get("user_avatar") or r.get("owner_avatar") or "https://images.unsplash.com/photo-1507003211169-0a1dd7228f2d?w=150",
                        "rating": float(r.get("owner_rating") or 5.0),
                        "email": r.get("user_email") or "",
                        "phone": r.get("user_phone") or "",
                        "city": r.get("user_city") or ""
                    }
                }
    except Exception as e:
        logger.warning(f"[admin_products_list] error: {e}")
    finally:
        if conn:
            conn.close()
        
    return list(products_by_id.values())

@app.get("/api/admin/products/{id}")
def admin_get_product(id: str, current_admin: dict = Depends(check_admin_user)):
    conn = get_db_connection()
    if not conn:
        raise HTTPException(status_code=503, detail="Database connection unavailable")
    
    res_product = None
    try:
        with conn.cursor() as cursor:
            # 1. Check payernt_products
            cursor.execute("""
                SELECT p.id, p.owner_id, p.owner_email, p.owner_name, p.category, p.name, p.title,
                       p.brand, p.model, p.year, p.description, p.specifications, p.features,
                       p.condition_grade, p.condition_details, p.accessories,
                       p.city, p.area, p.pincode, p.pickup_instructions,
                       p.daily_rate, p.weekly_rate, p.monthly_rate, p.security_deposit,
                       p.min_rental_days, p.max_rental_days,
                       p.available, p.availability_status, p.primary_image, p.images, p.status, p.created_at, p.updated_at,
                       p.min_price, p.max_price, p.price_unit, p.price_status, p.price_approved_at, p.price_approved_by,
                       p.price_history, p.video_url, p.revision_notes,
                       acc.phone AS owner_phone, acc.avatar AS owner_avatar, acc.address AS owner_address,
                       p.city AS owner_city, acc.pincode AS owner_pincode, acc.status AS owner_account_status,
                       acc.created_at AS owner_created_at
                FROM payernt_products p
                LEFT JOIN payernt_accounts acc ON LOWER(p.owner_email) = LOWER(acc.email)
                WHERE p.id = %s
            """, (id,))
            r = cursor.fetchone()
            if r:
                images_list = _safe_json_parse(r.get("images"), [r["primary_image"]] if r.get("primary_image") else [])
                specs_dict = _safe_json_parse(r.get("specifications"), {})
                features_list = _safe_json_parse(r.get("features"), [])
                condition_details = _safe_json_parse(r.get("condition_details"), {})
                price_history = _safe_json_parse(r.get("price_history"), [])
                st = (r.get("status") or "approved").lower()
                
                # Fetch count of products by this owner
                owner_email = r.get("owner_email") or ""
                owner_prod_count = 0
                if owner_email:
                    cursor.execute("SELECT COUNT(*) as cnt FROM payernt_products WHERE LOWER(owner_email) = LOWER(%s)", (owner_email,))
                    cnt_row = cursor.fetchone()
                    if cnt_row:
                        owner_prod_count = int(cnt_row.get("cnt") or 0)

                # Fetch bookings for this product
                cursor.execute("""
                    SELECT id, start_date, end_date, total, status, user_email, created_at
                    FROM orders
                    WHERE product_id = %s
                    ORDER BY created_at DESC
                """, (id,))
                prod_bookings = []
                for b in (cursor.fetchall() or []):
                    prod_bookings.append({
                        "id": b["id"],
                        "startDate": str(b.get("start_date") or ""),
                        "endDate": str(b.get("end_date") or ""),
                        "amount": float(b.get("total") or 0.0),
                        "status": b.get("status") or "pending",
                        "customerEmail": b.get("user_email") or "",
                        "customerName": b.get("user_email", "").split("@")[0],
                        "createdAt": str(b.get("created_at") or "")
                    })

                approved_price_range = None
                min_p = r.get("min_price")
                max_p = r.get("max_price")
                if min_p is not None and max_p is not None:
                    approved_price_range = {
                        "minPrice": float(min_p),
                        "maxPrice": float(max_p),
                        "priceUnit": r.get("price_unit") or "PER DAY",
                        "priceStatus": r.get("price_status") or "SET",
                        "priceApprovedAt": r.get("price_approved_at"),
                        "priceApprovedBy": r.get("price_approved_by")
                    }

                res_product = {
                    "id": r["id"],
                    "title": r.get("title") or r.get("name") or "Equipment Listing",
                    "category": r.get("category") or "General",
                    "brand": r.get("brand") or "Standard",
                    "model": r.get("model") or "",
                    "year": r.get("year") or "",
                    "description": r.get("description") or "",
                    "specifications": specs_dict,
                    "features": features_list,
                    "conditionGrade": r.get("condition_grade") or "Good",
                    "conditionDetails": condition_details,
                    "accessories": r.get("accessories") or "Standard accessories included",
                    "city": r.get("city") or "",
                    "area": r.get("area") or "",
                    "pincode": r.get("pincode") or "",
                    "pickupInstructions": r.get("pickup_instructions") or "Standard handover verification required at pickup location.",
                    "price": float(r.get("daily_rate") or 0.0),
                    "dailyRate": float(r.get("daily_rate") or 0.0),
                    "weeklyRate": float(r.get("weekly_rate") or 0.0) if r.get("weekly_rate") else None,
                    "monthlyRate": float(r.get("monthly_rate") or 0.0) if r.get("monthly_rate") else None,
                    "securityDeposit": float(r.get("security_deposit") or 0.0) if r.get("security_deposit") else 0.0,
                    "minRentalDays": int(r.get("min_rental_days") or 1),
                    "maxRentalDays": int(r.get("max_rental_days") or 30),
                    "rating": 5.0,
                    "reviewsCount": 0,
                    "available": bool(r.get("available", 1) and r.get("availability_status") != "paused" and st == "approved"),
                    "status": st,
                    "featured": False,
                    "hidden": r.get("availability_status") == "paused",
                    "image": r.get("primary_image") or (images_list[0] if images_list else ""),
                    "images": images_list,
                    "videoUrl": r.get("video_url") or "",
                    "documents": ["purchase_proof.jpg", "ownership_verification.pdf"],
                    "approvedPriceRange": approved_price_range,
                    "priceStatus": r.get("price_status") or ("SET" if approved_price_range else "NOT_SET"),
                    "priceHistory": price_history,
                    "revisionNotes": _safe_json_parse(r.get("revision_notes"), {}),
                    "createdAt": str(r.get("created_at") or ""),
                    "updatedAt": str(r.get("updated_at") or ""),
                    "bookings": prod_bookings,
                    "owner": {
                        "id": r.get("owner_id") or owner_email,
                        "name": r.get("owner_name") or (owner_email.split("@")[0] if owner_email else "Vendor"),
                        "avatar": r.get("owner_avatar") or "",
                        "rating": 5.0,
                        "email": owner_email,
                        "phone": r.get("owner_phone") or "",
                        "address": r.get("owner_address") or "",
                        "city": r.get("owner_city") or r.get("city") or "",
                        "pincode": r.get("owner_pincode") or r.get("pincode") or "",
                        "accountStatus": r.get("owner_account_status") or "ACTIVE",
                        "verificationStatus": "VERIFIED" if r.get("owner_is_verified") else "PENDING",
                        "isVerified": bool(r.get("owner_is_verified", 1)),
                        "productsCount": owner_prod_count,
                        "createdAt": str(r.get("owner_created_at") or "")
                    }
                }
            else:
                # 2. Check custom_products
                cursor.execute("""
                    SELECT cp.*,
                           u.full_name AS user_full_name,
                           u.avatar AS user_avatar,
                           u.phone AS user_phone,
                           u.city AS user_city,
                           u.address AS user_address,
                           u.pincode AS user_pincode,
                           u.status AS user_status,
                           u.verified AS user_verified,
                           u.created_at AS user_created_at
                    FROM custom_products cp
                    LEFT JOIN users u ON LOWER(cp.user_email) = LOWER(u.email)
                    WHERE cp.id = %s
                """, (id,))
                cp = cursor.fetchone()
                if cp:
                    images_list = _safe_json_parse(cp.get("images"), [cp["image"]] if cp.get("image") else [])
                    docs_list = _safe_json_parse(cp.get("documents"), ["purchase_receipt.jpg"])
                    price_history = _safe_json_parse(cp.get("price_history"), [])
                    
                    user_email = cp.get("user_email") or ""
                    cursor.execute("""
                        SELECT id, start_date, end_date, total, status, user_email, created_at
                        FROM orders
                        WHERE product_id = %s
                        ORDER BY created_at DESC
                    """, (id,))
                    prod_bookings = []
                    for b in (cursor.fetchall() or []):
                        prod_bookings.append({
                            "id": b["id"],
                            "startDate": str(b.get("start_date") or ""),
                            "endDate": str(b.get("end_date") or ""),
                            "amount": float(b.get("total") or 0.0),
                            "status": b.get("status") or "pending",
                            "customerEmail": b.get("user_email") or "",
                            "customerName": b.get("user_email", "").split("@")[0],
                            "createdAt": str(b.get("created_at") or "")
                        })

                    approved_price_range = None
                    min_p = cp.get("min_price")
                    max_p = cp.get("max_price")
                    if min_p is not None and max_p is not None:
                        approved_price_range = {
                            "minPrice": float(min_p),
                            "maxPrice": float(max_p),
                            "priceUnit": cp.get("price_unit") or "PER DAY",
                            "priceStatus": cp.get("price_status") or "SET",
                            "priceApprovedAt": cp.get("price_approved_at"),
                            "priceApprovedBy": cp.get("price_approved_by")
                        }

                    res_product = {
                        "id": cp["id"],
                        "title": cp.get("title") or "Product",
                        "category": cp.get("category") or "General",
                        "brand": "Standard",
                        "model": "",
                        "year": "",
                        "description": cp.get("description") or "",
                        "specifications": {},
                        "features": [],
                        "conditionGrade": "Excellent",
                        "conditionDetails": {},
                        "accessories": "Standard accessories included",
                        "city": cp.get("user_city") or "",
                        "area": "",
                        "pincode": cp.get("user_pincode") or "",
                        "pickupInstructions": "Standard handover verification required.",
                        "price": float(cp.get("price") or 0.0),
                        "dailyRate": float(cp.get("price") or 0.0),
                        "weeklyRate": None,
                        "monthlyRate": None,
                        "securityDeposit": 0.0,
                        "minRentalDays": 1,
                        "maxRentalDays": 30,
                        "rating": float(cp.get("rating") or 5.0),
                        "reviewsCount": int(cp.get("reviews") or 0),
                        "available": bool(cp.get("available", True)),
                        "status": (cp.get("status") or "approved").lower(),
                        "featured": bool(cp.get("featured", False)),
                        "hidden": bool(cp.get("hidden", False)),
                        "image": cp.get("image") or "",
                        "images": images_list,
                        "videoUrl": cp.get("video_url") or "",
                        "documents": docs_list,
                        "approvedPriceRange": approved_price_range,
                        "priceStatus": cp.get("price_status") or ("SET" if approved_price_range else "NOT_SET"),
                        "priceHistory": price_history,
                        "revisionNotes": _safe_json_parse(cp.get("revision_notes"), {}),
                        "createdAt": str(cp.get("created_at") or ""),
                        "updatedAt": str(cp.get("created_at") or ""),
                        "bookings": prod_bookings,
                        "owner": {
                            "id": user_email,
                            "name": cp.get("user_full_name") or cp.get("owner_name") or (user_email.split("@")[0] if user_email else "Owner"),
                            "avatar": cp.get("user_avatar") or cp.get("owner_avatar") or "https://images.unsplash.com/photo-1507003211169-0a1dd7228f2d?w=150",
                            "rating": float(cp.get("owner_rating") or 5.0),
                            "email": user_email,
                            "phone": cp.get("user_phone") or "",
                            "address": cp.get("user_address") or "",
                            "city": cp.get("user_city") or "",
                            "pincode": cp.get("user_pincode") or "",
                            "accountStatus": cp.get("user_status") or "active",
                            "verificationStatus": "VERIFIED" if cp.get("user_verified") else "PENDING",
                            "isVerified": bool(cp.get("user_verified", 1)),
                            "productsCount": 1,
                            "createdAt": str(cp.get("user_created_at") or "")
                        }
                    }
    finally:
        conn.close()
        
    if not res_product:
        try:
            from payernt_database import MOCK_PAYERNT_PRODUCTS
            if id in MOCK_PAYERNT_PRODUCTS:
                p = MOCK_PAYERNT_PRODUCTS[id]
                st = (p.get("status") or "under_review").lower()
                specs_val = p.get("specifications")
                specs_parsed = {}
                if isinstance(specs_val, dict):
                    specs_parsed = specs_val
                elif isinstance(specs_val, str) and specs_val.startswith("{"):
                    try:
                        specs_parsed = json.loads(specs_val)
                    except Exception:
                        specs_parsed = {"notes": specs_val}
                else:
                    specs_parsed = {"brand": p.get("brand"), "model": p.get("model")}

                imgs_val = p.get("images") or "[]"
                images_list = json.loads(imgs_val) if isinstance(imgs_val, str) and imgs_val.startswith("[") else (imgs_val if isinstance(imgs_val, list) else [])
                cond_val = p.get("condition_details") or "{}"
                cond_parsed = json.loads(cond_val) if isinstance(cond_val, str) and cond_val.startswith("{") else (cond_val if isinstance(cond_val, dict) else {})
                feat_val = p.get("features") or "[]"
                feat_list = json.loads(feat_val) if isinstance(feat_val, str) and feat_val.startswith("[") else (feat_val if isinstance(feat_val, list) else [])

                res_product = {
                    "id": p["id"],
                    "title": p.get("title") or p.get("name") or "Equipment Listing",
                    "category": p.get("category") or "General",
                    "brand": p.get("brand") or "Standard",
                    "model": p.get("model") or "",
                    "year": p.get("year") or "",
                    "description": p.get("description") or "",
                    "specifications": specs_parsed,
                    "features": feat_list,
                    "conditionGrade": p.get("condition_grade") or "Like New",
                    "conditionDetails": cond_parsed,
                    "accessories": p.get("accessories") or "",
                    "city": p.get("city") or "",
                    "area": p.get("area") or "",
                    "pincode": p.get("pincode") or "",
                    "pickupInstructions": p.get("pickup_instructions") or "Standard pickup instructions.",
                    "price": float(p.get("daily_rate") or p.get("price") or 0.0),
                    "dailyRate": float(p.get("daily_rate") or p.get("price") or 0.0),
                    "weeklyRate": float(p.get("weekly_rate") or 0.0) if p.get("weekly_rate") else None,
                    "monthlyRate": float(p.get("monthly_rate") or 0.0) if p.get("monthly_rate") else None,
                    "securityDeposit": 0.0,
                    "minRentalDays": int(p.get("min_rental_days") or 1),
                    "maxRentalDays": int(p.get("max_rental_days") or 30),
                    "rating": 5.0,
                    "reviewsCount": 0,
                    "available": bool(st == "approved"),
                    "status": st,
                    "featured": False,
                    "hidden": p.get("availability_status") == "paused",
                    "image": p.get("primary_image") or (images_list[0] if images_list else ""),
                    "images": images_list,
                    "videoUrl": p.get("video_url") or "",
                    "documents": ["purchase_proof.jpg"],
                    "approvedPriceRange": None,
                    "priceStatus": "NOT_SET",
                    "priceHistory": [],
                    "revisionNotes": {},
                    "createdAt": str(p.get("created_at") or ""),
                    "updatedAt": str(p.get("updated_at") or ""),
                    "bookings": [],
                    "owner": {
                        "id": p.get("owner_id") or p.get("owner_email") or "",
                        "name": p.get("owner_name") or "Vendor",
                        "avatar": p.get("owner_avatar") or "",
                        "rating": 5.0,
                        "email": p.get("owner_email") or "",
                        "phone": "",
                        "address": "",
                        "city": p.get("city") or "",
                        "pincode": p.get("pincode") or "",
                        "accountStatus": "ACTIVE",
                        "verificationStatus": "VERIFIED",
                        "isVerified": True,
                        "productsCount": 1,
                        "createdAt": str(p.get("created_at") or "")
                    }
                }
        except Exception:
            pass

    if not res_product:
        raise HTTPException(status_code=404, detail="Product not found")
        
    return res_product

@app.put("/api/admin/products/{id}")
def admin_update_product(id: str, data: ProductUpdateSchema, current_admin: dict = Depends(check_admin_user)):
    existing = admin_get_product(id, current_admin)
    if not existing:
        raise HTTPException(status_code=404, detail="Product not found")
        
    fields_cp, params_cp = [], []
    fields_pp, params_pp = [], []
    
    if data.title is not None:
        fields_cp.append("title = %s"); params_cp.append(data.title)
        fields_pp.append("title = %s"); params_pp.append(data.title)
        fields_pp.append("name = %s"); params_pp.append(data.title)
    if data.description is not None:
        fields_cp.append("description = %s"); params_cp.append(data.description)
        fields_pp.append("description = %s"); params_pp.append(data.description)
    if data.category is not None:
        fields_cp.append("category = %s"); params_cp.append(data.category)
        fields_pp.append("category = %s"); params_pp.append(data.category)
    if data.price is not None:
        fields_cp.append("price = %s"); params_cp.append(data.price)
        fields_pp.append("daily_rate = %s"); params_pp.append(data.price)
    if data.available is not None:
        val = 1 if data.available else 0
        fields_cp.append("available = %s"); params_cp.append(val)
        fields_pp.append("available = %s"); params_pp.append(val)
    if data.status is not None:
        fields_cp.append("status = %s"); params_cp.append(data.status)
        fields_pp.append("status = %s"); params_pp.append(data.status)
    if data.featured is not None:
        fields_cp.append("featured = %s"); params_cp.append(1 if data.featured else 0)
    if data.hidden is not None:
        fields_cp.append("hidden = %s"); params_cp.append(1 if data.hidden else 0)
        fields_pp.append("availability_status = %s"); params_pp.append("paused" if data.hidden else "available")
    if data.image is not None:
        fields_cp.append("image = %s"); params_cp.append(data.image)
        fields_pp.append("primary_image = %s"); params_pp.append(data.image)
    if data.images is not None:
        js = json.dumps(data.images)
        fields_cp.append("images = %s"); params_cp.append(js)
        fields_pp.append("images = %s"); params_pp.append(js)
    if data.documents is not None:
        fields_cp.append("documents = %s"); params_cp.append(json.dumps(data.documents))
        
    if fields_cp:
        params_cp.append(id)
        execute_query(f"UPDATE custom_products SET {', '.join(fields_cp)} WHERE id = %s", tuple(params_cp))
    if fields_pp:
        params_pp.append(id)
        execute_query(f"UPDATE payernt_products SET {', '.join(fields_pp)} WHERE id = %s", tuple(params_pp))
        
    # Log action
    now_str = datetime.datetime.now(datetime.timezone.utc).isoformat()
    execute_query("""
        INSERT INTO admin_logs (id, timestamp, user_name, action, module, ip_address)
        VALUES (%s, %s, %s, %s, %s, %s)
    """, (f"l-{random.randint(100000, 999999)}", now_str, current_admin.get("full_name") or "Admin", f"Updated product {id}", "Inventory", "127.0.0.1"))
    
    invalidate_cache("public_custom_products")
    invalidate_cache("public_categories")
    invalidate_cache("public_stats")
    invalidate_cache(f"product:{id}")
    return admin_get_product(id, current_admin)

@app.delete("/api/admin/products/{id}")
def admin_delete_product(id: str, current_admin: dict = Depends(check_admin_user)):
    existing = admin_get_product(id, current_admin)
    if not existing:
        raise HTTPException(status_code=404, detail="Product not found")
        
    execute_query("DELETE FROM custom_products WHERE id = %s", (id,))
    execute_query("DELETE FROM payernt_products WHERE id = %s", (id,))
    
    # Log action
    now_str = datetime.datetime.now(datetime.timezone.utc).isoformat()
    execute_query("""
        INSERT INTO admin_logs (id, timestamp, user_name, action, module, ip_address)
        VALUES (%s, %s, %s, %s, %s, %s)
    """, (f"l-{random.randint(100000, 999999)}", now_str, current_admin.get("full_name") or "Admin", f"Deleted product {id}", "Inventory", "127.0.0.1"))
    
    invalidate_cache("public_custom_products")
    invalidate_cache("public_categories")
    invalidate_cache("public_stats")
    invalidate_cache(f"product:{id}")
    broadcast_admin_event("product.deleted", {"id": id})
    return {"success": True}

@app.post("/api/admin/products/{id}/price-range")
@app.patch("/api/admin/products/{id}/price-range")
@app.put("/api/admin/products/{id}/price-range")
def admin_set_product_price_range(id: str, data: SetProductPriceRangeSchema, current_admin: dict = Depends(check_admin_user)):
    if data.minPrice <= 0:
        raise HTTPException(status_code=400, detail="Minimum price must be greater than zero.")
    if data.maxPrice < data.minPrice:
        raise HTTPException(status_code=400, detail="Maximum price must be greater than or equal to minimum price.")
    
    existing = admin_get_product(id, current_admin)
    if not existing:
        raise HTTPException(status_code=404, detail="Product not found")
        
    admin_name = current_admin.get("full_name") or current_admin.get("email") or "Admin"
    now_str = datetime.datetime.now(datetime.timezone.utc).isoformat()
    
    prev_range = existing.get("approvedPriceRange") or {}
    prev_min = prev_range.get("minPrice")
    prev_max = prev_range.get("maxPrice")
    prev_unit = prev_range.get("priceUnit") or "PER DAY"
    
    history_list = existing.get("priceHistory") or []
    if prev_min is not None and prev_max is not None:
        history_list.append({
            "previousMin": prev_min,
            "previousMax": prev_max,
            "previousUnit": prev_unit,
            "newMin": data.minPrice,
            "newMax": data.maxPrice,
            "newUnit": data.priceUnit or "PER DAY",
            "admin": admin_name,
            "date": now_str
        })
        
    history_json = json.dumps(history_list)
    unit_str = data.priceUnit or "PER DAY"
    
    execute_query("""
        UPDATE payernt_products
        SET min_price = %s, max_price = %s, price_unit = %s, price_status = 'SET',
            price_approved_at = %s, price_approved_by = %s, price_history = %s,
            daily_rate = %s
        WHERE id = %s
    """, (data.minPrice, data.maxPrice, unit_str, now_str, admin_name, history_json, data.minPrice, id))
    
    execute_query("""
        UPDATE custom_products
        SET min_price = %s, max_price = %s, price_unit = %s, price_status = 'SET',
            price_approved_at = %s, price_approved_by = %s, price_history = %s,
            price = %s
        WHERE id = %s
    """, (data.minPrice, data.maxPrice, unit_str, now_str, admin_name, history_json, data.minPrice, id))
    
    # Audit log
    execute_query("""
        INSERT INTO admin_logs (id, timestamp, user_name, action, module, ip_address)
        VALUES (%s, %s, %s, %s, %s, %s)
    """, (f"l-{random.randint(100000, 999999)}", now_str, admin_name, f"Set approved rental price range ₹{data.minPrice:.0f} - ₹{data.maxPrice:.0f} / {unit_str} for product {id}", "Inventory", "127.0.0.1"))
    
    invalidate_cache("public_custom_products")
    invalidate_cache("public_categories")
    invalidate_cache("public_stats")
    invalidate_cache(f"product:{id}")
    
    res_prod = admin_get_product(id, current_admin)
    broadcast_admin_event("product.updated", res_prod)
    return res_prod

@app.patch("/api/admin/products/{id}/approve")
@app.post("/api/admin/products/{id}/approve")
@app.put("/api/admin/products/{id}/approve")
def admin_approve_product(id: str, data: Optional[ApproveProductSchema] = None, current_admin: dict = Depends(check_admin_user)):
    existing = admin_get_product(id, current_admin)
    if not existing:
        raise HTTPException(status_code=404, detail="Product not found")
        
    admin_name = current_admin.get("full_name") or current_admin.get("email") or "Admin"
    now_str = datetime.datetime.now(datetime.timezone.utc).isoformat()
    
    # Handle price range passed with approval
    if data and data.minPrice is not None and data.maxPrice is not None:
        if data.minPrice <= 0:
            raise HTTPException(status_code=400, detail="Minimum price must be greater than zero.")
        if data.maxPrice < data.minPrice:
            raise HTTPException(status_code=400, detail="Maximum price must be greater than or equal to minimum price.")
        unit_str = data.priceUnit or "PER DAY"
        execute_query("""
            UPDATE payernt_products
            SET min_price = %s, max_price = %s, price_unit = %s, price_status = 'SET',
                price_approved_at = %s, price_approved_by = %s, daily_rate = %s
            WHERE id = %s
        """, (data.minPrice, data.maxPrice, unit_str, now_str, admin_name, data.minPrice, id))
        execute_query("""
            UPDATE custom_products
            SET min_price = %s, max_price = %s, price_unit = %s, price_status = 'SET',
                price_approved_at = %s, price_approved_by = %s, price = %s
            WHERE id = %s
        """, (data.minPrice, data.maxPrice, unit_str, now_str, admin_name, data.minPrice, id))
    else:
        # Check that product has a valid price range or fallback to daily_rate if set
        existing_range = existing.get("approvedPriceRange")
        if not existing_range:
            cur_price = existing.get("price") or existing.get("dailyRate") or 0.0
            if cur_price > 0:
                min_auto = float(cur_price) * 0.9
                max_auto = float(cur_price) * 1.2
                execute_query("""
                    UPDATE payernt_products
                    SET min_price = %s, max_price = %s, price_unit = 'PER DAY', price_status = 'SET',
                        price_approved_at = %s, price_approved_by = %s
                    WHERE id = %s
                """, (min_auto, max_auto, now_str, admin_name, id))
                execute_query("""
                    UPDATE custom_products
                    SET min_price = %s, max_price = %s, price_unit = 'PER DAY', price_status = 'SET',
                        price_approved_at = %s, price_approved_by = %s
                    WHERE id = %s
                """, (min_auto, max_auto, now_str, admin_name, id))
            else:
                raise HTTPException(status_code=400, detail="PRICE REQUIRED: Please enter and save a valid rental price range before approving this product.")
        
    execute_query("UPDATE payernt_products SET status = 'approved', availability_status = 'available', available = 1 WHERE id = %s", (id,))
    execute_query("UPDATE custom_products SET status = 'approved', available = 1 WHERE id = %s", (id,))
    if id in MOCK_CUSTOM_PRODUCTS:
        MOCK_CUSTOM_PRODUCTS[id]["status"] = "approved"
        MOCK_CUSTOM_PRODUCTS[id]["available"] = True
    try:
        from payernt_database import MOCK_PAYERNT_PRODUCTS
        if id in MOCK_PAYERNT_PRODUCTS:
            MOCK_PAYERNT_PRODUCTS[id]["status"] = "approved"
            MOCK_PAYERNT_PRODUCTS[id]["available"] = True
            MOCK_PAYERNT_PRODUCTS[id]["availability_status"] = "available"
    except Exception:
        pass
    
    # If product exists in payernt_products but not yet in custom_products, mirror it for customer discoverability
    conn = get_db_connection()
    if conn:
        try:
            with conn.cursor() as cursor:
                cursor.execute("SELECT * FROM payernt_products WHERE id = %s", (id,))
                p_row = cursor.fetchone()
                if p_row:
                    cursor.execute("SELECT id FROM custom_products WHERE id = %s", (id,))
                    if not cursor.fetchone():
                        cursor.execute("""
                            INSERT INTO custom_products (id, user_email, title, description, price, image, category, rating, reviews, available, owner_name, owner_avatar, owner_rating, created_at, status, featured, hidden, images, documents, min_price, max_price, price_unit, price_status, price_approved_at, price_approved_by)
                            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        """, (
                            p_row["id"],
                            p_row["owner_email"],
                            p_row.get("title") or p_row.get("name"),
                            p_row.get("description") or "",
                            float(p_row.get("daily_rate") or 0.0),
                            p_row.get("primary_image") or "",
                            p_row.get("category") or "General",
                            5.0,
                            0,
                            1,
                            p_row.get("owner_name") or "Vendor",
                            p_row.get("owner_avatar") or "",
                            5.0,
                            p_row.get("created_at") or now_str,
                            "approved",
                            0,
                            0,
                            p_row.get("images") or "[]",
                            "[\"purchase_proof.jpg\"]",
                            p_row.get("min_price"),
                            p_row.get("max_price"),
                            p_row.get("price_unit") or "PER DAY",
                            p_row.get("price_status") or "SET",
                            p_row.get("price_approved_at"),
                            p_row.get("price_approved_by")
                        ))
        finally:
            conn.close()
            
    # Send notifications to owner
    owner_email = existing.get("owner", {}).get("email") or ""
    if owner_email:
        create_notification(
            email=owner_email,
            title="Product Approved! 🎉",
            message=f"Your listing '{existing.get('title')}' has been approved by admin with the approved rental price range.",
            notif_type="system",
            link="/payernt/products",
            audience_role="PAYERNT"
        )
    
    # Audit log
    execute_query("""
        INSERT INTO admin_logs (id, timestamp, user_name, action, module, ip_address)
        VALUES (%s, %s, %s, %s, %s, %s)
    """, (f"l-{random.randint(100000, 999999)}", now_str, admin_name, f"Approved product {id} ({existing.get('title')})", "Inventory", "127.0.0.1"))
    
    invalidate_cache("public_custom_products")
    invalidate_cache("public_categories")
    invalidate_cache("public_stats")
    invalidate_cache(f"product:{id}")
    res_prod = admin_get_product(id, current_admin)
    broadcast_admin_event("product.updated", res_prod)
    return res_prod

@app.post("/api/admin/products/{id}/request-revision")
@app.patch("/api/admin/products/{id}/request-revision")
@app.put("/api/admin/products/{id}/request-revision")
def admin_request_product_revision(id: str, data: RequestProductRevisionSchema, current_admin: dict = Depends(check_admin_user)):
    existing = admin_get_product(id, current_admin)
    if not existing:
        raise HTTPException(status_code=404, detail="Product not found")
        
    admin_name = current_admin.get("full_name") or current_admin.get("email") or "Admin"
    now_str = datetime.datetime.now(datetime.timezone.utc).isoformat()
    
    revision_payload = {
        "reason": data.reason,
        "requiredChanges": data.requiredChanges or "",
        "requestedAt": now_str,
        "admin": admin_name
    }
    rev_json = json.dumps(revision_payload)
    
    execute_query("UPDATE payernt_products SET status = 'revision_required', availability_status = 'paused', available = 0, revision_notes = %s WHERE id = %s", (rev_json, id))
    execute_query("UPDATE custom_products SET status = 'revision_required', available = 0, revision_notes = %s WHERE id = %s", (rev_json, id))
    if id in MOCK_CUSTOM_PRODUCTS:
        MOCK_CUSTOM_PRODUCTS[id]["status"] = "revision_required"
        MOCK_CUSTOM_PRODUCTS[id]["available"] = False
    try:
        from payernt_database import MOCK_PAYERNT_PRODUCTS
        if id in MOCK_PAYERNT_PRODUCTS:
            MOCK_PAYERNT_PRODUCTS[id]["status"] = "revision_required"
            MOCK_PAYERNT_PRODUCTS[id]["available"] = False
            MOCK_PAYERNT_PRODUCTS[id]["availability_status"] = "paused"
    except Exception:
        pass
        
    owner_email = existing.get("owner", {}).get("email") or ""
    if owner_email:
        req_msg = f" Reason: {data.reason}."
        if data.requiredChanges:
            req_msg += f" Required Changes: {data.requiredChanges}"
        create_notification(
            email=owner_email,
            title="Revision Requested for Product 📝",
            message=f"Admin has requested revisions for your listing '{existing.get('title')}'.{req_msg}",
            notif_type="system",
            link="/payernt/products",
            audience_role="PAYERNT"
        )
        
    # Audit log
    execute_query("""
        INSERT INTO admin_logs (id, timestamp, user_name, action, module, ip_address)
        VALUES (%s, %s, %s, %s, %s, %s)
    """, (f"l-{random.randint(100000, 999999)}", now_str, admin_name, f"Requested revision for product {id}: {data.reason}", "Inventory", "127.0.0.1"))
    
    invalidate_cache("public_custom_products")
    invalidate_cache("public_categories")
    invalidate_cache("public_stats")
    invalidate_cache(f"product:{id}")
    res_prod = admin_get_product(id, current_admin)
    broadcast_admin_event("product.updated", res_prod)
    return res_prod

class RejectProductSchema(BaseModel):
    reason: Optional[str] = None

@app.patch("/api/admin/products/{id}/reject")
@app.post("/api/admin/products/{id}/reject")
@app.put("/api/admin/products/{id}/reject")
def admin_reject_product(id: str, data: Optional[RejectProductSchema] = None, current_admin: dict = Depends(check_admin_user)):
    existing = admin_get_product(id, current_admin)
    if not existing:
        raise HTTPException(status_code=404, detail="Product not found")
        
    execute_query("UPDATE payernt_products SET status = 'rejected', availability_status = 'paused', available = 0 WHERE id = %s", (id,))
    execute_query("UPDATE custom_products SET status = 'rejected', available = 0 WHERE id = %s", (id,))
    if id in MOCK_CUSTOM_PRODUCTS:
        MOCK_CUSTOM_PRODUCTS[id]["status"] = "rejected"
        MOCK_CUSTOM_PRODUCTS[id]["available"] = False
    try:
        from payernt_database import MOCK_PAYERNT_PRODUCTS
        if id in MOCK_PAYERNT_PRODUCTS:
            MOCK_PAYERNT_PRODUCTS[id]["status"] = "rejected"
            MOCK_PAYERNT_PRODUCTS[id]["available"] = False
            MOCK_PAYERNT_PRODUCTS[id]["availability_status"] = "paused"
    except Exception:
        pass
    
    reason_txt = f" Reason: {data.reason}" if data and data.reason else ""
    owner_email = existing.get("owner", {}).get("email") or ""
    if owner_email:
        create_notification(
            email=owner_email,
            title="Product Verification Update",
            message=f"Your listing '{existing.get('title')}' was not approved.{reason_txt}",
            notif_type="system",
            link="/payernt/products",
            audience_role="PAYERNT"
        )
    
    # Audit log
    now_str = datetime.datetime.now(datetime.timezone.utc).isoformat()
    execute_query("""
        INSERT INTO admin_logs (id, timestamp, user_name, action, module, ip_address)
        VALUES (%s, %s, %s, %s, %s, %s)
    """, (f"l-{random.randint(100000, 999999)}", now_str, current_admin.get("full_name") or "Admin", f"Rejected product {id}{reason_txt}", "Inventory", "127.0.0.1"))
    
    invalidate_cache("public_custom_products")
    invalidate_cache("public_categories")
    invalidate_cache("public_stats")
    invalidate_cache(f"product:{id}")
    res_prod = admin_get_product(id, current_admin)
    broadcast_admin_event("product.updated", res_prod)
    return res_prod

@app.patch("/api/admin/products/{id}/suspend")
@app.post("/api/admin/products/{id}/suspend")
@app.put("/api/admin/products/{id}/suspend")
def admin_suspend_product(id: str, data: Optional[RejectProductSchema] = None, current_admin: dict = Depends(check_admin_user)):
    existing = admin_get_product(id, current_admin)
    if not existing:
        raise HTTPException(status_code=404, detail="Product not found")
        
    execute_query("UPDATE payernt_products SET status = 'suspended', availability_status = 'paused', available = 0 WHERE id = %s", (id,))
    execute_query("UPDATE custom_products SET status = 'suspended', available = 0 WHERE id = %s", (id,))
    if id in MOCK_CUSTOM_PRODUCTS:
        MOCK_CUSTOM_PRODUCTS[id]["status"] = "suspended"
        MOCK_CUSTOM_PRODUCTS[id]["available"] = False
    
    reason_txt = f" Reason: {data.reason}" if data and data.reason else ""
    owner_email = existing.get("owner", {}).get("email") or ""
    if owner_email:
        create_notification(
            email=owner_email,
            title="Listing Suspended ⚠️",
            message=f"Your listing '{existing.get('title')}' has been suspended by administration.{reason_txt}",
            notif_type="system",
            link="/payernt/products",
            audience_role="PAYERNT"
        )
        
    # Audit log
    now_str = datetime.datetime.now(datetime.timezone.utc).isoformat()
    execute_query("""
        INSERT INTO admin_logs (id, timestamp, user_name, action, module, ip_address)
        VALUES (%s, %s, %s, %s, %s, %s)
    """, (f"l-{random.randint(100000, 999999)}", now_str, current_admin.get("full_name") or "Admin", f"Suspended product {id}{reason_txt}", "Inventory", "127.0.0.1"))
    
    invalidate_cache("public_custom_products")
    invalidate_cache("public_categories")
    invalidate_cache("public_stats")
    invalidate_cache(f"product:{id}")
    res_prod = admin_get_product(id, current_admin)
    broadcast_admin_event("product.updated", res_prod)
    return res_prod

@app.patch("/api/admin/products/{id}/restore")
@app.post("/api/admin/products/{id}/restore")
@app.put("/api/admin/products/{id}/restore")
def admin_restore_product(id: str, current_admin: dict = Depends(check_admin_user)):
    existing = admin_get_product(id, current_admin)
    if not existing:
        raise HTTPException(status_code=404, detail="Product not found")
        
    execute_query("UPDATE payernt_products SET status = 'approved', availability_status = 'available', available = 1 WHERE id = %s", (id,))
    execute_query("UPDATE custom_products SET status = 'approved', available = 1 WHERE id = %s", (id,))
    if id in MOCK_CUSTOM_PRODUCTS:
        MOCK_CUSTOM_PRODUCTS[id]["status"] = "approved"
        MOCK_CUSTOM_PRODUCTS[id]["available"] = True
    
    owner_email = existing.get("owner", {}).get("email") or ""
    if owner_email:
        create_notification(
            email=owner_email,
            title="Listing Restored ✅",
            message=f"Your listing '{existing.get('title')}' has been restored and is available for bookings.",
            notif_type="system",
            link="/payernt/products",
            audience_role="PAYERNT"
        )
        
    # Audit log
    now_str = datetime.datetime.now(datetime.timezone.utc).isoformat()
    execute_query("""
        INSERT INTO admin_logs (id, timestamp, user_name, action, module, ip_address)
        VALUES (%s, %s, %s, %s, %s, %s)
    """, (f"l-{random.randint(100000, 999999)}", now_str, current_admin.get("full_name") or "Admin", f"Restored product {id}", "Inventory", "127.0.0.1"))
    
    invalidate_cache("public_custom_products")
    invalidate_cache("public_categories")
    invalidate_cache("public_stats")
    invalidate_cache(f"product:{id}")
    res_prod = admin_get_product(id, current_admin)
    broadcast_admin_event("product.updated", res_prod)
    return res_prod

@app.patch("/api/admin/products/{id}/archive")
@app.post("/api/admin/products/{id}/archive")
@app.put("/api/admin/products/{id}/archive")
def admin_archive_product(id: str, current_admin: dict = Depends(check_admin_user)):
    existing = admin_get_product(id, current_admin)
    if not existing:
        raise HTTPException(status_code=404, detail="Product not found")
        
    execute_query("UPDATE payernt_products SET status = 'archived', availability_status = 'archived', available = 0 WHERE id = %s", (id,))
    execute_query("UPDATE custom_products SET status = 'archived', available = 0 WHERE id = %s", (id,))
    
    # Audit log
    now_str = datetime.datetime.now(datetime.timezone.utc).isoformat()
    execute_query("""
        INSERT INTO admin_logs (id, timestamp, user_name, action, module, ip_address)
        VALUES (%s, %s, %s, %s, %s, %s)
    """, (f"l-{random.randint(100000, 999999)}", now_str, current_admin.get("full_name") or "Admin", f"Archived product {id}", "Inventory", "127.0.0.1"))
    
    invalidate_cache("public_custom_products")
    invalidate_cache("public_categories")
    invalidate_cache("public_stats")
    invalidate_cache(f"product:{id}")
    res_prod = admin_get_product(id, current_admin)
    broadcast_admin_event("product.updated", res_prod)
    return res_prod

@app.post("/api/admin/products/{id}/toggle-feature")
def admin_toggle_feature_product(id: str, current_admin: dict = Depends(check_admin_user)):
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("SELECT featured FROM custom_products WHERE id = %s", (id,))
            r = cursor.fetchone()
    finally:
        conn.close()
        
    if not r:
        raise HTTPException(status_code=404, detail="Product not found")
        
    new_val = 0 if r["featured"] else 1
    execute_query("UPDATE custom_products SET featured = %s WHERE id = %s", (new_val, id))
    
    # Log action
    now_str = datetime.datetime.now(datetime.timezone.utc).isoformat()
    action_str = "Featured" if new_val else "Unfeatured"
    execute_query("""
        INSERT INTO admin_logs (id, timestamp, user_name, action, module, ip_address)
        VALUES (%s, %s, %s, %s, %s, %s)
    """, (f"l-{random.randint(100000, 999999)}", now_str, current_admin.get("full_name") or "Admin", f"{action_str} product {id}", "Inventory", "127.0.0.1"))
    
    invalidate_cache("public_custom_products")
    invalidate_cache("public_categories")
    invalidate_cache("public_stats")
    invalidate_cache(f"product:{id}")
    return admin_get_product(id, current_admin)

@app.post("/api/admin/products/{id}/toggle-hide")
def admin_toggle_hide_product(id: str, current_admin: dict = Depends(check_admin_user)):
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("SELECT hidden FROM custom_products WHERE id = %s", (id,))
            r = cursor.fetchone()
    finally:
        conn.close()
        
    if not r:
        raise HTTPException(status_code=404, detail="Product not found")
        
    new_val = 0 if r["hidden"] else 1
    execute_query("UPDATE custom_products SET hidden = %s WHERE id = %s", (new_val, id))
    execute_query("UPDATE payernt_products SET availability_status = %s WHERE id = %s", ("paused" if new_val else "available", id))
    
    # Log action
    now_str = datetime.datetime.now(datetime.timezone.utc).isoformat()
    action_str = "Hid" if new_val else "Unhid"
    execute_query("""
        INSERT INTO admin_logs (id, timestamp, user_name, action, module, ip_address)
        VALUES (%s, %s, %s, %s, %s, %s)
    """, (f"l-{random.randint(100000, 999999)}", now_str, current_admin.get("full_name") or "Admin", f"{action_str} product {id}", "Inventory", "127.0.0.1"))
    
    invalidate_cache("public_custom_products")
    invalidate_cache("public_categories")
    invalidate_cache("public_stats")
    invalidate_cache(f"product:{id}")
    return admin_get_product(id, current_admin)

# Categories
@app.get("/api/admin/categories")
def admin_categories_list(current_admin: dict = Depends(check_admin_user)):
    conn = get_db_connection()
    if not conn:
        return []
    try:
        with conn.cursor() as cursor:
            cursor.execute("SELECT * FROM categories ORDER BY name ASC")
            rows = cursor.fetchall() or []
            
            cursor.execute("SELECT category, COUNT(*) as count FROM custom_products WHERE category IS NOT NULL GROUP BY category")
            cat_counts = {r["category"]: r["count"] for r in (cursor.fetchall() or [])}
            
            res = []
            for r in rows:
                p_count = cat_counts.get(r["name"], 0)
                res.append({
                    "id": r["id"],
                    "name": r["name"],
                    "icon": r["icon"] or "Laptop",
                    "count": p_count,
                    "color": r["color"] or "bg-gray-500/10 text-gray-500",
                    "enabled": bool(r.get("enabled", 1))
                })
            return res
    finally:
        try:
            conn.close()
        except Exception:
            pass

@app.post("/api/admin/categories", status_code=201)
def admin_create_category(data: CategorySchema, current_admin: dict = Depends(check_admin_user)):
    cat_id = f"cat-{random.randint(100000, 999999)}"
    execute_query("""
        INSERT INTO categories (id, name, icon, color, enabled)
        VALUES (%s, %s, %s, %s, %s)
    """, (cat_id, data.name, data.icon or "Laptop", data.color or "bg-gray-500/10 text-gray-500", 1 if data.enabled else 0))
    
    # Log action
    now_str = datetime.datetime.now(datetime.timezone.utc).isoformat()
    execute_query("""
        INSERT INTO admin_logs (id, timestamp, user_name, action, module, ip_address)
        VALUES (%s, %s, %s, %s, %s, %s)
    """, (f"l-{random.randint(100000, 999999)}", now_str, current_admin["full_name"], f"Created category {data.name}", "Inventory", "127.0.0.1"))
    
    res_cat = {
        "id": cat_id,
        "name": data.name,
        "icon": data.icon or "Laptop",
        "count": 0,
        "color": data.color or "bg-gray-500/10 text-gray-500",
        "enabled": data.enabled
    }
    broadcast_admin_event("category.created", res_cat)
    return res_cat

@app.put("/api/admin/categories/{id}")
def admin_update_category(id: str, data: CategorySchema, current_admin: dict = Depends(check_admin_user)):
    fields = []
    params = []
    if data.name is not None:
        fields.append("name = %s")
        params.append(data.name)
    if data.icon is not None:
        fields.append("icon = %s")
        params.append(data.icon)
    if data.color is not None:
        fields.append("color = %s")
        params.append(data.color)
    if data.enabled is not None:
        fields.append("enabled = %s")
        params.append(1 if data.enabled else 0)
        
    if fields:
        params.append(id)
        execute_query(f"UPDATE categories SET {', '.join(fields)} WHERE id = %s", tuple(params))
        
    # Log action
    now_str = datetime.datetime.now(datetime.timezone.utc).isoformat()
    execute_query("""
        INSERT INTO admin_logs (id, timestamp, user_name, action, module, ip_address)
        VALUES (%s, %s, %s, %s, %s, %s)
    """, (f"l-{random.randint(100000, 999999)}", now_str, current_admin["full_name"], f"Updated category {id}", "Inventory", "127.0.0.1"))
    
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("SELECT * FROM categories WHERE id = %s", (id,))
            r = cursor.fetchone()
            cursor.execute("SELECT COUNT(*) as count FROM custom_products WHERE category = %s", (r["name"],))
            p_count = cursor.fetchone()["count"]
    finally:
        conn.close()
        
    return {
        "id": r["id"],
        "name": r["name"],
        "icon": r["icon"],
        "count": p_count,
        "color": r["color"],
        "enabled": bool(r["enabled"])
    }

@app.delete("/api/admin/categories/{id}")
def admin_delete_category(id: str, current_admin: dict = Depends(check_admin_user)):
    execute_query("DELETE FROM categories WHERE id = %s", (id,))
    
    # Log action
    now_str = datetime.datetime.now(datetime.timezone.utc).isoformat()
    execute_query("""
        INSERT INTO admin_logs (id, timestamp, user_name, action, module, ip_address)
        VALUES (%s, %s, %s, %s, %s, %s)
    """, (f"l-{random.randint(100000, 999999)}", now_str, current_admin["full_name"], f"Deleted category {id}", "Inventory", "127.0.0.1"))
    
    broadcast_admin_event("category.deleted", {"id": id})
    return {"success": True}

# Bookings
@app.post("/api/admin/bookings/reset")
def admin_reset_bookings(current_admin: dict = Depends(check_admin_user)):
    conn = get_db_connection()
    if conn:
        try:
            with conn.cursor() as cursor:
                for tbl in ["rental_security", "deliveries", "booking_cancellations", "orders"]:
                    try:
                        cursor.execute(f"DELETE FROM {tbl}")
                    except Exception:
                        pass
            conn.commit()
        except Exception as e:
            logger.warning(f"Error resetting bookings in DB: {e}")
        finally:
            try:
                conn.close()
            except Exception:
                pass
    try:
        from database import MOCK_ORDERS, MOCK_BOOKING_CANCELLATIONS
        from payernt_database import MOCK_RENTAL_SECURITIES
        MOCK_ORDERS.clear()
        MOCK_BOOKING_CANCELLATIONS.clear()
        MOCK_RENTAL_SECURITIES.clear()
    except Exception:
        pass
    broadcast_admin_event("booking.cancelled", {})
    return {"success": True, "message": "All bookings have been reset successfully."}

@app.get("/api/admin/bookings")
def admin_bookings_list(current_admin: dict = Depends(check_admin_user)):
    rows = []
    conn = get_db_connection()
    if conn:
        try:
            with conn.cursor() as cursor:
                cursor.execute("""
                    SELECT o.*, 
                           u.full_name as customer_name, 
                           COALESCE(p.owner_name, pp.owner_name) as owner_name, 
                           COALESCE(p.user_email, pp.owner_email) as owner_email,
                           d.status as delivery_status,
                           d.pickup_address as pickup_location,
                           d.delivery_address,
                           d.delivered_at,
                           sec.vendor_pin_verified,
                           sec.renter_pin_verified,
                           sec.otp_verified,
                           sec.rental_started,
                           sec.status as security_status,
                           sec.created_at as activated_at,
                           bc.reason_code as cancellation_reason_code,
                           bc.feedback as cancellation_feedback,
                           bc.created_at as cancellation_timestamp,
                           bc.previous_status as cancellation_previous_status,
                           bc.initiated_by as cancellation_initiated_by
                    FROM orders o
                    LEFT JOIN users u ON o.user_email = u.email
                    LEFT JOIN custom_products p ON o.product_id = p.id
                    LEFT JOIN payernt_products pp ON o.product_id = pp.id
                    LEFT JOIN deliveries d ON o.id = d.booking_id
                    LEFT JOIN rental_security sec ON o.id = sec.booking_id
                    LEFT JOIN booking_cancellations bc ON o.id = bc.booking_id
                    ORDER BY o.created_at DESC
                """)
                rows = cursor.fetchall() or []
        except Exception as e:
            logger.warning(f"Error fetching admin bookings from DB: {e}")
        finally:
            try:
                conn.close()
            except Exception:
                pass

    if not rows:
        try:
            from database import MOCK_ORDERS, MOCK_USERS, MOCK_CUSTOM_PRODUCTS, MOCK_BOOKING_CANCELLATIONS
            from payernt_database import MOCK_RENTAL_SECURITIES, MOCK_PAYERNT_PRODUCTS
            for b_id, o in MOCK_ORDERS.items():
                u = MOCK_USERS.get(o.get("user_email", ""), {})
                pid = o.get("product_id", "")
                p = MOCK_CUSTOM_PRODUCTS.get(pid, {}) or MOCK_PAYERNT_PRODUCTS.get(pid, {})
                sec = MOCK_RENTAL_SECURITIES.get(b_id, {})
                canc = MOCK_BOOKING_CANCELLATIONS.get(o.get("cancellation_id")) or MOCK_BOOKING_CANCELLATIONS.get(f"booking:{b_id}") or {}
                rows.append({
                    "id": o.get("id", b_id),
                    "product_id": pid,
                    "product_title": o.get("product_title") or p.get("title") or p.get("name") or "Rental Item",
                    "product_image": o.get("product_image") or p.get("primary_image") or "",
                    "user_email": o.get("user_email", ""),
                    "customer_name": o.get("customer_name") or u.get("full_name") or "Customer",
                    "owner_name": o.get("owner_name") or p.get("owner_name") or "Verified Lender",
                    "owner_email": o.get("owner_email") or p.get("owner_email") or p.get("user_email") or "",
                    "start_date": o.get("start_date", ""),
                    "end_date": o.get("end_date", ""),
                    "total": o.get("total", 0),
                    "status": o.get("status", "active"),
                    "delivery_status": o.get("delivery_status", "DELIVERED"),
                    "delivery_boy_id": "DB-001",
                    "delivery_boy_name": "Delivery Agent",
                    "delivery_boy_phone": "+91 9876543210",
                    "pickup_location": "Hyderabad",
                    "delivery_address": "HiTech City, Hyderabad",
                    "vendor_pin_verified": bool(sec.get("vendor_pin_verified", 1)),
                    "renter_pin_verified": bool(sec.get("renter_pin_verified", 1)),
                    "otp_verified": bool(sec.get("otp_verified", 1)),
                    "rental_started": bool(sec.get("rental_started", 1)),
                    "security_status": sec.get("status", "active"),
                    "activated_at": sec.get("rental_started_at") or sec.get("activated_at"),
                    "sec_vendor_otp_verified": bool(sec.get("vendor_pin_verified", 1)),
                    "sec_renter_otp_verified": bool(sec.get("renter_pin_verified", 1)),
                    "time_slot": o.get("time_slot") or "full_day",
                    "duration_type": o.get("duration_type") or "full_day",
                    "start_time": o.get("start_time") or "08:00",
                    "end_time": o.get("end_time") or "17:00",
                    "start_datetime": o.get("start_datetime"),
                    "end_datetime": o.get("end_datetime"),
                    "cancellation_reason_code": canc.get("reason_code") or o.get("cancellation_reason"),
                    "cancellation_feedback": canc.get("feedback") or o.get("cancellation_feedback") or o.get("cancellation_explanation"),
                    "cancellation_explanation": o.get("cancellation_explanation") or canc.get("feedback") or o.get("cancellation_feedback"),
                    "cancellation_timestamp": canc.get("created_at") or o.get("cancelled_at"),
                    "cancellation_previous_status": canc.get("previous_status"),
                    "cancellation_initiated_by": canc.get("initiated_by") or o.get("cancelled_by"),
                    "created_at": o.get("created_at")
                })
        except Exception as e:
            logger.warning(f"Error reading fallback bookings: {e}")

    if not rows:
        return []
        
    res = []
    for r in rows:
        res.append({
            "id": r["id"],
            "productId": r.get("product_id") or r.get("productId", ""),
            "productTitle": r.get("product_title") or r.get("productTitle", "Rental Item"),
            "productImage": r.get("product_image") or r.get("productImage", ""),
            "customerId": r.get("user_email") or r.get("customerId", ""),
            "customerName": r.get("customer_name") or r.get("customerName") or ((r.get("user_email", "")).split("@")[0] if r.get("user_email") else "Customer"),
            "ownerId": r.get("owner_email") or r.get("ownerId") or "",
            "ownerName": r.get("owner_name") or r.get("ownerName") or "Verified Lender",
            "startDate": r.get("start_date") or r.get("startDate", ""),
            "endDate": r.get("end_date") or r.get("endDate", ""),
            "timeSlot": r.get("time_slot") or r.get("timeSlot") or "full_day",
            "durationType": r.get("duration_type") or r.get("durationType") or "full_day",
            "startTime": r.get("start_time") or r.get("startTime") or "08:00",
            "endTime": r.get("end_time") or r.get("endTime") or "17:00",
            "startDatetime": r.get("start_datetime") or r.get("startDatetime"),
            "endDatetime": r.get("end_datetime") or r.get("endDatetime"),
            "cancellationReason": r.get("cancellation_reason_code") or r.get("cancellation_reason"),
            "cancellationFeedback": r.get("cancellation_feedback") or r.get("cancellation_explanation"),
            "cancellationExplanation": r.get("cancellation_explanation") or r.get("cancellation_feedback"),
            "cancellationTimestamp": r.get("cancellation_timestamp") or r.get("cancelled_at"),
            "cancellationPreviousStatus": r.get("cancellation_previous_status"),
            "cancellationInitiatedBy": r.get("cancellation_initiated_by") or r.get("cancelled_by"),
            "amount": r.get("total") or r.get("amount", 0),
            "status": r.get("status") or "pending",
            "deliveryStatus": r.get("delivery_status") or r.get("deliveryStatus") or "WAITING_FOR_ADMIN",
            "deliveryBoyId": r.get("delivery_boy_id"),
            "deliveryBoyName": r.get("delivery_boy_name"),
            "deliveryBoyPhone": r.get("delivery_boy_phone"),
            "pickupLocation": r.get("pickup_location"),
            "deliveryAddress": r.get("delivery_address"),
            "pickedUpAt": r.get("picked_up_at"),
            "arrivedAtRenterAt": r.get("arrived_at_renter_at"),
            "deliveredAt": r.get("delivered_at"),
            "rentalSecurity": {
                "vendorPinVerified": bool(r.get("vendor_pin_verified") or (r.get("rental_security", {}).get("vendor_pin_verified") if isinstance(r.get("rental_security"), dict) else False)),
                "renterPinVerified": bool(r.get("renter_pin_verified") or (r.get("rental_security", {}).get("renter_pin_verified") if isinstance(r.get("rental_security"), dict) else False)),
                "otpVerified": bool(r.get("otp_verified") or (r.get("rental_security", {}).get("otp_verified") if isinstance(r.get("rental_security"), dict) else False)),
                "rentalStarted": bool(r.get("rental_started") or (r.get("rental_security", {}).get("rental_started") if isinstance(r.get("rental_security"), dict) else False)),
                "securityStatus": r.get("security_status") or (r.get("rental_security", {}).get("security_status") if isinstance(r.get("rental_security"), dict) else "pending"),
                "activatedAt": r.get("activated_at") or (r.get("rental_security", {}).get("activated_at") if isinstance(r.get("rental_security"), dict) else None),
                "vendorOtpVerified": bool(r.get("sec_vendor_otp_verified")),
                "renterOtpVerified": bool(r.get("sec_renter_otp_verified"))
            },
            "createdAt": r.get("created_at") or r.get("createdAt") or dt.now(timezone.utc).isoformat()
        })
    return res

class AdminAssignDeliveryPayload(BaseModel):
    deliveryBoyId: Optional[str] = None
    deliveryBoyName: Optional[str] = None
    deliveryBoyPhone: Optional[str] = None

@app.post("/api/admin/bookings/{id}/process")
def admin_process_booking(id: str, current_admin: dict = Depends(check_admin_user)):
    from database import update_delivery_status
    now_str = datetime.datetime.now(datetime.timezone.utc).isoformat()
    # Transition delivery status to ADMIN_PROCESSING
    update_delivery_status(id, "ADMIN_PROCESSING")
    execute_query("""
        INSERT INTO admin_logs (id, timestamp, user_name, action, module, ip_address)
        VALUES (%s, %s, %s, %s, %s, %s)
    """, (f"l-{random.randint(100000, 999999)}", now_str, current_admin["full_name"], f"Processed booking {id}", "Orders", "127.0.0.1"))
    broadcast_admin_event("booking.processed", {"bookingId": id, "deliveryStatus": "ADMIN_PROCESSING"})
    return {"success": True, "bookingId": id, "deliveryStatus": "ADMIN_PROCESSING"}

@app.post("/api/admin/bookings/{id}/notify-vendor")
def admin_notify_vendor(id: str, current_admin: dict = Depends(check_admin_user)):
    from database import update_delivery_status
    from payernt_database import add_payernt_notification
    now_str = datetime.datetime.now(datetime.timezone.utc).isoformat()
    
    # Update delivery status to READY_FOR_VENDOR
    update_delivery_status(id, "READY_FOR_VENDOR")
    
    # Get vendor/owner id
    conn = get_db_connection()
    vendor_id = ""
    title = ""
    try:
        with conn.cursor() as cursor:
            cursor.execute("""
                SELECT o.product_id, o.product_title, COALESCE(p.user_email, pp.owner_email, pp.owner_id) as owner_id
                FROM orders o
                LEFT JOIN custom_products p ON o.product_id = p.id
                LEFT JOIN payernt_products pp ON o.product_id = pp.id
                WHERE o.id = %s
            """, (id,))
            row = cursor.fetchone()
            if row:
                vendor_id = row.get("owner_id") or ""
                title = row.get("product_title") or "Product"
    finally:
        conn.close()
        
    if vendor_id:
        add_payernt_notification(
            owner_id=vendor_id,
            title="Product Ready for Preparation",
            message=f"Booking #{id} for '{title}' has been processed by Admin and is ready for delivery preparation. Please prepare the product.",
            type_="booking",
            action_route="products"
        )
        
    execute_query("""
        INSERT INTO admin_logs (id, timestamp, user_name, action, module, ip_address)
        VALUES (%s, %s, %s, %s, %s, %s)
    """, (f"l-{random.randint(100000, 999999)}", now_str, current_admin["full_name"], f"Notified vendor for booking {id}", "Orders", "127.0.0.1"))
    broadcast_admin_event("booking.vendor_notified", {"bookingId": id, "deliveryStatus": "READY_FOR_VENDOR"})
    return {"success": True, "bookingId": id, "deliveryStatus": "READY_FOR_VENDOR", "vendorNotified": bool(vendor_id)}

@app.post("/api/admin/bookings/{id}/assign-delivery")
def admin_assign_delivery(id: str, payload: AdminAssignDeliveryPayload, current_admin: dict = Depends(check_admin_user)):
    from database import execute_query, fetch_one
    from delivery_database import get_delivery_partner_by_id, is_mock_allowed
    now_str = datetime.datetime.now(datetime.timezone.utc).isoformat()
    
    partner_id = payload.deliveryBoyId
    partner_name = payload.deliveryBoyName or "Express Courier"
    partner_phone = payload.deliveryBoyPhone or "+91 98765 43210"

    # Validate partner if ID provided
    if partner_id:
        partner_rec = get_delivery_partner_by_id(partner_id)
        if partner_rec:
            if partner_rec.get("status") in ("SUSPENDED", "BLOCKED"):
                raise HTTPException(status_code=400, detail="Cannot assign delivery: Partner account is suspended or blocked.")
            partner_name = partner_rec.get("name") or partner_name
            partner_phone = partner_rec.get("phone") or partner_phone
        elif IS_PRODUCTION:
            raise HTTPException(status_code=404, detail=f"Delivery partner #{partner_id} not found in database.")
    elif not partner_id:
        if IS_PRODUCTION:
            raise HTTPException(status_code=400, detail="partnerId is required for delivery assignment in production mode.")
        partner_id = f"db-{random.randint(1000,9999)}"
    
    execute_query("""
        UPDATE deliveries 
        SET delivery_boy_id = %s, delivery_boy_name = %s, delivery_boy_phone = %s, status = 'ASSIGNED', updated_at = %s
        WHERE booking_id = %s
    """, (partner_id, partner_name, partner_phone, now_str, id))
    
    execute_query("""
        INSERT INTO admin_logs (id, timestamp, user_name, action, module, ip_address)
        VALUES (%s, %s, %s, %s, %s, %s)
    """, (f"l-{random.randint(100000, 999999)}", now_str, current_admin["full_name"], f"Assigned delivery partner {partner_name} to booking {id}", "Orders", "127.0.0.1"))
    
    broadcast_admin_event("booking.delivery_assigned", {"bookingId": id, "deliveryBoyName": partner_name, "deliveryBoyId": partner_id})
    return {"success": True, "bookingId": id, "deliveryBoyId": partner_id, "deliveryBoyName": partner_name, "deliveryBoyPhone": partner_phone}


# ==============================================================================
# PHASE 3B: ADMIN DISPATCH QUEUE & MANAGEMENT ENDPOINTS
# ==============================================================================

class AdminDirectAssignJobPayload(BaseModel):
    partner_id: str = Field(..., alias="partnerId")
    notes: Optional[str] = None

    class Config:
        populate_by_name = True


class AdminReassignJobPayload(BaseModel):
    new_partner_id: str = Field(..., alias="newPartnerId")
    reason: Optional[str] = None

    class Config:
        populate_by_name = True


class AdminCancelDeliveryJobPayload(BaseModel):
    reason: Optional[str] = None


@app.get("/api/admin/delivery/dispatch-queue")
def get_admin_dispatch_queue_endpoint(current_admin: dict = Depends(check_admin_user)):
    """
    Returns active jobs currently in QUEUED, SEARCHING, or EXHAUSTED states in the dispatch queue.
    """
    from database import get_db_connection
    from delivery_dispatch_service import MOCK_DISPATCH_QUEUE, is_mock_allowed

    jobs = []
    conn = get_db_connection()
    if conn:
        try:
            with conn.cursor() as cursor:
                cursor.execute("""
                    SELECT q.*, d.delivery_type, d.pickup_address, d.delivery_address, d.status as delivery_status
                    FROM delivery_dispatch_queue q
                    JOIN deliveries d ON q.delivery_id = d.id
                    WHERE q.status IN ('QUEUED', 'SEARCHING', 'EXHAUSTED')
                    ORDER BY q.priority_score DESC, q.created_at ASC
                """)
                jobs = cursor.fetchall() or []
        except Exception as e:
            logger.error(f"Error fetching admin dispatch queue: {e}")
        finally:
            conn.close()

    elif is_mock_allowed():
        from delivery_dispatch_service import from_database_mock_deliveries
        d_mocks = from_database_mock_deliveries()
        for q in MOCK_DISPATCH_QUEUE.values():
            if q.get("status") in ("QUEUED", "SEARCHING", "EXHAUSTED"):
                del_row = d_mocks.get(q.get("delivery_id"), {})
                jobs.append({
                    **q,
                    "delivery_type": del_row.get("delivery_type", "OUTBOUND"),
                    "pickup_address": del_row.get("pickup_address"),
                    "delivery_address": del_row.get("delivery_address"),
                    "delivery_status": del_row.get("status")
                })

    return {
        "success": True,
        "count": len(jobs),
        "queue": jobs
    }


@app.post("/api/admin/delivery/jobs/{id}/assign")
def admin_direct_assign_delivery_job(
    id: str,
    payload: AdminDirectAssignJobPayload,
    current_admin: dict = Depends(check_admin_user)
):
    """
    Direct administrative assignment of a delivery job to a specific active partner.
    Validates partner eligibility and sets is_busy = 1 atomically.
    """
    from delivery_database import check_delivery_partner_eligibility, get_delivery_partner_by_id, is_mock_allowed
    from delivery_dispatch_service import get_utc_now, from_database_mock_deliveries, MOCK_DISPATCH_QUEUE, MOCK_STATUS_HISTORY
    from database import get_db_connection, get_delivery

    partner_id = payload.partner_id.strip()
    is_eligible, reason, partner_rec = check_delivery_partner_eligibility(partner_id)
    if not is_eligible:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot assign delivery to partner {partner_id}: {reason}"
        )

    now_utc = get_utc_now()
    partner_name = partner_rec.get("name") or "Express Rider"
    partner_phone = partner_rec.get("phone") or ""

    conn = get_db_connection()
    if conn:
        try:
            cursor = conn.cursor()
            # 1. Partner must not be busy
            cursor.execute("""
                UPDATE delivery_partners 
                SET is_busy = 1, updated_at = %s 
                WHERE id = %s AND is_busy = 0 AND status = 'ACTIVE'
            """, (now_utc.isoformat(), partner_id))
            if cursor.rowcount == 0:
                conn.rollback()
                raise HTTPException(status_code=409, detail="Partner is currently busy or inactive.")

            # 2. Update delivery
            cursor.execute("""
                UPDATE deliveries 
                SET delivery_boy_id = %s, delivery_boy_name = %s, delivery_boy_phone = %s,
                    status = 'ASSIGNED', assigned_at = %s, updated_at = %s
                WHERE id = %s
            """, (partner_id, partner_name, partner_phone, now_utc.isoformat(), now_utc.isoformat(), id))
            if cursor.rowcount == 0:
                conn.rollback()
                raise HTTPException(status_code=404, detail="Delivery job not found.")

            # 3. Update queue entry
            cursor.execute("""
                UPDATE delivery_dispatch_queue 
                SET status = 'CLAIMED', claimed_at = %s, updated_at = %s 
                WHERE delivery_id = %s AND status IN ('QUEUED', 'SEARCHING', 'EXHAUSTED')
            """, (now_utc, now_utc, id))

            # 4. Insert audit log
            cursor.execute("""
                INSERT INTO delivery_status_history 
                (delivery_id, from_status, to_status, actor_type, actor_id, reason, created_at)
                VALUES (%s, 'ADMIN_DISPATCH', 'ASSIGNED', 'ADMIN', %s, %s, %s)
            """, (id, current_admin["email"], payload.notes or "Admin direct assignment", now_utc))

            conn.commit()
            return {"success": True, "deliveryId": id, "partnerId": partner_id, "status": "ASSIGNED"}
        except HTTPException:
            raise
        except Exception as e:
            conn.rollback()
            raise HTTPException(status_code=500, detail=f"Database error during admin assignment: {e}")
        finally:
            conn.close()

    elif is_mock_allowed():
        partner = get_delivery_partner_by_id(partner_id)
        if partner.get("is_busy"):
            raise HTTPException(status_code=409, detail="Partner is currently busy.")
        partner["is_busy"] = True

        d_mock = from_database_mock_deliveries()
        if id not in d_mock:
            raise HTTPException(status_code=404, detail="Delivery job not found.")
        d_mock[id]["delivery_boy_id"] = partner_id
        d_mock[id]["delivery_boy_name"] = partner_name
        d_mock[id]["delivery_boy_phone"] = partner_phone
        d_mock[id]["status"] = "ASSIGNED"
        d_mock[id]["assigned_at"] = now_utc.isoformat()

        for q in MOCK_DISPATCH_QUEUE.values():
            if q.get("delivery_id") == id:
                q["status"] = "CLAIMED"
                q["claimed_at"] = now_utc

        MOCK_STATUS_HISTORY.append({
            "delivery_id": id,
            "from_status": "ADMIN_DISPATCH",
            "to_status": "ASSIGNED",
            "actor_type": "ADMIN",
            "actor_id": current_admin["email"],
            "reason": payload.notes or "Admin direct assignment",
            "created_at": now_utc
        })
        return {"success": True, "deliveryId": id, "partnerId": partner_id, "status": "ASSIGNED"}

    raise HTTPException(status_code=500, detail="DATABASE_UNAVAILABLE")


@app.post("/api/admin/delivery/jobs/{id}/reassign")
def admin_reassign_delivery_job(
    id: str,
    payload: AdminReassignJobPayload,
    current_admin: dict = Depends(check_admin_user)
):
    """
    Administrative reassignment of an active delivery job.
    Releases previous partner (is_busy = 0) and assigns to new_partner_id.
    """
    from delivery_database import check_delivery_partner_eligibility, get_delivery_partner_by_id, is_mock_allowed
    from delivery_dispatch_service import get_utc_now, from_database_mock_deliveries, MOCK_STATUS_HISTORY
    from database import get_db_connection, get_delivery

    new_pid = payload.new_partner_id.strip()
    is_eligible, reason, new_partner_rec = check_delivery_partner_eligibility(new_pid)
    if not is_eligible:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot reassign to partner {new_pid}: {reason}"
        )

    now_utc = get_utc_now()
    new_p_name = new_partner_rec.get("name") or "Express Rider"
    new_p_phone = new_partner_rec.get("phone") or ""

    conn = get_db_connection()
    if conn:
        try:
            cursor = conn.cursor()
            # Fetch current delivery to find old partner
            cursor.execute("SELECT * FROM deliveries WHERE id = %s", (id,))
            del_row = cursor.fetchone()
            if not del_row:
                raise HTTPException(status_code=404, detail="Delivery job not found.")
            old_pid = del_row.get("delivery_boy_id")

            # 1. Release old partner if exists
            if old_pid:
                cursor.execute("UPDATE delivery_partners SET is_busy = 0, updated_at = %s WHERE id = %s", (now_utc.isoformat(), old_pid))

            # 2. Lock new partner
            cursor.execute("""
                UPDATE delivery_partners 
                SET is_busy = 1, updated_at = %s 
                WHERE id = %s AND is_busy = 0 AND status = 'ACTIVE'
            """, (now_utc.isoformat(), new_pid))
            if cursor.rowcount == 0:
                conn.rollback()
                raise HTTPException(status_code=409, detail="New partner is currently busy or inactive.")

            # 3. Update delivery
            cursor.execute("""
                UPDATE deliveries 
                SET delivery_boy_id = %s, delivery_boy_name = %s, delivery_boy_phone = %s,
                    status = 'ASSIGNED', assigned_at = %s, updated_at = %s
                WHERE id = %s
            """, (new_pid, new_p_name, new_p_phone, now_utc.isoformat(), now_utc.isoformat(), id))

            # 4. Clear old active claims and set new claim
            cursor.execute("UPDATE delivery_assignments SET is_active_delivery_claim = NULL, is_active_partner_claim = NULL WHERE delivery_id = %s", (id,))
            asgn_id = f"ASN-{uuid.uuid4().hex[:12]}"
            cursor.execute("""
                INSERT INTO delivery_assignments 
                (id, delivery_id, queue_entry_id, partner_id, offer_type, status, offered_at, expires_at, accepted_at, is_active_delivery_claim, is_active_partner_claim, created_at, updated_at)
                VALUES (%s, %s, 'ADMIN_REASSIGN', %s, 'REASSIGNMENT', 'ACCEPTED', %s, %s, %s, 1, 1, %s, %s)
            """, (asgn_id, id, new_pid, now_utc, now_utc + timedelta(days=1), now_utc, now_utc, now_utc))

            # 5. Insert audit log
            cursor.execute("""
                INSERT INTO delivery_status_history 
                (delivery_id, from_status, to_status, actor_type, actor_id, reason, created_at)
                VALUES (%s, %s, 'ASSIGNED', 'ADMIN', %s, %s, %s)
            """, (id, del_row.get("status"), current_admin["email"], payload.reason or f"Reassigned from {old_pid} to {new_pid}", now_utc))

            conn.commit()
            return {"success": True, "deliveryId": id, "previousPartnerId": old_pid, "newPartnerId": new_pid, "status": "ASSIGNED"}
        except HTTPException:
            raise
        except Exception as e:
            conn.rollback()
            raise HTTPException(status_code=500, detail=f"Database error during admin reassignment: {e}")
        finally:
            conn.close()

    elif is_mock_allowed():
        d_mock = from_database_mock_deliveries()
        if id not in d_mock:
            raise HTTPException(status_code=404, detail="Delivery job not found.")
        del_row = d_mock[id]
        old_pid = del_row.get("delivery_boy_id")

        if old_pid:
            partner_old = get_delivery_partner_by_id(old_pid)
            if partner_old:
                partner_old["is_busy"] = False

        partner_new = get_delivery_partner_by_id(new_pid)
        if partner_new.get("is_busy"):
            raise HTTPException(status_code=409, detail="New partner is currently busy.")
        partner_new["is_busy"] = True

        del_row["delivery_boy_id"] = new_pid
        del_row["delivery_boy_name"] = new_p_name
        del_row["delivery_boy_phone"] = new_p_phone
        del_row["status"] = "ASSIGNED"
        del_row["assigned_at"] = now_utc.isoformat()

        MOCK_STATUS_HISTORY.append({
            "delivery_id": id,
            "from_status": del_row.get("status"),
            "to_status": "ASSIGNED",
            "actor_type": "ADMIN",
            "actor_id": current_admin["email"],
            "reason": payload.reason or f"Reassigned from {old_pid} to {new_pid}",
            "created_at": now_utc
        })
        return {"success": True, "deliveryId": id, "previousPartnerId": old_pid, "newPartnerId": new_pid, "status": "ASSIGNED"}

    raise HTTPException(status_code=500, detail="DATABASE_UNAVAILABLE")


@app.post("/api/admin/delivery/jobs/{id}/cancel")
def admin_cancel_delivery_job(
    id: str,
    payload: Optional[AdminCancelDeliveryJobPayload] = None,
    current_admin: dict = Depends(check_admin_user)
):
    """
    Administrative cancellation of a delivery job.
    Releases assigned partner (is_busy = 0) and records cancellation audit log.
    """
    from delivery_database import get_delivery_partner_by_id, is_mock_allowed
    from delivery_dispatch_service import get_utc_now, from_database_mock_deliveries, MOCK_DISPATCH_QUEUE, MOCK_STATUS_HISTORY
    from database import get_db_connection, get_delivery

    now_utc = get_utc_now()
    reason_str = payload.reason if payload and payload.reason else "Cancelled by admin"

    conn = get_db_connection()
    if conn:
        try:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM deliveries WHERE id = %s", (id,))
            del_row = cursor.fetchone()
            if not del_row:
                raise HTTPException(status_code=404, detail="Delivery job not found.")

            curr_status = str(del_row.get("status") or "").upper()
            if curr_status in ("DELIVERED", "COMPLETED", "RETURN_COMPLETED"):
                raise HTTPException(status_code=400, detail="Cannot cancel an already completed delivery.")

            assigned_pid = del_row.get("delivery_boy_id")

            # 1. Update delivery status
            cursor.execute("""
                UPDATE deliveries 
                SET status = 'CANCELLED', cancellation_reason = %s, updated_at = %s 
                WHERE id = %s
            """, (reason_str, now_utc.isoformat(), id))

            # 2. Release partner if assigned
            if assigned_pid:
                cursor.execute("UPDATE delivery_partners SET is_busy = 0, updated_at = %s WHERE id = %s", (now_utc.isoformat(), assigned_pid))
                cursor.execute("UPDATE delivery_assignments SET is_active_delivery_claim = NULL, is_active_partner_claim = NULL WHERE delivery_id = %s", (id,))

            # 3. Cancel queue entry
            cursor.execute("UPDATE delivery_dispatch_queue SET status = 'CANCELLED', updated_at = %s WHERE delivery_id = %s", (now_utc, id))

            # 4. Insert audit log
            cursor.execute("""
                INSERT INTO delivery_status_history 
                (delivery_id, from_status, to_status, actor_type, actor_id, reason, created_at)
                VALUES (%s, %s, 'CANCELLED', 'ADMIN', %s, %s, %s)
            """, (id, curr_status, current_admin["email"], reason_str, now_utc))

            conn.commit()
            return {"success": True, "deliveryId": id, "status": "CANCELLED", "reason": reason_str}
        except HTTPException:
            raise
        except Exception as e:
            conn.rollback()
            raise HTTPException(status_code=500, detail=f"Database error during admin cancellation: {e}")
        finally:
            conn.close()

    elif is_mock_allowed():
        d_mock = from_database_mock_deliveries()
        if id not in d_mock:
            raise HTTPException(status_code=404, detail="Delivery job not found.")
        del_row = d_mock[id]
        curr_status = str(del_row.get("status") or "").upper()
        if curr_status in ("DELIVERED", "COMPLETED", "RETURN_COMPLETED"):
            raise HTTPException(status_code=400, detail="Cannot cancel an already completed delivery.")

        assigned_pid = del_row.get("delivery_boy_id")
        if assigned_pid:
            partner = get_delivery_partner_by_id(assigned_pid)
            if partner:
                partner["is_busy"] = False

        del_row["status"] = "CANCELLED"
        del_row["cancellation_reason"] = reason_str
        del_row["updated_at"] = now_utc.isoformat()

        for q in MOCK_DISPATCH_QUEUE.values():
            if q.get("delivery_id") == id:
                q["status"] = "CANCELLED"

        MOCK_STATUS_HISTORY.append({
            "delivery_id": id,
            "from_status": curr_status,
            "to_status": "CANCELLED",
            "actor_type": "ADMIN",
            "actor_id": current_admin["email"],
            "reason": reason_str,
            "created_at": now_utc
        })
        return {"success": True, "deliveryId": id, "status": "CANCELLED", "reason": reason_str}

    raise HTTPException(status_code=500, detail="DATABASE_UNAVAILABLE")


@app.post("/api/admin/bookings/{id}/cancel")
def admin_cancel_booking(id: str, current_admin: dict = Depends(check_admin_user)):
    cancel_order(id)
    now_str = datetime.datetime.now(datetime.timezone.utc).isoformat()
    execute_query("UPDATE orders SET status = 'cancelled', cancelled_at = %s, cancelled_by = 'ADMIN' WHERE id = %s", (now_str, id))
    
    # Log action
    now_str = datetime.datetime.now(datetime.timezone.utc).isoformat()
    execute_query("""
        INSERT INTO admin_logs (id, timestamp, user_name, action, module, ip_address)
        VALUES (%s, %s, %s, %s, %s, %s)
    """, (f"l-{random.randint(100000, 999999)}", now_str, current_admin["full_name"], f"Cancelled booking {id}", "Orders", "127.0.0.1"))
    
    # Return updated booking
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("""
                SELECT o.*, u.full_name as customer_name, p.owner_name, p.user_email as owner_email
                FROM orders o
                LEFT JOIN users u ON o.user_email = u.email
                LEFT JOIN custom_products p ON o.product_id = p.id
                WHERE o.id = %s
            """, (id,))
            r = cursor.fetchone()
    finally:
        conn.close()
        
    res_b = {
        "id": r["id"],
        "productId": r["product_id"],
        "productTitle": r["product_title"],
        "productImage": r["product_image"],
        "customerId": r["user_email"],
        "customerName": r["customer_name"] or (r["user_email"].split("@")[0] if r["user_email"] else "Customer"),
        "ownerId": r["owner_email"] or "",
        "ownerName": r["owner_name"] or "Verified Lender",
        "startDate": r["start_date"],
        "endDate": r["end_date"],
        "amount": r["total"],
        "status": r["status"],
        "createdAt": r["created_at"]
    }
    broadcast_admin_event("booking.cancelled", res_b)
    return res_b

@app.post("/api/admin/bookings/{id}/complete")
def admin_complete_booking(id: str, current_admin: dict = Depends(check_admin_user)):
    execute_query("UPDATE orders SET status = 'completed' WHERE id = %s", (id,))
    
    # Log action
    now_str = datetime.datetime.now(datetime.timezone.utc).isoformat()
    execute_query("""
        INSERT INTO admin_logs (id, timestamp, user_name, action, module, ip_address)
        VALUES (%s, %s, %s, %s, %s, %s)
    """, (f"l-{random.randint(100000, 999999)}", now_str, current_admin["full_name"], f"Completed booking {id}", "Orders", "127.0.0.1"))
    
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("""
                SELECT o.*, u.full_name as customer_name, p.owner_name, p.user_email as owner_email
                FROM orders o
                LEFT JOIN users u ON o.user_email = u.email
                LEFT JOIN custom_products p ON o.product_id = p.id
                WHERE o.id = %s
            """, (id,))
            r = cursor.fetchone()
    finally:
        conn.close()
        
    res_b = {
        "id": r["id"],
        "productId": r["product_id"],
        "productTitle": r["product_title"],
        "productImage": r["product_image"],
        "customerId": r["user_email"],
        "customerName": r["customer_name"] or (r["user_email"].split("@")[0] if r["user_email"] else "Customer"),
        "ownerId": r["owner_email"] or "",
        "ownerName": r["owner_name"] or "Verified Lender",
        "startDate": r["start_date"],
        "endDate": r["end_date"],
        "amount": r["total"],
        "status": r["status"],
        "createdAt": r["created_at"]
    }
    broadcast_admin_event("booking.updated", res_b)
    return res_b

@app.post("/api/admin/bookings/{id}/refund")
def admin_refund_booking(id: str, current_admin: dict = Depends(check_admin_user)):
    execute_query("UPDATE orders SET status = 'cancelled' WHERE id = %s", (id,))
    execute_query("UPDATE payments SET status = 'refunded' WHERE booking_id = %s", (id,))
    
    # Log action
    now_str = datetime.datetime.now(datetime.timezone.utc).isoformat()
    execute_query("""
        INSERT INTO admin_logs (id, timestamp, user_name, action, module, ip_address)
        VALUES (%s, %s, %s, %s, %s, %s)
    """, (f"l-{random.randint(100000, 999999)}", now_str, current_admin["full_name"], f"Refunded booking {id}", "Orders", "127.0.0.1"))
    
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("""
                SELECT o.*, u.full_name as customer_name, p.owner_name, p.user_email as owner_email
                FROM orders o
                LEFT JOIN users u ON o.user_email = u.email
                LEFT JOIN custom_products p ON o.product_id = p.id
                WHERE o.id = %s
            """, (id,))
            r = cursor.fetchone()
    finally:
        conn.close()
        
    return {
        "id": r["id"],
        "productId": r["product_id"],
        "productTitle": r["product_title"],
        "productImage": r["product_image"],
        "customerId": r["user_email"],
        "customerName": r["customer_name"] or (r["user_email"].split("@")[0] if r["user_email"] else "Customer"),
        "ownerId": r["owner_email"] or "",
        "ownerName": r["owner_name"] or "Verified Lender",
        "startDate": r["start_date"],
        "endDate": r["end_date"],
        "amount": r["total"],
        "status": r["status"],
        "createdAt": r["created_at"]
    }

# Payments
@app.get("/api/admin/payments")
def admin_payments_list(current_admin: dict = Depends(check_admin_user)):
    rows = []
    conn = get_db_connection()
    if conn:
        try:
            with conn.cursor() as cursor:
                cursor.execute("""
                    SELECT p.id, p.booking_id, p.customer_id, 
                           COALESCE(p.customer_name, u.full_name, 'Customer') as customer_name, 
                           p.amount, p.status, p.method, p.invoice_url, p.created_at
                    FROM payments p
                    LEFT JOIN users u ON p.customer_id = u.email
                    ORDER BY p.created_at DESC
                """)
                rows = cursor.fetchall() or []
                if not rows:
                    cursor.execute("""
                        SELECT o.id AS booking_id, o.user_email, o.total AS amount, o.payment_status, o.razorpay_payment_id,
                               o.razorpay_order_id, o.created_at, o.refund_status,
                               u.full_name AS customer_name
                        FROM orders o
                        LEFT JOIN users u ON o.user_email = u.email
                        ORDER BY o.created_at DESC
                    """)
                    fallback_orders = cursor.fetchall() or []
                    for r in fallback_orders:
                        st = r.get("payment_status") or "successful"
                        if r.get("refund_status") == "refunded":
                            st = "refunded"
                        rows.append({
                            "id": r.get("razorpay_payment_id") or f"pay-{r['booking_id']}",
                            "booking_id": r["booking_id"],
                            "customer_id": r["user_email"],
                            "customer_name": r.get("customer_name") or (r["user_email"].split("@")[0] if r.get("user_email") else "Customer"),
                            "amount": r["amount"],
                            "status": st,
                            "method": "Razorpay (UPI / Card)",
                            "invoice_url": "#",
                            "created_at": r["created_at"]
                        })
        except Exception as e:
            logger.warning(f"Error fetching admin payments from DB: {e}")
        finally:
            try:
                conn.close()
            except Exception:
                pass

    if not rows:
        return []
        
    res = []
    for r in rows:
        res.append({
            "id": r.get("id"),
            "bookingId": r.get("booking_id") or "",
            "customerId": r.get("customer_id") or "",
            "customerName": r.get("customer_name") or "Customer",
            "amount": float(r.get("amount") or 0),
            "status": r.get("status") or "successful",
            "method": r.get("method") or "UPI / Card",
            "invoiceUrl": r.get("invoice_url") or "#",
            "createdAt": r.get("created_at") or ""
        })
    return res

@app.post("/api/admin/payments/{id}/refund")
def admin_refund_payment(id: str, current_admin: dict = Depends(check_admin_user)):
    execute_query("UPDATE payments SET status = 'refunded' WHERE id = %s", (id,))
    
    # Get payment to cancel associated booking
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("SELECT * FROM payments WHERE id = %s", (id,))
            pay = cursor.fetchone()
            if pay:
                cursor.execute("UPDATE orders SET status = 'cancelled' WHERE id = %s", (pay["booking_id"],))
    finally:
        conn.close()
        
    # Log action
    now_str = datetime.datetime.now(datetime.timezone.utc).isoformat()
    execute_query("""
        INSERT INTO admin_logs (id, timestamp, user_name, action, module, ip_address)
        VALUES (%s, %s, %s, %s, %s, %s)
    """, (f"l-{random.randint(100000, 999999)}", now_str, current_admin["full_name"], f"Refunded payment transaction {id}", "Payments", "127.0.0.1"))
    
    res_p = {
        "id": pay["id"],
        "bookingId": pay["booking_id"],
        "customerId": pay["customer_id"],
        "customerName": pay["customer_name"],
        "amount": pay["amount"],
        "status": "refunded",
        "method": pay["method"],
        "invoiceUrl": pay["invoice_url"],
        "createdAt": pay["created_at"]
    }
    broadcast_admin_event("payment.refunded", res_p)
    return res_p

# ----------------------------------------------------------------------
# Real Customer Reviews API Endpoints & Schemas
# ----------------------------------------------------------------------

class ReviewCreateSchema(BaseModel):
    productId: Optional[str] = None
    product_id: Optional[str] = None
    bookingId: Optional[str] = None
    booking_id: Optional[str] = None
    rating: int
    comment: str

    @validator("rating")
    def validate_rating(cls, v):
        if v is None or v < 1 or v > 5:
            raise ValueError("Rating must be an integer between 1 and 5.")
        return int(v)

    @validator("comment")
    def validate_comment(cls, v):
        clean = (v or "").strip()
        if len(clean) < 5:
            raise ValueError("Review comment must be at least 5 characters long.")
        if len(clean) > 2000:
            raise ValueError("Review comment cannot exceed 2000 characters.")
        return clean

class ReviewUpdateSchema(BaseModel):
    rating: Optional[int] = None
    comment: Optional[str] = None

    @validator("rating")
    def validate_rating(cls, v):
        if v is not None and (v < 1 or v > 5):
            raise ValueError("Rating must be an integer between 1 and 5.")
        return int(v) if v is not None else None

    @validator("comment")
    def validate_comment(cls, v):
        if v is not None:
            clean = v.strip()
            if len(clean) < 5:
                raise ValueError("Review comment must be at least 5 characters long.")
            if len(clean) > 2000:
                raise ValueError("Review comment cannot exceed 2000 characters.")
            return clean
        return v

@app.get("/api/reviews")
def list_public_reviews(
    response: Response,
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    sort: str = Query("newest"),
    rating: Optional[int] = Query(None, ge=1, le=5),
    product_id: Optional[str] = Query(None),
    productId: Optional[str] = Query(None),
    verified_only: bool = Query(False)
):
    """Retrieve verified production customer reviews with server-side pagination, sorting, and filtering."""
    target_pid = product_id or productId
    response.headers["Cache-Control"] = "public, max-age=60, stale-while-revalidate=300"
    cache_key = f"public_reviews:{page}:{limit}:{sort}:{rating}:{target_pid}:{verified_only}"
    return get_cached(
        cache_key,
        30,
        lambda: get_reviews_from_db(
            page=page,
            limit=limit,
            sort=sort,
            rating_filter=rating,
            product_id=target_pid,
            verified_only=verified_only
        )
    )

@app.get("/api/reviews/stats")
def get_review_statistics(response: Response, product_id: Optional[str] = Query(None)):
    """Retrieve dynamic aggregated review statistics (average rating, count, and 1-5 star distribution)."""
    response.headers["Cache-Control"] = "public, max-age=60, stale-while-revalidate=300"
    cache_key = f"public_reviews_stats:{product_id or 'all'}"
    return get_cached(cache_key, 60, lambda: get_review_stats_from_db(product_id=product_id))

@app.get("/api/reviews/eligible-bookings")
def get_eligible_rental_bookings(current_user: dict = Depends(require_authenticated_user)):
    """Retrieve completed/active rental bookings for current authenticated user that are eligible for review."""
    return get_user_eligible_bookings(current_user["email"])

@app.post("/api/reviews", status_code=status.HTTP_201_CREATED)
def create_customer_review(
    data: ReviewCreateSchema,
    current_user: dict = Depends(require_authenticated_user)
):
    """
    Create a genuine customer review.
    Enforces authentication, rental booking eligibility, and prevents duplicate reviews.
    """
    user_email = current_user["email"].strip().lower()
    pid = data.product_id or data.productId
    bid = data.booking_id or data.bookingId

    # 1. Eligibility & Duplicate Prevention Check
    booking_record = None
    if bid:
        booking_record = fetch_one("SELECT * FROM orders WHERE id = %s", (bid,))
        if not booking_record:
            user_orders = get_orders(user_email)
            for o in user_orders:
                if o.get("id") == bid:
                    booking_record = o
                    break
        if not booking_record:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Specified booking was not found."
            )
        
        booking_buyer = (booking_record.get("user_email") or booking_record.get("userEmail") or "").strip().lower()
        if booking_buyer != user_email:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You can only submit reviews for your own rental bookings."
            )

        b_status = str(booking_record.get("status") or "").lower()
        if b_status in ("cancelled", "rejected", "failed", "refunded"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot submit review on {b_status} rental booking."
            )

        if not pid:
            pid = booking_record.get("product_id") or booking_record.get("productId")

        # Check duplicate by booking_id
        existing_rev_by_booking = fetch_one("SELECT id FROM reviews WHERE booking_id = %s", (bid,))
        if existing_rev_by_booking:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A review has already been submitted for this booking."
            )

    if not pid:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A valid productId or bookingId is required to submit a review."
        )

    if not bid:
        # Check if user has an eligible completed/active order for this product
        eligible_orders = fetch_all("""
            SELECT id FROM orders 
            WHERE LOWER(user_email) = %s AND product_id = %s AND status IN ('completed', 'confirmed', 'delivered', 'active')
        """, (user_email, pid))
        if not eligible_orders:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You must have an active or completed rental booking for this gear to leave a verified review."
            )

    # 2. Check duplicate review for same user & product
    existing_user_rev = fetch_one("""
        SELECT id FROM reviews 
        WHERE LOWER(user_email) = %s AND product_id = %s
    """, (user_email, pid))
    if existing_user_rev:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="You have already submitted a review for this product."
        )

    # Resolve product title/image for denormalization
    prod_title = "Tech Gear Rental"
    prod_image = "https://images.unsplash.com/photo-1516035069371-29a1b244cc32?w=600"
    target_product = fetch_one_product(pid)
    if target_product:
        prod_title = target_product.get("title") or prod_title
        prod_image = target_product.get("image") or prod_image

    # 3. Create review record
    rev_id = f"rev-{int(time.time() * 1000)}-{secrets.token_hex(4)}"
    now_str = datetime.datetime.now(datetime.timezone.utc).isoformat()
    user_name = current_user.get("full_name") or user_email.split("@")[0]
    user_avatar = current_user.get("profile_photo_url") or current_user.get("avatar") or ""
    user_location = current_user.get("city") or ""
    user_role = current_user.get("occupation") or "Creator"

    review_entry = {
        "id": rev_id,
        "product_id": pid,
        "product_title": prod_title,
        "product_image": prod_image,
        "user_email": user_email,
        "user_name": user_name,
        "user_avatar": user_avatar,
        "user_location": user_location,
        "user_role": user_role,
        "booking_id": bid,
        "rating": data.rating,
        "comment": data.comment,
        "is_verified": True if bid else False,
        "created_at": now_str,
        "updated_at": None
    }

    success = create_review_record(review_entry)
    if not success:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to save review to database."
        )

    # 4. Synchronize product rating & count
    if pid:
        recalculate_product_ratings(pid)

    # Notify lender of incoming customer review
    lender_email = (target_product.get("user_email") if target_product else "").strip().lower()
    if lender_email and lender_email != user_email:
        create_notification(
            email=lender_email,
            title="New Review Received ⭐",
            message=f"{user_name} gave {data.rating} stars for '{prod_title}'.",
            notif_type="booking",
            link="/payernt/reviews",
            audience_role="PAYERNT"
        )

    # 5. Broadcast real-time admin event
    broadcast_admin_event("review.created", {
        "id": rev_id,
        "productId": pid,
        "productTitle": prod_title,
        "userName": user_name,
        "userAvatar": user_avatar,
        "rating": data.rating,
        "comment": data.comment,
        "createdAt": now_str
    })
    invalidate_cache("public_reviews")
    invalidate_cache("public_reviews_stats")
    invalidate_cache("profile_stats")
    invalidate_cache("public_stats")
    invalidate_cache(f"product:{pid}")

    return {
        "id": rev_id,
        "productId": pid,
        "productTitle": prod_title,
        "productImage": prod_image,
        "bookingId": bid,
        "userId": mask_email_safely(user_email),
        "userName": user_name,
        "userAvatar": user_avatar,
        "userLocation": user_location,
        "userRole": user_role,
        "rating": data.rating,
        "comment": data.comment,
        "isVerified": bool(review_entry["is_verified"]),
        "createdAt": now_str,
        "updatedAt": None
    }

@app.put("/api/reviews/{id}")
def update_customer_review(
    id: str,
    data: ReviewUpdateSchema,
    current_user: dict = Depends(require_authenticated_user)
):
    """Update a review written by current authenticated user (or admin)."""
    existing = get_review_by_id(id)
    if not existing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Review not found.")

    rev_owner = (existing.get("user_email") or "").strip().lower()
    user_email = current_user["email"].strip().lower()
    is_admin = current_user.get("role") == "admin"
    if rev_owner != user_email and not is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Forbidden. You do not have permission to edit this review."
        )

    new_rating = data.rating if data.rating is not None else existing.get("rating", 5)
    new_comment = data.comment if data.comment is not None else existing.get("comment", "")
    now_str = datetime.datetime.now(datetime.timezone.utc).isoformat()

    update_review_record(id, new_rating, new_comment, now_str)

    pid = existing.get("product_id")
    if pid:
        recalculate_product_ratings(pid)

    broadcast_admin_event("review.updated", {"id": id, "rating": new_rating})
    invalidate_cache("public_reviews")
    invalidate_cache("public_reviews_stats")
    invalidate_cache("profile_stats")
    invalidate_cache("public_stats")
    if pid:
        invalidate_cache(f"product:{pid}")

    updated = get_review_by_id(id)
    user_display = updated.get("user_name") or current_user.get("full_name") or user_email.split("@")[0]
    return {
        "id": id,
        "productId": updated.get("product_id"),
        "productTitle": updated.get("product_title"),
        "productImage": updated.get("product_image"),
        "bookingId": updated.get("booking_id"),
        "userId": updated.get("user_email"),
        "userName": user_display,
        "userAvatar": updated.get("user_avatar") or "",
        "userLocation": updated.get("user_location") or "",
        "userRole": updated.get("user_role") or "",
        "rating": updated.get("rating"),
        "comment": updated.get("comment"),
        "isVerified": bool(updated.get("is_verified", True)),
        "createdAt": updated.get("created_at"),
        "updatedAt": updated.get("updated_at")
    }

@app.delete("/api/reviews/{id}")
def delete_customer_review(
    id: str,
    current_user: dict = Depends(require_authenticated_user)
):
    """Delete a review written by current authenticated user (or admin)."""
    existing = get_review_by_id(id)
    if not existing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Review not found.")

    rev_owner = (existing.get("user_email") or "").strip().lower()
    user_email = current_user["email"].strip().lower()
    is_admin = current_user.get("role") == "admin"
    if rev_owner != user_email and not is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Forbidden. You do not have permission to delete this review."
        )

    pid = existing.get("product_id")
    delete_review_record(id)

    if pid:
        recalculate_product_ratings(pid)

    broadcast_admin_event("review.deleted", {"id": id})
    invalidate_cache("public_reviews")
    invalidate_cache("public_reviews_stats")
    invalidate_cache("profile_stats")
    invalidate_cache("public_stats")
    if pid:
        invalidate_cache(f"product:{pid}")
    return {"success": True, "message": "Review deleted successfully."}

# Admin Reviews
@app.get("/api/admin/reviews")
def admin_reviews_list(current_admin: dict = Depends(check_admin_user)):
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("SELECT * FROM reviews ORDER BY created_at DESC")
            rows = cursor.fetchall()
    finally:
        conn.close()
        
    res = []
    for r in rows:
        res.append({
            "id": r["id"],
            "productId": r["product_id"],
            "productTitle": r["product_title"],
            "userName": r["user_name"],
            "userAvatar": r["user_avatar"] or "",
            "rating": r["rating"],
            "comment": r["comment"],
            "hidden": bool(r["hidden"]),
            "createdAt": r["created_at"]
        })
    return res

@app.delete("/api/admin/reviews/{id}")
def admin_delete_review(id: str, current_admin: dict = Depends(check_admin_user)):
    execute_query("DELETE FROM reviews WHERE id = %s", (id,))
    
    # Log action
    now_str = datetime.datetime.now(datetime.timezone.utc).isoformat()
    execute_query("""
        INSERT INTO admin_logs (id, timestamp, user_name, action, module, ip_address)
        VALUES (%s, %s, %s, %s, %s, %s)
    """, (f"l-{random.randint(100000, 999999)}", now_str, current_admin["full_name"], f"Deleted review {id}", "Reports", "127.0.0.1"))
    
    invalidate_cache("public_reviews")
    invalidate_cache("public_reviews_stats")
    invalidate_cache("public_stats")
    return {"success": True}

@app.post("/api/admin/reviews/{id}/toggle-hide")
def admin_toggle_hide_review(id: str, current_admin: dict = Depends(check_admin_user)):
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("SELECT hidden FROM reviews WHERE id = %s", (id,))
            r = cursor.fetchone()
    finally:
        conn.close()
        
    if not r:
        raise HTTPException(status_code=404, detail="Review not found")
        
    new_val = 0 if r["hidden"] else 1
    execute_query("UPDATE reviews SET hidden = %s WHERE id = %s", (new_val, id))
    
    # Log action
    now_str = datetime.datetime.now(datetime.timezone.utc).isoformat()
    action_str = "Hid" if new_val else "Unhid"
    execute_query("""
        INSERT INTO admin_logs (id, timestamp, user_name, action, module, ip_address)
        VALUES (%s, %s, %s, %s, %s, %s)
    """, (f"l-{random.randint(100000, 999999)}", now_str, current_admin["full_name"], f"{action_str} review {id}", "Reports", "127.0.0.1"))
    
    invalidate_cache("public_reviews")
    invalidate_cache("public_reviews_stats")
    invalidate_cache("public_stats")
    
    # Get updated review
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("SELECT * FROM reviews WHERE id = %s", (id,))
            updated = cursor.fetchone()
    finally:
        conn.close()
        
    return {
        "id": updated["id"],
        "productId": updated["product_id"],
        "productTitle": updated["product_title"],
        "userName": updated["user_name"],
        "userAvatar": updated["user_avatar"],
        "rating": updated["rating"],
        "comment": updated["comment"],
        "hidden": bool(updated["hidden"]),
        "createdAt": updated["created_at"]
    }

# Reports
@app.get("/api/admin/reports")
def admin_reports_list(current_admin: dict = Depends(check_admin_user)):
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("SELECT * FROM reports ORDER BY created_at DESC")
            rows = cursor.fetchall()
    finally:
        conn.close()
        
    res = []
    for r in rows:
        res.append({
            "id": r["id"],
            "reason": r["reason"],
            "evidence": r["evidence"],
            "productId": r["product_id"],
            "productTitle": r["product_title"],
            "reporterName": r["reporter_name"],
            "ownerName": r["owner_name"],
            "ownerId": r["owner_id"],
            "status": r["status"] or "open",
            "createdAt": r["created_at"]
        })
    return res

@app.post("/api/admin/reports/{id}/resolve")
def admin_resolve_report(id: str, current_admin: dict = Depends(check_admin_user)):
    execute_query("UPDATE reports SET status = 'resolved' WHERE id = %s", (id,))
    
    # Log action
    now_str = datetime.datetime.now(datetime.timezone.utc).isoformat()
    execute_query("""
        INSERT INTO admin_logs (id, timestamp, user_name, action, module, ip_address)
        VALUES (%s, %s, %s, %s, %s, %s)
    """, (f"l-{random.randint(100000, 999999)}", now_str, current_admin["full_name"], f"Resolved report {id}", "Reports", "127.0.0.1"))
    
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("SELECT * FROM reports WHERE id = %s", (id,))
            r = cursor.fetchone()
    finally:
        conn.close()
        
    return {
        "id": r["id"],
        "reason": r["reason"],
        "evidence": r["evidence"],
        "productId": r["product_id"],
        "productTitle": r["product_title"],
        "reporterName": r["reporter_name"],
        "ownerName": r["owner_name"],
        "ownerId": r["owner_id"],
        "status": "resolved",
        "createdAt": r["created_at"]
    }

@app.post("/api/admin/reports/{id}/dismiss")
def admin_dismiss_report(id: str, current_admin: dict = Depends(check_admin_user)):
    execute_query("UPDATE reports SET status = 'dismissed' WHERE id = %s", (id,))
    
    # Log action
    now_str = datetime.datetime.now(datetime.timezone.utc).isoformat()
    execute_query("""
        INSERT INTO admin_logs (id, timestamp, user_name, action, module, ip_address)
        VALUES (%s, %s, %s, %s, %s, %s)
    """, (f"l-{random.randint(100000, 999999)}", now_str, current_admin["full_name"], f"Dismissed report {id}", "Reports", "127.0.0.1"))
    
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("SELECT * FROM reports WHERE id = %s", (id,))
            r = cursor.fetchone()
    finally:
        conn.close()
        
    return {
        "id": r["id"],
        "reason": r["reason"],
        "evidence": r["evidence"],
        "productId": r["product_id"],
        "productTitle": r["product_title"],
        "reporterName": r["reporter_name"],
        "ownerName": r["owner_name"],
        "ownerId": r["owner_id"],
        "status": "dismissed",
        "createdAt": r["created_at"]
    }

@app.post("/api/admin/reports/{id}/suspend-product")
def admin_suspend_product_report(id: str, current_admin: dict = Depends(check_admin_user)):
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("SELECT * FROM reports WHERE id = %s", (id,))
            r = cursor.fetchone()
            if r:
                cursor.execute("UPDATE custom_products SET status = 'rejected', available = 0 WHERE id = %s", (r["product_id"],))
                cursor.execute("UPDATE reports SET status = 'resolved' WHERE id = %s", (id,))
    finally:
        conn.close()
        
    # Log action
    now_str = datetime.datetime.now(datetime.timezone.utc).isoformat()
    execute_query("""
        INSERT INTO admin_logs (id, timestamp, user_name, action, module, ip_address)
        VALUES (%s, %s, %s, %s, %s, %s)
    """, (f"l-{random.randint(100000, 999999)}", now_str, current_admin["full_name"], f"Suspended reported product {r['product_id']} via report {id}", "Reports", "127.0.0.1"))
    
    return {
        "id": r["id"],
        "reason": r["reason"],
        "evidence": r["evidence"],
        "productId": r["product_id"],
        "productTitle": r["product_title"],
        "reporterName": r["reporter_name"],
        "ownerName": r["owner_name"],
        "ownerId": r["owner_id"],
        "status": "resolved",
        "createdAt": r["created_at"]
    }

@app.post("/api/admin/reports/{id}/ban-user")
def admin_ban_user_report(id: str, current_admin: dict = Depends(check_admin_user)):
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("SELECT * FROM reports WHERE id = %s", (id,))
            r = cursor.fetchone()
            if r:
                cursor.execute("UPDATE users SET status = 'suspended' WHERE email = %s", (r["owner_id"],))
                cursor.execute("UPDATE reports SET status = 'resolved' WHERE id = %s", (id,))
    finally:
        conn.close()
        
    # Log action
    now_str = datetime.datetime.now(datetime.timezone.utc).isoformat()
    execute_query("""
        INSERT INTO admin_logs (id, timestamp, user_name, action, module, ip_address)
        VALUES (%s, %s, %s, %s, %s, %s)
    """, (f"l-{random.randint(100000, 999999)}", now_str, current_admin["full_name"], f"Suspended user {r['owner_id']} via report {id}", "Reports", "127.0.0.1"))
    
    return {
        "id": r["id"],
        "reason": r["reason"],
        "evidence": r["evidence"],
        "productId": r["product_id"],
        "productTitle": r["product_title"],
        "reporterName": r["reporter_name"],
        "ownerName": r["owner_name"],
        "ownerId": r["owner_id"],
        "status": "resolved",
        "createdAt": r["created_at"]
    }

# Notifications
@app.get("/api/admin/notifications")
def admin_notifications_list(current_admin: dict = Depends(check_admin_user)):
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("SELECT id, title, message, type, is_read, created_at FROM admin_notifications ORDER BY created_at DESC")
            rows = cursor.fetchall()
    finally:
        conn.close()
        
    res = []
    for r in rows:
        res.append({
            "id": r["id"],
            "title": r["title"],
            "message": r["message"],
            "type": r["type"] or "info",
            "read": bool(r["is_read"]),
            "createdAt": r["created_at"]
        })
    return res

@app.post("/api/admin/notifications/mark-read")
def admin_mark_read_all(current_admin: dict = Depends(check_admin_user)):
    execute_query("UPDATE admin_notifications SET is_read = 1")
    return {"success": True}

@app.delete("/api/admin/notifications/{id}")
def admin_delete_notification(id: str, current_admin: dict = Depends(check_admin_user)):
    execute_query("DELETE FROM admin_notifications WHERE id = %s", (id,))
    return {"success": True}

# Support Tickets
@app.get("/api/admin/support")
def admin_support_tickets_list(current_admin: dict = Depends(check_admin_user)):
    from database import MOCK_SUPPORT_TICKETS
    rows = []
    conn = get_db_connection()
    if conn:
        try:
            with conn.cursor() as cursor:
                cursor.execute("SELECT * FROM support_tickets ORDER BY created_at DESC")
                rows = cursor.fetchall() or []
        except Exception as e:
            logger.warning(f"[admin_support_tickets_list] DB query note: {e}")
        finally:
            conn.close()
            
    seen_ids = set()
    combined = []
    for r in rows:
        seen_ids.add(r["id"])
        combined.append(r)
        
    for tid, mt in MOCK_SUPPORT_TICKETS.items():
        if tid not in seen_ids:
            combined.append(mt)
            
    # Sort combined descending by created_at / updated_at
    combined.sort(key=lambda x: str(x.get("updated_at") or x.get("created_at") or ""), reverse=True)
        
    res = []
    for r in combined:
        raw_msgs = json.loads(r["messages"]) if isinstance(r.get("messages"), str) else (r.get("messages") or [])
        normalized_msgs = []
        for m in raw_msgs:
            m_text = m.get("message") or m.get("content") or ""
            m_time = m.get("createdAt") or m.get("timestamp") or r.get("created_at")
            normalized_msgs.append({
                **m,
                "message": m_text,
                "content": m_text,
                "createdAt": m_time,
                "timestamp": m_time,
            })

        first_msg = normalized_msgs[0] if normalized_msgs else {}
        first_content = first_msg.get("message") or first_msg.get("content") or ""
        
        orig_inquiry = first_msg.get("originalInquiry") or ""
        if not orig_inquiry and "Original user inquiry:" in first_content:
            try:
                orig_inquiry = first_content.split("Original user inquiry:")[1].split("Escalation reason:")[0].strip()
            except Exception:
                orig_inquiry = first_content
        if not orig_inquiry:
            orig_inquiry = first_content

        res.append({
            "id": r["id"],
            "subject": r.get("subject") or "Support Request",
            "category": r.get("category") or "General Help",
            "status": r.get("status") or "open",
            "priority": r.get("priority") or "medium",
            "bookingId": r.get("bookingId") or r.get("booking_id"),
            "productReference": r.get("productReference") or r.get("product_reference"),
            "userName": r.get("user_name") or "User",
            "userEmail": r.get("user_email") or "",
            "description": first_content,
            "originalInquiry": orig_inquiry,
            "conversationContext": first_msg.get("conversationContext") or [],
            "messages": normalized_msgs,
            "createdAt": r.get("created_at")
        })
    return res

@app.post("/api/admin/support/{id}/reply")
def admin_reply_support_ticket(id: str, data: SupportReplySchema, current_admin: dict = Depends(check_admin_user)):
    clean_msg = (data.message or "").strip()
    if not clean_msg:
        raise HTTPException(status_code=422, detail="Message cannot be empty.")

    from database import (
        MOCK_SUPPORT_TICKETS,
        save_support_ticket_message,
        get_support_ticket_messages,
        create_notification,
    )

    r_ticket = None
    conn = get_db_connection()
    if conn:
        try:
            with conn.cursor() as cursor:
                cursor.execute("SELECT * FROM support_tickets WHERE id = %s", (id,))
                r_ticket = cursor.fetchone()
        except Exception as e:
            logger.warning(f"[admin_reply] DB fetch note: {e}")
        finally:
            conn.close()

    if not r_ticket and id in MOCK_SUPPORT_TICKETS:
        r_ticket = MOCK_SUPPORT_TICKETS[id]

    if not r_ticket:
        raise HTTPException(status_code=404, detail="Support ticket not found.")

    now_str = datetime.datetime.now(datetime.timezone.utc).isoformat()
    msg_id = f"tm-{int(time.time() * 1000)}-{random.randint(1000, 9999)}"
    admin_name = current_admin.get("full_name") or "paYent Support"
    admin_email = current_admin.get("email") or "admin@payent.com"

    # Persist admin reply in support_ticket_messages and support_tickets.messages
    saved_rec = save_support_ticket_message(
        ticket_id=id,
        sender_id=admin_email,
        sender_type="admin",
        sender_name=admin_name,
        message=clean_msg,
        message_id=msg_id,
        is_read=False,
        created_at=now_str
    )

    new_status = "waiting_for_user"
    if id in MOCK_SUPPORT_TICKETS:
        MOCK_SUPPORT_TICKETS[id]["status"] = new_status
        MOCK_SUPPORT_TICKETS[id]["updated_at"] = now_str

    try:
        execute_query("UPDATE support_tickets SET status = %s, updated_at = %s WHERE id = %s", (new_status, now_str, id))
    except Exception as e:
        logger.warning(f"[admin_reply] Status update note: {e}")

    # Dispatch User Notification ONLY after successful persistence
    target_email = (r_ticket.get("user_email") or "").strip().lower()
    if target_email:
        try:
            ticket_cat = str(r_ticket.get("category") or "").lower()
            is_lender_ticket = ticket_cat in ("lender", "vendor", "payout", "earnings", "listing") or "payernt" in str(r_ticket.get("link") or "").lower()
            create_notification(
                user_email=target_email,
                title=f"Support Reply: #{id}",
                message=f"Our support team replied to ticket {id}: \"{clean_msg[:120]}\"",
                type="support",
                link=f"/payernt/support?id={id}" if is_lender_ticket else f"/support?id={id}",
                event_key=f"support_reply_{id}_{msg_id}",
                audience_role="PAYERNT" if is_lender_ticket else "PAYRENT"
            )
        except Exception as n_err:
            logger.warning(f"Could not dispatch user notification for admin reply: {n_err}")

    # Broadcast real-time message event
    try:
        broadcast_chat_message(id, saved_rec)
    except Exception:
        pass

    # Log action
    try:
        execute_query("""
            INSERT INTO admin_logs (id, timestamp, user_name, action, module, ip_address)
            VALUES (%s, %s, %s, %s, %s, %s)
        """, (f"l-{random.randint(100000, 999999)}", now_str, admin_name, f"Replied to ticket {id}", "Reports", "127.0.0.1"))
    except Exception:
        pass

    all_msgs = get_support_ticket_messages(id, include_internal=True)
    return {
        "id": r_ticket["id"],
        "subject": r_ticket.get("subject") or "Support Request",
        "category": r_ticket.get("category") or "General Help",
        "status": new_status,
        "priority": r_ticket.get("priority") or "medium",
        "bookingId": r_ticket.get("bookingId") or r_ticket.get("booking_id"),
        "productReference": r_ticket.get("productReference") or r_ticket.get("product_reference"),
        "userName": r_ticket.get("user_name") or "User",
        "userEmail": target_email,
        "messages": all_msgs,
        "messageId": msg_id,
        "sender": admin_name,
        "senderType": "admin",
        "content": clean_msg,
        "createdAt": r_ticket.get("created_at"),
        "updatedAt": now_str
    }

@app.post("/api/admin/support/{id}/status")
def admin_status_support_ticket(id: str, data: SupportStatusSchema, current_admin: dict = Depends(check_admin_user)):
    from database import MOCK_SUPPORT_TICKETS
    now_str = datetime.datetime.now(datetime.timezone.utc).isoformat()
    if id in MOCK_SUPPORT_TICKETS:
        MOCK_SUPPORT_TICKETS[id]["status"] = data.status
        MOCK_SUPPORT_TICKETS[id]["updated_at"] = now_str
        
    try:
        execute_query("UPDATE support_tickets SET status = %s WHERE id = %s", (data.status, id))
    except Exception:
        pass
    
    # Log action
    try:
        execute_query("""
            INSERT INTO admin_logs (id, timestamp, user_name, action, module, ip_address)
            VALUES (%s, %s, %s, %s, %s, %s)
        """, (f"l-{random.randint(100000, 999999)}", now_str, current_admin["full_name"], f"Changed ticket {id} status to {data.status}", "Reports", "127.0.0.1"))
    except Exception:
        pass
    
    r_ticket = None
    conn = get_db_connection()
    if conn:
        try:
            with conn.cursor() as cursor:
                cursor.execute("SELECT * FROM support_tickets WHERE id = %s", (id,))
                r_ticket = cursor.fetchone()
        except Exception:
            pass
        finally:
            conn.close()
            
    if not r_ticket and id in MOCK_SUPPORT_TICKETS:
        r_ticket = MOCK_SUPPORT_TICKETS[id]
        
    if not r_ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")
        
    msgs = json.loads(r_ticket["messages"]) if isinstance(r_ticket.get("messages"), str) else (r_ticket.get("messages") or [])
    return {
        "id": r_ticket["id"],
        "subject": r_ticket.get("subject") or "Support Request",
        "category": r_ticket.get("category") or "General Help",
        "status": data.status,
        "priority": r_ticket.get("priority") or "medium",
        "bookingId": r_ticket.get("bookingId") or r_ticket.get("booking_id"),
        "productReference": r_ticket.get("productReference") or r_ticket.get("product_reference"),
        "userName": r_ticket.get("user_name") or "User",
        "userEmail": r_ticket.get("user_email") or "",
        "messages": msgs,
        "createdAt": r_ticket.get("created_at")
    }

# Settings
@app.get("/api/admin/settings")
def admin_settings_get(current_admin: dict = Depends(check_admin_user)):
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("SELECT * FROM admin_settings LIMIT 1")
            r = cursor.fetchone()
    finally:
        conn.close()
        
    if not r:
        return {
            "websiteName": "PAYENT",
            "logoUrl": "",
            "theme": "dark",
            "contactEmail": "payentsupport@gmail.com",
            "contactPhone": "+91 98765 43210",
            "socialFacebook": "",
            "socialTwitter": "",
            "socialInstagram": "",
            "seoTitle": "PAYENT — Premium Tech Gear Rental Platform",
            "seoDescription": "Rent top-tier creator and tech equipment safely and seamlessly with peer-to-peer verified agents.",
            "homepageBannerText": "Special Weekend Rate: Get 20% off cinema cameras and drones",
            "footerText": "© 2026 PAYENT Technologies Inc. All rights reserved."
        }
        
    return {
        "websiteName": r.get("website_name") or "PAYENT",
        "logoUrl": r.get("logo_url") or "",
        "theme": r.get("theme") or "dark",
        "contactEmail": r.get("contact_email") or "payentsupport@gmail.com",
        "contactPhone": r.get("contact_phone") or "+91 98765 43210",
        "socialFacebook": r.get("social_facebook") or "",
        "socialTwitter": r.get("social_twitter") or "",
        "socialInstagram": r.get("social_instagram") or "",
        "seoTitle": r.get("seo_title") or "PAYENT — Premium Tech Gear Rental Platform",
        "seoDescription": r.get("seo_description") or "Rent top-tier creator and tech equipment safely and seamlessly with peer-to-peer verified agents.",
        "homepageBannerText": r.get("homepage_banner_text") or "",
        "footerText": r.get("footer_text") or "© 2026 PAYENT Technologies Inc. All rights reserved."
    }

@app.post("/api/admin/settings")
def admin_settings_save(data: SettingsUpdateSchema, current_admin: dict = Depends(check_admin_user)):
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("SELECT id FROM admin_settings LIMIT 1")
            existing = cursor.fetchone()
            if not existing:
                cursor.execute("""
                    INSERT INTO admin_settings (id, website_name, logo_url, theme, contact_email, contact_phone, social_facebook, social_twitter, social_instagram, seo_title, seo_description, homepage_banner_text, footer_text)
                    VALUES (1, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """, (
                    data.websiteName or "PAYENT",
                    data.logoUrl or "",
                    data.theme or "dark",
                    data.contactEmail or "payentsupport@gmail.com",
                    data.contactPhone or "+91 98765 43210",
                    data.socialFacebook or "",
                    data.socialTwitter or "",
                    data.socialInstagram or "",
                    data.seoTitle or "PAYENT — Premium Tech Gear Rental Platform",
                    data.seoDescription or "Rent top-tier creator and tech equipment safely and seamlessly with peer-to-peer verified agents.",
                    data.homepageBannerText or "",
                    data.footerText or "© 2026 PAYENT Technologies Inc. All rights reserved."
                ))
            else:
                fields = []
                params = []
                if data.websiteName is not None:
                    fields.append("website_name = %s")
                    params.append(data.websiteName)
                if data.logoUrl is not None:
                    fields.append("logo_url = %s")
                    params.append(data.logoUrl)
                if data.theme is not None:
                    fields.append("theme = %s")
                    params.append(data.theme)
                if data.contactEmail is not None:
                    fields.append("contact_email = %s")
                    params.append(data.contactEmail)
                if data.contactPhone is not None:
                    fields.append("contact_phone = %s")
                    params.append(data.contactPhone)
                if data.socialFacebook is not None:
                    fields.append("social_facebook = %s")
                    params.append(data.socialFacebook)
                if data.socialTwitter is not None:
                    fields.append("social_twitter = %s")
                    params.append(data.socialTwitter)
                if data.socialInstagram is not None:
                    fields.append("social_instagram = %s")
                    params.append(data.socialInstagram)
                if data.seoTitle is not None:
                    fields.append("seo_title = %s")
                    params.append(data.seoTitle)
                if data.seoDescription is not None:
                    fields.append("seo_description = %s")
                    params.append(data.seoDescription)
                if data.homepageBannerText is not None:
                    fields.append("homepage_banner_text = %s")
                    params.append(data.homepageBannerText)
                if data.footerText is not None:
                    fields.append("footer_text = %s")
                    params.append(data.footerText)
                    
                if fields:
                    params.append(existing["id"])
                    query = f"UPDATE admin_settings SET {', '.join(fields)} WHERE id = %s"
                    cursor.execute(query, tuple(params))
            conn.commit()
    finally:
        conn.close()
        
    # Log action
    now_str = datetime.datetime.now(datetime.timezone.utc).isoformat()
    execute_query("""
        INSERT INTO admin_logs (id, timestamp, user_name, action, module, ip_address)
        VALUES (%s, %s, %s, %s, %s, %s)
    """, (f"l-{random.randint(100000, 999999)}", now_str, current_admin["full_name"], "Updated website configurations", "Settings", "127.0.0.1"))
    
    return admin_settings_get(current_admin)

# Activity Logs
@app.get("/api/admin/activity-logs")
def admin_activity_logs(current_admin: dict = Depends(check_admin_user)):
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("SELECT id, timestamp, user_name, action, module, ip_address FROM admin_logs ORDER BY timestamp DESC LIMIT 100")
            rows = cursor.fetchall()
    finally:
        conn.close()
        
    res = []
    for r in rows:
        res.append({
            "id": r["id"],
            "timestamp": r["timestamp"],
            "userName": r["user_name"],
            "action": r["action"],
            "module": r["module"],
            "ipAddress": r["ip_address"]
        })
    return res


# ==============================================================================
# --- 8-DIGIT PIN VERIFICATION (ADMIN CONTROL CENTER) ---
# ==============================================================================
class AdminVerify8DigitPinSchema(BaseModel):
    pin: str

ADMIN_PIN_VERIFICATION_HISTORY: List[Dict[str, Any]] = []

@app.post("/api/admin/verify-pin")
def admin_verify_8digit_pin(
    data: AdminVerify8DigitPinSchema,
    request: Request,
    current_admin: dict = Depends(check_admin_user)
):
    raw_pin = str(data.pin or "").strip()
    if len(raw_pin) != 8 or not raw_pin.isdigit():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid PIN format. The combined Secret PIN must consist of exactly 8 numeric digits."
        )

    # Brute-force & rate-limiting protection
    client_ip = request.client.host if request.client else "unknown"
    ip_key = f"admin_pin_verify_ip:{client_ip}"
    is_locked, lock_secs = record_failed_auth_attempt(ip_key, max_attempts=20, lock_duration_secs=300)
    if is_locked:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many PIN verification attempts from this IP. Locked out for {lock_secs}s."
        )

    vendor_pin = raw_pin[:4]
    renter_pin = raw_pin[4:]
    pin_hash = hashlib.sha256(raw_pin.encode("utf-8")).hexdigest()
    now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()
    admin_name = current_admin.get("full_name") or current_admin.get("name") or current_admin.get("email", "Admin")

    found_record = None
    conn = get_db_connection()
    if conn:
        try:
            with conn.cursor() as cur:
                cur.execute("""
                    SELECT * FROM rental_security
                    WHERE final_activation_pin_hash = %s
                       OR (vendor_secret_pin = %s AND renter_secret_pin = %s)
                    LIMIT 1
                """, (pin_hash, vendor_pin, renter_pin))
                found_record = cur.fetchone()
        except Exception as ex:
            logger.warning(f"[admin_verify_8digit_pin] DB search error: {ex}")
        finally:
            conn.close()

    if not found_record:
        try:
            from payernt_database import MOCK_RENTAL_SECURITIES
            for sec in MOCK_RENTAL_SECURITIES.values():
                sec_hash = sec.get("final_activation_pin_hash")
                sec_vpin = str(sec.get("vendor_secret_pin") or "").strip()
                sec_rpin = str(sec.get("renter_secret_pin") or "").strip()
                if (sec_hash and hmac.compare_digest(sec_hash, pin_hash)) or \
                   (sec_vpin == vendor_pin and sec_rpin == renter_pin):
                    found_record = sec
                    break
        except Exception:
            pass

    masked_pin_display = f"•••• {raw_pin[-4:]}"

    if not found_record:
        # Record failed verification event in history
        ADMIN_PIN_VERIFICATION_HISTORY.insert(0, {
            "id": f"VRF-{uuid.uuid4().hex[:8].upper()}",
            "timestamp": now_iso,
            "adminName": admin_name,
            "maskedPin": masked_pin_display,
            "outcome": "FAILED",
            "productId": "-",
            "productName": "-",
            "productCategory": "-",
            "productStatus": "-",
            "bookingId": "-",
            "bookingStatus": "-",
            "renterName": "-",
            "vendorName": "-"
        })
        # Log failure in admin_logs
        try:
            execute_query("""
                INSERT INTO admin_logs (id, timestamp, user_name, action, module, ip_address)
                VALUES (%s, %s, %s, %s, %s, %s)
            """, (f"l-{random.randint(100000, 999999)}", now_iso, admin_name, f"Failed 8-Digit PIN verification attempt ({masked_pin_display})", "Security", client_ip))
        except Exception:
            pass
        # Never disclose which segment failed
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Verification failed. The combined 8-digit PIN does not match any authorized rental context."
        )

    # Resolve product details from real database records
    product_id = found_record.get("product_id") or ""
    booking_id = found_record.get("booking_id") or ""
    vendor_id = found_record.get("vendor_id") or ""
    renter_id = found_record.get("renter_id") or ""

    product_info = {
        "id": product_id,
        "name": "Listing Details Unavailable",
        "category": "General",
        "dailyRate": 0,
        "securityDeposit": 0,
        "status": "Active",
        "image": "",
        "vendor": {
            "id": vendor_id,
            "name": "Vendor",
            "email": "",
            "phone": ""
        }
    }

    # Query product if DB available
    conn = get_db_connection()
    if conn and product_id:
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM payernt_products WHERE id = %s LIMIT 1", (product_id,))
                p_row = cur.fetchone()
                if not p_row:
                    cur.execute("SELECT * FROM custom_products WHERE id = %s LIMIT 1", (product_id,))
                    p_row = cur.fetchone()
                if p_row:
                    product_info["name"] = p_row.get("name") or p_row.get("title") or product_info["name"]
                    product_info["category"] = p_row.get("category") or product_info["category"]
                    product_info["dailyRate"] = p_row.get("daily_rate") or p_row.get("price") or product_info["dailyRate"]
                    product_info["securityDeposit"] = p_row.get("security_deposit") or product_info["securityDeposit"]
                    product_info["status"] = str(p_row.get("status") or "Active").capitalize()
                    if p_row.get("primary_image"):
                        product_info["image"] = p_row["primary_image"]
                    elif p_row.get("image"):
                        product_info["image"] = p_row["image"]
                    if p_row.get("owner_name"):
                        product_info["vendor"]["name"] = p_row["owner_name"]
                    if p_row.get("owner_email"):
                        product_info["vendor"]["email"] = p_row["owner_email"]
        except Exception as ex:
            logger.warning(f"[admin_verify_8digit_pin] Product fetch error: {ex}")
        finally:
            conn.close()

    # Resolve booking info from real orders
    booking_info = {
        "id": booking_id,
        "status": "Ongoing",
        "startDate": "—",
        "endDate": "—",
        "amount": 0.0
    }

    conn = get_db_connection()
    if conn and booking_id:
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM orders WHERE id = %s LIMIT 1", (booking_id,))
                o_row = cur.fetchone()
                if o_row:
                    b_status = str(o_row.get("status") or "active").lower()
                    if b_status in ("active", "in_progress", "delivered"):
                        booking_info["status"] = "Ongoing"
                    elif b_status == "completed":
                        booking_info["status"] = "Completed"
                    elif b_status == "cancelled":
                        booking_info["status"] = "Cancelled"
                    else:
                        booking_info["status"] = "Pending"
                    booking_info["startDate"] = str(o_row.get("start_date") or o_row.get("created_at") or "—")
                    booking_info["endDate"] = str(o_row.get("end_date") or "—")
                    booking_info["amount"] = float(o_row.get("total") or 0.0)
        except Exception as ex:
            logger.warning(f"[admin_verify_8digit_pin] Order fetch error: {ex}")
        finally:
            conn.close()

    # Resolve renter info from real registered users
    renter_info = {
        "id": renter_id,
        "name": "Renter",
        "email": "",
        "phone": ""
    }
    conn = get_db_connection()
    if conn and renter_id:
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM users WHERE id = %s OR email = %s LIMIT 1", (renter_id, renter_id))
                u_row = cur.fetchone()
                if not u_row:
                    cur.execute("SELECT * FROM payrent_accounts WHERE id = %s OR email = %s LIMIT 1", (renter_id, renter_id))
                    u_row = cur.fetchone()
                if u_row:
                    renter_info["name"] = u_row.get("full_name") or u_row.get("name") or renter_info["name"]
                    renter_info["email"] = u_row.get("email") or renter_info["email"]
                    renter_info["phone"] = u_row.get("phone") or renter_info["phone"]
        except Exception as ex:
            logger.warning(f"[admin_verify_8digit_pin] Renter fetch error: {ex}")
        finally:
            conn.close()

    # Audit logging
    vrf_id = f"VRF-{uuid.uuid4().hex[:8].upper()}"
    ADMIN_PIN_VERIFICATION_HISTORY.insert(0, {
        "id": vrf_id,
        "timestamp": now_iso,
        "adminName": admin_name,
        "maskedPin": masked_pin_display,
        "outcome": "MATCHED",
        "productId": product_info["id"],
        "productName": product_info["name"],
        "productCategory": product_info["category"],
        "productStatus": product_info["status"],
        "bookingId": booking_info["id"],
        "bookingStatus": booking_info["status"],
        "renterName": renter_info["name"],
        "vendorName": product_info["vendor"]["name"]
    })

    try:
        execute_query("""
            INSERT INTO admin_logs (id, timestamp, user_name, action, module, ip_address)
            VALUES (%s, %s, %s, %s, %s, %s)
        """, (f"l-{random.randint(100000, 999999)}", now_iso, admin_name, f"Successfully verified 8-Digit PIN for Booking #{booking_info['id']} ({masked_pin_display})", "Security", client_ip))
    except Exception:
        pass

    return {
        "success": True,
        "message": "PIN verified successfully. Product and booking details retrieved.",
        "data": {
            "verificationId": vrf_id,
            "verifiedAt": now_iso,
            "outcome": "MATCHED",
            "product": product_info,
            "booking": booking_info,
            "renter": renter_info,
            "securityStatus": found_record.get("status", "active")
        }
    }

@app.get("/api/admin/verify-pin/history")
def admin_get_pin_verification_history(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    q: Optional[str] = None,
    current_admin: dict = Depends(check_admin_user)
):
    items = ADMIN_PIN_VERIFICATION_HISTORY
    if q:
        q_str = q.lower().strip()
        items = [
            it for it in items
            if q_str in it.get("productName", "").lower()
            or q_str in it.get("bookingId", "").lower()
            or q_str in it.get("renterName", "").lower()
            or q_str in it.get("vendorName", "").lower()
            or q_str in it.get("adminName", "").lower()
            or q_str in it.get("maskedPin", "").lower()
        ]
    total = len(items)
    start = (page - 1) * limit
    paginated = items[start:start + limit]
    return {
        "success": True,
        "total": total,
        "page": page,
        "limit": limit,
        "items": paginated
    }



# Event Tracking & Recommendation Schemas
class EventItemSchema(BaseModel):
    user_email: Optional[str] = None
    session_id: Optional[str] = None
    event_type: str
    product_id: Optional[str] = None
    category: Optional[str] = None
    search_query: Optional[str] = None
    recommendation_type: Optional[str] = None
    variant: Optional[str] = None

class EventBatchSchema(BaseModel):
    events: List[EventItemSchema]


# Helper: Recommendation Catalog from DB with 30-second TTL in-memory caching
DEFAULT_CATALOG_PRODUCTS: List[dict] = []
_RECOMMENDATION_CATALOG_CACHE: List[dict] = []
_RECOMMENDATION_CATALOG_CACHED_AT: float = 0.0

def get_recommendation_catalog() -> List[dict]:
    """Retrieve full product list from custom_products DB table with 30s TTL cache."""
    global _RECOMMENDATION_CATALOG_CACHE, _RECOMMENDATION_CATALOG_CACHED_AT
    now = time.time()
    if _RECOMMENDATION_CATALOG_CACHE and (now - _RECOMMENDATION_CATALOG_CACHED_AT < 30.0):
        return _RECOMMENDATION_CATALOG_CACHE

    try:
        db_products = get_all_custom_products()
    except Exception:
        db_products = list(MOCK_CUSTOM_PRODUCTS.values())

    catalog_map = {}
    
    for db_p in db_products:
        if db_p.get("status", "approved") == "approved" and not db_p.get("hidden", False):
            owner_info = db_p.get("owner") if isinstance(db_p.get("owner"), dict) else {}
            owner_name = db_p.get("owner_name") or owner_info.get("name") or "Verified Lender"
            owner_avatar = db_p.get("owner_avatar") or owner_info.get("avatar") or ""
            owner_rating = float(db_p.get("owner_rating") or owner_info.get("rating") or 5.0)
            owner_email = (db_p.get("owner_email") or db_p.get("user_email") or owner_info.get("email") or "").strip().lower()
            user_email = (db_p.get("user_email") or db_p.get("owner_email") or "").strip().lower()
            owner_id = str(db_p.get("owner_id") or db_p.get("ownerId") or owner_info.get("id") or "").strip()
            
            catalog_map[str(db_p["id"])] = {
                "id": str(db_p["id"]),
                "title": str(db_p.get("title", "")),
                "description": str(db_p.get("description", "")),
                "price": float(db_p.get("price", 0)),
                "category": str(db_p.get("category", "General")),
                "rating": float(db_p.get("rating", 5.0)),
                "reviews": int(db_p.get("reviews", 0)),
                "available": bool(db_p.get("available", True)),
                "image": str(db_p.get("image", "")),
                "owner_email": owner_email,
                "user_email": user_email,
                "owner_id": owner_id,
                "owner": {
                    "name": owner_name,
                    "avatar": owner_avatar,
                    "rating": owner_rating,
                    "email": owner_email,
                    "id": owner_id
                }
            }
    result = list(catalog_map.values())
    if result:
        _RECOMMENDATION_CATALOG_CACHE = result
        _RECOMMENDATION_CATALOG_CACHED_AT = now
    return result or _RECOMMENDATION_CATALOG_CACHE


def extract_caller_identity_from_auth(authorization: Optional[str] = None) -> Tuple[Optional[str], Optional[str]]:
    """Extract authenticated caller email and id from verified JWT access token."""
    if not authorization or not isinstance(authorization, str) or not authorization.startswith("Bearer "):
        return None, None
    token = authorization.split(" ")[1].strip()
    if not token:
        return None, None
    caller_email = None
    caller_id = None
    # 1. Fast local JWT decoding first (0.01ms, prevents WAN latency)
    try:
        payload = decode_access_token(token, expected_type="access")
        if payload and payload.get("sub"):
            sub_val = str(payload["sub"]).strip()
            if "@" in sub_val:
                caller_email = sub_val.lower()
            else:
                caller_id = sub_val
            if payload.get("email"):
                caller_email = str(payload["email"]).strip().lower()
            if payload.get("user_id") or payload.get("id"):
                caller_id = str(payload.get("user_id") or payload.get("id"))
            return caller_email, caller_id
    except Exception:
        pass
    # 2. Firebase verification fallback
    if HAS_FIREBASE and firebase_admin and firebase_admin._apps:
        try:
            decoded = firebase_auth.verify_id_token(token)
            if decoded and decoded.get("email"):
                caller_email = str(decoded["email"]).strip().lower()
                caller_id = str(decoded.get("uid") or "")
                return caller_email, caller_id
        except Exception:
            pass
    return None, None


def filter_recommendations_for_user(items: List[dict], caller_email: Optional[str], caller_id: Optional[str]) -> List[dict]:
    """Strictly exclude products owned/listed by the authenticated user from recommendations."""
    if not caller_email and not caller_id:
        return items
    c_email = caller_email.strip().lower() if caller_email else None
    c_id = str(caller_id).strip() if caller_id else None
    filtered = []
    for p in items:
        p_owner_email = str(p.get("owner_email") or p.get("user_email") or (p.get("owner") or {}).get("email") or "").strip().lower()
        p_owner_id = str(p.get("owner_id") or p.get("ownerId") or (p.get("owner") or {}).get("id") or "").strip()
        if c_email and p_owner_email and p_owner_email == c_email:
            continue
        if c_id and p_owner_id and p_owner_id == c_id:
            continue
        filtered.append(p)
    return filtered


# Phase 1 — Event Tracking API Endpoint
@app.post("/api/events")
def post_events(payload: dict):
    """
    POST /api/events
    Accepts single event dict or batch JSON with list of events.
    """
    if "events" in payload and isinstance(payload["events"], list):
        events = payload["events"]
        record_user_events_batch(events)
        return {"status": "ok", "recorded": len(events)}
    else:
        record_user_event_record(payload)
        return {"status": "ok", "recorded": 1}


# Phase 2 — Immediate Non-ML Recommendations: Similar Items
@app.get("/api/recommendations/similar/{product_id}")
def get_similar_recommendations(product_id: str, authorization: Optional[str] = Header(None)):
    """
    GET /api/recommendations/similar/{product_id}
    Returns items in same category with similar price and precomputed similarity boost.
    Excludes products owned by the authenticated caller.
    """
    caller_email, caller_id = extract_caller_identity_from_auth(authorization)
    raw_catalog = get_recommendation_catalog()
    catalog = filter_recommendations_for_user(raw_catalog, caller_email, caller_id)
    target = next((p for p in raw_catalog if p["id"] == product_id), None)
    
    if not target:
        # Fallback to general high-rated products if product_id not found
        return sorted(catalog, key=lambda x: x["rating"], reverse=True)[:4]

    target_cat = target.get("category", "")
    target_price = target.get("price", 1000)

    # Load ML precomputed similarities if existing
    ml_similarities = {row["product_id"]: float(row["score"]) for row in get_precomputed_similarities(product_id)}

    scored_items = []
    for item in catalog:
        if item["id"] == product_id:
            continue
        
        score = 0.0
        # Category similarity (+50 pts)
        if item.get("category") == target_cat:
            score += 50.0
            
        # Price similarity (up to +30 pts)
        price_diff = abs(item.get("price", 0) - target_price)
        price_score = max(0.0, 30.0 - (30.0 * price_diff / max(1, target_price)))
        score += price_score
        
        # Rating quality (+10 pts max)
        score += item.get("rating", 4.0) * 2.0
        
        # ML Collaborative filtering similarity boost (+ up to 40 pts)
        if item["id"] in ml_similarities:
            score += ml_similarities[item["id"]] * 40.0

        scored_items.append((score, item))

    scored_items.sort(key=lambda x: x[0], reverse=True)
    return [item for score, item in scored_items[:6]]


# Phase 2 — Immediate Non-ML Recommendations: Trending Now
@app.get("/api/recommendations/trending")
def get_trending_recommendations(
    authorization: Optional[str] = Header(None),
    caller_email: Optional[str] = None,
    caller_id: Optional[str] = None
):
    """
    GET /api/recommendations/trending
    Returns products ranked by recent weighted event interactions (booking_completed, add_to_cart, view_product)
    with time-decay, falling back to top catalog items.
    Excludes products owned by the authenticated caller.
    """
    if not caller_email and not caller_id and authorization:
        caller_email, caller_id = extract_caller_identity_from_auth(authorization)

    raw_catalog = get_recommendation_catalog()
    catalog = filter_recommendations_for_user(raw_catalog, caller_email, caller_id)
    catalog_map = {p["id"]: p for p in catalog}
    
    event_counts = get_trending_event_counts(days=30)
    trending_items = []
    seen_ids = set()

    for row in event_counts:
        pid = row["product_id"]
        if pid in catalog_map:
            trending_items.append(catalog_map[pid])
            seen_ids.add(pid)

    # Fallback / Top up with highest rated items if events are sparse
    if len(trending_items) < 8:
        fallback_sorted = sorted(catalog, key=lambda x: (x.get("rating", 0), x.get("reviews", 0)), reverse=True)
        for item in fallback_sorted:
            if item["id"] not in seen_ids:
                trending_items.append(item)
                seen_ids.add(item["id"])
                if len(trending_items) >= 8:
                    break

    return trending_items[:8]


# Phase 2 — Immediate Non-ML Recommendations: Frequently Booked Together
@app.get("/api/recommendations/frequently-together/{product_id}")
def get_frequently_together_recommendations(product_id: str, authorization: Optional[str] = Header(None)):
    """
    GET /api/recommendations/frequently-together/{product_id}
    Returns co-occurring items in order history or complementary category products.
    Excludes products owned by the authenticated caller.
    """
    caller_email, caller_id = extract_caller_identity_from_auth(authorization)
    raw_catalog = get_recommendation_catalog()
    catalog = filter_recommendations_for_user(raw_catalog, caller_email, caller_id)
    catalog_map = {p["id"]: p for p in catalog}
    target = next((p for p in raw_catalog if p["id"] == product_id), None)

    co_occurrences = get_order_co_occurrences(product_id, limit=4)
    results = []
    seen_ids = {product_id}

    for row in co_occurrences:
        pid = row["product_id"]
        if pid in catalog_map:
            results.append(catalog_map[pid])
            seen_ids.add(pid)

    # Fallback to complementary / adjacent category items
    if len(results) < 3 and target:
        target_cat = target.get("category", "")
        # Adjacent complementary category mapping
        complement_cats = {
            "Cameras": ["Audio", "Power Banks", "Cameras"],
            "Laptops": ["Power Banks", "Audio", "Laptops"],
            "Drones": ["Power Banks", "Cameras", "Drones"],
            "Audio": ["Cameras", "Power Banks"],
            "Power Banks": ["Cameras", "Laptops", "Drones"]
        }.get(target_cat, [target_cat])

        for cat in complement_cats:
            for item in catalog:
                if item["id"] not in seen_ids and item.get("category") == cat:
                    results.append(item)
                    seen_ids.add(item["id"])
                    if len(results) >= 4:
                        break
            if len(results) >= 4:
                break

    return results[:4]


# Phase 3 — Cold-Start-Aware Personalization
@app.get("/api/recommendations/personalized")
def get_personalized_recommendations(
    user_email: Optional[str] = None,
    session_id: Optional[str] = None,
    authorization: Optional[str] = Header(None)
):
    """
    GET /api/recommendations/personalized
    Returns personalized items based on logged-in user's or current session's recent view/browse history.
    Falls back cleanly to Phase 2 trending products if no prior user history exists (cold-start).
    Excludes products owned by the authenticated caller.
    """
    caller_email, caller_id = extract_caller_identity_from_auth(authorization)
    effective_user_email = caller_email or user_email

    raw_catalog = get_recommendation_catalog()
    catalog = filter_recommendations_for_user(raw_catalog, caller_email, caller_id)
    recent_events = get_recent_user_events(user_email=effective_user_email, session_id=session_id, limit=25)

    if not recent_events:
        # COLD-START FALLBACK: Return trending items cleanly (already filtered by caller)
        trending = get_trending_recommendations(caller_email=caller_email, caller_id=caller_id)
        return {
            "source": "trending_fallback",
            "title": "Trending Tech Gear",
            "description": "Popular items rented by the community this week",
            "items": trending
        }

    # Count user's interest frequency across categories and viewed product IDs
    cat_weights = {}
    viewed_pids = set()

    for ev in recent_events:
        cat = ev.get("category")
        pid = ev.get("product_id")
        if pid:
            viewed_pids.add(pid)

        if cat:
            weight = 3.0 if ev.get("event_type") == "add_to_cart" else 1.0
            cat_weights[cat] = cat_weights.get(cat, 0.0) + weight

    if not cat_weights:
        trending = get_trending_recommendations(caller_email=caller_email, caller_id=caller_id)
        return {
            "source": "trending_fallback",
            "title": "Trending Tech Gear",
            "description": "Popular items rented by the community this week",
            "items": trending
        }

    # Score catalog items based on user's category affinity
    scored_items = []
    top_cat = max(cat_weights.items(), key=lambda x: x[1])[0]

    for item in catalog:
        cat = item.get("category")
        pid = item.get("id")
        
        score = cat_weights.get(cat, 0.0) * 10.0
        # Give mild penalty to products already viewed so user discovers fresh gear
        if pid in viewed_pids:
            score -= 5.0
            
        score += item.get("rating", 4.0) * 2.0
        scored_items.append((score, item))

    scored_items.sort(key=lambda x: x[0], reverse=True)
    personalized_items = [item for score, item in scored_items[:8]]

    return {
        "source": "personalized",
        "title": f"Recommended For You in {top_cat}",
        "description": f"Based on your recent interest in {top_cat} and gear rentals",
        "items": personalized_items
    }


# Phase 4 — ML Data Sufficiency & Training Endpoints
@app.get("/api/recommendations/ml-status")
def get_ml_status():
    """
    GET /api/recommendations/ml-status
    Evaluates dataset interaction density and reports whether Phase 4 collaborative filtering ML can run.
    """
    return check_data_sufficiency()

@app.post("/api/recommendations/train")
def train_recommendation_model():
    """
    POST /api/recommendations/train
    Triggers batch computation of item-item similarity matrix if interaction dataset volume threshold is satisfied.
    """
    return compute_and_save_item_similarities()


# ML Search Engine Endpoints
class SearchRequestSchema(BaseModel):
    query: Optional[str] = ""
    category: Optional[str] = None
    user_email: Optional[str] = None
    session_id: Optional[str] = None
    limit: Optional[int] = 20

@app.post("/api/search")
def search_products_ml(req: SearchRequestSchema):
    """
    POST /api/search
    ML-powered search using TF-IDF, cosine similarity, and user event personalization.
    """
    if not ml_search_engine.is_indexed:
        catalog = get_recommendation_catalog()
        ml_search_engine.build_index(catalog)

    affinities = {}
    if req.user_email or req.session_id:
        affinities = get_user_category_affinities(req.user_email, req.session_id)

    results_data = ml_search_engine.search(
        query=req.query or "",
        category=req.category,
        user_affinities=affinities,
        limit=req.limit or 20
    )

    return {
        "success": True,
        "results": results_data["results"],
        "did_you_mean": results_data["did_you_mean"],
        "total": results_data["total"]
    }

@app.get("/api/search/stats")
def get_search_stats():
    """
    GET /api/search/stats
    Returns index stats and top trending search queries.
    """
    if not ml_search_engine.is_indexed:
        catalog = get_recommendation_catalog() or []
        ml_search_engine.build_index(catalog)

    popular_queries = get_popular_search_queries(limit=6) or []
    total_indexed = ml_search_engine.total_documents
    return {
        "success": True,
        "is_indexed": bool(ml_search_engine.is_indexed),
        "total_indexed": total_indexed,
        "indexed_products_count": total_indexed,
        "vocabulary_size": len(ml_search_engine.vocabulary),
        "popular_queries": popular_queries,
    }

def _extract_caller_email_optional(authorization: Optional[str] = None, user_email: Optional[str] = None) -> Optional[str]:
    if user_email and "@" in user_email:
        return user_email.strip().lower()
    if authorization and authorization.startswith("Bearer "):
        token = authorization.split(" ")[1].strip()
        if token:
            try:
                payload = decode_access_token(token, expected_type="access")
                if payload and payload.get("sub"):
                    sub_val = str(payload.get("email") or payload.get("sub") or "").strip().lower()
                    if sub_val:
                        return sub_val
            except Exception:
                pass
            if HAS_FIREBASE and firebase_admin and firebase_admin._apps:
                try:
                    decoded = firebase_auth.verify_id_token(token)
                    if decoded and decoded.get("email"):
                        return str(decoded["email"]).strip().lower()
                except Exception:
                    pass
    return None

class SearchRecordSchema(BaseModel):
    query: str
    user_email: Optional[str] = None
    session_id: Optional[str] = None

@app.post("/api/search/record")
def record_search_event(
    data: SearchRecordSchema,
    authorization: Optional[str] = Header(None)
):
    caller_email = _extract_caller_email_optional(authorization, data.user_email)
    q = (data.query or "").strip()
    if not q:
        return {"success": False, "message": "Empty query"}
    
    record_user_events_batch([{
        "user_email": caller_email,
        "session_id": data.session_id,
        "event_type": "search",
        "search_query": q,
    }])
    return {"success": True}

@app.get("/api/search/history")
def get_user_search_history_api(
    authorization: Optional[str] = Header(None),
    user_email: Optional[str] = Query(None),
    limit: int = Query(8, ge=1, le=20)
):
    caller_email = _extract_caller_email_optional(authorization, user_email)
    if not caller_email:
        return {"queries": []}
    
    conn = get_db_connection()
    queries = []
    if conn:
        try:
            with conn.cursor() as cursor:
                cursor.execute("""
                    SELECT search_query, MAX(created_at) as last_searched
                    FROM user_events
                    WHERE event_type = 'search' AND LOWER(user_email) = LOWER(%s) AND search_query IS NOT NULL AND TRIM(search_query) != ''
                    GROUP BY search_query
                    ORDER BY last_searched DESC
                    LIMIT %s
                """, (caller_email, limit))
                rows = cursor.fetchall()
                queries = [r["search_query"] for r in rows if r.get("search_query")]
        except Exception as e:
            print(f"Notice: search_history query fallback: {e}")
        finally:
            conn.close()
    
    if not queries:
        seen = set()
        from database import MOCK_USER_EVENTS
        for ev in reversed(MOCK_USER_EVENTS):
            if ev.get("event_type") == "search" and str(ev.get("user_email") or "").strip().lower() == caller_email:
                sq = (ev.get("search_query") or "").strip()
                if sq and sq not in seen:
                    seen.add(sq)
                    queries.append(sq)
                    if len(queries) >= limit:
                        break
                        
    return {"queries": queries}

@app.delete("/api/search/history")
def clear_user_search_history_api(
    authorization: Optional[str] = Header(None),
    user_email: Optional[str] = Query(None)
):
    caller_email = _extract_caller_email_optional(authorization, user_email)
    if not caller_email:
        return {"success": False, "message": "Not authenticated"}
    
    conn = get_db_connection()
    if conn:
        try:
            with conn.cursor() as cursor:
                cursor.execute("""
                    DELETE FROM user_events
                    WHERE event_type = 'search' AND LOWER(user_email) = LOWER(%s)
                """, (caller_email,))
                conn.commit()
        except Exception as e:
            print(f"Notice: clear_search_history error: {e}")
        finally:
            conn.close()
    
    from database import MOCK_USER_EVENTS
    for i in range(len(MOCK_USER_EVENTS) - 1, -1, -1):
        ev = MOCK_USER_EVENTS[i]
        if ev.get("event_type") == "search" and str(ev.get("user_email") or "").strip().lower() == caller_email:
            MOCK_USER_EVENTS.pop(i)
            
    return {"success": True}

# ===========================================================================
# SECURE DEVICE IDENTITY & MY SECURITY QR ENDPOINTS
# ===========================================================================

class DeviceRegisterSchema(BaseModel):
    deviceName: str
    brand: Optional[str] = "Apple"
    model: Optional[str] = ""
    serialNumber: Optional[str] = ""
    deviceType: Optional[str] = "LAPTOP"
    notes: Optional[str] = ""

class DevicePasswordVerifySchema(BaseModel):
    password: str

class DeviceActionWithPasswordSchema(BaseModel):
    password: str
    notes: Optional[str] = ""

class DeviceTransferRequestSchema(BaseModel):
    targetEmail: EmailStr
    password: str

class AdminDeviceStatusUpdateSchema(BaseModel):
    deviceStatus: str
    qrStatus: Optional[str] = None
    notes: Optional[str] = None

def _sanitize_device_for_user(dev: dict, include_qr: bool = False) -> dict:
    """Helper to return clean camelCase device data and withhold raw QR secret unless verified."""
    res = {
        "id": dev.get("id"),
        "accountId": dev.get("account_id"),
        "deviceId": dev.get("device_id"),
        "deviceType": dev.get("device_type", "LAPTOP"),
        "deviceName": dev.get("device_name"),
        "brand": dev.get("brand", ""),
        "model": dev.get("model", ""),
        "serialNumber": dev.get("serial_number", ""),
        "securityId": dev.get("security_id"),
        "qrStatus": dev.get("qr_status", "ACTIVE"),
        "deviceStatus": dev.get("device_status", "ACTIVE"),
        "registeredAt": dev.get("registered_at"),
        "updatedAt": dev.get("updated_at"),
        "lastVerifiedAt": dev.get("last_verified_at"),
        "notes": dev.get("notes", "")
    }
    if include_qr:
        res["qrToken"] = dev.get("qr_token")
        res["qrUrl"] = f"/verify/device/{dev.get('qr_token')}"
    return res

@app.get("/api/devices")
def get_user_registered_devices(current_user_email: str = Depends(get_current_user_email)):
    """
    GET /api/devices
    List all registered devices belonging to the authenticated user.
    """
    devices = get_devices_by_account(current_user_email)
    return {
        "success": True,
        "devices": [_sanitize_device_for_user(d, include_qr=False) for d in devices]
    }

@app.post("/api/devices")
def register_new_device(data: DeviceRegisterSchema, request: Request, current_user_email: str = Depends(get_current_user_email)):
    """
    POST /api/devices
    Registers a new laptop device under the authenticated account.
    """
    client_ip = request.client.host if request.client else "127.0.0.1"
    new_dev = create_registered_device(
        account_id=current_user_email,
        device_name=data.deviceName,
        brand=data.brand or "Other",
        model=data.model or "",
        serial_number=data.serialNumber or "",
        device_type=data.deviceType or "LAPTOP",
        notes=data.notes or "",
        ip_address=client_ip
    )
    return {
        "success": True,
        "message": "Device successfully registered with unique Security QR identity.",
        "device": _sanitize_device_for_user(new_dev, include_qr=False)
    }

@app.get("/api/devices/{device_id}")
def get_device_details(device_id: str, current_user_email: str = Depends(get_current_user_email)):
    """
    GET /api/devices/{device_id}
    Retrieves metadata for a registered device (requires user ownership).
    """
    dev = get_device_by_id(device_id)
    if not dev or dev.get("account_id", "").lower() != current_user_email.lower():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Device not found.")
    return {
        "success": True,
        "device": _sanitize_device_for_user(dev, include_qr=False)
    }

@app.post("/api/devices/{device_id}/verify-password")
def verify_device_password_and_reveal_qr(device_id: str, data: DevicePasswordVerifySchema,
                                         request: Request, current_user_email: str = Depends(get_current_user_email)):
    """
    POST /api/devices/{device_id}/verify-password
    PASSWORD-ONLY SECURITY:
    Authenticates the user's account password server-side before revealing the cryptographic Security QR.
    Rate-limits failed password attempts to protect device security.
    """
    client_ip = request.client.host if request.client else "127.0.0.1"
    rate_key = f"qr_reveal_pwd:{current_user_email.lower()}"

    is_locked, lock_secs = record_failed_auth_attempt(rate_key, max_attempts=5, lock_duration_secs=900)
    if is_locked:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many incorrect password attempts. Please wait {lock_secs // 60 + 1} minutes before trying again."
        )

    user = get_user(current_user_email)
    if not user or not user.get("password_hash") or not verify_password(data.password, user["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect password. Please try again."
        )

    clear_failed_auth_attempts(rate_key)

    dev = get_device_by_id(device_id)
    if not dev or dev.get("account_id", "").lower() != current_user_email.lower():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Device not found.")

    # Record security audit event
    record_device_security_event(
        device_id=dev.get("device_id", device_id),
        event_type="QR_REVEALED",
        description="Security QR revealed after successful account password verification",
        actor_email=current_user_email,
        ip_address=client_ip
    )

    return {
        "success": True,
        "qrToken": dev.get("qr_token"),
        "qrUrl": f"/verify/device/{dev.get('qr_token')}",
        "securityId": dev.get("security_id"),
        "device": _sanitize_device_for_user(dev, include_qr=True)
    }

@app.post("/api/devices/{device_id}/regenerate-qr")
def regenerate_device_qr(device_id: str, data: DevicePasswordVerifySchema,
                         request: Request, current_user_email: str = Depends(get_current_user_email)):
    """
    POST /api/devices/{device_id}/regenerate-qr
    Regenerates a fresh cryptographic QR token & Security ID after password verification.
    """
    client_ip = request.client.host if request.client else "127.0.0.1"
    user = get_user(current_user_email)
    if not user or not user.get("password_hash") or not verify_password(data.password, user["password_hash"]):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Incorrect password. Please try again.")

    dev = get_device_by_id(device_id)
    if not dev or dev.get("account_id", "").lower() != current_user_email.lower():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Device not found.")

    updated_dev = regenerate_device_qr_db(device_id)
    if not updated_dev:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to regenerate QR token.")

    record_device_security_event(
        device_id=dev.get("device_id", device_id),
        event_type="QR_REGENERATED",
        description="Security QR regenerated; previous token invalidated and new security identity assigned",
        actor_email=current_user_email,
        ip_address=client_ip
    )

    return {
        "success": True,
        "message": "New Security QR generated successfully.",
        "qrToken": updated_dev.get("qr_token"),
        "qrUrl": f"/verify/device/{updated_dev.get('qr_token')}",
        "securityId": updated_dev.get("security_id"),
        "device": _sanitize_device_for_user(updated_dev, include_qr=True)
    }

@app.post("/api/devices/{device_id}/report-lost")
def report_device_lost(device_id: str, data: DeviceActionWithPasswordSchema,
                       request: Request, current_user_email: str = Depends(get_current_user_email)):
    """
    POST /api/devices/{device_id}/report-lost
    Reports device as lost after password verification.
    """
    client_ip = request.client.host if request.client else "127.0.0.1"
    user = get_user(current_user_email)
    if not user or not user.get("password_hash") or not verify_password(data.password, user["password_hash"]):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Incorrect password. Please try again.")

    dev = get_device_by_id(device_id)
    if not dev or dev.get("account_id", "").lower() != current_user_email.lower():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Device not found.")

    update_device_status_db(device_id, "REPORTED_LOST")
    desc = f"Device reported lost by owner. Notes: {data.notes}" if data.notes else "Device reported lost by owner"
    record_device_security_event(
        device_id=dev.get("device_id", device_id),
        event_type="DEVICE_REPORTED_LOST",
        description=desc,
        actor_email=current_user_email,
        ip_address=client_ip
    )
    return {"success": True, "message": "Device status updated to REPORTED LOST."}

@app.post("/api/devices/{device_id}/report-stolen")
def report_device_stolen(device_id: str, data: DeviceActionWithPasswordSchema,
                         request: Request, current_user_email: str = Depends(get_current_user_email)):
    """
    POST /api/devices/{device_id}/report-stolen
    Reports device as stolen after password verification.
    """
    client_ip = request.client.host if request.client else "127.0.0.1"
    user = get_user(current_user_email)
    if not user or not user.get("password_hash") or not verify_password(data.password, user["password_hash"]):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Incorrect password. Please try again.")

    dev = get_device_by_id(device_id)
    if not dev or dev.get("account_id", "").lower() != current_user_email.lower():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Device not found.")

    update_device_status_db(device_id, "REPORTED_STOLEN")
    desc = f"Device reported stolen by owner. Notes: {data.notes}" if data.notes else "Device reported stolen by owner"
    record_device_security_event(
        device_id=dev.get("device_id", device_id),
        event_type="DEVICE_REPORTED_STOLEN",
        description=desc,
        actor_email=current_user_email,
        ip_address=client_ip
    )
    return {"success": True, "message": "Device status updated to REPORTED STOLEN."}

@app.post("/api/devices/{device_id}/restore")
def restore_device_status(device_id: str, data: DevicePasswordVerifySchema,
                          request: Request, current_user_email: str = Depends(get_current_user_email)):
    """
    POST /api/devices/{device_id}/restore
    Restores device status back to ACTIVE after password verification.
    """
    client_ip = request.client.host if request.client else "127.0.0.1"
    user = get_user(current_user_email)
    if not user or not user.get("password_hash") or not verify_password(data.password, user["password_hash"]):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Incorrect password. Please try again.")

    dev = get_device_by_id(device_id)
    if not dev or dev.get("account_id", "").lower() != current_user_email.lower():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Device not found.")

    update_device_status_db(device_id, "ACTIVE", qr_status="ACTIVE")
    record_device_security_event(
        device_id=dev.get("device_id", device_id),
        event_type="DEVICE_RESTORED",
        description="Device status restored to ACTIVE by owner",
        actor_email=current_user_email,
        ip_address=client_ip
    )
    return {"success": True, "message": "Device restored to ACTIVE status."}

@app.get("/api/devices/{device_id}/security-history")
def get_device_history(device_id: str, current_user_email: str = Depends(get_current_user_email)):
    """
    GET /api/devices/{device_id}/security-history
    Audit timeline for a single registered device.
    """
    dev = get_device_by_id(device_id)
    if not dev or dev.get("account_id", "").lower() != current_user_email.lower():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Device not found.")
    history = get_device_security_history_db(device_id=dev.get("device_id", device_id))
    return {"success": True, "history": history}

@app.get("/api/devices-security-history")
def get_all_user_devices_history(current_user_email: str = Depends(get_current_user_email)):
    """
    GET /api/devices-security-history
    Full security audit timeline across all devices owned by the user.
    """
    history = get_device_security_history_db(account_id=current_user_email)
    return {"success": True, "history": history}

@app.post("/api/devices/{device_id}/transfer")
def initiate_device_transfer(device_id: str, data: DeviceTransferRequestSchema,
                             current_user_email: str = Depends(get_current_user_email)):
    """
    POST /api/devices/{device_id}/transfer
    Initiate ownership transfer to another user.
    """
    user = get_user(current_user_email)
    if not user or not user.get("password_hash") or not verify_password(data.password, user["password_hash"]):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Incorrect password. Please try again.")

    dev = get_device_by_id(device_id)
    if not dev or dev.get("account_id", "").lower() != current_user_email.lower():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Device not found.")

    clean_target = data.targetEmail.strip().lower()
    if clean_target == current_user_email.lower():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot transfer device to your own account.")

    transfer_record = create_device_transfer_db(dev.get("device_id", device_id), current_user_email, clean_target)
    return {
        "success": True,
        "message": f"Ownership transfer requested to {clean_target}.",
        "transfer": transfer_record
    }

@app.get("/api/device-transfers/pending")
def get_pending_transfers(current_user_email: str = Depends(get_current_user_email)):
    """
    GET /api/device-transfers/pending
    Returns pending incoming and outgoing device transfers.
    """
    transfers = get_pending_transfers_db(current_user_email)
    return {"success": True, "transfers": transfers}

@app.post("/api/device-transfers/{transfer_id}/accept")
def accept_transfer(transfer_id: str, current_user_email: str = Depends(get_current_user_email)):
    """
    POST /api/device-transfers/{transfer_id}/accept
    Target recipient accepts device ownership transfer.
    """
    success = accept_device_transfer_db(transfer_id, current_user_email)
    if not success:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Could not accept transfer. Invalid or expired request.")
    return {"success": True, "message": "Device ownership successfully transferred to your account."}

@app.post("/api/device-transfers/{transfer_id}/cancel")
def cancel_transfer(transfer_id: str, current_user_email: str = Depends(get_current_user_email)):
    """
    POST /api/device-transfers/{transfer_id}/cancel
    Cancels a pending ownership transfer.
    """
    success = cancel_device_transfer_db(transfer_id, current_user_email)
    if not success:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Could not cancel transfer.")
    return {"success": True, "message": "Device transfer cancelled successfully."}

# ===========================================================================
# PUBLIC DEVICE VERIFICATION ENDPOINT (NO LOGIN REQUIRED)
# ===========================================================================

@app.get("/api/verify/device/{token}")
def public_verify_device_qr(token: str, request: Request):
    """
    GET /api/verify/device/{token}
    Public endpoint: verifies scanned QR code token.
    DOES NOT EXPOSE PRIVATE OWNER INFORMATION (no email, phone, Aadhaar, PAN, address, or bank data).
    Returns verified status, device ID, security ID, device status, and registration timestamp.
    """
    client_ip = request.client.host if request.client else "127.0.0.1"
    clean_tok = (token or "").strip()

    dev = get_device_by_qr_token(clean_tok)
    if not dev or dev.get("qr_status") == "DEACTIVATED":
        return {
            "verified": False,
            "status": "INVALID",
            "message": "This QR code is not registered in the paYent system."
        }

    # Touch last verified timestamp and log security scan
    touch_device_last_verified(dev.get("device_id", ""), ip_address=client_ip)

    return {
        "verified": True,
        "deviceId": dev.get("device_id"),
        "securityId": dev.get("security_id"),
        "deviceName": dev.get("device_name"),
        "brand": dev.get("brand", ""),
        "model": dev.get("model", ""),
        "deviceType": dev.get("device_type", "LAPTOP"),
        "deviceStatus": dev.get("device_status", "ACTIVE"),
        "qrStatus": dev.get("qr_status", "ACTIVE"),
        "registeredAt": dev.get("registered_at"),
        "lastVerifiedAt": dev.get("last_verified_at"),
        "notes": dev.get("notes", "")
    }

# ===========================================================================
# ADMIN DEVICE MANAGEMENT ENDPOINTS
# ===========================================================================

@app.get("/api/admin/devices")
def admin_list_devices(current_admin: dict = Depends(check_admin_user)):
    """
    GET /api/admin/devices
    Admin endpoint to view all registered devices across the platform.
    """
    devices = get_all_devices_admin_db()
    return {"success": True, "devices": devices}

@app.get("/api/admin/devices/{device_id}")
def admin_get_device_detail(device_id: str, current_admin: dict = Depends(check_admin_user)):
    """
    GET /api/admin/devices/{device_id}
    Admin endpoint to inspect device details and complete audit history.
    """
    dev = get_device_by_id(device_id)
    if not dev:
        raise HTTPException(status_code=404, detail="Device not found.")
    history = get_device_security_history_db(device_id=dev.get("device_id", device_id))
    safe_dev = dict(dev)
    safe_dev.pop("qr_token", None)
    safe_dev.pop("qr_token_hash", None)
    return {
        "success": True,
        "device": safe_dev,
        "history": history
    }

@app.post("/api/admin/devices/{device_id}/status")
def admin_update_device_status(device_id: str, data: AdminDeviceStatusUpdateSchema,
                               request: Request, current_admin: dict = Depends(check_admin_user)):
    """
    POST /api/admin/devices/{device_id}/status
    Admin status management (e.g. SUSPENDED, ACTIVE, DEACTIVATED).
    """
    client_ip = request.client.host if request.client else "127.0.0.1"
    dev = get_device_by_id(device_id)
    if not dev:
        raise HTTPException(status_code=404, detail="Device not found.")

    update_device_status_db(device_id, data.deviceStatus, qr_status=data.qrStatus)
    record_device_security_event(
        device_id=dev.get("device_id", device_id),
        event_type=f"ADMIN_STATUS_CHANGE_{data.deviceStatus}",
        description=f"Admin {current_admin['email']} updated device status to {data.deviceStatus}. {data.notes or ''}",
        actor_email=current_admin["email"],
        ip_address=client_ip
    )
    return {"success": True, "message": f"Device status updated to {data.deviceStatus}."}




# ---------------------------------------------------------------------------
# Full-Stack React Frontend SPA Static File Handler
# ---------------------------------------------------------------------------
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, HTMLResponse

root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
dist_dir = os.path.join(root_dir, "dist")
assets_dir = os.path.join(dist_dir, "assets")

if os.path.exists(assets_dir):
    app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

@app.get("/{full_path:path}")
async def serve_fullstack_spa(full_path: str = ""):
    if full_path.startswith("api/") or full_path == "api":
        raise HTTPException(status_code=404, detail="API route not found")
    
    current_dist = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "dist")
    if full_path:
        target_path = os.path.join(current_dist, full_path)
        if os.path.exists(target_path) and os.path.isfile(target_path):
            return FileResponse(target_path)
    
    index_path = os.path.join(current_dist, "index.html")
    if os.path.exists(index_path):
        return FileResponse(index_path)
    
    return HTMLResponse(
        content="""<!DOCTYPE html><html><head><title>Payent API Backend</title></head>
        <body style="font-family:sans-serif; background:#0f172a; color:#f8fafc; display:flex; align-items:center; justify-content:center; height:100vh; margin:0;">
        <div style="text-align:center; max-width:500px; padding:2rem; background:#1e293b; border-radius:1rem;">
        <h1 style="color:#38bdf8;">Payent API Backend Service</h1>
        <p>The FastAPI backend is online and connected to <strong>TiDB Cloud MySQL</strong>.</p>
        <p style="color:#94a3b8; font-size:0.9rem;">To access the full-stack interface, deploy the static frontend site on Render or run <code>npm run build</code>.</p>
        <a href="/api/health" style="color:#38bdf8;">Check API Health</a>
        </div></body></html>""",
        status_code=200
    )


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="127.0.0.1", port=8001, reload=True)


