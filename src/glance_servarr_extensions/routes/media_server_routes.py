import logging
from typing import Annotated

from fastapi import APIRouter, Header, HTTPException, status
from plexapi.exceptions import PlexApiException
from plexapi.library import MovieSection, ShowSection
from plexapi.server import PlexServer
from requests.exceptions import RequestException

from ..util.formatting import format_bytes

logger = logging.getLogger("MEDIA_SERVER_ROUTES")

media_server_router = APIRouter(prefix="/plex", tags=["media-server"])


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
                    season["episodes"].append({"title": episode.title, "size": size})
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
            for ep in season["episodes"]:
                ep["size"] = format_bytes(ep["size"])

    return {
        "totalSpace": format_bytes(total_space),
        "mediaItems": media_items,
    }
