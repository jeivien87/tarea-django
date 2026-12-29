# Django Streamers & Twitch API

API RESTful desarrollada con **Django** y **Django REST Framework** para la asignatura *Fundamentos de Backend con Python* (Unidad 4, Universidad Europea).

Evoluciona la práctica de la Unidad 2 (Flask en memoria) hacia una arquitectura profesional y modular conectada a **MySQL**, con validación estricta de datos, caché de tokens OAuth2 de Twitch en memoria, gestión individual de preferencias validadas contra Twitch, documentación interactiva **OpenAPI 3 / Swagger UI** y batería de tests automáticos.

---

## Características principales

- **Arquitectura modular**: separación clara en aplicaciones `config/`, `core/`, `users/` y `twitch_integration/`.
- **Persistencia en MySQL**: modelos relacionales normalizados (`UserProfile`, `FavoriteStreamer`, `FavoriteGame`) con restricciones de unicidad y borrado en cascada.
- **Seguridad con variables de entorno**: todas las credenciales (`DJANGO_SECRET_KEY`, `DB_*`, `API_AUTH_TOKEN`, `TWITCH_CLIENT_ID`, `TWITCH_CLIENT_SECRET`) se cargan desde `.env` (excluido en `.gitignore`). Se incluye `.env.template`.
- **Validación estricta de entrada**: `StrictFieldsMixin` rechaza campos desconocidos y prohíbe enviar o sobrescribir el campo `id`.
- **Integración completa con Twitch (Helix)**:
  - Caché del token OAuth2 en memoria segura para hilos (`threading.Lock`) con control de expiración (`TTL`) y reintento automático ante `401`.
  - Validación real de streamers y juegos contra Twitch antes de guardarlos en MySQL.
  - Consulta de canales, juegos, perfil, estado en directo, vídeos recientes, clips y contenido agregado de los streamers favoritos de un usuario.
  - Modo de respaldo opcional (`TWITCH_MOCK_MODE=True`) para pruebas sin credenciales.
- **Preferencias granulares**: permite añadir o eliminar un streamer o juego individual sin sobrescribir el resto del diccionario.
- **Manejo centralizado de errores**: respuestas JSON consistentes (`400`, `401`, `404`, `409`, `502`, `503`, `500`) en todos los endpoints.
- **Documentación interactiva**: Swagger UI (`/api/docs/`), ReDoc (`/api/redoc/`) y esquema OpenAPI 3 (`/api/schema/`).

---

## Estructura del proyecto

```text
django_twitch_api/
├── config/                    # Configuración de Django, URLs raíz y puente PyMySQL
│   ├── __init__.py
│   ├── settings.py
│   ├── urls.py
│   ├── wsgi.py
│   └── asgi.py
├── core/                      # Excepciones centralizadas, validación estricta y health check
│   ├── exceptions.py
│   ├── serializers.py
│   └── views.py
├── twitch_integration/        # Cliente Twitch Helix con caché de token y vistas de consulta
│   ├── services.py
│   ├── serializers.py
│   ├── views.py
│   └── urls.py
├── users/                     # Modelos MySQL, CRUD usuarios, preferencias y tests automáticos
│   ├── models.py
│   ├── serializers.py
│   ├── views.py
│   ├── urls.py
│   ├── admin.py
│   ├── management/commands/seed_users.py
│   └── tests/
│       ├── test_users.py
│       ├── test_preferences.py
│       └── test_twitch.py
├── .env.template
├── .gitignore
├── manage.py
├── requirements.txt
└── README.md
```

---

## Instalación y puesta en marcha

### 1. Clonar el repositorio y crear el entorno virtual

```bash
git clone https://github.com/jeivien87/tarea-django.git
cd tarea-django
python -m venv .venv
```

Activar el entorno virtual:
- **Windows (PowerShell)**: `.\.venv\Scripts\Activate.ps1`
- **Linux / macOS**: `source .venv/bin/activate`

Instalar dependencias:

```bash
pip install -r requirements.txt
```

### 2. Configurar variables de entorno

Copiar la plantilla `.env.template` a `.env` y rellenar los datos de MySQL y Twitch:

```bash
cp .env.template .env
```

### 3. Crear la base de datos MySQL y aplicar migraciones

```sql
CREATE DATABASE twitch_streamers_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```

```bash
python manage.py makemigrations
python manage.py migrate
python manage.py seed_users
```

### 4. Ejecutar el servidor de desarrollo

```bash
python manage.py runserver
```

- Estado del servicio: `http://127.0.0.1:8000/api/health/`
- Swagger UI interactivo: `http://127.0.0.1:8000/api/docs/`
- Documentación ReDoc: `http://127.0.0.1:8000/api/redoc/`

---

## Endpoints principales

| Método | Ruta | Descripción |
| :--- | :--- | :--- |
| `GET` | `/api/health/` | Comprueba estado del servicio, conexión a MySQL y modo de Twitch |
| `GET` | `/api/users/` | Lista todos los usuarios y sus preferencias |
| `POST` | `/api/users/` | Crea un usuario con validación estricta y preferencias validadas en Twitch |
| `POST` | `/api/users/bulk/` | Crea múltiples usuarios en lote de forma atómica |
| `GET` | `/api/users/<id>/` | Obtiene un usuario por su ID |
| `PUT` / `PATCH` | `/api/users/<id>/` | Actualiza un usuario (impide sobrescribir `id` y rechaza campos extra) |
| `PUT` | `/api/users/<id>/authorized/` | Actualiza un usuario exigiendo cabecera `Authorization: Bearer <API_AUTH_TOKEN>` |
| `DELETE` | `/api/users/<id>/` | Elimina un usuario y sus preferencias en cascada |
| `GET` / `PUT` | `/api/users/<id>/preferences/` | Consulta o reemplaza las preferencias completas validadas contra Twitch |
| `POST` | `/api/users/<id>/preferences/streamers/` | Añade un streamer favorito individual sin sobrescribir los existentes |
| `DELETE` | `/api/users/<id>/preferences/streamers/<login>/` | Elimina un streamer favorito individual |
| `POST` | `/api/users/<id>/preferences/games/` | Añade un juego favorito individual sin sobrescribir los existentes |
| `DELETE` | `/api/users/<id>/preferences/games/<game_name>/` | Elimina un juego favorito individual |
| `GET` | `/api/users/<id>/favorites/twitch/` | Devuelve información en tiempo real y contenido (directo, vídeos, clips) de los streamers favoritos del usuario |
| `GET` | `/api/twitch/search/?q=<texto>` | Busca canales/streamers en Twitch |
| `GET` | `/api/twitch/games/search/?q=<texto>` | Busca juegos y categorías oficiales en Twitch |
| `GET` | `/api/twitch/streamers/<login>/` | Obtiene perfil y estado en directo de un streamer |
| `GET` | `/api/twitch/streamers/<login>/content/` | Obtiene perfil, directo, vídeos recientes y clips destacados de un streamer |

---

## Ejecutar la batería de tests automáticos

```bash
python manage.py test -v 2
```

(Para ejecutar los tests de forma aislada y rápida sin afectar a la base de datos principal, Django crea automáticamente una base de datos temporal de pruebas en MySQL y la destruye al finalizar.)

---

## Autor

**José Manuel Valencia** — Máster Universitario en Desarrollo de Aplicaciones Web (Universidad Europea).
