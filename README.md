# Glance Servarr Extensions

Lightweight, self-hosted [Glance](https://github.com/glanceapp/glance) dashboard extensions for Servarr applications such as Sonarr, Radarr and Gluetun.

## Available Widgets

| Widget | Endpoint | Features |
| :--- | :--- | :--- |
| **Mediarr Upcoming** | `GET /api/mediarr/upcoming` | Combined, chronologically sorted Sonarr (including unmonitored) & Radarr calendar, poster thumbnails, hover popovers with overview/genres/local time, and color-coded rows. |
| **Gluetun VPN** | `GET /api/gluetun/widget` | Live VPN status & public IP/location with auto-polling, optional in-place Start/Stop button, and optional multi-select country switcher. |

---

## Quick Start (Docker Compose)

Add the service to your `docker-compose.yml` on the same Docker network as Glance, Sonarr, Radarr, and Gluetun:

```yaml
services:
  glance-extensions:
    build: https://github.com/DayReveille/glance-servarr-extensions.git
    # Or build locally:
    # build: ./glance-servarr-extensions
    container_name: glance-extensions
    restart: unless-stopped
    volumes:
      # Required only if using Gluetun's country selection dropdown
      - ./configs/gluetun/servers:/app/gluetun_config/servers:ro
```

> **Note:** No host ports or reverse-proxy labels are needed for `glance-extensions` itself—Glance fetches the rendered HTML server-side over Docker's internal network.

---

## Widget Configuration (`glance.yml`)

### 1. Mediarr Upcoming Releases (Sonarr + Radarr)

```yaml
- type: extension
  url: http://glance-extensions:8000/api/mediarr/upcoming
  allow-potentially-dangerous-html: true
  cache: 30m
  headers:
    X-Sonarr-Url: ${SONARR_URL}
    X-Sonarr-Api-Key: ${SONARR_API_KEY}
    X-Radarr-Url: ${RADARR_URL}
    X-Radarr-Api-Key: ${RADARR_API_KEY}
  parameters:
    title: Upcoming Releases
    days: 30
    height: 45
```

#### Headers

At least one service (Sonarr or Radarr) must be configured:

| Header | Required | Description |
| :--- | :--- | :--- |
| `X-Sonarr-Url` | Optional | Internal URL for Sonarr (e.g. `http://sonarr:8989`). |
| `X-Sonarr-Api-Key` | Optional | Sonarr API key. |
| `X-Radarr-Url` | Optional | Internal URL for Radarr (e.g. `http://radarr:7878`). |
| `X-Radarr-Api-Key` | Optional | Radarr API key. |

#### Query Parameters

| Parameter | Default | Description |
| :--- | :--- | :--- |
| `title` | `Upcoming Releases` | Widget title sent via the `Widget-Title` header. |
| `days` | `30` | Number of future days to fetch (`1`–`365`). |
| `height` | `45` | Max scrollable height of the widget in `rem` (min `15`). |
| `sonarr-include-unmonitored` | `false` | Include unmonitored media for Sonarr. |
| `radarr-include-unmonitored` | `false` | Include unmonitored media for Radarr. |

---

### 2. Gluetun VPN

```yaml
- type: extension
  url: http://glance-extensions:8000/api/gluetun/widget
  allow-potentially-dangerous-html: true
  cache: 5s
  headers:
    X-Gluetun-Url: http://gluetun:8000
    X-Gluetun-Api-Key: ${GLUETUN_API_KEY}
    X-Gluetun-Browser-Url: /gluetun-api
  parameters:
    title: Gluetun
    enable-control-button: true
    enable-country-selection: true
```

#### Headers

| Header | Required | Description |
| :--- | :--- | :--- |
| `X-Gluetun-Url` | Yes | Internal URL for Gluetun's Control Server (e.g. `http://gluetun:8000`). |
| `X-Gluetun-Api-Key` | Yes | Gluetun Control Server API key. |
| `X-Gluetun-Browser-Url` | Conditional | Browser-reachable base URL (e.g. `/gluetun-api`). Required if `enableControlButton` or `enableCountrySelection` is `true`. |

#### Query Parameters

| Parameter | Default | Description |
| :--- | :--- | :--- |
| `title` | `Gluetun` | Widget title sent via the `Widget-Title` header. |
| `enable-control-button` | `false` | Show the Start/Stop VPN toggle button. |
| `enable-country-selection` | `false` | Show the collapsible multi-select country dropdown. Requires mounting Gluetun's servers directory to `/app/gluetun_config/servers`. |

#### Same-Origin Reverse Proxy for Gluetun (Traefik Example)

Because the Start/Stop and Country Apply buttons send `PUT` requests directly from your browser, proxying Gluetun under Glance's domain avoids CORS issues and keeps your Gluetun API key out of the browser HTML.

Add these labels to your `gluetun` service in `docker-compose.yml` (adjust `home.arpa` to your Glance domain):

```yaml
labels:
  - "traefik.http.routers.gluetun-api.rule=Host(`home.arpa`) && PathPrefix(`/gluetun-api`)"
  - "traefik.http.routers.gluetun-api.entrypoints=websecure"
  - "traefik.http.routers.gluetun-api.service=gluetun"
  - "traefik.http.routers.gluetun-api.middlewares=gluetun-strip@docker,gluetun-auth@docker"
  - "traefik.http.middlewares.gluetun-strip.stripprefix.prefixes=/gluetun-api"
  - "traefik.http.middlewares.gluetun-auth.headers.customrequestheaders.X-API-Key=${GLUETUN_API_KEY}"
```

Make sure your Gluetun Control Server auth role permits:

* `GET /v1/vpn/status`
* `PUT /v1/vpn/status`
* `GET /v1/publicip/ip`
* `GET /v1/vpn/settings` *(if using country selection)*
* `PUT /v1/vpn/settings` *(if using country selection)*

---

## Local Development

This project uses [uv](https://docs.astral.sh/uv/) for dependency management.

```bash
# Install dependencies
uv sync

# Run the FastAPI server with auto-reload
uv run uvicorn src.main:app --reload --host 0.0.0.0 --port 8000
```

> **Tip:** Set `cache: 1s` on your extension widgets in `glance.yml` while developing so changes appear immediately on refresh.