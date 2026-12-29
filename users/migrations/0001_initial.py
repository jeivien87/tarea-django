import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
    ]

    operations = [
        migrations.CreateModel(
            name='UserProfile',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('nombre', models.CharField(max_length=120)),
                ('email', models.EmailField(max_length=254, unique=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
            ],
            options={
                'verbose_name': 'Usuario',
                'verbose_name_plural': 'Usuarios',
                'db_table': 'users',
                'ordering': ['id'],
            },
        ),
        migrations.CreateModel(
            name='FavoriteStreamer',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('streamer_login', models.CharField(max_length=100)),
                ('display_name', models.CharField(max_length=120)),
                ('twitch_id', models.CharField(blank=True, default='', max_length=64)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('user', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='favorite_streamers', to='users.userprofile')),
            ],
            options={
                'verbose_name': 'Streamer favorito',
                'verbose_name_plural': 'Streamers favoritos',
                'db_table': 'user_favorite_streamers',
                'ordering': ['id'],
                'constraints': [models.UniqueConstraint(fields=('user', 'streamer_login'), name='unique_user_favorite_streamer')],
            },
        ),
        migrations.CreateModel(
            name='FavoriteGame',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('game_name', models.CharField(max_length=150)),
                ('normalized_name', models.CharField(max_length=150)),
                ('twitch_game_id', models.CharField(blank=True, default='', max_length=64)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('user', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='favorite_games', to='users.userprofile')),
            ],
            options={
                'verbose_name': 'Juego favorito',
                'verbose_name_plural': 'Juegos favoritos',
                'db_table': 'user_favorite_games',
                'ordering': ['id'],
                'constraints': [models.UniqueConstraint(fields=('user', 'normalized_name'), name='unique_user_favorite_game')],
            },
        ),
    ]
