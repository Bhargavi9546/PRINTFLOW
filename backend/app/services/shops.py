"""Find a shop from a public link. Old links (aliases) forward to the shop only while they are active."""
from sqlalchemy.orm import Session

from ..models import Business, ShopSlugAlias


class ShopNotFound(Exception):
    def __init__(self, msg="Shop not found"):
        super().__init__(msg)


def resolve(db: Session, slug: str, listed_only: bool = False) -> tuple[Business, bool]:
    """Returns (business, came_via_old_link). Never guesses: unknown or switched-off links raise ShopNotFound."""
    slug = (slug or "").strip().lower()
    b = db.query(Business).filter_by(slug=slug).first()
    via_alias = False
    if not b:
        a = db.query(ShopSlugAlias).filter_by(slug=slug).first()
        if not a:
            raise ShopNotFound()
        if not a.active:
            raise ShopNotFound("This QR code or link has been switched off by the shop. Please ask the shop for its new QR code.")
        b, via_alias = db.get(Business, a.business_id), True
    if listed_only and not b.listed:
        raise ShopNotFound()
    return b, via_alias


def slug_taken(db: Session, slug: str) -> bool:
    return bool(db.query(Business).filter_by(slug=slug).first() or db.query(ShopSlugAlias).filter_by(slug=slug).first())
