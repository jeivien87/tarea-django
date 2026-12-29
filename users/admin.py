from django.contrib import admin

from users.models import FavoriteGame, FavoriteStreamer, UserProfile


class FavoriteStreamerInline(admin.TabularInline):
    model = FavoriteStreamer
    extra = 0


class FavoriteGameInline(admin.TabularInline):
    model = FavoriteGame
    extra = 0


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ("id", "nombre", "email", "created_at", "updated_at")
    search_fields = ("nombre", "email")
    inlines = [FavoriteStreamerInline, FavoriteGameInline]


@admin.register(FavoriteStreamer)
class FavoriteStreamerAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "streamer_login", "display_name", "twitch_id")
    search_fields = ("streamer_login", "display_name", "user__nombre")


@admin.register(FavoriteGame)
class FavoriteGameAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "game_name", "twitch_game_id")
    search_fields = ("game_name", "user__nombre")
