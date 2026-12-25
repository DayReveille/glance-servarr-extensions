import logging
from typing import Annotated

from fastapi import APIRouter, Header, HTTPException, Request, status
from fastapi import Query as FastAPIQuery
from fastapi.responses import HTMLResponse
from plexapi.exceptions import PlexApiException
from plexapi.library import MovieSection, ShowSection
from plexapi.server import PlexServer
from requests.exceptions import RequestException

from ..util.formatting import format_bytes
from ..util.templating import templates

logger = logging.getLogger("MEDIA_SERVER_ROUTES")

media_server_router = APIRouter(prefix="/media-server", tags=["media-server"])


def _media_size(item) -> int:
    return sum(part.size or 0 for media in item.media for part in media.parts)


@media_server_router.get("/freeable-space")
def get_freeable_space(
    x_plex_url: Annotated[str, Header()],
    x_plex_token: Annotated[str, Header()],
):
    try:
        plex = PlexServer(x_plex_url, x_plex_token, timeout=10)
        total_space = 0
        media_items: dict[int, dict] = {}

        for section in plex.library.sections():
            if isinstance(section, MovieSection):
                for movie in section.search(unwatched=False):
                    size = _media_size(movie)
                    total_space += size
                    media_items[movie.ratingKey] = {
                        "title": movie.title,
                        "size": size,
                        "type": "movie",
                    }
            elif isinstance(section, ShowSection):
                for episode in section.searchEpisodes(unwatched=False):
                    size = _media_size(episode)
                    total_space += size

                    show = media_items.setdefault(
                        episode.grandparentRatingKey,
                        {
                            "title": episode.grandparentTitle,
                            "type": "show",
                            "size": 0,
                            "seasons": {},
                        },
                    )
                    show["size"] += size

                    season = show["seasons"].setdefault(
                        episode.parentRatingKey,
                        {
                            "title": episode.parentTitle,
                            "size": 0,
                            "episodes": [],
                        },
                    )
                    season["size"] += size
                    season["episodes"].append(
                        {"title": episode.title, "size": format_bytes(size)}
                    )
    except (PlexApiException, RequestException) as exc:
        logger.exception("Error querying Plex library")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Error querying Plex library: {exc}",
        ) from exc

    for item in media_items.values():
        item["size"] = format_bytes(item["size"])
        for season in item.get("seasons", {}).values():
            season["size"] = format_bytes(season["size"])

    return {
        "totalSpace": format_bytes(total_space),
        "mediaItems": media_items,
    }


@media_server_router.get("/recently-added", response_class=HTMLResponse)
def get_recently_added(
    request: Request,
    x_plex_url: Annotated[str | None, Header()] = None,
    x_plex_token: Annotated[str | None, Header()] = None,
    num_items: Annotated[
        int, FastAPIQuery(ge=1, le=365, description="Number of latest items")
    ] = 20,
):
    errors = []
    if not x_plex_url:
        errors.append("Plex URL not provided")
    if not x_plex_token:
        errors.append("Plex Token not provided")
    if len(errors) > 0:
        return templates.TemplateResponse(
            request=request,
            name="mediaserver/recently-added.html",
            context={"errors": errors},
            headers={
                "Widget-Title": "Recently Added to Media Server",
                "Widget-Content-Type": "html",
            },
        )
    try:
        plex = PlexServer(x_plex_url, x_plex_token, timeout=10)
        media_items = []
        for section in plex.library.sections():
            if isinstance(section, ShowSection):
                for episode in section.searchEpisodes(
                    sort="addedAt:desc", maxresults=num_items
                ):
                    media_items.append(
                        {
                            "type": "episode",
                            "heading": episode.grandparentTitle,
                            "subHeadings": [
                                f"S{episode.parentIndex:02d}E{episode.index:02d}",
                                episode.title,
                            ],
                            "addedAt": episode.addedAt,
                        }
                    )
            elif isinstance(section, MovieSection):
                for movie in section.search(sort="addedAt:desc", maxresults=num_items):
                    media_items.append(
                        {
                            "type": "movie",
                            "heading": movie.title,
                            "subHeadings": [movie.tagline],
                            "addedAt": movie.addedAt,
                        }
                    )
        media_items.sort(key=lambda item: item["addedAt"], reverse=True)

    except (PlexApiException, RequestException) as exc:
        logger.exception("Error querying Plex library")
        errors.append(f"Error querying Plex library: {exc}")

    return templates.TemplateResponse(
        request=request,
        name="mediaserver/recently-added.html",
        context={
            "errors": errors,
            "items": media_items[:20] if media_items and len(media_items) > 0 else None,
        },
        headers={
            "Widget-Title": "Recently Added to Media Server",
            "Widget-Content-Type": "html",
        },
    )
