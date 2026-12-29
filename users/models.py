from django.db import models


class UserProfile(models.Model):

    nombre = models.CharField(max_length=120)
    email = models.EmailField(max_length=254, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "users"
        ordering = ["id"]
        verbose_name = "Usuario"
        verbose_name_plural = "Usuarios"

    def __str__(self) -> str:
        return f"{self.nombre} ({self.email})"


class FavoriteStreamer(models.Model):

    user = models.ForeignKey(
        UserProfile,
        on_delete=models.CASCADE,
        related_name="favorite_streamers",
    )
    streamer_login = models.CharField(max_length=100)
    display_name = models.CharField(max_length=120)
    twitch_id = models.CharField(max_length=64, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "user_favorite_streamers"
        ordering = ["id"]
        verbose_name = "Streamer favorito"
        verbose_name_plural = "Streamers favoritos"
        constraints = [
            models.UniqueConstraint(
                fields=["user", "streamer_login"],
                name="unique_user_favorite_streamer",
            )
        ]

    def __str__(self) -> str:
        return f"{self.user.nombre} -> {self.display_name}"


class FavoriteGame(models.Model):

    user = models.ForeignKey(
        UserProfile,
        on_delete=models.CASCADE,
        related_name="favorite_games",
    )
    game_name = models.CharField(max_length=150)
    normalized_name = models.CharField(max_length=150)
    twitch_game_id = models.CharField(max_length=64, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "user_favorite_games"
        ordering = ["id"]
        verbose_name = "Juego favorito"
        verbose_name_plural = "Juegos favoritos"
        constraints = [
            models.UniqueConstraint(
                fields=["user", "normalized_name"],
                name="unique_user_favorite_game",
            )
        ]

    def __str__(self) -> str:
        return f"{self.user.nombre} -> {self.game_name}"
