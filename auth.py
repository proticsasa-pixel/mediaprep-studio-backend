
import re
from datetime import datetime, timezone

from flask import Blueprint, jsonify, request
from flask_jwt_extended import (
    create_access_token,
    get_jwt_identity,
    get_jwt,
    jwt_required,
)
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app import db
from models import User, RevokedToken
from profiles import create_default_profiles

auth_bp = Blueprint("auth", __name__, url_prefix="/api/auth")


def serialize_user(user):
    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "created_at": user.created_at.isoformat(),
    }


@auth_bp.post("/register")
def register():
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({"error": "Invalid request data."}), 400

    name = data.get("name", "")
    email = data.get("email", "")
    password = data.get("password", "")

    if not all(isinstance(value, str) for value in (name, email, password)):
        return jsonify({"error": "Invalid input."}), 400

    name = name.strip()
    email = email.strip().lower()

    if not name or len(name) > 120:
        return jsonify({"error": "Please enter a valid name."}), 400

    if len(email) > 255 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        return jsonify({"error": "Please enter a valid email address."}), 400

    if not 8 <= len(password) <= 128:
        return jsonify({"error": "Password must contain 8 to 128 characters."}), 400

    existing_user = User.query.filter_by(email=email).first()

    if existing_user:
        return jsonify({"error": "An account with this email already exists."}), 409

    user = User(name=name, email=email)
    user.set_password(password)

    db.session.add(user)

    try:
        create_default_profiles(user)
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify({"error": "Unable to create account."}), 409

    access_token = create_access_token(identity=user.id)

    return (
        jsonify(
            {
                "message": "Account created successfully.",
                "access_token": access_token,
                "user": serialize_user(user),
            }
        ),
        201,
    )


@auth_bp.post("/login")
def login():
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({"error": "Invalid request data."}), 400

    email = data.get("email", "")
    password = data.get("password", "")

    if not isinstance(email, str) or not isinstance(password, str):
        return jsonify({"error": "Invalid input."}), 400

    email = email.strip().lower()

    if len(email) > 255 or len(password) > 128:
        return jsonify({"error": "Invalid email or password."}), 401

    user = User.query.filter_by(email=email).first()

    if not user or not user.check_password(password):
        return jsonify({"error": "Invalid email or password."}), 401

    access_token = create_access_token(identity=user.id)

    return (
        jsonify(
            {
                "message": "Login successful.",
                "access_token": access_token,
                "user": serialize_user(user),
            }
        ),
        200,
    )


@auth_bp.get("/me")
@jwt_required()
def get_current_user():
    user_id = get_jwt_identity()
    user = db.session.get(User, user_id)

    if not user:
        return jsonify({"error": "User not found."}), 404

    return jsonify({"user": serialize_user(user)}), 200


@auth_bp.post("/logout")
@jwt_required()
def logout():
    token = get_jwt()

    revoked_token = RevokedToken(
        jti=token["jti"],
        expires_at=datetime.fromtimestamp(
            token["exp"], tz=timezone.utc
        ),
    )

    try:
        db.session.add(revoked_token)
        db.session.commit()

    except IntegrityError:
        db.session.rollback()

        if not db.session.get(RevokedToken, token["jti"]):
            return jsonify({"error": "Unable to log out."}), 500

    except SQLAlchemyError:
        db.session.rollback()
        return jsonify({"error": "Unable to log out."}), 500

    return jsonify({"message": "Logout successful."}), 200
