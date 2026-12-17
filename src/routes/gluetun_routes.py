import asyncio
import json
import logging
from pathlib import Path
from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, Header, Request
from fastapi import Query as FastAPIQuery
from fastapi.responses import HTMLResponse

from ..util.httpx_helper import handle_httpx_response
from ..util.templating import templates

logger = logging.getLogger("GLUETUN_ROUTES")

GLUETUN_SERVERS_DIR = Path("/app/gluetun_config/servers")


async def _no_op() -> None:
    return None


def get_gluetun_client(request: Request) -> httpx.AsyncClient:
    return request.app.state.httpx_async_client


GluetunClientDep = Annotated[httpx.AsyncClient, Depends(get_gluetun_client)]
gluetun_router = APIRouter(prefix="/gluetun", tags=["gluetun"])


@gluetun_router.get("/widget", response_class=HTMLResponse)
async def get_widget(
    request: Request,
    client: GluetunClientDep,
    title: Annotated[str, FastAPIQuery()] = "Gluetun",
    enable_control_button: Annotated[
        bool, FastAPIQuery(alias="enable-control-button")
    ] = False,
    enable_country_selection: Annotated[
        bool, FastAPIQuery(alias="enable-country-selection")
    ] = False,
    x_gluetun_url: Annotated[str | None, Header()] = None,
    x_gluetun_browser_url: Annotated[str | None, Header()] = None,
    x_gluetun_api_key: Annotated[str | None, Header()] = None,
):
    if not (x_gluetun_url and x_gluetun_api_key):
        return templates.TemplateResponse(
            request=request,
            name="gluetun/widget.html",
            context={
                "errors": ["Gluetun configuration not provided"],
                "gluetunInfo": None,
                "enableControlButton": False,
                "enableCountrySelection": False,
            },
            headers={
                "Widget-Title": title,
                "Widget-Content-Type": "html",
            },
        )

    base_url = x_gluetun_url.rstrip("/")
    headers = {"X-Api-Key": x_gluetun_api_key}

    status_res, ip_res, settings_res = await asyncio.gather(
        client.get(f"{base_url}/v1/vpn/status", headers=headers),
        client.get(f"{base_url}/v1/publicip/ip", headers=headers),
        client.get(f"{base_url}/v1/vpn/settings", headers=headers)
        if enable_country_selection
        else _no_op(),
        return_exceptions=True,
    )

    errors: list[str] = []
    gluetun_info: dict = {}

    status_data, err = handle_httpx_response("Gluetun Status", status_res)
    if err:
        errors.append(err)
        return templates.TemplateResponse(
            request=request,
            name="gluetun/widget.html",
            context={
                "errors": errors,
                "gluetunInfo": None,
                "enableControlButton": False,
                "enableCountrySelection": False,
            },
            headers={
                "Widget-Title": title,
                "Widget-Content-Type": "html",
            },
        )
    elif status_data:
        gluetun_info["isRunning"] = status_data.get("status") == "running"

        ip_data, err = handle_httpx_response("Gluetun IP", ip_res)
        if err:
            errors.append(err)
        elif ip_data:
            gluetun_info["ipInfo"] = {
                "ip": ip_data.get("public_ip") or "",
                "city": ip_data.get("city") or None,
                "country": ip_data.get("country") or None,
            }

        settings_data, err = handle_httpx_response("Gluetun Settings", settings_res)
        if err:
            errors.append(err)
        elif settings_data:
            provider = settings_data.get("provider", {})
            selection = provider.get("server_selection", {})
            gluetun_info["settings"] = {
                "type": settings_data.get("type"),
                "provider": provider.get("name"),
                "countries": selection.get("countries") or [],
            }

        unique_countries: list[str] = []
        provider_key = gluetun_info.get("settings", {}).get("provider")
        target_type = gluetun_info.get("settings", {}).get("type")

        if enable_country_selection:
            if x_gluetun_browser_url:
                if provider_key:
                    servers_dir = GLUETUN_SERVERS_DIR.resolve()
                    file_path = (servers_dir / f"{provider_key}.json").resolve()
                    if file_path.parent != servers_dir or not file_path.is_file():
                        errors.append(
                            f"Server list for provider '{provider_key}' not found"
                        )
                        enable_country_selection = False
                    else:
                        try:
                            with file_path.open("r", encoding="utf-8") as f:
                                data = json.load(f)
                            unique_countries = sorted(
                                {
                                    s["country"]
                                    for s in data.get("servers", [])
                                    if s.get("vpn") == target_type and s.get("country")
                                }
                            )
                        except (json.JSONDecodeError, OSError) as exc:
                            errors.append(f"Failed to read '{file_path.name}': {exc}")
                            enable_country_selection = False
                else:
                    errors.append("Error getting provider key from Gluetun settings.")
                    enable_country_selection = False
            else:
                if not x_gluetun_browser_url:
                    errors.append("Browser URL required for Country Selection")
                enable_country_selection = False

        if gluetun_info:
            selected_countries = gluetun_info.get("settings", {}).get("countries", [])

            country_lookup = {c.casefold(): c for c in unique_countries}

            gluetun_info.setdefault("ipInfo", {"ip": "", "city": None, "country": None})
            gluetun_info["serverCountries"] = unique_countries
            gluetun_info["selectedCountries"] = [
                country_lookup.get(c.casefold())
                for c in selected_countries
                if country_lookup.get(c.casefold())
            ]
            gluetun_info["browserUrl"] = (x_gluetun_browser_url or "").rstrip("/")

        if enable_control_button and not x_gluetun_browser_url:
            errors.append("Browser URL required for Control Button")
            enable_control_button = False

    return templates.TemplateResponse(
        request=request,
        name="gluetun/widget.html",
        context={
            "errors": errors,
            "gluetunInfo": gluetun_info or None,
            "enableControlButton": enable_control_button,
            "enableCountrySelection": enable_country_selection,
        },
        headers={
            "Widget-Title": title,
            "Widget-Content-Type": "html",
        },
    )
