"""Production FastAPI transport. Run a single worker on the private listener."""
import hashlib
import ipaddress
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool
from starlette.middleware.trustedhost import TrustedHostMiddleware
from . import writegate
from . import settings
from .api import Api, COOKIE, MAX_BODY, ROUTES
from .db import Database, DatabaseError
from .service import Service


PUBLIC_HOST = "olt.quicks.cc"  # publicado pelo Nginx da VPS, que só aceita a Cloudflare
HOSTS = ["localhost", "127.0.0.1", PUBLIC_HOST]  # sem curinga; os dois primeiros são o túnel do PuTTY


def peer(request):
    """Endereço usado no limite de tentativas. Pelo domínio, o visitante informado pela Cloudflare:
    sem isso todos teriam o endereço do Nginx e um estranho esgotaria o limite de todo mundo."""
    direct = request.client.host if request.client else "local"
    if request.headers.get("host", "").split(":")[0].lower() != PUBLIC_HOST:
        return direct
    try:
        return str(ipaddress.ip_address(request.headers.get("cf-connecting-ip", "")))
    except ValueError:
        return direct


def application(service):
    @asynccontextmanager
    async def lifespan(app):
        service.initialize()
        service.provisioning.recover()
        service.replacement.recover()
        if not service.simulated:
            service.scheduler.start()
        yield
        service.scheduler.stop.set()

    app = FastAPI(title="PREMIUM OLT MANAGER", version="0.1.0", lifespan=lifespan,
                  docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=HOSTS)
    api = Api(service)
    # Muda quando o frontend é publicado: abas abertas descobrem que ficaram para trás.
    build = hashlib.sha256(b"".join(p.read_bytes() for p in sorted((settings.ROOT / "frontend").glob("*.*")))
                           ).hexdigest()[:16]

    @app.middleware("http")
    async def protection(request, call_next):
        response = await call_next(request)
        response.headers.update({
            "X-Panel-Build": build,
            "Content-Security-Policy": "default-src 'self'; style-src 'self'; "
                                       "object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
            "Cache-Control": "no-store",
            "X-Frame-Options": "DENY",
            "Referrer-Policy": "no-referrer",
            "X-Content-Type-Options": "nosniff",
            "Permissions-Policy": "camera=(), microphone=(), geolocation=()"
        })
        return response

    @app.get("/health")
    def health():
        try:
            with service.db.transaction() as tx:
                tx.one("SELECT COUNT(*) FROM schema_changes")
            return {"ready": True, "read_only": not writegate.is_open()}
        except DatabaseError:
            return JSONResponse({"ready": False}, status_code=503)

    async def endpoint(request: Request):
        body = bytearray()
        async for chunk in request.stream():
            if len(body) + len(chunk) > MAX_BODY:
                return JSONResponse({"detail": "Corpo muito grande."}, status_code=413)
            body.extend(chunk)
        result = await run_in_threadpool(api.handle, request.method, request.url.path.removeprefix("/api/"),
                                         request.headers, peer(request),
                                         dict(request.query_params), body)
        response = JSONResponse(result.data, status_code=result.status)
        if result.cookie is not None:
            response.set_cookie(COOKIE, result.cookie, secure=True, httponly=True, samesite="strict",
                                max_age=28800 if result.cookie else 0, path="/")
        return response

    for (method, route), title in ROUTES.items():
        app.add_api_route("/api/" + route, endpoint, methods=[method], summary=title,
                          operation_id=method.lower() + "_" + route)
    app.mount("/", StaticFiles(directory=settings.ROOT / "frontend", html=True))
    return app


def create_app():
    service = Service(Database(settings.database_url()))
    service.startup()
    return application(service)
