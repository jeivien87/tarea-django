import logging
from typing import Any

from django.db import DatabaseError, IntegrityError
from django.http import Http404
from rest_framework import status
from rest_framework.exceptions import APIException, ValidationError
from rest_framework.response import Response
from rest_framework.views import exception_handler

logger = logging.getLogger(__name__)


class DomainAPIError(Exception):

    status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
    default_message = "Error interno en el servidor."

    def __init__(self, message: str | None = None, details: Any = None, status_code: int | None = None):
        self.message = message or self.default_message
        self.details = details
        if status_code is not None:
            self.status_code = status_code
        super().__init__(self.message)


class BadRequestError(DomainAPIError):
    status_code = status.HTTP_400_BAD_REQUEST
    default_message = "Petición inválida."


class UnauthorizedError(DomainAPIError):
    status_code = status.HTTP_401_UNAUTHORIZED
    default_message = "No autorizado. Se requiere un token de autorización válido."


class ResourceNotFoundError(DomainAPIError):
    status_code = status.HTTP_404_NOT_FOUND
    default_message = "Recurso no encontrado."


class ConflictError(DomainAPIError):
    status_code = status.HTTP_409_CONFLICT
    default_message = "Conflicto con el estado actual del recurso."


class TwitchConfigurationError(DomainAPIError):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_message = "La integración con Twitch no está configurada correctamente."


class TwitchUpstreamError(DomainAPIError):
    status_code = status.HTTP_502_BAD_GATEWAY
    default_message = "Error al comunicarse con la API externa de Twitch."


class TwitchNotFoundError(DomainAPIError):
    status_code = status.HTTP_404_NOT_FOUND
    default_message = "El recurso solicitado no existe en Twitch."


def build_error_payload(status_code: int, message: str, details: Any = None) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "error": True,
        "status_code": status_code,
        "message": message,
    }
    if details is not None:
        payload["details"] = details
    return payload


def custom_exception_handler(exc: Exception, context: dict[str, Any]) -> Response:
    if isinstance(exc, DomainAPIError):
        return Response(
            build_error_payload(exc.status_code, exc.message, exc.details),
            status=exc.status_code,
        )

    if isinstance(exc, IntegrityError):
        logger.warning("IntegrityError capturado: %s", exc)
        return Response(
            build_error_payload(
                status.HTTP_409_CONFLICT,
                "Conflicto de integridad en base de datos (posible registro duplicado).",
            ),
            status=status.HTTP_409_CONFLICT,
        )

    if isinstance(exc, DatabaseError):
        logger.exception("DatabaseError capturado en la API.")
        return Response(
            build_error_payload(
                status.HTTP_500_INTERNAL_SERVER_ERROR,
                "Error de base de datos al procesar la solicitud.",
            ),
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    response = exception_handler(exc, context)
    if response is not None:
        if isinstance(exc, ValidationError):
            message = "Error de validación en los datos enviados."
            details = response.data
        elif isinstance(exc, Http404):
            message = "Recurso no encontrado."
            details = None
        elif isinstance(exc, APIException):
            message = str(exc.detail) if not isinstance(exc.detail, (dict, list)) else "Error en la solicitud."
            details = response.data if isinstance(response.data, (dict, list)) else None
        else:
            message = "Error al procesar la solicitud."
            details = response.data

        response.data = build_error_payload(response.status_code, message, details)
        return response

    logger.exception("Excepción no controlada en %s", context.get("view"))
    return Response(
        build_error_payload(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Error interno inesperado en el servidor.",
        ),
        status=status.HTTP_500_INTERNAL_SERVER_ERROR,
    )
