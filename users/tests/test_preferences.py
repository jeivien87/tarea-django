from django.test import override_settings
from rest_framework import status
from rest_framework.test import APITestCase

from users.models import FavoriteGame, FavoriteStreamer, UserProfile


@override_settings(TWITCH_MOCK_MODE=True)
class PreferencesAPITestCase(APITestCase):

    def setUp(self) -> None:
        self.user = UserProfile.objects.create(nombre="Cristiano", email="cr7@gmail.com")
        FavoriteStreamer.objects.create(
            user=self.user,
            streamer_login="auronplay",
            display_name="auronplay",
            twitch_id="459331509",
        )
        FavoriteGame.objects.create(
            user=self.user,
            game_name="Just Chatting",
            normalized_name="just chatting",
            twitch_game_id="509658",
        )

    def test_add_individual_streamer_preserves_existing_streamers(self):
        response = self.client.post(
            f"/api/users/{self.user.id}/preferences/streamers/",
            {"streamer": "ibai"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(
            response.data["preferences"]["favorite_streamers"],
            ["auronplay", "ibai"],
        )

    def test_add_nonexistent_streamer_is_rejected(self):
        response = self.client.post(
            f"/api/users/{self.user.id}/preferences/streamers/",
            {"streamer": "streamer_totalmente_inexistente_999"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(self.user.favorite_streamers.count(), 1)

    def test_add_duplicate_streamer_returns_409(self):
        response = self.client.post(
            f"/api/users/{self.user.id}/preferences/streamers/",
            {"streamer": "auronplay"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)

    def test_delete_individual_streamer_without_touching_others(self):
        self.client.post(
            f"/api/users/{self.user.id}/preferences/streamers/",
            {"streamer": "rubius"},
            format="json",
        )
        resp = self.client.delete(
            f"/api/users/{self.user.id}/preferences/streamers/auronplay/"
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.data["preferences"]["favorite_streamers"], ["rubius"])

    def test_add_and_delete_individual_game(self):
        resp_add = self.client.post(
            f"/api/users/{self.user.id}/preferences/games/",
            {"game": "Minecraft"},
            format="json",
        )
        self.assertEqual(resp_add.status_code, status.HTTP_201_CREATED)
        self.assertEqual(
            resp_add.data["preferences"]["favorite_games"],
            ["Just Chatting", "Minecraft"],
        )

        resp_invalid = self.client.post(
            f"/api/users/{self.user.id}/preferences/games/",
            {"game": "JuegoInventadoQueNoExiste123"},
            format="json",
        )
        self.assertEqual(resp_invalid.status_code, status.HTTP_400_BAD_REQUEST)

        resp_del = self.client.delete(
            f"/api/users/{self.user.id}/preferences/games/Just Chatting/"
        )
        self.assertEqual(resp_del.status_code, status.HTTP_200_OK)
        self.assertEqual(resp_del.data["preferences"]["favorite_games"], ["Minecraft"])

    def test_replace_preferences_validates_against_twitch(self):
        resp_bad = self.client.put(
            f"/api/users/{self.user.id}/preferences/",
            {
                "favorite_streamers": ["ibai", "no_existe_xyz"],
                "favorite_games": ["Minecraft"],
            },
            format="json",
        )
        self.assertEqual(resp_bad.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(
            list(self.user.favorite_streamers.values_list("streamer_login", flat=True)),
            ["auronplay"],
        )

        resp_ok = self.client.put(
            f"/api/users/{self.user.id}/preferences/",
            {
                "favorite_streamers": ["ibai", "rubius"],
                "favorite_games": ["Minecraft", "Fortnite"],
            },
            format="json",
        )
        self.assertEqual(resp_ok.status_code, status.HTTP_200_OK)
        self.assertEqual(
            resp_ok.data["preferences"]["favorite_streamers"],
            ["ibai", "rubius"],
        )
