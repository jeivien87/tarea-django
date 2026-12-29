import hmac
import logging

from django.conf import settings
from django.db import DatabaseError, IntegrityError, transaction
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from core.exceptions import (
    BadRequestError,
    ConflictError,
    DomainAPIError,
    ResourceNotFoundError,
    UnauthorizedError,
)
from twitch_integration.services import twitch_service
from users.models import FavoriteGame, FavoriteStreamer, UserProfile
from users.serializers import (
    AddFavoriteGameSerializer,
    AddFavoriteStreamerSerializer,
    PreferencesInputSerializer,
    UserBulkCreateSerializer,
    UserCreateSerializer,
    UserReadSerializer,
    UserUpdateSerializer,
    replace_user_preferences,
    serialize_user_preferences_response,
)

logger = logging.getLogger(__name__)


def _get_user_or_404(user_id: int) -> UserProfile:
    try:
        return UserProfile.objects.prefetch_related(
            "favorite_streamers", "favorite_games"
        ).get(pk=user_id)
    except UserProfile.DoesNotExist as exc:
        raise ResourceNotFoundError(f"Usuario con ID {user_id} no encontrado.") from exc


def _verify_auth_token(request) -> None:
    expected_token = getattr(settings, "API_AUTH_TOKEN", "")
    if not expected_token:
        raise UnauthorizedError("API_AUTH_TOKEN no está configurado en el servidor.")

    auth_header = (request.headers.get("Authorization") or "").strip()
    if not auth_header:
        raise UnauthorizedError("Cabecera 'Authorization' requerida.")

    provided_token = (
        auth_header[7:].strip() if auth_header.lower().startswith("bearer ") else auth_header
    )
    if not hmac.compare_digest(provided_token, expected_token):
        raise UnauthorizedError("Token de autorización inválido.")


class UserListCreateView(APIView):

    @extend_schema(
        tags=["Usuarios"],
        summary="Listar todos los usuarios",
        description="Devuelve todos los usuarios registrados en MySQL junto con sus preferencias.",
        responses={200: UserReadSerializer(many=True)},
    )
    def get(self, request):
        try:
            users = UserProfile.objects.prefetch_related(
                "favorite_streamers", "favorite_games"
            ).all()
            serializer = UserReadSerializer(users, many=True)
            return Response(
                {"count": len(serializer.data), "users": serializer.data},
                status=status.HTTP_200_OK,
            )
        except DatabaseError as exc:
            logger.exception("Error de base de datos al listar usuarios.")
            raise DomainAPIError("Error de base de datos al listar usuarios.") from exc

    @extend_schema(
        tags=["Usuarios"],
        summary="Crear un nuevo usuario",
        description=(
            "Crea un usuario en MySQL con validación estricta de campos (rechaza campos "
            "desconocidos o el envío de 'id') y valida opcionalmente sus streamers/juegos "
            "favoritos contra la API de Twitch."
        ),
        request=UserCreateSerializer,
        responses={
            201: UserReadSerializer,
            400: OpenApiResponse(description="Datos inválidos o streamer/juego inexistente en Twitch"),
            409: OpenApiResponse(description="Ya existe un usuario con ese email"),
        },
    )
    def post(self, request):
        try:
            serializer = UserCreateSerializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            validated = serializer.validated_data

            if UserProfile.objects.filter(email=validated["email"]).exists():
                raise ConflictError(
                    f"Ya existe un usuario registrado con el email '{validated['email']}'."
                )

            with transaction.atomic():
                user = UserProfile.objects.create(
                    nombre=validated["nombre"],
                    email=validated["email"],
                )
                if "preferences" in validated:
                    replace_user_preferences(user, validated["preferences"])

            user = _get_user_or_404(user.id)
            return Response(
                {
                    "message": "Usuario creado correctamente.",
                    "user": UserReadSerializer(user).data,
                },
                status=status.HTTP_201_CREATED,
            )
        except (ValidationError, DomainAPIError, IntegrityError):
            raise
        except Exception as exc:
            logger.exception("Error inesperado al crear usuario.")
            raise DomainAPIError("Error inesperado al crear el usuario.") from exc


class UserBulkCreateView(APIView):

    @extend_schema(
        tags=["Usuarios"],
        summary="Crear varios usuarios en lote",
        description=(
            "Inserta una lista de usuarios de forma atómica en MySQL. Si cualquier usuario "
            "falla la validación o ya existe su email, se revierte toda la transacción."
        ),
        request=UserBulkCreateSerializer,
        responses={
            201: OpenApiResponse(description="Usuarios creados correctamente"),
            400: OpenApiResponse(description="Error de validación en el lote"),
            409: OpenApiResponse(description="Alguno de los correos ya existe en MySQL"),
        },
    )
    def post(self, request):
        try:
            serializer = UserBulkCreateSerializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            users_payload = serializer.validated_data["users"]

            emails = [u["email"] for u in users_payload]
            existing = list(
                UserProfile.objects.filter(email__in=emails).values_list("email", flat=True)
            )
            if existing:
                raise ConflictError(
                    f"Los siguientes correos ya están registrados: {', '.join(existing)}."
                )

            created_users: list[UserProfile] = []
            with transaction.atomic():
                for item in users_payload:
                    user = UserProfile.objects.create(
                        nombre=item["nombre"],
                        email=item["email"],
                    )
                    if "preferences" in item:
                        replace_user_preferences(user, item["preferences"])
                    created_users.append(user)

            refreshed = UserProfile.objects.prefetch_related(
                "favorite_streamers", "favorite_games"
            ).filter(id__in=[u.id for u in created_users])
            serialized = UserReadSerializer(refreshed, many=True).data

            return Response(
                {
                    "message": "Usuarios creados correctamente.",
                    "count": len(serialized),
                    "users_names": [u["nombre"] for u in serialized],
                    "users": serialized,
                },
                status=status.HTTP_201_CREATED,
            )
        except (ValidationError, DomainAPIError, IntegrityError):
            raise
        except Exception as exc:
            logger.exception("Error inesperado en creación masiva de usuarios.")
            raise DomainAPIError("Error inesperado al crear el lote de usuarios.") from exc


class UserDetailView(APIView):

    @extend_schema(
        tags=["Usuarios"],
        summary="Obtener un usuario por ID",
        responses={
            200: UserReadSerializer,
            404: OpenApiResponse(description="Usuario no encontrado"),
        },
    )
    def get(self, request, user_id: int):
        try:
            user = _get_user_or_404(user_id)
            return Response({"user": UserReadSerializer(user).data}, status=status.HTTP_200_OK)
        except DomainAPIError:
            raise
        except Exception as exc:
            logger.exception("Error inesperado al obtener usuario %s.", user_id)
            raise DomainAPIError("Error inesperado al consultar el usuario.") from exc

    def _perform_update(self, request, user_id: int, partial: bool) -> Response:
        user = _get_user_or_404(user_id)
        serializer = UserUpdateSerializer(data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        validated = serializer.validated_data

        new_email = validated.get("email")
        if new_email and UserProfile.objects.filter(email=new_email).exclude(pk=user.pk).exists():
            raise ConflictError(f"El email '{new_email}' ya pertenece a otro usuario.")

        with transaction.atomic():
            if "nombre" in validated:
                user.nombre = validated["nombre"]
            if "email" in validated:
                user.email = validated["email"]
            user.save()

            if "preferences" in validated:
                replace_user_preferences(user, validated["preferences"])

        user = _get_user_or_404(user.id)
        return Response(
            {
                "message": "Usuario actualizado correctamente.",
                "user": UserReadSerializer(user).data,
            },
            status=status.HTTP_200_OK,
        )

    @extend_schema(
        tags=["Usuarios"],
        summary="Actualizar un usuario completo (PUT)",
        description="Actualiza nombre, email y opcionalmente preferencias. Rechaza campos extra o intento de sobrescribir 'id'.",
        request=UserUpdateSerializer,
        responses={
            200: UserReadSerializer,
            400: OpenApiResponse(description="Error de validación"),
            404: OpenApiResponse(description="Usuario no encontrado"),
            409: OpenApiResponse(description="Email duplicado"),
        },
    )
    def put(self, request, user_id: int):
        try:
            return self._perform_update(request, user_id, partial=False)
        except (ValidationError, DomainAPIError, IntegrityError):
            raise
        except Exception as exc:
            logger.exception("Error inesperado al actualizar usuario %s.", user_id)
            raise DomainAPIError("Error inesperado al actualizar el usuario.") from exc

    @extend_schema(
        tags=["Usuarios"],
        summary="Actualizar parcialmente un usuario (PATCH)",
        request=UserUpdateSerializer,
        responses={
            200: UserReadSerializer,
            400: OpenApiResponse(description="Error de validación"),
            404: OpenApiResponse(description="Usuario no encontrado"),
            409: OpenApiResponse(description="Email duplicado"),
        },
    )
    def patch(self, request, user_id: int):
        try:
            return self._perform_update(request, user_id, partial=True)
        except (ValidationError, DomainAPIError, IntegrityError):
            raise
        except Exception as exc:
            logger.exception("Error inesperado en PATCH de usuario %s.", user_id)
            raise DomainAPIError("Error inesperado al actualizar parcialmente el usuario.") from exc

    @extend_schema(
        tags=["Usuarios"],
        summary="Eliminar un usuario por ID",
        description="Elimina el usuario y en cascada todas sus preferencias en MySQL.",
        responses={
            200: OpenApiResponse(description="Usuario eliminado correctamente"),
            404: OpenApiResponse(description="Usuario no encontrado"),
        },
    )
    def delete(self, request, user_id: int):
        try:
            user = _get_user_or_404(user_id)
            nombre = user.nombre
            user.delete()
            return Response(
                {"message": f"Usuario '{nombre}' (ID {user_id}) eliminado correctamente."},
                status=status.HTTP_200_OK,
            )
        except DomainAPIError:
            raise
        except Exception as exc:
            logger.exception("Error inesperado al eliminar usuario %s.", user_id)
            raise DomainAPIError("Error inesperado al eliminar el usuario.") from exc


class UserAuthorizedUpdateView(APIView):

    @extend_schema(
        tags=["Usuarios"],
        summary="Actualizar usuario con autorización",
        description=(
            "Evolución segura del endpoint protegido de la Unidad 2. Requiere la cabecera "
            "'Authorization: Bearer <API_AUTH_TOKEN>' (o '<API_AUTH_TOKEN>') configurada en .env."
        ),
        parameters=[
            OpenApiParameter(
                name="Authorization",
                type=OpenApiTypes.STR,
                location=OpenApiParameter.HEADER,
                required=True,
                description="Token configurado en API_AUTH_TOKEN (acepta 'Bearer <token>' o '<token>').",
            )
        ],
        request=UserUpdateSerializer,
        responses={
            200: UserReadSerializer,
            400: OpenApiResponse(description="Error de validación"),
            401: OpenApiResponse(description="Token ausente o inválido"),
            404: OpenApiResponse(description="Usuario no encontrado"),
        },
    )
    def put(self, request, user_id: int):
        try:
            _verify_auth_token(request)
            user = _get_user_or_404(user_id)
            serializer = UserUpdateSerializer(data=request.data, partial=True)
            serializer.is_valid(raise_exception=True)
            validated = serializer.validated_data

            new_email = validated.get("email")
            if new_email and UserProfile.objects.filter(email=new_email).exclude(pk=user.pk).exists():
                raise ConflictError(f"El email '{new_email}' ya pertenece a otro usuario.")

            with transaction.atomic():
                if "nombre" in validated:
                    user.nombre = validated["nombre"]
                if "email" in validated:
                    user.email = validated["email"]
                user.save()
                if "preferences" in validated:
                    replace_user_preferences(user, validated["preferences"])

            user = _get_user_or_404(user.id)
            return Response(
                {
                    "message": "Usuario actualizado correctamente con autorización.",
                    "user": UserReadSerializer(user).data,
                },
                status=status.HTTP_200_OK,
            )
        except (ValidationError, DomainAPIError, IntegrityError):
            raise
        except Exception as exc:
            logger.exception("Error inesperado en actualización autorizada de usuario %s.", user_id)
            raise DomainAPIError("Error inesperado al actualizar el usuario.") from exc


class UserPreferencesView(APIView):

    @extend_schema(
        tags=["Preferencias"],
        summary="Consultar preferencias de un usuario",
        responses={
            200: OpenApiResponse(description="Preferencias del usuario"),
            404: OpenApiResponse(description="Usuario no encontrado"),
        },
    )
    def get(self, request, user_id: int):
        try:
            user = _get_user_or_404(user_id)
            return Response(
                {
                    "user_id": user.id,
                    "nombre": user.nombre,
                    "preferences": serialize_user_preferences_response(user),
                },
                status=status.HTTP_200_OK,
            )
        except DomainAPIError:
            raise
        except Exception as exc:
            logger.exception("Error inesperado al consultar preferencias del usuario %s.", user_id)
            raise DomainAPIError("Error inesperado al consultar las preferencias.") from exc

    @extend_schema(
        tags=["Preferencias"],
        summary="Reemplazar todas las preferencias de un usuario (PUT)",
        description="Valida cada streamer y juego contra Twitch antes de persistirlos en MySQL.",
        request=PreferencesInputSerializer,
        responses={
            200: OpenApiResponse(description="Preferencias actualizadas correctamente"),
            400: OpenApiResponse(description="Datos inválidos o streamer/juego no encontrado en Twitch"),
            404: OpenApiResponse(description="Usuario no encontrado"),
        },
    )
    def put(self, request, user_id: int):
        try:
            user = _get_user_or_404(user_id)
            serializer = PreferencesInputSerializer(data=request.data)
            serializer.is_valid(raise_exception=True)

            with transaction.atomic():
                replace_user_preferences(user, serializer.validated_data)

            user = _get_user_or_404(user.id)
            return Response(
                {
                    "message": "Preferencias actualizadas correctamente.",
                    "preferences": serialize_user_preferences_response(user),
                },
                status=status.HTTP_200_OK,
            )
        except (ValidationError, DomainAPIError, IntegrityError):
            raise
        except Exception as exc:
            logger.exception("Error inesperado al reemplazar preferencias del usuario %s.", user_id)
            raise DomainAPIError("Error inesperado al actualizar las preferencias.") from exc


class UserFavoriteStreamerAddView(APIView):

    @extend_schema(
        tags=["Preferencias"],
        summary="Añadir un streamer favorito individual",
        description="Valida el streamer contra la API de Twitch y lo añade a MySQL sin sobrescribir los existentes.",
        request=AddFavoriteStreamerSerializer,
        responses={
            201: OpenApiResponse(description="Streamer añadido correctamente"),
            400: OpenApiResponse(description="Streamer inválido o inexistente en Twitch"),
            404: OpenApiResponse(description="Usuario no encontrado"),
            409: OpenApiResponse(description="El streamer ya está en los favoritos del usuario"),
        },
    )
    def post(self, request, user_id: int):
        try:
            user = _get_user_or_404(user_id)
            serializer = AddFavoriteStreamerSerializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            streamer_info = serializer.validated_data["streamer"]
            login = streamer_info["login"].lower()

            if FavoriteStreamer.objects.filter(user=user, streamer_login=login).exists():
                raise ConflictError(
                    f"El streamer '{streamer_info['display_name']}' ya está en los favoritos del usuario."
                )

            FavoriteStreamer.objects.create(
                user=user,
                streamer_login=login,
                display_name=streamer_info["display_name"],
                twitch_id=streamer_info.get("twitch_id", ""),
            )
            user = _get_user_or_404(user.id)
            return Response(
                {
                    "message": f"Streamer '{streamer_info['display_name']}' añadido a favoritos.",
                    "added": streamer_info,
                    "preferences": serialize_user_preferences_response(user),
                },
                status=status.HTTP_201_CREATED,
            )
        except (ValidationError, DomainAPIError, IntegrityError):
            raise
        except Exception as exc:
            logger.exception("Error inesperado al añadir streamer al usuario %s.", user_id)
            raise DomainAPIError("Error inesperado al añadir el streamer favorito.") from exc


class UserFavoriteStreamerDeleteView(APIView):

    @extend_schema(
        tags=["Preferencias"],
        summary="Eliminar un streamer favorito individual",
        responses={
            200: OpenApiResponse(description="Streamer eliminado de favoritos"),
            404: OpenApiResponse(description="Usuario o streamer favorito no encontrado"),
        },
    )
    def delete(self, request, user_id: int, streamer_login: str):
        try:
            user = _get_user_or_404(user_id)
            normalized = streamer_login.strip().lower()
            deleted_count, _ = FavoriteStreamer.objects.filter(
                user=user, streamer_login=normalized
            ).delete()
            if deleted_count == 0:
                raise ResourceNotFoundError(
                    f"El streamer '{streamer_login}' no está en los favoritos del usuario {user_id}."
                )

            user = _get_user_or_404(user.id)
            return Response(
                {
                    "message": f"Streamer '{normalized}' eliminado de favoritos.",
                    "preferences": serialize_user_preferences_response(user),
                },
                status=status.HTTP_200_OK,
            )
        except DomainAPIError:
            raise
        except Exception as exc:
            logger.exception("Error inesperado al eliminar streamer del usuario %s.", user_id)
            raise DomainAPIError("Error inesperado al eliminar el streamer favorito.") from exc


class UserFavoriteGameAddView(APIView):

    @extend_schema(
        tags=["Preferencias"],
        summary="Añadir un juego favorito individual",
        description="Valida el juego/categoría contra la API de Twitch y lo guarda en MySQL sin sobrescribir los existentes.",
        request=AddFavoriteGameSerializer,
        responses={
            201: OpenApiResponse(description="Juego añadido correctamente"),
            400: OpenApiResponse(description="Juego inválido o inexistente en Twitch"),
            404: OpenApiResponse(description="Usuario no encontrado"),
            409: OpenApiResponse(description="El juego ya está en los favoritos del usuario"),
        },
    )
    def post(self, request, user_id: int):
        try:
            user = _get_user_or_404(user_id)
            serializer = AddFavoriteGameSerializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            game_info = serializer.validated_data["game"]
            normalized = game_info["name"].lower()

            if FavoriteGame.objects.filter(user=user, normalized_name=normalized).exists():
                raise ConflictError(
                    f"El juego '{game_info['name']}' ya está en los favoritos del usuario."
                )

            FavoriteGame.objects.create(
                user=user,
                game_name=game_info["name"],
                normalized_name=normalized,
                twitch_game_id=game_info.get("twitch_game_id", ""),
            )
            user = _get_user_or_404(user.id)
            return Response(
                {
                    "message": f"Juego '{game_info['name']}' añadido a favoritos.",
                    "added": game_info,
                    "preferences": serialize_user_preferences_response(user),
                },
                status=status.HTTP_201_CREATED,
            )
        except (ValidationError, DomainAPIError, IntegrityError):
            raise
        except Exception as exc:
            logger.exception("Error inesperado al añadir juego al usuario %s.", user_id)
            raise DomainAPIError("Error inesperado al añadir el juego favorito.") from exc


class UserFavoriteGameDeleteView(APIView):

    @extend_schema(
        tags=["Preferencias"],
        summary="Eliminar un juego favorito individual",
        responses={
            200: OpenApiResponse(description="Juego eliminado de favoritos"),
            404: OpenApiResponse(description="Usuario o juego favorito no encontrado"),
        },
    )
    def delete(self, request, user_id: int, game_name: str):
        try:
            user = _get_user_or_404(user_id)
            normalized = game_name.strip().lower()
            deleted_count, _ = FavoriteGame.objects.filter(
                user=user, normalized_name=normalized
            ).delete()
            if deleted_count == 0:
                raise ResourceNotFoundError(
                    f"El juego '{game_name}' no está en los favoritos del usuario {user_id}."
                )

            user = _get_user_or_404(user.id)
            return Response(
                {
                    "message": f"Juego '{game_name}' eliminado de favoritos.",
                    "preferences": serialize_user_preferences_response(user),
                },
                status=status.HTTP_200_OK,
            )
        except DomainAPIError:
            raise
        except Exception as exc:
            logger.exception("Error inesperado al eliminar juego del usuario %s.", user_id)
            raise DomainAPIError("Error inesperado al eliminar el juego favorito.") from exc


class UserFavoritesTwitchContentView(APIView):

    @extend_schema(
        tags=["Twitch", "Preferencias"],
        summary="Obtener información y contenido de Twitch de los streamers favoritos del usuario",
        description=(
            "Consulta los streamers favoritos del usuario almacenados en MySQL y recupera "
            "desde la API de Twitch su estado en directo, perfil, vídeos recientes y clips."
        ),
        parameters=[
            OpenApiParameter(name="videos", type=OpenApiTypes.INT, required=False, description="Vídeos por streamer (1-10, por defecto 3)."),
            OpenApiParameter(name="clips", type=OpenApiTypes.INT, required=False, description="Clips por streamer (1-10, por defecto 3)."),
        ],
        responses={
            200: OpenApiResponse(description="Contenido de Twitch de los streamers favoritos"),
            404: OpenApiResponse(description="Usuario no encontrado"),
            502: OpenApiResponse(description="Error al comunicarse con Twitch"),
        },
    )
    def get(self, request, user_id: int):
        try:
            user = _get_user_or_404(user_id)

            def _parse_limit(param: str, default: int) -> int:
                raw = request.query_params.get(param)
                if not raw:
                    return default
                try:
                    val = int(raw)
                except ValueError as exc:
                    raise BadRequestError(f"El parámetro '{param}' debe ser un entero.") from exc
                if val < 1 or val > 10:
                    raise BadRequestError(f"El parámetro '{param}' debe estar entre 1 y 10.")
                return val

            videos_limit = _parse_limit("videos", 3)
            clips_limit = _parse_limit("clips", 3)

            logins = [s.streamer_login for s in user.favorite_streamers.all()]
            favorites_content = twitch_service.get_favorites_content(
                streamer_logins=logins,
                video_limit=videos_limit,
                clip_limit=clips_limit,
            )

            return Response(
                {
                    "user": {
                        "id": user.id,
                        "nombre": user.nombre,
                        "email": user.email,
                    },
                    "mode": "mock" if twitch_service.is_mock_mode() else "live",
                    "favorites_count": len(favorites_content),
                    "favorites_content": favorites_content,
                },
                status=status.HTTP_200_OK,
            )
        except DomainAPIError:
            raise
        except Exception as exc:
            logger.exception("Error inesperado al obtener contenido de favoritos del usuario %s.", user_id)
            raise DomainAPIError("Error inesperado al consultar los favoritos en Twitch.") from exc
