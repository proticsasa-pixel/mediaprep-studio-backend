
from datetime import datetime, timezone
from uuid import uuid4

from werkzeug.security import generate_password_hash, check_password_hash

from app import db


def generate_id():
    return str(uuid4())


def utc_now():
    return datetime.now(timezone.utc)


class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.String(36), primary_key=True, default=generate_id)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(255), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    created_at = db.Column(
        db.DateTime(timezone=True), default=utc_now, nullable=False
    )

    projects = db.relationship(
        "Project", back_populates="user",
        cascade="all, delete-orphan"
    )

    profile_groups = db.relationship(
        "ProfileGroup", back_populates="user",
        cascade="all, delete-orphan"
    )

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


class Project(db.Model):
    __tablename__ = "projects"

    id = db.Column(db.String(36), primary_key=True, default=generate_id)
    user_id = db.Column(
        db.String(36), db.ForeignKey("users.id"),
        nullable=False, index=True
    )
    name = db.Column(db.String(150), nullable=False)
    description = db.Column(db.Text, default="")
    created_at = db.Column(
        db.DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at = db.Column(
        db.DateTime(timezone=True), default=utc_now,
        onupdate=utc_now, nullable=False
    )

    user = db.relationship("User", back_populates="projects")

    assets = db.relationship(
        "ImageAsset", back_populates="project",
        cascade="all, delete-orphan"
    )


class ProfileGroup(db.Model):
    __tablename__ = "profile_groups"

    id = db.Column(db.String(36), primary_key=True, default=generate_id)
    user_id = db.Column(
        db.String(36), db.ForeignKey("users.id"),
        nullable=False, index=True
    )
    name = db.Column(db.String(120), nullable=False)
    description = db.Column(db.Text, default="")
    created_at = db.Column(
        db.DateTime(timezone=True), default=utc_now, nullable=False
    )

    __table_args__ = (
        db.UniqueConstraint("user_id", "name"),
    )

    user = db.relationship("User", back_populates="profile_groups")

    profiles = db.relationship(
        "ImageProfile", back_populates="group",
        cascade="all, delete-orphan"
    )


class ImageProfile(db.Model):
    __tablename__ = "image_profiles"

    id = db.Column(db.String(36), primary_key=True, default=generate_id)
    group_id = db.Column(
        db.String(36), db.ForeignKey("profile_groups.id"),
        nullable=False, index=True
    )
    name = db.Column(db.String(150), nullable=False)
    description = db.Column(db.Text, default="")
    width = db.Column(db.Integer, nullable=False)
    height = db.Column(db.Integer, nullable=False)
    format = db.Column(db.String(10), nullable=False, default="JPG")
    quality = db.Column(db.Integer, nullable=False, default=85)
    created_at = db.Column(
        db.DateTime(timezone=True), default=utc_now, nullable=False
    )

    __table_args__ = (
        db.CheckConstraint("width BETWEEN 1 AND 8192"),
        db.CheckConstraint("height BETWEEN 1 AND 8192"),
        db.CheckConstraint("width * height <= 32000000"),
        db.CheckConstraint("quality BETWEEN 1 AND 100"),
        db.CheckConstraint("format IN ('JPG', 'PNG', 'WEBP')"),
    )

    group = db.relationship("ProfileGroup", back_populates="profiles")


class ImageAsset(db.Model):
    __tablename__ = "image_assets"

    id = db.Column(db.String(36), primary_key=True, default=generate_id)
    project_id = db.Column(
        db.String(36), db.ForeignKey("projects.id"),
        nullable=False, index=True
    )
    name = db.Column(db.String(255), nullable=False)
    storage_path = db.Column(db.String(500), nullable=False, unique=True)
    mime_type = db.Column(db.String(100), nullable=False)
    size = db.Column(db.BigInteger, nullable=False)
    width = db.Column(db.Integer, nullable=False)
    height = db.Column(db.Integer, nullable=False)
    created_at = db.Column(
        db.DateTime(timezone=True), default=utc_now, nullable=False
    )

    project = db.relationship("Project", back_populates="assets")

    versions = db.relationship(
        "ProcessedVersion", back_populates="asset",
        cascade="all, delete-orphan"
    )


class ProcessedVersion(db.Model):
    __tablename__ = "processed_versions"

    id = db.Column(db.String(36), primary_key=True, default=generate_id)
    asset_id = db.Column(
        db.String(36), db.ForeignKey("image_assets.id"),
        nullable=False, index=True
    )
    name = db.Column(db.String(255), nullable=False)
    storage_path = db.Column(db.String(500), nullable=False, unique=True)
    mime_type = db.Column(db.String(100), nullable=False)
    size = db.Column(db.BigInteger, nullable=False)
    width = db.Column(db.Integer, nullable=False)
    height = db.Column(db.Integer, nullable=False)
    created_at = db.Column(
        db.DateTime(timezone=True), default=utc_now, nullable=False
    )

    asset = db.relationship("ImageAsset", back_populates="versions")


class RevokedToken(db.Model):
    __tablename__ = "revoked_tokens"

    jti = db.Column(db.String(36), primary_key=True)

    revoked_at = db.Column(
        db.DateTime(timezone=True),
        default=utc_now,
        nullable=False
    )

    expires_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        index=True
    )
