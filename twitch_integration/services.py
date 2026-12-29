import logging
import threading
import time
from typing import Any

import requests
from django.conf import settings

from core.exceptions import (
    TwitchConfigurationError,
    TwitchNotFoundError,
    TwitchUpstreamError,
)

logger = logging.getLogger(__name__)

TWITCH_OAUTH_URL = "https://id.twitch.tv/oauth2/token"
TWITCH_HELIX_BASE_URL = "https://api.twitch.tv/helix"
TOKEN_REFRESH_MARGIN_SECONDS = 60

MOCK_STREAMERS: dict[str, dict[str, Any]] = {
    "ibai": {
        "twitch_id": "83232866",
        "login": "ibai",
        "display_name": "ibai",
        "description": "Streamer español de entretenimiento, deportes electrónicos y eventos.",
        "broadcaster_type": "partner",
        "profile_image_url": "https://static-cdn.jtvnw.net/jtv_user_pictures/ibai-profile.png",
        "url": "https://www.twitch.tv/ibai",
        "is_live": True,
        "game_name": "Just Chatting",
        "title": "Charlando con la comunidad y preparando La Velada",
        "viewer_count": 48200,
    },
    "auronplay": {
        "twitch_id": "459331509",
        "login": "auronplay",
        "display_name": "auronplay",
        "description": "Directos diarios de gaming, rol y entretenimiento.",
        "broadcaster_type": "partner",
        "profile_image_url": "https://static-cdn.jtvnw.net/jtv_user_pictures/auronplay-profile.png",
        "url": "https://www.twitch.tv/auronplay",
        "is_live": False,
        "game_name": "Minecraft",
        "title": "Aventura en Minecraft con amigos",
        "viewer_count": 0,
    },
    "rubius": {
        "twitch_id": "39276140",
        "login": "rubius",
        "display_name": "Rubius",
        "description": "Canal oficial de Rubius en Twitch.",
        "broadcaster_type": "partner",
        "profile_image_url": "https://static-cdn.jtvnw.net/jtv_user_pictures/rubius-profile.png",
        "url": "https://www.twitch.tv/rubius",
        "is_live": True,
        "game_name": "Fortnite",
        "title": "Partidas con suscriptores y retos",
        "viewer_count": 31500,
    },
    "illojuan": {
        "twitch_id": "90075649",
        "login": "illojuan",
        "display_name": "IlloJuan",
        "description": "Juegos narrativos, variedad y charlas.",
        "broadcaster_type": "partner",
        "profile_image_url": "https://static-cdn.jtvnw.net/jtv_user_pictures/illojuan-profile.png",
        "url": "https://www.twitch.tv/illojuan",
        "is_live": False,
        "game_name": "Grand Theft Auto V",
        "title": "Jugando campañas clásicas",
        "viewer_count": 0,
    },
    "thegrefg": {
        "twitch_id": "71546365",
        "login": "thegrefg",
        "display_name": "TheGrefg",
        "description": "Fortnite, eventos en directo y premios ESLAND.",
        "broadcaster_type": "partner",
        "profile_image_url": "https://static-cdn.jtvnw.net/jtv_user_pictures/thegrefg-profile.png",
        "url": "https://www.twitch.tv/thegrefg",
        "is_live": False,
        "game_name": "Fortnite",
        "title": "Torneo comunitario de Fortnite",
        "viewer_count": 0,
    },
    "elzeein": {
        "twitch_id": "238509452",
        "login": "elzeein",
        "display_name": "ElZeein",
        "description": "Streaming de variedad, fútbol y entretenimiento.",
        "broadcaster_type": "partner",
        "profile_image_url": "https://static-cdn.jtvnw.net/jtv_user_pictures/elzeein-profile.png",
        "url": "https://www.twitch.tv/elzeein",
        "is_live": False,
        "game_name": "Just Chatting",
        "title": "Reaccionando y conversando con el chat",
        "viewer_count": 0,
    },
    "dmarino": {
        "twitch_id": "412890123",
        "login": "dmarino",
        "display_name": "dmarino",
        "description": "Partidas de Fortnite y shooters competitivos.",
        "broadcaster_type": "affiliate",
        "profile_image_url": "https://static-cdn.jtvnw.net/jtv_user_pictures/dmarino-profile.png",
        "url": "https://www.twitch.tv/dmarino",
        "is_live": False,
        "game_name": "Fortnite",
        "title": "Ranked squads",
        "viewer_count": 0,
    },
}

MOCK_GAMES: dict[str, dict[str, str]] = {
    "minecraft": {"twitch_game_id": "27471", "name": "Minecraft", "box_art_url": "https://static-cdn.jtvnw.net/ttv-boxart/27471.jpg"},
    "just chatting": {"twitch_game_id": "509658", "name": "Just Chatting", "box_art_url": "https://static-cdn.jtvnw.net/ttv-boxart/509658.jpg"},
    "fortnite": {"twitch_game_id": "33214", "name": "Fortnite", "box_art_url": "https://static-cdn.jtvnw.net/ttv-boxart/33214.jpg"},
    "grand theft auto v": {"twitch_game_id": "32982", "name": "Grand Theft Auto V", "box_art_url": "https://static-cdn.jtvnw.net/ttv-boxart/32982.jpg"},
    "gta v": {"twitch_game_id": "32982", "name": "Grand Theft Auto V", "box_art_url": "https://static-cdn.jtvnw.net/ttv-boxart/32982.jpg"},
    "league of legends": {"twitch_game_id": "21779", "name": "League of Legends", "box_art_url": "https://static-cdn.jtvnw.net/ttv-boxart/21779.jpg"},
    "valorant": {"twitch_game_id": "516575", "name": "VALORANT", "box_art_url": "https://static-cdn.jtvnw.net/ttv-boxart/516575.jpg"},
    "counter-strike 2": {"twitch_game_id": "32399", "name": "Counter-Strike", "box_art_url": "https://static-cdn.jtvnw.net/ttv-boxart/32399.jpg"},
}


class TwitchService:

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._access_token: str | None = None
        self._token_expires_at: float = 0.0

    def is_mock_mode(self) -> bool:
        if getattr(settings, "TWITCH_MOCK_MODE", False):
            return True
        return not (getattr(settings, "TWITCH_CLIENT_ID", "") and getattr(settings, "TWITCH_CLIENT_SECRET", ""))

    def clear_token_cache(self) -> None:
        with self._lock:
            self._access_token = None
            self._token_expires_at = 0.0

    def get_token_cache_status(self) -> dict[str, Any]:
        with self._lock:
            now = time.monotonic()
            is_valid = bool(self._access_token and now < self._token_expires_at)
            remaining = max(0, int(self._token_expires_at - now)) if is_valid else 0
            return {
                "cached": is_valid,
                "expires_in_seconds": remaining,
                "mode": "mock" if self.is_mock_mode() else "live",
            }

    def get_access_token(self, force_refresh: bool = False) -> str:
        if self.is_mock_mode():
            return "mock-twitch-access-token"

        client_id = getattr(settings, "TWITCH_CLIENT_ID", "")
        client_secret = getattr(settings, "TWITCH_CLIENT_SECRET", "")
        if not client_id or not client_secret:
            raise TwitchConfigurationError(
                "Faltan TWITCH_CLIENT_ID o TWITCH_CLIENT_SECRET en las variables de entorno."
            )

        with self._lock:
            now = time.monotonic()
            if not force_refresh and self._access_token and now < self._token_expires_at:
                return self._access_token

            logger.info("Solicitando nuevo token OAuth2 a Twitch (caché vacía o expirada).")
            try:
                response = requests.post(
                    TWITCH_OAUTH_URL,
                    data={
                        "client_id": client_id,
                        "client_secret": client_secret,
                        "grant_type": "client_credentials",
                    },
                    timeout=getattr(settings, "TWITCH_REQUEST_TIMEOUT", 15),
                )
                response.raise_for_status()
                payload = response.json()
            except requests.exceptions.HTTPError as exc:
                logger.error("Error HTTP al obtener token de Twitch: %s", exc)
                raise TwitchUpstreamError(
                    "Error HTTP al autenticarse con la API de Twitch.",
                    details=str(exc),
                ) from exc
            except requests.exceptions.RequestException as exc:
                logger.error("Error de conexión al obtener token de Twitch: %s", exc)
                raise TwitchUpstreamError(
                    "No se pudo conectar con el servidor de autenticación de Twitch.",
                    details=str(exc),
                ) from exc

            access_token = payload.get("access_token")
            expires_in = int(payload.get("expires_in", 3600))
            if not access_token:
                raise TwitchUpstreamError("Twitch no devolvió un access_token válido.")

            ttl = max(30, expires_in - TOKEN_REFRESH_MARGIN_SECONDS)
            self._access_token = access_token
            self._token_expires_at = time.monotonic() + ttl
            return self._access_token

    def _helix_get(self, endpoint: str, params: dict[str, Any] | list[tuple[str, Any]] | None = None) -> dict[str, Any]:
        url = f"{TWITCH_HELIX_BASE_URL}/{endpoint.lstrip('/')}"
        timeout = getattr(settings, "TWITCH_REQUEST_TIMEOUT", 15)

        for attempt in range(2):
            token = self.get_access_token(force_refresh=(attempt == 1))
            headers = {
                "Authorization": f"Bearer {token}",
                "Client-Id": settings.TWITCH_CLIENT_ID,
            }
            try:
                response = requests.get(url, headers=headers, params=params, timeout=timeout)
                if response.status_code == 401 and attempt == 0:
                    logger.warning("Token de Twitch rechazado (401). Renovando caché y reintentando.")
                    self.clear_token_cache()
                    continue
                response.raise_for_status()
                return response.json()
            except requests.exceptions.HTTPError as exc:
                logger.error("Error HTTP en Twitch Helix (%s): %s", endpoint, exc)
                raise TwitchUpstreamError(
                    "Twitch devolvió un error HTTP al procesar la consulta.",
                    details=str(exc),
                ) from exc
            except requests.exceptions.RequestException as exc:
                logger.error("Error de red en Twitch Helix (%s): %s", endpoint, exc)
                raise TwitchUpstreamError(
                    "Error de conexión con la API de Twitch.",
                    details=str(exc),
                ) from exc

        raise TwitchUpstreamError("No se pudo autenticar contra la API de Twitch tras reintento.")

    def search_channels(self, query: str, limit: int = 10) -> list[dict[str, Any]]:
        clean_query = query.strip()
        if self.is_mock_mode():
            q_lower = clean_query.lower()
            matches = [
                {
                    "id": item["twitch_id"],
                    "name": item["display_name"],
                    "login": item["login"],
                    "game": item["game_name"],
                    "title": item["title"],
                    "is_live": item["is_live"],
                    "thumbnail": item["profile_image_url"],
                    "url": item["url"],
                }
                for item in MOCK_STREAMERS.values()
                if q_lower in item["login"] or q_lower in item["display_name"].lower()
            ]
            return matches[:limit]

        data = self._helix_get("search/channels", params={"query": clean_query, "first": limit})
        return [
            {
                "id": streamer.get("id", ""),
                "name": streamer.get("display_name", ""),
                "login": streamer.get("broadcaster_login", ""),
                "game": streamer.get("game_name", ""),
                "title": streamer.get("title", ""),
                "is_live": bool(streamer.get("is_live", False)),
                "thumbnail": streamer.get("thumbnail_url", ""),
                "url": f"https://www.twitch.tv/{streamer.get('broadcaster_login', '')}",
            }
            for streamer in data.get("data", [])
        ]

    def search_games(self, query: str, limit: int = 10) -> list[dict[str, Any]]:
        clean_query = query.strip()
        if self.is_mock_mode():
            q_lower = clean_query.lower()
            seen_ids: set[str] = set()
            results = []
            for item in MOCK_GAMES.values():
                if q_lower in item["name"].lower() and item["twitch_game_id"] not in seen_ids:
                    seen_ids.add(item["twitch_game_id"])
                    results.append(
                        {
                            "id": item["twitch_game_id"],
                            "name": item["name"],
                            "box_art_url": item["box_art_url"],
                        }
                    )
            return results[:limit]

        data = self._helix_get("search/categories", params={"query": clean_query, "first": limit})
        return [
            {
                "id": game.get("id", ""),
                "name": game.get("name", ""),
                "box_art_url": game.get("box_art_url", ""),
            }
            for game in data.get("data", [])
        ]

    def validate_streamer(self, identifier: str) -> dict[str, str]:
        clean = identifier.strip()
        if not clean:
            raise TwitchNotFoundError("El nombre del streamer no puede estar vacío.")

        normalized_login = clean.lower().replace(" ", "")

        if self.is_mock_mode():
            if normalized_login in MOCK_STREAMERS:
                item = MOCK_STREAMERS[normalized_login]
                return {
                    "twitch_id": item["twitch_id"],
                    "login": item["login"],
                    "display_name": item["display_name"],
                    "url": item["url"],
                }
            raise TwitchNotFoundError(
                f"El streamer '{clean}' no fue encontrado en Twitch.",
                details={"streamer": clean},
            )

        if normalized_login.replace("_", "").isalnum():
            users_data = self._helix_get("users", params={"login": normalized_login}).get("data", [])
            if users_data:
                user = users_data[0]
                return {
                    "twitch_id": user["id"],
                    "login": user["login"],
                    "display_name": user["display_name"],
                    "url": f"https://www.twitch.tv/{user['login']}",
                }

        channels = self._helix_get("search/channels", params={"query": clean, "first": 10}).get("data", [])
        for channel in channels:
            if (
                channel.get("broadcaster_login", "").lower() == clean.lower()
                or channel.get("display_name", "").lower() == clean.lower()
            ):
                login = channel["broadcaster_login"]
                return {
                    "twitch_id": channel["id"],
                    "login": login,
                    "display_name": channel["display_name"],
                    "url": f"https://www.twitch.tv/{login}",
                }

        raise TwitchNotFoundError(
            f"El streamer '{clean}' no existe en Twitch y no se puede guardar.",
            details={"streamer": clean},
        )

    def validate_game(self, game_name: str) -> dict[str, str]:
        clean = game_name.strip()
        if not clean:
            raise TwitchNotFoundError("El nombre del juego no puede estar vacío.")

        if self.is_mock_mode():
            key = clean.lower()
            if key in MOCK_GAMES:
                item = MOCK_GAMES[key]
                return {
                    "twitch_game_id": item["twitch_game_id"],
                    "name": item["name"],
                }
            raise TwitchNotFoundError(
                f"El juego '{clean}' no fue encontrado en Twitch.",
                details={"game": clean},
            )

        games_data = self._helix_get("games", params={"name": clean}).get("data", [])
        if games_data:
            game = games_data[0]
            return {
                "twitch_game_id": game["id"],
                "name": game["name"],
            }

        categories = self._helix_get("search/categories", params={"query": clean, "first": 10}).get("data", [])
        for category in categories:
            if category.get("name", "").lower() == clean.lower():
                return {
                    "twitch_game_id": category["id"],
                    "name": category["name"],
                }

        alias_map = {"gta v": "Grand Theft Auto V", "lol": "League of Legends", "cs2": "Counter-Strike"}
        if clean.lower() in alias_map:
            alias_games = self._helix_get("games", params={"name": alias_map[clean.lower()]}).get("data", [])
            if alias_games:
                game = alias_games[0]
                return {
                    "twitch_game_id": game["id"],
                    "name": game["name"],
                }

        raise TwitchNotFoundError(
            f"El juego o categoría '{clean}' no existe en Twitch y no se puede guardar.",
            details={"game": clean},
        )

    def get_streamer_detail(self, login: str) -> dict[str, Any]:
        clean_login = login.strip().lower()
        if self.is_mock_mode():
            if clean_login not in MOCK_STREAMERS:
                raise TwitchNotFoundError(f"El streamer '{login}' no fue encontrado en Twitch.")
            item = MOCK_STREAMERS[clean_login]
            live_stream = (
                {
                    "title": item["title"],
                    "game_name": item["game_name"],
                    "viewer_count": item["viewer_count"],
                    "started_at": "2026-12-29T10:00:00Z",
                }
                if item["is_live"]
                else None
            )
            return {
                "id": item["twitch_id"],
                "login": item["login"],
                "display_name": item["display_name"],
                "description": item["description"],
                "broadcaster_type": item["broadcaster_type"],
                "profile_image_url": item["profile_image_url"],
                "url": item["url"],
                "is_live": item["is_live"],
                "live_stream": live_stream,
            }

        users_data = self._helix_get("users", params={"login": clean_login}).get("data", [])
        if not users_data:
            raise TwitchNotFoundError(f"El streamer '{login}' no fue encontrado en Twitch.")

        user = users_data[0]
        streams_data = self._helix_get("streams", params={"user_id": user["id"]}).get("data", [])
        live_stream = None
        if streams_data:
            stream = streams_data[0]
            live_stream = {
                "title": stream.get("title", ""),
                "game_name": stream.get("game_name", ""),
                "viewer_count": stream.get("viewer_count", 0),
                "started_at": stream.get("started_at", ""),
                "language": stream.get("language", ""),
            }

        return {
            "id": user["id"],
            "login": user["login"],
            "display_name": user["display_name"],
            "description": user.get("description", ""),
            "broadcaster_type": user.get("broadcaster_type", ""),
            "profile_image_url": user.get("profile_image_url", ""),
            "url": f"https://www.twitch.tv/{user['login']}",
            "is_live": live_stream is not None,
            "live_stream": live_stream,
        }

    def get_streamer_content(self, login: str, video_limit: int = 5, clip_limit: int = 5) -> dict[str, Any]:
        streamer = self.get_streamer_detail(login)

        if self.is_mock_mode():
            videos = [
                {
                    "id": f"v-{streamer['id']}-1",
                    "title": f"Directo completo reciente de {streamer['display_name']}",
                    "url": f"https://www.twitch.tv/videos/{streamer['id']}01",
                    "view_count": 124500,
                    "duration": "3h12m45s",
                    "created_at": "2026-12-28T20:00:00Z",
                }
            ][:video_limit]
            clips = [
                {
                    "id": f"clip-{streamer['id']}-1",
                    "title": f"Mejor momento de {streamer['display_name']}",
                    "url": f"https://clips.twitch.tv/MockClip{streamer['id']}",
                    "view_count": 34200,
                    "duration": 30.0,
                    "created_at": "2026-12-28T21:15:00Z",
                }
            ][:clip_limit]
            return {
                "streamer": streamer,
                "videos": videos,
                "clips": clips,
            }

        videos_raw = self._helix_get(
            "videos",
            params={"user_id": streamer["id"], "first": video_limit, "sort": "time"},
        ).get("data", [])
        videos = [
            {
                "id": v.get("id", ""),
                "title": v.get("title", ""),
                "url": v.get("url", ""),
                "view_count": v.get("view_count", 0),
                "duration": v.get("duration", ""),
                "created_at": v.get("created_at", ""),
            }
            for v in videos_raw
        ]

        clips_raw = self._helix_get(
            "clips",
            params={"broadcaster_id": streamer["id"], "first": clip_limit},
        ).get("data", [])
        clips = [
            {
                "id": c.get("id", ""),
                "title": c.get("title", ""),
                "url": c.get("url", ""),
                "view_count": c.get("view_count", 0),
                "duration": c.get("duration", 0),
                "created_at": c.get("created_at", ""),
            }
            for c in clips_raw
        ]

        return {
            "streamer": streamer,
            "videos": videos,
            "clips": clips,
        }

    def get_favorites_content(self, streamer_logins: list[str], video_limit: int = 3, clip_limit: int = 3) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        for login in streamer_logins:
            try:
                content = self.get_streamer_content(login, video_limit=video_limit, clip_limit=clip_limit)
                results.append(content)
            except TwitchNotFoundError:
                results.append(
                    {
                        "streamer": {"login": login, "found": False},
                        "videos": [],
                        "clips": [],
                    }
                )
        return results


twitch_service = TwitchService()
