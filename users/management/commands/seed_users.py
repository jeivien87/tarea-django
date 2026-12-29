from django.core.management.base import BaseCommand
from django.db import transaction

from twitch_integration.services import twitch_service
from users.models import UserProfile
from users.serializers import replace_user_preferences

INITIAL_USERS = [
    {
        "nombre": "Leo",
        "email": "messi@gmail.com",
        "favorite_streamers": ["ibai"],
        "favorite_games": ["Minecraft"],
    },
    {
        "nombre": "Cristiano",
        "email": "cr7@gmail.com",
        "favorite_streamers": ["auronplay"],
        "favorite_games": ["Just Chatting"],
    },
    {
        "nombre": "Jose",
        "email": "jvalencia@gmail.com",
        "favorite_streamers": ["rubius", "ibai"],
        "favorite_games": ["Fortnite", "Minecraft"],
    },
]


class Command(BaseCommand):
    help = "Carga los usuarios de ejemplo iniciales en MySQL validando sus preferencias contra Twitch."

    def handle(self, *args, **options):
        created_count = 0
        for item in INITIAL_USERS:
            if UserProfile.objects.filter(email=item["email"]).exists():
                self.stdout.write(f"Usuario ya existente, omitido: {item['email']}")
                continue

            streamers_validated = [
                twitch_service.validate_streamer(s) for s in item["favorite_streamers"]
            ]
            games_validated = [
                twitch_service.validate_game(g) for g in item["favorite_games"]
            ]

            with transaction.atomic():
                user = UserProfile.objects.create(
                    nombre=item["nombre"],
                    email=item["email"],
                )
                replace_user_preferences(
                    user,
                    {
                        "favorite_streamers": streamers_validated,
                        "favorite_games": games_validated,
                    },
                )
                created_count += 1
                self.stdout.write(
                    self.style.SUCCESS(f"Usuario creado: {user.nombre} (ID {user.id})")
                )

        self.stdout.write(
            self.style.SUCCESS(f"Carga inicial completada. Nuevos usuarios creados: {created_count}.")
        )
