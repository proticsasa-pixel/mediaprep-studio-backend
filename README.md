# MediaPrep Studio — Backend

MediaPrep Studio is a full-stack application for preparing and organizing images for digital publishing, educational materials and social media. This repository contains the Flask REST API responsible for authentication, persistent project and profile management, image validation and file storage.

## Features

- User registration, login and logout with JWT authentication.
- User-specific projects, profile groups and image profiles with CRUD operations.
- Default IZZI and Social Media profiles, including proportional resizing profiles with automatic height.
- Persistent storage of original images and multiple processed versions.
- Protected image retrieval and downloads.
- Resource ownership checks, project statistics and cascade deletion.
- Server-side token revocation on logout.

Image preparation (Crop, Fit, resizing, format conversion and batch export) is performed in the React frontend using browser Canvas. Pillow is used on the backend for image validation and metadata inspection.

## Technology Stack

- Python 3.13 and Flask
- PostgreSQL and psycopg
- Flask-SQLAlchemy and Flask-Migrate (Alembic)
- Flask-JWT-Extended and Werkzeug password hashing
- Flask-CORS, Pillow and python-dotenv

## Repositories

- [Backend](https://github.com/proticsasa-pixel/mediaprep-studio-backend)
- [Frontend](https://github.com/proticsasa-pixel/mediaprep-studio-frontend)

## Local Setup

### 1. Prerequisites

Install Python 3.13, PostgreSQL and Git. Ensure PostgreSQL is running and that you have a database role with permission to create or access the application database.

### 2. Clone and install dependencies

```bash
git clone https://github.com/proticsasa-pixel/mediaprep-studio-backend.git
cd mediaprep-studio-backend
python3 -m venv venv
source venv/bin/activate
```

Install the dependencies from `requirements.txt` if present:

```bash
pip install -r requirements.txt
```

Alternatively, install the application dependencies directly:

```bash
pip install Flask Flask-SQLAlchemy Flask-Migrate Flask-JWT-Extended Flask-CORS psycopg Pillow python-dotenv
```

### 3. Configure PostgreSQL

Create an empty database using your configured PostgreSQL role:

```bash
createdb mediaprep_studio
```

If your PostgreSQL installation requires explicit host or user arguments, supply the appropriate values for your environment.

### 4. Configure environment variables

Create a `.env` file in the backend root. Example for a password-authenticated local PostgreSQL installation:

```dotenv
DATABASE_URL=postgresql+psycopg://YOUR_USER:YOUR_PASSWORD@localhost:5432/mediaprep_studio
JWT_SECRET_KEY=REPLACE_WITH_A_RANDOM_SECRET
```

For local Unix socket authentication, adapt the database URL to your PostgreSQL socket directory and role. Generate a JWT secret with:

```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

Never commit `.env`, real credentials, JWTs or database backups to Git.

### 5. Apply database migrations

```bash
flask --app app db upgrade
```

New registrations receive default profiles automatically. For existing accounts that need IZZI defaults, the application provides a backfill command:

```bash
flask --app app profiles seed-izzi
```

Review intentionally renamed or deleted defaults before running the backfill on an existing database.

### 6. Start the API

```bash
flask --app app run --port 5000
```

API base URL: `http://127.0.0.1:5000/api`

Verify the database connection and API health:

```bash
curl http://127.0.0.1:5000/api/health
```

Start the frontend separately using its README instructions. The local CORS configuration permits `http://localhost:5173`.

## API Overview

All routes below are relative to `/api`. Protected requests require an `Authorization: Bearer <access_token>` header.

| Method | Route | Purpose |
| --- | --- | --- |
| GET | `/health` | API and database health |
| POST | `/auth/register` | Create account |
| POST | `/auth/login` | Authenticate |
| GET | `/auth/me` | Current user |
| POST | `/auth/logout` | Revoke access token |
| GET, POST | `/profile-groups` | List or create groups |
| PUT, DELETE | `/profile-groups/<id>` | Update or delete group |
| GET, POST | `/profiles` | List or create profiles |
| PUT, DELETE | `/profiles/<id>` | Update or delete profile |
| GET, POST | `/projects` | List or create projects |
| GET, PUT, DELETE | `/projects/<id>` | Retrieve, update or delete project |
| GET, POST | `/projects/<id>/assets` | List or upload originals |
| GET, DELETE | `/assets/<id>` | Retrieve metadata or delete original |
| GET | `/assets/<id>/file` | Retrieve original image |
| GET, POST | `/assets/<id>/versions` | List or upload processed versions |
| GET, DELETE | `/versions/<id>` | Retrieve metadata or delete version |
| GET | `/versions/<id>/file` | Retrieve processed image |

Uploads use multipart form data with the field `file`. File endpoints support protected downloads. Profile duplication is also supported by the API.

## Data Model

- **User** owns projects and profile groups.
- **ProfileGroup** contains image profiles.
- **ImageProfile** defines dimensions, format and quality; height may be null for proportional resizing.
- **Project** contains original image assets.
- **ImageAsset** contains original image metadata and associated processed versions.
- **ProcessedVersion** records a processed image and its storage location.
- **RevokedToken** records revoked JWT identifiers and expiration information.

PostgreSQL stores relational data and file metadata. Image binaries are stored on the local filesystem rather than inside the database.

## Image Storage and Validation

```text
storage/
├── originals/<user_id>/<project_id>/
└── processed/<user_id>/<project_id>/<asset_id>/
```

The backend validates JPG, PNG and WebP images, enforces a 20 MB image size limit, a maximum dimension of 8192 pixels and a maximum area of 32 million pixels. Animated images are not supported. Original images remain separate from processed versions. Protected file endpoints enforce ownership checks.

## Authentication and Authorization

Passwords are hashed before storage. JWT access tokens expire after 60 minutes. Logout revokes the token using a persistent database record. Protected resources are scoped to the authenticated owner. Missing, invalid, expired and revoked tokens are rejected.

## Testing and Current Status

Local manual tests covered registration, login, logout, token rejection, resource ownership, CRUD, uploads, downloads, cascade deletion, database migrations and frontend integration. Cross-account access to another user's project and image files was rejected during regression testing.

The application is prepared for a local General Assembly course demonstration. These checks are not an exhaustive automated test suite or security audit. The setup instructions have not been independently rerun on a clean machine.

## Known Limitations and Future Work

- Production hosting and persistent production storage have not been configured or verified.
- The Flask development server is intended for local development, not production.
- Automatic JWT refresh and cleanup of expired revocation records are not implemented.
- Database operations and filesystem cleanup are not a single atomic transaction; failed cleanup may leave orphaned files.
- Additional automated tests, failure-path tests and security hardening are future work.
- Production configuration will require appropriate CORS origins, HTTPS, secure secrets, database and storage backups, and a production WSGI server.

## Project Context

Developed as a General Assembly full-stack course project, with digital textbook image preparation as its primary use case. The longer-term goal is an internal publishing workflow tool.
