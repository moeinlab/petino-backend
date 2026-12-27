from pathlib import Path
from uuid import uuid4
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.models import User
from app.schemas.auth import ProfilePatch, RegisterIn
from app.utils.errors import fail


async def register(db: AsyncSession, data: RegisterIn) -> User:
    """Create a user after checking username and email uniqueness."""
    existing_username = (await db.execute(
        select(User).where(User.username == data.username)
    )).scalar_one_or_none()
    if existing_username is not None:
        fail(409, "USERNAME_TAKEN")

    existing_email = (await db.execute(
        select(User).where(User.email == str(data.email))
    )).scalar_one_or_none()
    if existing_email is not None:
        fail(409, "EMAIL_TAKEN")

    user = User(
        full_name=data.full_name,
        username=data.username,
        email=str(data.email),
        password_hash=hash_password(data.password),
        role=data.role,
        center_type=data.center_type,
    )
    db.add(user)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        duplicate_username = (await db.execute(
            select(User).where(User.username == data.username)
        )).scalar_one_or_none()
        if duplicate_username is not None:
            fail(409, "USERNAME_TAKEN")
        duplicate_email = (await db.execute(
            select(User).where(User.email == str(data.email))
        )).scalar_one_or_none()
        if duplicate_email is not None:
            fail(409, "EMAIL_TAKEN")
        raise
    await db.refresh(user)
    return user


async def login(
    db: AsyncSession, identifier: str, password: str
) -> tuple[str, str, User]:
    """Authenticate with username or email and issue access/refresh tokens."""
    user = (await db.execute(
        select(User).where(
            or_(User.username == identifier, User.email == identifier)
        )
    )).scalar_one_or_none()
    if user is not None and not user.is_active:
        fail(409, "USER_INACTIVE")
    if user is None or not verify_password(password, user.password_hash):
        fail(401, "INVALID_CREDENTIALS")
    return (
        create_access_token(user.id, user.role, user.center_type),
        create_refresh_token(user.id),
        user,
    )


async def refresh(db: AsyncSession, token: str) -> str:
    """Validate a refresh token and issue a new access token."""
    try:
        payload = decode_token(token)
        if payload.get("type") != "refresh":
            raise ValueError("wrong token type")
        user_id = int(str(payload.get("sub")))
    except (ValueError, TypeError):
        fail(401, "INVALID_REFRESH_TOKEN")

    user = await db.get(User, user_id)
    if user is None:
        fail(401, "INVALID_REFRESH_TOKEN")
    if not user.is_active:
        fail(409, "USER_INACTIVE")
    return create_access_token(user.id, user.role, user.center_type)


async def patch_profile(
    db: AsyncSession, user: User, data: ProfilePatch
) -> User:
    """Update a user's public profile fields."""
    values = data.model_dump(exclude_unset=True)
    if "email" in values and values["email"] is not None:
        email = str(values["email"])
        existing = (await db.execute(
            select(User).where(User.email == email, User.id != user.id)
        )).scalar_one_or_none()
        if existing is not None:
            fail(409, "EMAIL_TAKEN")
        values["email"] = email

    if "username" in values and values["username"] is not None:
        username = values["username"].strip()
        existing = (await db.execute(
            select(User).where(User.username == username, User.id != user.id)
        )).scalar_one_or_none()
        if existing is not None:
            fail(409, "USERNAME_TAKEN")
        values["username"] = username

    if "phone" in values and values["phone"] is not None:
        values["phone"] = values["phone"].strip() or None

    for key, value in values.items():
        setattr(user, key, value)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        if "email" in values:
            duplicate_email = (await db.execute(
                select(User).where(User.email == values["email"], User.id != user.id)
            )).scalar_one_or_none()
            if duplicate_email is not None:
                fail(409, "EMAIL_TAKEN")
        if "username" in values:
            duplicate_username = (await db.execute(
                select(User).where(User.username == values["username"], User.id != user.id)
            )).scalar_one_or_none()
            if duplicate_username is not None:
                fail(409, "USERNAME_TAKEN")
        raise
    await db.refresh(user)
    return user


async def change_password(
    user: User, old_password: str, new_password: str, db: AsyncSession
) -> None:
    """Change a user's password after verifying the current password."""
    if not verify_password(old_password, user.password_hash):
        fail(401, "WRONG_OLD_PASSWORD")
    user.password_hash = hash_password(new_password)
    await db.commit()



def _remove_profile_photo(photo_url: str | None) -> None:
    if not photo_url or not photo_url.startswith("/uploads/images/profiles/"):
        return
    root = Path(settings.UPLOAD_DIR).resolve()
    candidate = (root / photo_url.removeprefix("/uploads/")).resolve()
    try:
        candidate.relative_to(root)
    except ValueError:
        return
    try:
        candidate.unlink(missing_ok=True)
    except OSError:
        pass


async def upload_profile_photo(
    db: AsyncSession,
    user: User,
    filename: str | None,
    content_type: str | None,
    content: bytes,
) -> User:
    from app.services.center_admin import validate_image_content

    suffix = validate_image_content(filename, content_type, content, settings.MAX_UPLOAD_SIZE)
    directory = Path(settings.UPLOAD_DIR) / "images" / "profiles" / str(user.id)
    directory.mkdir(parents=True, exist_ok=True)
    stored_name = f"{uuid4().hex}{suffix}"
    file_path = directory / stored_name
    file_path.write_bytes(content)
    previous_url = user.photo_url
    user.photo_url = f"/uploads/images/profiles/{user.id}/{stored_name}"
    try:
        await db.commit()
    except Exception:
        await db.rollback()
        file_path.unlink(missing_ok=True)
        raise
    await db.refresh(user)
    if previous_url != user.photo_url:
        _remove_profile_photo(previous_url)
    return user


async def delete_profile_photo(db: AsyncSession, user: User) -> User:
    previous_url = user.photo_url
    if not previous_url:
        return user
    user.photo_url = None
    await db.commit()
    await db.refresh(user)
    _remove_profile_photo(previous_url)
    return user
