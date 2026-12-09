from functools import lru_cache

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import RedirectResponse
from prometheus_fastapi_instrumentator import Instrumentator
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import engine, get_db
from app.models import Base, Link
from app.schemas import LinkCreate, LinkOut
from app.shortcode import generate_code

settings = get_settings()
Base.metadata.create_all(bind=engine)

app = FastAPI(title="shortlink-service", version=settings.version)

# Exposes Prometheus metrics at /metrics: request rate, latency histogram and
# per-status-code counters, labelled by handler. Scraped by Prometheus and
# graphed in Grafana (see docker-compose.yml and monitoring/).
Instrumentator(
    excluded_handlers=["/metrics"],
    should_group_status_codes=False,
).instrument(app).expose(app, endpoint="/metrics", tags=["ops"])

_MAX_CODE_ATTEMPTS = 5


@lru_cache
def _reserved_codes() -> frozenset[str]:
    """First path segment of every fixed route: healthz, version, metrics, docs, api...

    A short link with one of these codes would be shadowed by that route, so the
    generator skips them. Computed on first use, once every route is registered.
    """
    segments = (getattr(route, "path", "").strip("/").split("/")[0] for route in app.routes)
    return frozenset(s for s in segments if s and not s.startswith("{"))


def _to_out(link: Link) -> LinkOut:
    return LinkOut(
        code=link.code,
        target_url=link.target_url,
        short_url=f"{settings.base_url.rstrip('/')}/{link.code}",
        visits=link.visits,
    )


@app.get("/healthz", tags=["ops"])
def healthz() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/version", tags=["ops"])
def version() -> dict[str, str]:
    return {"version": settings.version}


@app.post("/api/links", response_model=LinkOut, status_code=201, tags=["links"])
def create_link(payload: LinkCreate, db: Session = Depends(get_db)) -> LinkOut:
    for _ in range(_MAX_CODE_ATTEMPTS):
        code = generate_code(settings.code_length)
        if code in _reserved_codes():
            continue
        # Insert and let the unique constraint detect collisions: checking first
        # and inserting later races with a concurrent request that drew the same code.
        link = Link(code=code, target_url=str(payload.target_url))
        db.add(link)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            continue
        db.refresh(link)
        return _to_out(link)
    raise HTTPException(status_code=503, detail="could not allocate a unique code")


@app.get("/api/links/{code}", response_model=LinkOut, tags=["links"])
def get_link(code: str, db: Session = Depends(get_db)) -> LinkOut:
    link = db.scalar(select(Link).where(Link.code == code))
    if link is None:
        raise HTTPException(status_code=404, detail="unknown code")
    return _to_out(link)


@app.api_route("/{code}", methods=["GET", "HEAD"], tags=["links"])
def follow(code: str, request: Request, db: Session = Depends(get_db)) -> RedirectResponse:
    if request.method == "HEAD":
        # Link previews and `curl -I` only inspect the redirect: not a visit.
        target_url = db.scalar(select(Link.target_url).where(Link.code == code))
    else:
        # The increment runs in SQL (visits = visits + 1): a read-modify-write in
        # Python loses counts when several requests follow the same link at once.
        target_url = db.scalar(
            update(Link)
            .where(Link.code == code)
            .values(visits=Link.visits + 1)
            .returning(Link.target_url)
        )
        db.commit()
    if target_url is None:
        raise HTTPException(status_code=404, detail="unknown code")
    return RedirectResponse(url=target_url, status_code=307)
