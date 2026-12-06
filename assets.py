
import warnings
from pathlib import Path
from uuid import uuid4

from flask import Blueprint, jsonify, request, send_file
from flask_jwt_extended import jwt_required, get_jwt_identity
from PIL import Image, UnidentifiedImageError
from werkzeug.utils import secure_filename

from app import db
from models import Project, ImageAsset


assets_bp = Blueprint(
    "assets",
    __name__,
    url_prefix="/api"
)


STORAGE_ROOT = Path(__file__).resolve().parent / "storage"

MAX_FILE_SIZE = 20 * 1024 * 1024
MAX_IMAGE_DIMENSION = 8192
MAX_IMAGE_PIXELS = 32_000_000

ALLOWED_FORMATS = {
    "JPEG": ("jpg", "image/jpeg"),
    "PNG": ("png", "image/png"),
    "WEBP": ("webp", "image/webp"),
}


def serialize_asset(asset):
    return {
        "id": asset.id,
        "project_id": asset.project_id,
        "name": asset.name,
        "type": asset.mime_type,
        "size": asset.size,
        "width": asset.width,
        "height": asset.height,
        "created_at": asset.created_at.isoformat(),
        "url": f"/api/assets/{asset.id}/file",
        "versions": [
            {
                "id": version.id,
                "name": version.name,
                "type": version.mime_type,
                "size": version.size,
                "width": version.width,
                "height": version.height,
                "created_at": version.created_at.isoformat(),
                "url": f"/api/versions/{version.id}/file",
            }
            for version in asset.versions
        ],
    }


def owned_project(project_id):
    return Project.query.filter_by(
        id=project_id,
        user_id=get_jwt_identity(),
    ).first()


def owned_asset(asset_id):
    return ImageAsset.query.join(Project).filter(
        ImageAsset.id == asset_id,
        Project.user_id == get_jwt_identity(),
    ).first()


def resolve_storage_path(storage_path):
    path = (STORAGE_ROOT / storage_path).resolve()

    if not path.is_relative_to(STORAGE_ROOT.resolve()):
        raise ValueError("Invalid storage path.")

    return path


def validate_image(upload):
    upload.stream.seek(0, 2)
    size = upload.stream.tell()
    upload.stream.seek(0)

    if size == 0:
        return None, "The uploaded file is empty."

    if size > MAX_FILE_SIZE:
        return None, "Image exceeds the 20 MB limit."

    try:
        with warnings.catch_warnings():
            warnings.simplefilter(
                "error",
                Image.DecompressionBombWarning,
            )

            with Image.open(upload.stream) as image:
                image_format = image.format
                width, height = image.size

                if image_format not in ALLOWED_FORMATS:
                    return None, "Unsupported image format."

                if (
                    width > MAX_IMAGE_DIMENSION
                    or height > MAX_IMAGE_DIMENSION
                    or width * height > MAX_IMAGE_PIXELS
                ):
                    return None, "Image dimensions exceed the allowed limit."

                if getattr(image, "n_frames", 1) > 1:
                    return None, "Animated images are not supported."

                image.verify()

            upload.stream.seek(0)

            with Image.open(upload.stream) as image:
                image.load()

    except (
        UnidentifiedImageError,
        OSError,
        ValueError,
        SyntaxError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
    ):
        return None, "Invalid or corrupted image."

    finally:
        upload.stream.seek(0)

    extension, mime_type = ALLOWED_FORMATS[image_format]

    return {
        "size": size,
        "width": width,
        "height": height,
        "extension": extension,
        "mime_type": mime_type,
    }, None


@assets_bp.get("/projects/<project_id>/assets")
@jwt_required()
def get_assets(project_id):
    project = owned_project(project_id)

    if not project:
        return jsonify({
            "error": "Project not found."
        }), 404

    assets = ImageAsset.query.filter_by(
        project_id=project.id
    ).order_by(
        ImageAsset.created_at.desc()
    ).all()

    return jsonify({
        "assets": [
            serialize_asset(asset)
            for asset in assets
        ]
    }), 200


@assets_bp.post("/projects/<project_id>/assets")
@jwt_required()
def upload_asset(project_id):
    project = owned_project(project_id)

    if not project:
        return jsonify({
            "error": "Project not found."
        }), 404

    upload = request.files.get("file")

    if not upload or not upload.filename:
        return jsonify({
            "error": "No image selected."
        }), 400

    metadata, error = validate_image(upload)

    if error:
        return jsonify({"error": error}), 400

    safe_name = secure_filename(upload.filename)
    stem = Path(safe_name).stem[:200] or "image"

    filename = (
        f"{stem}.{metadata['extension']}"
    )

    asset_id = str(uuid4())

    relative_path = (
        Path("originals")
        / project.user_id
        / project.id
        / f"{asset_id}.{metadata['extension']}"
    )

    file_path = resolve_storage_path(relative_path)

    try:
        file_path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        upload.save(file_path)

        asset = ImageAsset(
            id=asset_id,
            project=project,
            name=filename,
            storage_path=relative_path.as_posix(),
            mime_type=metadata["mime_type"],
            size=metadata["size"],
            width=metadata["width"],
            height=metadata["height"],
        )

        db.session.add(asset)
        db.session.commit()

    except Exception:
        db.session.rollback()
        file_path.unlink(missing_ok=True)

        return jsonify({
            "error": "Unable to save image."
        }), 500

    return jsonify({
        "asset": serialize_asset(asset)
    }), 201


@assets_bp.get("/assets/<asset_id>")
@jwt_required()
def get_asset(asset_id):
    asset = owned_asset(asset_id)

    if not asset:
        return jsonify({
            "error": "Image not found."
        }), 404

    return jsonify({
        "asset": serialize_asset(asset)
    }), 200


@assets_bp.get("/assets/<asset_id>/file")
@jwt_required()
def get_asset_file(asset_id):
    asset = owned_asset(asset_id)

    if not asset:
        return jsonify({
            "error": "Image not found."
        }), 404

    file_path = resolve_storage_path(
        asset.storage_path
    )

    if not file_path.is_file():
        return jsonify({
            "error": "Image file not found."
        }), 404

    download = request.args.get("download") == "1"

    response = send_file(
        file_path,
        mimetype=asset.mime_type,
        as_attachment=download,
        download_name=asset.name,
    )

    response.headers["Cache-Control"] = "private, no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"

    return response


@assets_bp.delete("/assets/<asset_id>")
@jwt_required()
def delete_asset(asset_id):
    asset = owned_asset(asset_id)

    if not asset:
        return jsonify({
            "error": "Image not found."
        }), 404

    if asset.versions:
        return jsonify({
            "error": "Remove processed versions before deleting this image."
        }), 409

    file_path = resolve_storage_path(
        asset.storage_path
    )

    try:
        db.session.delete(asset)
        db.session.commit()

    except Exception:
        db.session.rollback()

        return jsonify({
            "error": "Unable to delete image."
        }), 500

    try:
        file_path.unlink(missing_ok=True)

    except OSError:
        return jsonify({
            "message": "Image record deleted.",
            "warning": "Physical file cleanup failed.",
        }), 200

    return jsonify({
        "message": "Image deleted successfully."
    }), 200
