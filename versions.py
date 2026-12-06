from pathlib import Path
from uuid import uuid4

from flask import Blueprint, jsonify, request, send_file
from flask_jwt_extended import jwt_required, get_jwt_identity
from werkzeug.utils import secure_filename

from app import db
from models import Project, ImageAsset, ProcessedVersion
from assets import owned_asset, validate_image
from storage_utils import (
    resolve_storage_path,
    delete_storage_files,
)


versions_bp = Blueprint(
    "versions",
    __name__,
    url_prefix="/api",
)


def serialize_version(version):
    return {
        "id": version.id,
        "asset_id": version.asset_id,
        "name": version.name,
        "type": version.mime_type,
        "size": version.size,
        "width": version.width,
        "height": version.height,
        "created_at": version.created_at.isoformat(),
        "url": f"/api/versions/{version.id}/file",
    }


def owned_version(version_id):
    return (
        ProcessedVersion.query
        .join(ImageAsset)
        .join(Project)
        .filter(
            ProcessedVersion.id == version_id,
            Project.user_id == get_jwt_identity(),
        )
        .first()
    )


@versions_bp.get("/assets/<asset_id>/versions")
@jwt_required()
def get_versions(asset_id):
    asset = owned_asset(asset_id)

    if not asset:
        return jsonify({
            "error": "Image not found."
        }), 404

    versions = (
        ProcessedVersion.query
        .filter_by(asset_id=asset.id)
        .order_by(ProcessedVersion.created_at.desc())
        .all()
    )

    return jsonify({
        "versions": [
            serialize_version(version)
            for version in versions
        ]
    }), 200


@versions_bp.post("/assets/<asset_id>/versions")
@jwt_required()
def create_version(asset_id):
    asset = owned_asset(asset_id)

    if not asset:
        return jsonify({
            "error": "Image not found."
        }), 404

    upload = request.files.get("file")

    if not upload or not upload.filename:
        return jsonify({
            "error": "No processed image selected."
        }), 400

    metadata, error = validate_image(upload)

    if error:
        return jsonify({
            "error": error
        }), 400

    safe_name = secure_filename(upload.filename)

    stem = Path(safe_name).stem[:200] or "processed"

    filename = (
        f"{stem}.{metadata['extension']}"
    )

    version_id = str(uuid4())

    relative_path = (
        Path("processed")
        / asset.project.user_id
        / asset.project_id
        / asset.id
        / f"{version_id}.{metadata['extension']}"
    )

    file_path = resolve_storage_path(relative_path)

    try:
        file_path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        upload.save(file_path)

        version = ProcessedVersion(
            id=version_id,
            asset=asset,
            name=filename,
            storage_path=relative_path.as_posix(),
            mime_type=metadata["mime_type"],
            size=metadata["size"],
            width=metadata["width"],
            height=metadata["height"],
        )

        db.session.add(version)
        db.session.commit()

    except Exception:
        db.session.rollback()

        delete_storage_files([
            relative_path.as_posix()
        ])

        return jsonify({
            "error": "Unable to save processed image."
        }), 500

    return jsonify({
        "version": serialize_version(version)
    }), 201


@versions_bp.get("/versions/<version_id>")
@jwt_required()
def get_version(version_id):
    version = owned_version(version_id)

    if not version:
        return jsonify({
            "error": "Processed image not found."
        }), 404

    return jsonify({
        "version": serialize_version(version)
    }), 200


@versions_bp.get("/versions/<version_id>/file")
@jwt_required()
def get_version_file(version_id):
    version = owned_version(version_id)

    if not version:
        return jsonify({
            "error": "Processed image not found."
        }), 404

    file_path = resolve_storage_path(
        version.storage_path
    )

    if not file_path.is_file():
        return jsonify({
            "error": "Processed image file not found."
        }), 404

    download = request.args.get("download") == "1"

    response = send_file(
        file_path,
        mimetype=version.mime_type,
        as_attachment=download,
        download_name=version.name,
    )

    response.headers["Cache-Control"] = (
        "private, no-store"
    )

    response.headers["X-Content-Type-Options"] = (
        "nosniff"
    )

    return response


@versions_bp.delete("/versions/<version_id>")
@jwt_required()
def delete_version(version_id):
    version = owned_version(version_id)

    if not version:
        return jsonify({
            "error": "Processed image not found."
        }), 404

    storage_path = version.storage_path

    try:
        db.session.delete(version)
        db.session.commit()

    except Exception:
        db.session.rollback()

        return jsonify({
            "error": "Unable to delete processed image."
        }), 500

    failed_count = delete_storage_files([
        storage_path
    ])

    response = {
        "message": "Processed image deleted successfully."
    }

    if failed_count:
        response["message"] = (
            "Processed image record deleted."
        )
        response["warning"] = (
            "Physical file cleanup failed."
        )
        response["cleanup_failed_count"] = failed_count

    return jsonify(response), 200