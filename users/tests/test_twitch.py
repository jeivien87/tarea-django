from unittest.mock import MagicMock, patch

import requests
from django.test import override_settings
from rest_framework import status
from rest_framework.test import APITestCase

from twitch_integration.services import TwitchService, twitch_service
from users.models import FavoriteStreamer, UserProfile


@override_settings(TWITCH_MOCK_MODE=True)
class TwitchEndpointsTestCase(APITestCase):

    def setUp(self) -> None:
        self.user = UserProfile.objects.create(nombre="Leo", email="leo@gmail.com")
        FavoriteStreamer.objects.create(
            user=self.user,
            streamer_login="ibai",
            display_name="ibai",
            twitch_id="83232866",
        )

    def test_search_channels_requires_query_param(self):
        response = self.client.get("/api/twitch/search/")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_search_channels_returns_matching_streamers(self):
        response = self.client.get("/api/twitch/search/?q=rubius")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertGreaterEqual(response.data["count"], 1)
        self.assertEqual(response.data["streamers"][0]["login"], "rubius")

    def test_search_games_returns_matching_games(self):
        response = self.client.get("/api/twitch/games/search/?q=mine")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["games"][0]["name"], "Minecraft")

    def test_streamer_content_returns_profile_videos_and_clips(self):
        response = self.client.get("/api/twitch/streamers/ibai/content/?videos=2&clips=2")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["streamer"]["login"], "ibai")
        self.assertIsInstance(response.data["videos"], list)
        self.assertIsInstance(response.data["clips"], list)

    def test_streamer_not_found_returns_404(self):
        response = self.client.get("/api/twitch/streamers/no_existe_ningun_canal/")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_user_favorites_twitch_content_endpoint(self):
        response = self.client.get(f"/api/users/{self.user.id}/favorites/twitch/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["favorites_count"], 1)
        self.assertEqual(
            response.data["favorites_content"][0]["streamer"]["login"],
            "ibai",
        )


@override_settings(
    TWITCH_MOCK_MODE=False,
    TWITCH_CLIENT_ID="test-client-id",
    TWITCH_CLIENT_SECRET="test-client-secret",
)
class TwitchTokenCacheAndErrorHandlingTestCase(APITestCase):

    def setUp(self) -> None:
        twitch_service.clear_token_cache()

    def tearDown(self) -> None:
        twitch_service.clear_token_cache()

    @patch("twitch_integration.services.requests.get")
    @patch("twitch_integration.services.requests.post")
    def test_token_is_cached_in_memory_across_multiple_searches(self, mock_post, mock_get):
        oauth_resp = MagicMock()
        oauth_resp.status_code = 200
        oauth_resp.json.return_value = {"access_token": "cached-token-xyz", "expires_in": 3600}
        oauth_resp.raise_for_status.return_value = None
        mock_post.return_value = oauth_resp

        helix_resp = MagicMock()
        helix_resp.status_code = 200
        helix_resp.json.return_value = {
            "data": [
                {
                    "id": "83232866",
                    "display_name": "ibai",
                    "broadcaster_login": "ibai",
                    "game_name": "Just Chatting",
                    "title": "Directo",
                    "is_live": True,
                    "thumbnail_url": "https://example.com/ibai.png",
                }
            ]
        }
        helix_resp.raise_for_status.return_value = None
        mock_get.return_value = helix_resp

        service = TwitchService()
        first = service.search_channels("ibai")
        second = service.search_channels("ibai")
        third = service.search_channels("ibai")

        self.assertEqual(len(first), 1)
        self.assertEqual(len(second), 1)
        self.assertEqual(len(third), 1)
        self.assertEqual(mock_post.call_count, 1)
        self.assertEqual(mock_get.call_count, 3)
        self.assertTrue(service.get_token_cache_status()["cached"])

    @patch("twitch_integration.services.requests.post")
    def test_twitch_connection_error_returns_502(self, mock_post):
        mock_post.side_effect = requests.exceptions.ConnectionError("Network unreachable")
        response = self.client.get("/api/twitch/search/?q=ibai")
        self.assertEqual(response.status_code, status.HTTP_502_BAD_GATEWAY)
        self.assertTrue(response.data["error"])
