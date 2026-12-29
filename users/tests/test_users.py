from django.test import override_settings
from rest_framework import status
from rest_framework.test import APITestCase

from users.models import UserProfile


@override_settings(TWITCH_MOCK_MODE=True, API_AUTH_TOKEN="super-secret-test-token")
class UserAPITestCase(APITestCase):

    def setUp(self) -> None:
        self.user = UserProfile.objects.create(nombre="Leo", email="messi@gmail.com")

    def test_health_check_returns_ok(self):
        response = self.client.get("/api/health/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["status"], "ok")
        self.assertTrue(response.data["database_connected"])

    def test_list_users_returns_all_users(self):
        response = self.client.get("/api/users/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["users"][0]["nombre"], "Leo")

    def test_create_user_with_valid_preferences(self):
        payload = {
            "nombre": "Jose",
            "email": "jvalencia@gmail.com",
            "preferences": {
                "favorite_streamers": ["rubius", "ibai"],
                "favorite_games": ["Fortnite", "Minecraft"],
            },
        }
        response = self.client.post("/api/users/", payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["user"]["nombre"], "Jose")
        self.assertEqual(
            response.data["user"]["preferences"]["favorite_streamers"],
            ["rubius", "ibai"],
        )
        self.assertEqual(
            response.data["user"]["preferences"]["favorite_games"],
            ["Fortnite", "Minecraft"],
        )

    def test_create_user_rejects_id_override(self):
        payload = {
            "id": 999,
            "nombre": "Intruso",
            "email": "intruso@gmail.com",
        }
        response = self.client.post("/api/users/", payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertTrue(response.data["error"])
        self.assertIn("id", response.data["details"])

    def test_create_user_rejects_unknown_fields(self):
        payload = {
            "nombre": "Test",
            "email": "test@gmail.com",
            "rol_secreto": "superadmin",
        }
        response = self.client.post("/api/users/", payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("campos_no_permitidos", response.data["details"])

    def test_create_user_duplicate_email_returns_409(self):
        payload = {
            "nombre": "Otro Leo",
            "email": "MESSI@gmail.com",
        }
        response = self.client.post("/api/users/", payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)

    def test_bulk_create_users_atomic_success(self):
        payload = {
            "users": [
                {
                    "nombre": "Zlatan",
                    "email": "zibra@gmail.com",
                    "preferences": {
                        "favorite_streamers": ["elzeein"],
                        "favorite_games": ["Minecraft"],
                    },
                },
                {
                    "nombre": "Kilian",
                    "email": "mbappe@gmail.com",
                    "preferences": {
                        "favorite_streamers": ["dmarino"],
                        "favorite_games": ["Fortnite"],
                    },
                },
            ]
        }
        response = self.client.post("/api/users/bulk/", payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["count"], 2)
        self.assertEqual(UserProfile.objects.count(), 3)

    def test_bulk_create_rolls_back_on_duplicate_in_batch(self):
        payload = {
            "users": [
                {"nombre": "Uno", "email": "dup@gmail.com"},
                {"nombre": "Dos", "email": "dup@gmail.com"},
            ]
        }
        response = self.client.post("/api/users/bulk/", payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(UserProfile.objects.count(), 1)

    def test_get_user_not_found_returns_404(self):
        response = self.client.get("/api/users/99999/")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertTrue(response.data["error"])

    def test_put_user_rejects_id_overwrite_and_unknown_fields(self):
        response = self.client.put(
            f"/api/users/{self.user.id}/",
            {"id": 123, "nombre": "Leo", "email": "messi@gmail.com", "extra": "nope"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("id", response.data["details"])
        self.assertIn("campos_no_permitidos", response.data["details"])

    def test_patch_user_updates_only_provided_field(self):
        response = self.client.patch(
            f"/api/users/{self.user.id}/",
            {"nombre": "Lionel Messi"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["user"]["nombre"], "Lionel Messi")
        self.assertEqual(response.data["user"]["email"], "messi@gmail.com")

    def test_authorized_update_requires_valid_token(self):
        resp_no_header = self.client.put(
            f"/api/users/{self.user.id}/authorized/",
            {"nombre": "Zinedine"},
            format="json",
        )
        self.assertEqual(resp_no_header.status_code, status.HTTP_401_UNAUTHORIZED)

        resp_wrong = self.client.put(
            f"/api/users/{self.user.id}/authorized/",
            {"nombre": "Zinedine"},
            format="json",
            HTTP_AUTHORIZATION="Bearer wrong-token",
        )
        self.assertEqual(resp_wrong.status_code, status.HTTP_401_UNAUTHORIZED)

        resp_ok = self.client.put(
            f"/api/users/{self.user.id}/authorized/",
            {"nombre": "Zinedine", "email": "zidane@gmail.com"},
            format="json",
            HTTP_AUTHORIZATION="Bearer super-secret-test-token",
        )
        self.assertEqual(resp_ok.status_code, status.HTTP_200_OK)
        self.assertEqual(resp_ok.data["user"]["nombre"], "Zinedine")

    def test_delete_user_succeeds_and_returns_404_afterwards(self):
        resp = self.client.delete(f"/api/users/{self.user.id}/")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertFalse(UserProfile.objects.filter(pk=self.user.id).exists())

        resp_again = self.client.delete(f"/api/users/{self.user.id}/")
        self.assertEqual(resp_again.status_code, status.HTTP_404_NOT_FOUND)
