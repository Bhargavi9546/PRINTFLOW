"""Simple signed-token auth for the owner dashboard (no external deps)."""
import base64, hashlib, hmac, json, os, time
from fastapi import Depends, Header, HTTPException
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..models import User


def hash_password(password: str, salt: bytes | None = None) -> str:
    salt = salt or os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 120_000)
    return base64.b64encode(salt).decode() + "$" + base64.b64encode(digest).decode()


def verify_password(password: str, stored: str) -> bool:
    try:
        salt_b64, _ = stored.split("$", 1)
        return hmac.compare_digest(hash_password(password, base64.b64decode(salt_b64)), stored)
    except Exception:
        return False


def _sign(payload: bytes) -> str:
    return hmac.new(settings.SECRET_KEY.encode(), payload, hashlib.sha256).hexdigest()


def create_token(user: User) -> str:
    data = {"typ": "owner", "uid": user.id, "bid": user.business_id, "role": user.role,
            "exp": int(time.time()) + settings.TOKEN_HOURS * 3600}
    raw = base64.urlsafe_b64encode(json.dumps(data).encode())
    return raw.decode() + "." + _sign(raw)


def decode_token(token: str) -> dict:
    try:
        raw, sig = token.rsplit(".", 1)
        if not hmac.compare_digest(_sign(raw.encode()), sig):
            raise ValueError("bad signature")
        data = json.loads(base64.urlsafe_b64decode(raw.encode()))
        if data["exp"] < time.time():
            raise ValueError("expired")
        return data
    except Exception:
        raise HTTPException(401, "Invalid or expired session. Please log in again.")


def current_user(authorization: str = Header(default=""), db: Session = Depends(get_db)) -> User:
    if not authorization.startswith("Bearer "):
        raise HTTPException(401, "Login required")
    data = decode_token(authorization[7:])
    if data.get("typ", "owner") != "owner" or "uid" not in data:
        raise HTTPException(403, "This area is for shop owners and staff only")
    user = db.get(User, data["uid"])
    if not user or user.business_id != data["bid"]:
        raise HTTPException(401, "User not found")
    if not user.active:  # deactivation takes effect immediately, even for existing sessions
        raise HTTPException(401, "This account has been deactivated. Contact the shop owner.")
    return user


def require_owner(user: User = Depends(current_user)) -> User:
    """Role check: only owners can approve orders, edit pricing, etc."""
    if user.role != "owner":
        raise HTTPException(403, "Only the business owner can perform this action")
    return user


# ---------------------------------------------------------------- customer accounts (separate from owners)
CUSTOMER_TOKEN_DAYS = 14


def create_customer_token(account) -> str:
    data = {"typ": "customer", "cid": account.id, "tv": account.token_version,
            "exp": int(time.time()) + CUSTOMER_TOKEN_DAYS * 86400}
    raw = base64.urlsafe_b64encode(json.dumps(data).encode())
    return raw.decode() + "." + _sign(raw)


def current_customer(authorization: str = Header(default=""), db: Session = Depends(get_db)):
    from ..models import CustomerAccount
    if not authorization.startswith("Bearer "):
        raise HTTPException(401, "Please log in")
    data = decode_token(authorization[7:])
    if data.get("typ") != "customer":
        raise HTTPException(403, "This area is for customer accounts only")
    acc = db.get(CustomerAccount, data["cid"])
    if not acc or acc.token_version != data.get("tv"):
        raise HTTPException(401, "Your session has ended. Please log in again.")
    return acc
