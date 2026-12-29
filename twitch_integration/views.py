import logging

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from core.exceptions import (
    BadRequestError,
    DomainAPIError,
)
from twitch_integration.serializers import (
    TwitchChannelSearchResponseSerializer,
    TwitchGameSearchResponseSerializer,
    TwitchStreamerContentResponseSerializer,
    TwitchStreamerDetailSerializer,
)
from twitch_integration.services import twitch_service

logger = logging.getLogger(__name__)


def _parse_positive_int(raw_value: str | None, default: int, max_value: int, param_name: str) -> int:
    if raw_value is None or raw_value == "":
        return default
    try:
        value = int(raw_value)
    except ValueError as exc:
        raise BadRequestError(f"El parámetro '{param_name}' debe ser un número entero.") from exc
    if value < 1 or value > max_value:
        raise BadRequestError(
            f"El parámetro '{param_name}' debe estar comprendido entre 1 y {max_value}."
        )
    return value


class TwitchChannelSearchView(APIView):

    @extend_schema(
        tags=["Twitch"],
        summary="Buscar streamers en Twitch",
        description="Consulta la API de Twitch (Helix) reutilizando el token OAuth2 cacheado en memoria.",
        parameters=[
            OpenApiParameter(name="q", type=OpenApiTypes.STR, required=True, description="Texto de búsqueda del streamer (ej. ibai, rubius)."),
            OpenApiParameter(name="limit", type=OpenApiTypes.INT, required=False, description="Número máximo de resultados (1-20, por defecto 10)."),
        ],
        responses={
            200: TwitchChannelSearchResponseSerializer,
            400: OpenApiResponse(description="Parámetro q ausente o inválido"),
            502: OpenApiResponse(description="Error al comunicarse con Twitch"),
        },
    )
    def get(self, request):
        query = (request.query_params.get("q") or "").strip()
        if not query:
            raise BadRequestError("El parámetro de búsqueda 'q' es obligatorio.")

        limit = _parse_positive_int(request.query_params.get("limit"), default=10, max_value=20, param_name="limit")

        try:
            streamers = twitch_service.search_channels(query=query, limit=limit)
            return Response(
                {
                    "query": query,
                    "count": len(streamers),
                    "mode": "mock" if twitch_service.is_mock_mode() else "live",
                    "streamers": streamers,
                },
                status=status.HTTP_200_OK,
            )
        except DomainAPIError:
            raise
        except Exception as exc:
            logger.exception("Error inesperado en TwitchChannelSearchView.")
            raise DomainAPIError("Error inesperado al buscar canales en Twitch.", details=str(exc)) from exc


class TwitchGameSearchView(APIView):

    @extend_schema(
        tags=["Twitch"],
        summary="Buscar juegos y categorías en Twitch",
        parameters=[
            OpenApiParameter(name="q", type=OpenApiTypes.STR, required=True, description="Nombre del juego (ej. Minecraft, Fortnite)."),
            OpenApiParameter(name="limit", type=OpenApiTypes.INT, required=False, description="Máximo de resultados (1-20, por defecto 10)."),
        ],
        responses={
            200: TwitchGameSearchResponseSerializer,
            400: OpenApiResponse(description="Parámetro q ausente o inválido"),
            502: OpenApiResponse(description="Error al comunicarse con Twitch"),
        },
    )
    def get(self, request):
        query = (request.query_params.get("q") or "").strip()
        if not query:
            raise BadRequestError("El parámetro de búsqueda 'q' es obligatorio.")

        limit = _parse_positive_int(request.query_params.get("limit"), default=10, max_value=20, param_name="limit")

        try:
            games = twitch_service.search_games(query=query, limit=limit)
            return Response(
                {
                    "query": query,
                    "count": len(games),
                    "mode": "mock" if twitch_service.is_mock_mode() else "live",
                    "games": games,
                },
                status=status.HTTP_200_OK,
            )
        except DomainAPIError:
            raise
        except Exception as exc:
            logger.exception("Error inesperado en TwitchGameSearchView.")
            raise DomainAPIError("Error inesperado al buscar juegos en Twitch.", details=str(exc)) from exc


class TwitchStreamerDetailView(APIView):

    @extend_schema(
        tags=["Twitch"],
        summary="Obtener perfil y estado en directo de un streamer",
        responses={
            200: TwitchStreamerDetailSerializer,
            404: OpenApiResponse(description="Streamer no encontrado en Twitch"),
            502: OpenApiResponse(description="Error al comunicarse con Twitch"),
        },
    )
    def get(self, request, login: str):
        try:
            detail = twitch_service.get_streamer_detail(login=login)
            return Response(detail, status=status.HTTP_200_OK)
        except DomainAPIError:
            raise
        except Exception as exc:
            logger.exception("Error inesperado en TwitchStreamerDetailView.")
            raise DomainAPIError("Error inesperado al consultar el perfil del streamer.", details=str(exc)) from exc


class TwitchStreamerContentView(APIView):

    @extend_schema(
        tags=["Twitch"],
        summary="Obtener contenido de un streamer (directo, vídeos y clips)",
        parameters=[
            OpenApiParameter(name="videos", type=OpenApiTypes.INT, required=False, description="Cantidad de vídeos recientes (1-10, por defecto 5)."),
            OpenApiParameter(name="clips", type=OpenApiTypes.INT, required=False, description="Cantidad de clips destacados (1-10, por defecto 5)."),
        ],
        responses={
            200: TwitchStreamerContentResponseSerializer,
            404: OpenApiResponse(description="Streamer no encontrado en Twitch"),
            502: OpenApiResponse(description="Error al comunicarse con Twitch"),
        },
    )
    def get(self, request, login: str):
        video_limit = _parse_positive_int(request.query_params.get("videos"), default=5, max_value=10, param_name="videos")
        clip_limit = _parse_positive_int(request.query_params.get("clips"), default=5, max_value=10, param_name="clips")

        try:
            content = twitch_service.get_streamer_content(
                login=login,
                video_limit=video_limit,
                clip_limit=clip_limit,
            )
            return Response(content, status=status.HTTP_200_OK)
        except DomainAPIError:
            raise
        except Exception as exc:
            logger.exception("Error inesperado en TwitchStreamerContentView.")
            raise DomainAPIError("Error inesperado al obtener el contenido del streamer.", details=str(exc)) from exc
