import asyncio
import logging
from datetime import UTC, datetime, timedelta
from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, Header, Request
from fastapi import Query as FastAPIQuery
from fastapi.responses import HTMLResponse

from ..util.httpx_helper import handle_httpx_response
from ..util.templating import templates

logger = logging.getLogger("MEDIARR_ROUTES")

RADARR_RELEASE_TYPES = (
    ("inCinemas", "Cinemas"),
    ("digitalRelease", "Digital"),
    ("physicalRelease", "Physical"),
)


async def _noop() -> None:
    return None


def get_mediarr_client(request: Request) -> httpx.AsyncClient:
    return request.app.state.httpx_async_client


MediarrClientDep = Annotated[httpx.AsyncClient, Depends(get_mediarr_client)]

mediarr_router = APIRouter(prefix="/mediarr", tags=["mediarr"])


@mediarr_router.get("/upcoming", response_class=HTMLResponse)
async def get_upcoming(
    request: Request,
    client: MediarrClientDep,
    title: Annotated[str, FastAPIQuery()] = "Upcoming Releases",
    days: Annotated[
        int, FastAPIQuery(ge=1, le=365, description="Number of future days")
    ] = 30,
    height: Annotated[
        int, FastAPIQuery(ge=15, description="Widget height in rem")
    ] = 45,
    sonarr_include_unmonitored: Annotated[
        bool, FastAPIQuery(alias="sonarr-include-unmonitored")
    ] = False,
    radarr_include_unmonitored: Annotated[
        bool, FastAPIQuery(alias="radarr-include-unmonitored")
    ] = False,
    x_sonarr_url: Annotated[str | None, Header()] = None,
    x_sonarr_api_key: Annotated[str | None, Header()] = None,
    x_radarr_url: Annotated[str | None, Header()] = None,
    x_radarr_api_key: Annotated[str | None, Header()] = None,
):
    if not (x_sonarr_url and x_sonarr_api_key) and not (
        x_radarr_url and x_radarr_api_key
    ):
        return templates.TemplateResponse(
            request=request,
            name="mediarr/upcoming.html",
            context={
                "errors": ["No Sonarr or Radarr configuration provided"],
                "items": [],
                "days": days,
            },
            headers={
                "Widget-Title": title,
                "Widget-Content-Type": "html",
            },
        )

    start_dt = datetime.now(UTC)
    end_dt = start_dt + timedelta(days=days)
    start = start_dt.strftime("%Y-%m-%d")
    end = end_dt.strftime("%Y-%m-%d")

    sonarr_res, radarr_res = await asyncio.gather(
        client.get(
            f"{x_sonarr_url.rstrip('/')}/api/v3/calendar",
            params={
                "start": start,
                "end": end,
                "unmonitored": f"{sonarr_include_unmonitored}",
                "includeSeries": "true",
            },
            headers={"X-Api-Key": x_sonarr_api_key},
        )
        if x_sonarr_url and x_sonarr_api_key
        else _noop(),
        client.get(
            f"{x_radarr_url.rstrip('/')}/api/v3/calendar",
            params={
                "start": start,
                "end": end,
                "unmonitored": f"{radarr_include_unmonitored}",
            },
            headers={"X-Api-Key": x_radarr_api_key},
        )
        if x_radarr_url and x_radarr_api_key
        else _noop(),
        return_exceptions=True,
    )

    errors: list[str] = []
    items: list[dict] = []

    sonarr_data, err = handle_httpx_response("Sonarr", sonarr_res)
    if err:
        errors.append(err)
    elif sonarr_data:
        for ep in sonarr_data:
            dt_str = ep.get("airDateUtc")
            if not dt_str:
                continue
            poster = next(
                (
                    img["remoteUrl"]
                    for img in ep.get("series", {}).get("images", [])
                    if img.get("coverType") == "poster"
                ),
                None,
            )
            items.append(
                {
                    "source": "sonarr",
                    "ts": int(datetime.fromisoformat(dt_str).timestamp()),
                    "title": ep["series"]["title"],
                    "overview": ep.get("overview") or "No Overview Available",
                    "genres": ep.get("series", {}).get("genres") or [],
                    "subs": [
                        f"S{ep['seasonNumber']:02d}E{ep['episodeNumber']:02d}",
                        ep["title"],
                    ],
                    "poster": poster,
                }
            )

    radarr_data, err = handle_httpx_response("Radarr", radarr_res)
    if err:
        errors.append(err)
    elif radarr_data:
        for m in radarr_data:
            for field, label in RADARR_RELEASE_TYPES:
                dt_str = m.get(field)
                if not dt_str:
                    continue
                dt = datetime.fromisoformat(dt_str)
                if start_dt <= dt <= end_dt:
                    poster = next(
                        (
                            img["remoteUrl"]
                            for img in m.get("images", [])
                            if img.get("coverType") == "poster"
                        ),
                        None,
                    )
                    items.append(
                        {
                            "source": "radarr",
                            "ts": int(dt.timestamp()),
                            "title": m["title"],
                            "overview": m.get("overview") or "No Overview Available",
                            "genres": m.get("genres") or [],
                            "subs": [
                                str(m["year"]),
                                "Movie",
                                label,
                            ],
                            "poster": poster,
                        }
                    )

    items.sort(key=lambda x: x["ts"])

    return templates.TemplateResponse(
        request=request,
        name="mediarr/upcoming.html",
        context={
            "errors": errors,
            "items": items,
            "days": days,
            "widget_height": height,
        },
        headers={
            "Widget-Title": title,
            "Widget-Content-Type": "html",
        },
    )
