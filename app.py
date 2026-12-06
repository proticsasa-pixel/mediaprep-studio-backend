import os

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


app.register_blueprint(auth_bp)
app.register_blueprint(profiles_bp)
app.register_blueprint(projects_bp)
app.register_blueprint(assets_bp)
app.register_blueprint(versions_bp)