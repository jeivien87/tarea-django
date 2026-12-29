import logging

from django.conf import settings
from django.db import DatabaseError, connection
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from twitch_integration.services import twitch_service

logger = logging.getLogger(__name__)


class HealthStatusSerializer(serializers.Serializer):
    message = serializers.CharField()
    status = serializers.CharField()
    database = serializers.CharField()
    database_connected = serializers.BooleanField()
    twitch_mode = serializers.CharField()
    docs_url = serializers.CharField()


class HealthCheckView(APIView):

    @extend_schema(
        tags=["Sistema"],
        summary="Comprobar el estado de la API",
        description="Verifica que el servidor Django, la conexión a MySQL y el servicio de Twitch estén operativos.",
        responses={
            200: OpenApiResponse(response=HealthStatusSerializer, description="Servicio operativo"),
            503: OpenApiResponse(description="Base de datos no disponible"),
        },
    )
    def get(self, request):
        db_ok = True
        try:
            connection.ensure_connection()
        except DatabaseError:
            logger.exception("No se pudo conectar con la base de datos durante el health check.")
            db_ok = False

        payload = {
            "message": "Django Streamers & Twitch API is running",
            "status": "ok" if db_ok else "degraded",
            "database": settings.DATABASES["default"]["ENGINE"].split(".")[-1],
            "database_connected": db_ok,
            "twitch_mode": "mock" if twitch_service.is_mock_mode() else "live",
            "docs_url": "/api/docs/",
        }
        http_status = status.HTTP_200_OK if db_ok else status.HTTP_503_SERVICE_UNAVAILABLE
        return Response(payload, status=http_status)
