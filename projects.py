from flask import Blueprint, jsonify, request
from flask_jwt_extended import jwt_required, get_jwt_identity

from app import db
from models import User, Project
from storage_utils import (
    collect_project_paths,
    delete_storage_files,
)


projects_bp = Blueprint(
    "projects",
    __name__,
    url_prefix="/api/projects",
)


def serialize_project(project):
    return {
        "id": project.id,
        "name": project.name,
        "description": project.description or "",
        "created_at": project.created_at.isoformat(),
        "updated_at": project.updated_at.isoformat(),
        "asset_count": len(project.assets),
        "processed_count": sum(
            len(asset.versions)
            for asset in project.assets
        ),
        "storage_used": sum(
            asset.size + sum(
                version.size
                for version in asset.versions
            )
            for asset in project.assets
        ),
    }


def owned_project(project_id):
    return Project.query.filter_by(
        id=project_id,
        user_id=get_jwt_identity(),
    ).first()


def validate_project(data):
    if not isinstance(data, dict):
        return None, "Invalid request data."

    name = data.get("name", "")
    description = data.get("description", "")

    if not isinstance(name, str):
        return None, "Invalid project name."

    if not isinstance(description, str):
        return None, "Invalid project description."

    name = name.strip()
    description = description.strip()

    if not name or len(name) > 150:
        return None, "Please enter a valid project name."

    if len(description) > 2000:
        return None, "Description is too long."

    return {
        "name": name,
        "description": description,
    }, None


@projects_bp.get("")
@jwt_required()
def get_projects():
    projects = Project.query.filter_by(
        user_id=get_jwt_identity()
    ).order_by(
        Project.created_at.desc(),
        Project.id,
    ).all()

    return jsonify({
        "projects": [
            serialize_project(project)
            for project in projects
        ]
    }), 200


@projects_bp.get("/<project_id>")
@jwt_required()
def get_project(project_id):
    project = owned_project(project_id)

    if not project:
        return jsonify({
            "error": "Project not found."
        }), 404

    return jsonify({
        "project": serialize_project(project)
    }), 200


@projects_bp.post("")
@jwt_required()
def create_project():
    data, error = validate_project(
        request.get_json(silent=True)
    )

    if error:
        return jsonify({"error": error}), 400

    user = db.session.get(
        User,
        get_jwt_identity(),
    )

    if not user:
        return jsonify({
            "error": "User not found."
        }), 404

    project = Project(
        user=user,
        name=data["name"],
        description=data["description"],
    )

    db.session.add(project)
    db.session.commit()

    return jsonify({
        "project": serialize_project(project)
    }), 201


@projects_bp.put("/<project_id>")
@jwt_required()
def update_project(project_id):
    project = owned_project(project_id)

    if not project:
        return jsonify({
            "error": "Project not found."
        }), 404

    data, error = validate_project(
        request.get_json(silent=True)
    )

    if error:
        return jsonify({"error": error}), 400

    project.name = data["name"]
    project.description = data["description"]

    db.session.commit()

    return jsonify({
        "project": serialize_project(project)
    }), 200


@projects_bp.delete("/<project_id>")
@jwt_required()
def delete_project(project_id):
    project = owned_project(project_id)

    if not project:
        return jsonify({
            "error": "Project not found."
        }), 404

    storage_paths = collect_project_paths(project)

    deleted_assets = len(project.assets)

    deleted_versions = sum(
        len(asset.versions)
        for asset in project.assets
    )

    try:
        db.session.delete(project)
        db.session.commit()

    except Exception:
        db.session.rollback()

        return jsonify({
            "error": "Unable to delete project."
        }), 500

    failed_count = delete_storage_files(
        storage_paths
    )

    response = {
        "message": "Project deleted successfully.",
        "deleted_assets": deleted_assets,
        "deleted_versions": deleted_versions,
    }

    if failed_count:
        response["warning"] = (
            "Some physical files could not be deleted."
        )
        response["cleanup_failed_count"] = failed_count

    return jsonify(response), 200