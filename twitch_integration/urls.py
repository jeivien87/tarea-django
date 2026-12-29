from django.urls import path

from twitch_integration.views import (
    TwitchChannelSearchView,
    TwitchGameSearchView,
    TwitchStreamerContentView,
    TwitchStreamerDetailView,
)

urlpatterns = [
    path("search/", TwitchChannelSearchView.as_view(), name="twitch-channel-search"),
    path("games/search/", TwitchGameSearchView.as_view(), name="twitch-game-search"),
    path("streamers/<str:login>/", TwitchStreamerDetailView.as_view(), name="twitch-streamer-detail"),
    path("streamers/<str:login>/content/", TwitchStreamerContentView.as_view(), name="twitch-streamer-content"),
]
