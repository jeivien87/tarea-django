from django.urls import path

from users.views import (
    UserAuthorizedUpdateView,
    UserBulkCreateView,
    UserDetailView,
    UserFavoriteGameAddView,
    UserFavoriteGameDeleteView,
    UserFavoriteStreamerAddView,
    UserFavoriteStreamerDeleteView,
    UserFavoritesTwitchContentView,
    UserListCreateView,
    UserPreferencesView,
)

urlpatterns = [
    path("users/", UserListCreateView.as_view(), name="user-list-create"),
    path("users/bulk/", UserBulkCreateView.as_view(), name="user-bulk-create"),
    path("users/<int:user_id>/", UserDetailView.as_view(), name="user-detail"),
    path(
        "users/<int:user_id>/authorized/",
        UserAuthorizedUpdateView.as_view(),
        name="user-authorized-update",
    ),
    path(
        "users/<int:user_id>/preferences/",
        UserPreferencesView.as_view(),
        name="user-preferences",
    ),
    path(
        "users/<int:user_id>/preferences/streamers/",
        UserFavoriteStreamerAddView.as_view(),
        name="user-favorite-streamer-add",
    ),
    path(
        "users/<int:user_id>/preferences/streamers/<str:streamer_login>/",
        UserFavoriteStreamerDeleteView.as_view(),
        name="user-favorite-streamer-delete",
    ),
    path(
        "users/<int:user_id>/preferences/games/",
        UserFavoriteGameAddView.as_view(),
        name="user-favorite-game-add",
    ),
    path(
        "users/<int:user_id>/preferences/games/<path:game_name>/",
        UserFavoriteGameDeleteView.as_view(),
        name="user-favorite-game-delete",
    ),
    path(
        "users/<int:user_id>/favorites/twitch/",
        UserFavoritesTwitchContentView.as_view(),
        name="user-favorites-twitch-content",
    ),
]
