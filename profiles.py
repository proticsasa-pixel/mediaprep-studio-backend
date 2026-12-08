
import click
from flask import Blueprint, jsonify, request
from flask_jwt_extended import jwt_required, get_jwt_identity
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError

from app import db
from models import User, ProfileGroup, ImageProfile


profiles_bp = Blueprint(
    "profiles",
    __name__,
    url_prefix="/api"
)


DEFAULT_SOCIAL_PROFILES = [
    ("Instagram Square Post", 1080, 1080),
    ("Instagram Portrait Post", 1080, 1350),
    ("Instagram Story/Reel", 1080, 1920),
    ("Facebook Landscape Post", 1200, 630),
    ("LinkedIn Landscape Post", 1200, 627),
    ("YouTube Thumbnail", 1280, 720),
]


DEFAULT_IZZI_PROFILES = [
    (776, 446, 'D’n’d Background (adjustable height), Image, Image Compare, Image Puzzle, Object Slider, True-False (alternative).'),
    (776, 350, 'Clickable-string, Fill in, Multi Choice, True-False.'),
    (776, 320, 'Fill in and Multi Choice (long text).'),
    (500, 500, 'Clickable-string, D’n’d Items, Go to Page, Memory Items.'),
    (500, 400, 'Clickable (image + one word).'),
    (500, 350, 'Go to Page.'),
    (500, 250, 'Go to Page.'),
    (500, 226, 'Matching Items.'),
    (776, 378, 'Flipcard (horizontal, image only).'),
    (495, 378, 'Flipcard (horizontal, image + text).'),
    (1000, 574, 'Gallery.'),
    (600, 600, 'Header Featured Image.'),
    (1650, 800, 'Hero Image (title, module or unit opening image).'),
    (776, None, 'Hotspot (proportional height).'),
]


def add_izzi_profiles(group):
    existing = {(p.width, p.height, p.format, p.quality) for p in group.profiles}
    added = 0
    for width, height, description in DEFAULT_IZZI_PROFILES:
        key = (width, height, "JPG", 85)
        if key in existing:
            continue
        db.session.add(ImageProfile(
            group=group, name=f"{width} × {height if height is not None else 'Auto'}",
            description=description, width=width, height=height,
            format="JPG", quality=85,
        ))
        existing.add(key)
        added += 1
    return added


@profiles_bp.cli.command("seed-izzi")
def seed_izzi():
    """Add missing IZZI defaults to existing accounts without overwriting profiles."""
    added = 0
    for user in User.query.all():
        group = ProfileGroup.query.filter(
            ProfileGroup.user_id == user.id,
            func.lower(ProfileGroup.name) == "izzi",
        ).first()
        if group is None:
            group = ProfileGroup(user=user, name="IZZI",
                                 description="Image profiles for IZZI digital textbooks.")
            db.session.add(group)
        added += add_izzi_profiles(group)
    db.session.commit()
    click.echo(f"Added {added} IZZI profiles.")


def create_default_profiles(user):
    izzi = ProfileGroup(
        user=user,
        name="IZZI",
        description="Image profiles for IZZI digital textbooks."
    )

    social = ProfileGroup(
        user=user,
        name="Social Media",
        description="Image profiles for social media platforms."
    )

    custom = ProfileGroup(
        user=user,
        name="My Custom Profiles",
        description="Your own custom image profiles."
    )

    db.session.add_all([izzi, social, custom])
    add_izzi_profiles(izzi)

    for name, width, height in DEFAULT_SOCIAL_PROFILES:
        db.session.add(
            ImageProfile(
                group=social,
                name=name,
                width=width,
                height=height,
                format="JPG",
                quality=85
            )
        )


def serialize_group(group):
    return {
        "id": group.id,
        "name": group.name,
        "description": group.description or "",
        "profile_count": len(group.profiles)
    }


def serialize_profile(profile):
    return {
        "id": profile.id,
        "group_id": profile.group_id,
        "group": profile.group.name,
        "name": profile.name,
        "description": profile.description or "",
        "width": profile.width,
        "height": profile.height,
        "format": profile.format,
        "quality": profile.quality
    }


def owned_group(group_id):
    return ProfileGroup.query.filter_by(
        id=group_id,
        user_id=get_jwt_identity()
    ).first()


def owned_profile(profile_id):
    return ImageProfile.query.join(ProfileGroup).filter(
        ImageProfile.id == profile_id,
        ProfileGroup.user_id == get_jwt_identity()
    ).first()


def group_name_exists(name, exclude_id=None):
    query = ProfileGroup.query.filter(
        ProfileGroup.user_id == get_jwt_identity(),
        func.lower(ProfileGroup.name) == name.lower()
    )

    if exclude_id:
        query = query.filter(ProfileGroup.id != exclude_id)

    return query.first() is not None


def validate_group(data):
    if not isinstance(data, dict):
        return None, "Invalid request data."

    name = data.get("name", "")
    description = data.get("description", "")

    if not isinstance(name, str) or not isinstance(description, str):
        return None, "Invalid group data."

    name = name.strip()
    description = description.strip()

    if not name or len(name) > 120:
        return None, "Please enter a valid group name."

    if len(description) > 2000:
        return None, "Description is too long."

    return {
        "name": name,
        "description": description
    }, None


def validate_profile(data):
    if not isinstance(data, dict):
        return None, "Invalid request data."

    name = data.get("name", "")
    description = data.get("description", "")
    group_id = data.get("group_id")
    width = data.get("width")
    if "height" not in data:
        return None, "Height is required (null for automatic height)."
    height = data["height"]
    image_format = data.get("format", "JPG")
    quality = data.get("quality", 85)

    if not all(isinstance(value, str) for value in (
        name, description, group_id, image_format
    )):
        return None, "Invalid profile data."

    name = name.strip()
    description = description.strip()
    image_format = image_format.upper()

    if not name or len(name) > 150:
        return None, "Please enter a valid profile name."

    if len(description) > 2000:
        return None, "Description is too long."

    if type(width) is not int or type(quality) is not int or (
        height is not None and type(height) is not int
    ):
        return None, "Width and quality must be integers; height must be an integer or null."

    if not 1 <= width <= 8192 or (height is not None and not 1 <= height <= 8192):
        return None, "Invalid image dimensions."

    if height is not None and width * height > 32000000:
        return None, "Image dimensions exceed 32 megapixels."

    if image_format not in ("JPG", "PNG", "WEBP"):
        return None, "Unsupported image format."

    if not 1 <= quality <= 100:
        return None, "Quality must be between 1 and 100."

    if not owned_group(group_id):
        return None, "Profile group not found."

    return {
        "group_id": group_id,
        "name": name,
        "description": description,
        "width": width,
        "height": height,
        "format": image_format,
        "quality": quality
    }, None


@profiles_bp.get("/profile-groups")
@jwt_required()
def get_groups():
    groups = ProfileGroup.query.filter_by(
        user_id=get_jwt_identity()
    ).order_by(ProfileGroup.created_at, ProfileGroup.id).all()

    return jsonify({
        "groups": [serialize_group(group) for group in groups]
    }), 200


@profiles_bp.post("/profile-groups")
@jwt_required()
def create_group():
    data, error = validate_group(request.get_json(silent=True))

    if error:
        return jsonify({"error": error}), 400

    if group_name_exists(data["name"]):
        return jsonify({"error": "Group name already exists."}), 409

    user = db.session.get(User, get_jwt_identity())

    if not user:
        return jsonify({"error": "User not found."}), 404

    group = ProfileGroup(user=user, **data)
    db.session.add(group)

    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify({"error": "Unable to create group."}), 409

    return jsonify({"group": serialize_group(group)}), 201


@profiles_bp.put("/profile-groups/<group_id>")
@jwt_required()
def update_group(group_id):
    group = owned_group(group_id)

    if not group:
        return jsonify({"error": "Group not found."}), 404

    data, error = validate_group(request.get_json(silent=True))

    if error:
        return jsonify({"error": error}), 400

    if group_name_exists(data["name"], group.id):
        return jsonify({"error": "Group name already exists."}), 409

    group.name = data["name"]
    group.description = data["description"]

    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify({"error": "Unable to update group."}), 409

    return jsonify({"group": serialize_group(group)}), 200


@profiles_bp.delete("/profile-groups/<group_id>")
@jwt_required()
def delete_group(group_id):
    group = owned_group(group_id)

    if not group:
        return jsonify({"error": "Group not found."}), 404

    db.session.delete(group)
    db.session.commit()

    return jsonify({"message": "Group deleted successfully."}), 200


@profiles_bp.get("/profiles")
@jwt_required()
def get_profiles():
    query = ImageProfile.query.join(ProfileGroup).filter(
        ProfileGroup.user_id == get_jwt_identity()
    )

    group_id = request.args.get("group_id")

    if group_id:
        query = query.filter(ImageProfile.group_id == group_id)

    profiles = query.order_by(
        ImageProfile.created_at,
        ImageProfile.id
    ).all()

    return jsonify({
        "profiles": [
            serialize_profile(profile)
            for profile in profiles
        ]
    }), 200


@profiles_bp.post("/profiles")
@jwt_required()
def create_profile():
    data, error = validate_profile(request.get_json(silent=True))

    if error:
        return jsonify({"error": error}), 400

    profile = ImageProfile(**data)

    db.session.add(profile)
    db.session.commit()

    return jsonify({
        "profile": serialize_profile(profile)
    }), 201


@profiles_bp.put("/profiles/<profile_id>")
@jwt_required()
def update_profile(profile_id):
    profile = owned_profile(profile_id)

    if not profile:
        return jsonify({"error": "Profile not found."}), 404

    data, error = validate_profile(request.get_json(silent=True))

    if error:
        return jsonify({"error": error}), 400

    for key, value in data.items():
        setattr(profile, key, value)

    db.session.commit()

    return jsonify({
        "profile": serialize_profile(profile)
    }), 200


@profiles_bp.delete("/profiles/<profile_id>")
@jwt_required()
def delete_profile(profile_id):
    profile = owned_profile(profile_id)

    if not profile:
        return jsonify({"error": "Profile not found."}), 404

    db.session.delete(profile)
    db.session.commit()

    return jsonify({
        "message": "Profile deleted successfully."
    }), 200


@profiles_bp.post("/profiles/<profile_id>/duplicate")
@jwt_required()
def duplicate_profile(profile_id):
    original = owned_profile(profile_id)

    if not original:
        return jsonify({"error": "Profile not found."}), 404

    duplicate = ImageProfile(
        group_id=original.group_id,
        name=original.name[:143] + " (Copy)",
        description=original.description,
        width=original.width,
        height=original.height,
        format=original.format,
        quality=original.quality
    )

    db.session.add(duplicate)
    db.session.commit()

    return jsonify({
        "profile": serialize_profile(duplicate)
    }), 201
