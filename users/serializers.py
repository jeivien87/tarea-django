from typing import Any

from rest_framework import serializers

from core.exceptions import TwitchNotFoundError
from core.serializers import StrictFieldsMixin
from twitch_integration.services import twitch_service
from users.models import FavoriteGame, FavoriteStreamer, UserProfile


class PreferencesOutputSerializer(serializers.Serializer):
    favorite_streamers = serializers.ListField(child=serializers.CharField())
    favorite_games = serializers.ListField(child=serializers.CharField())


class StreamerDetailItemSerializer(serializers.Serializer):
    login = serializers.CharField()
    display_name = serializers.CharField()
    twitch_id = serializers.CharField()
    url = serializers.URLField()


class GameDetailItemSerializer(serializers.Serializer):
    name = serializers.CharField()
    twitch_game_id = serializers.CharField()


class UserReadSerializer(serializers.ModelSerializer):

    preferences = serializers.SerializerMethodField()

    class Meta:
        model = UserProfile
        fields = ("id", "nombre", "email", "preferences", "created_at", "updated_at")
        read_only_fields = fields

    def get_preferences(self, obj: UserProfile) -> dict[str, list[str]]:
        return {
            "favorite_streamers": [s.streamer_login for s in obj.favorite_streamers.all()],
            "favorite_games": [g.game_name for g in obj.favorite_games.all()],
        }


class PreferencesInputSerializer(StrictFieldsMixin, serializers.Serializer):

    favorite_streamers = serializers.ListField(
        child=serializers.CharField(min_length=1, max_length=100, trim_whitespace=True),
        required=False,
        default=list,
        max_length=30,
    )
    favorite_games = serializers.ListField(
        child=serializers.CharField(min_length=1, max_length=150, trim_whitespace=True),
        required=False,
        default=list,
        max_length=30,
    )

    def validate_favorite_streamers(self, value: list[str]) -> list[dict[str, str]]:
        validated: list[dict[str, str]] = []
        seen: set[str] = set()
        errors: list[str] = []

        for raw_name in value:
            try:
                info = twitch_service.validate_streamer(raw_name)
            except TwitchNotFoundError as exc:
                errors.append(exc.message)
                continue
            login_key = info["login"].lower()
            if login_key not in seen:
                seen.add(login_key)
                validated.append(info)

        if errors:
            raise serializers.ValidationError(errors)
        return validated

    def validate_favorite_games(self, value: list[str]) -> list[dict[str, str]]:
        validated: list[dict[str, str]] = []
        seen: set[str] = set()
        errors: list[str] = []

        for raw_game in value:
            try:
                info = twitch_service.validate_game(raw_game)
            except TwitchNotFoundError as exc:
                errors.append(exc.message)
                continue
            key = info["name"].lower()
            if key not in seen:
                seen.add(key)
                validated.append(info)

        if errors:
            raise serializers.ValidationError(errors)
        return validated


class UserCreateSerializer(StrictFieldsMixin, serializers.Serializer):

    nombre = serializers.CharField(min_length=2, max_length=120, trim_whitespace=True)
    email = serializers.EmailField(max_length=254)
    preferences = PreferencesInputSerializer(required=False)

    def validate_nombre(self, value: str) -> str:
        clean = value.strip()
        if len(clean) < 2:
            raise serializers.ValidationError("El nombre debe tener al menos 2 caracteres.")
        return clean

    def validate_email(self, value: str) -> str:
        return value.strip().lower()


class UserBulkCreateSerializer(StrictFieldsMixin, serializers.Serializer):

    users = serializers.ListField(
        child=UserCreateSerializer(),
        allow_empty=False,
        max_length=50,
    )

    def validate_users(self, value: list[dict[str, Any]]) -> list[dict[str, Any]]:
        seen_emails: set[str] = set()
        duplicates: list[str] = []
        for item in value:
            email = item["email"]
            if email in seen_emails:
                duplicates.append(email)
            seen_emails.add(email)
        if duplicates:
            raise serializers.ValidationError(
                f"Hay correos duplicados dentro del mismo lote: {', '.join(sorted(set(duplicates)))}."
            )
        return value


class UserUpdateSerializer(StrictFieldsMixin, serializers.Serializer):

    nombre = serializers.CharField(min_length=2, max_length=120, trim_whitespace=True, required=False)
    email = serializers.EmailField(max_length=254, required=False)
    preferences = PreferencesInputSerializer(required=False)

    def validate_nombre(self, value: str) -> str:
        clean = value.strip()
        if len(clean) < 2:
            raise serializers.ValidationError("El nombre debe tener al menos 2 caracteres.")
        return clean

    def validate_email(self, value: str) -> str:
        return value.strip().lower()

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        if not attrs:
            raise serializers.ValidationError(
                "Debe proporcionar al menos un campo válido para actualizar (nombre, email o preferences)."
            )
        if not self.partial:
            missing = [f for f in ("nombre", "email") if f not in attrs]
            if missing:
                raise serializers.ValidationError(
                    {field: ["Este campo es obligatorio en peticiones PUT completas."] for field in missing}
                )
        return attrs


class AddFavoriteStreamerSerializer(StrictFieldsMixin, serializers.Serializer):

    streamer = serializers.CharField(min_length=1, max_length=100, trim_whitespace=True)

    def validate_streamer(self, value: str) -> dict[str, str]:
        try:
            return twitch_service.validate_streamer(value)
        except TwitchNotFoundError as exc:
            raise serializers.ValidationError(exc.message) from exc


class AddFavoriteGameSerializer(StrictFieldsMixin, serializers.Serializer):

    game = serializers.CharField(min_length=1, max_length=150, trim_whitespace=True)

    def validate_game(self, value: str) -> dict[str, str]:
        try:
            return twitch_service.validate_game(value)
        except TwitchNotFoundError as exc:
            raise serializers.ValidationError(exc.message) from exc


def replace_user_preferences(user: UserProfile, preferences_data: dict[str, Any]) -> None:
    if "favorite_streamers" in preferences_data:
        user.favorite_streamers.all().delete()
        FavoriteStreamer.objects.bulk_create(
            [
                FavoriteStreamer(
                    user=user,
                    streamer_login=item["login"].lower(),
                    display_name=item["display_name"],
                    twitch_id=item.get("twitch_id", ""),
                )
                for item in preferences_data["favorite_streamers"]
            ]
        )

    if "favorite_games" in preferences_data:
        user.favorite_games.all().delete()
        FavoriteGame.objects.bulk_create(
            [
                FavoriteGame(
                    user=user,
                    game_name=item["name"],
                    normalized_name=item["name"].lower(),
                    twitch_game_id=item.get("twitch_game_id", ""),
                )
                for item in preferences_data["favorite_games"]
            ]
        )


def serialize_user_preferences_response(user: UserProfile) -> dict[str, Any]:
    streamers = list(user.favorite_streamers.all())
    games = list(user.favorite_games.all())
    return {
        "favorite_streamers": [s.streamer_login for s in streamers],
        "favorite_games": [g.game_name for g in games],
        "streamers_detail": [
            {
                "login": s.streamer_login,
                "display_name": s.display_name,
                "twitch_id": s.twitch_id,
                "url": f"https://www.twitch.tv/{s.streamer_login}",
            }
            for s in streamers
        ],
        "games_detail": [
            {
                "name": g.game_name,
                "twitch_game_id": g.twitch_game_id,
            }
            for g in games
        ],
    }
