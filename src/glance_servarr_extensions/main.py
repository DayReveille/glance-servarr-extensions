from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI

from .routes import gluetun_routes, media_server_routes, mediarr_routes


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with (
        httpx.AsyncClient(
            timeout=10.0,
        ) as httpx_async_client,
    ):
        app.state.httpx_async_client = httpx_async_client
        yield


app = FastAPI(title="Glance Servarr Extensions API", lifespan=lifespan)

app.include_router(mediarr_routes.mediarr_router, prefix="/api")
app.include_router(gluetun_routes.gluetun_router, prefix="/api")
app.include_router(media_server_routes.media_server_router, prefix="/api")
