
import os
from datetime import timedelta

from dotenv import load_dotenv
from flask import Flask, jsonify
from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate
from flask_jwt_extended import JWTManager
from flask_cors import CORS
from sqlalchemy import text


load_dotenv()

app = Flask(__name__)

app.config["SQLALCHEMY_DATABASE_URI"] = os.environ[
    "DATABASE_URL"
]

app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

app.config["JWT_SECRET_KEY"] = os.environ[
    "JWT_SECRET_KEY"
]

app.config["JWT_ACCESS_TOKEN_EXPIRES"] = timedelta(minutes=60)

app.config["MAX_CONTENT_LENGTH"] = 25 * 1024 * 1024


db = SQLAlchemy(app)
migrate = Migrate(app, db)
jwt = JWTManager(app)


CORS(
    app,
    resources={
        r"/api/*": {
            "origins": ["http://localhost:5173"]
        }
    },
)


@app.get("/api/health")
def health_check():
    try:
        db.session.execute(text("SELECT 1"))

        return jsonify({
            "application": "MediaPrep Studio",
            "status": "running",
            "database": "connected",
        }), 200

    except Exception:
        db.session.rollback()

        return jsonify({
            "application": "MediaPrep Studio",
            "status": "error",
            "database": "disconnected",
        }), 503


@app.errorhandler(413)
def request_too_large(error):
    return jsonify({
        "error": "The uploaded request is too large."
    }), 413


import models

from auth import auth_bp
from profiles import profiles_bp
from projects import projects_bp
from assets import assets_bp
from versions import versions_bp


@jwt.token_in_blocklist_loader
def check_revoked_token(jwt_header, jwt_payload):
    jti = jwt_payload["jti"]

    return db.session.get(models.RevokedToken, jti) is not None


@jwt.unauthorized_loader
def missing_token_callback(reason):
    return jsonify({
        "error": "Authentication required.",
        "code": "authentication_required",
    }), 401


@jwt.invalid_token_loader
def invalid_token_callback(reason):
    return jsonify({
        "error": "Invalid authentication token.",
        "code": "invalid_token",
    }), 401


@jwt.expired_token_loader
def expired_token_callback(jwt_header, jwt_payload):
    return jsonify({
        "error": "Your session has expired. Please log in again.",
        "code": "token_expired",
    }), 401


@jwt.revoked_token_loader
def revoked_token_callback(jwt_header, jwt_payload):
    return jsonify({
        "error": "Your session has ended. Please log in again.",
        "code": "token_revoked",
    }), 401


app.register_blueprint(auth_bp)
app.register_blueprint(profiles_bp)
app.register_blueprint(projects_bp)
app.register_blueprint(assets_bp)
app.register_blueprint(versions_bp)
