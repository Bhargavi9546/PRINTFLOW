"""Artwork versions: every upload is a new version; older versions are kept and marked superseded."""
import re
import uuid
from datetime import datetime
from sqlalchemy.orm import Session

from ..config import settings
from ..models import UploadedFile, Order
from . import files as file_svc, orders as order_svc


class ArtworkError(Exception):
    pass


def save_version(db: Session, order: Order, filename: str, data: bytes, by: str) -> UploadedFile:
    if len(data) > settings.MAX_UPLOAD_MB * 1024 * 1024:
        raise ArtworkError(f"File too large (max {settings.MAX_UPLOAD_MB} MB)")
    if not data:
        raise ArtworkError("Empty file")
    if order.status in ("In Production", "Quality Check", "Ready for Collection", "Dispatched", "Delivered", "Completed", "Cancelled"):
        raise ArtworkError("Artwork can't be replaced once production has started. Please contact the shop.")
    name = re.sub(r"[^\w.\- ]", "_", filename or "upload")[:120]
    try:
        ftype = file_svc.validate_type(name, data[:8])
        report = file_svc.inspect(data, ftype, (order.spec.data or {}).get("size"))
    except ValueError as e:
        raise ArtworkError(str(e))
    except Exception:
        raise ArtworkError("The file could not be read. It may be damaged.")
    prev = db.query(UploadedFile).filter_by(order_id=order.id, superseded=False).all()
    for f in prev:
        f.superseded = True
    version = (db.query(UploadedFile).filter_by(order_id=order.id).count()) + 1
    stored = f"{uuid.uuid4().hex}.{ftype}"
    (settings.UPLOAD_DIR / stored).write_bytes(data)
    f = UploadedFile(business_id=order.business_id, order_id=order.id, original_name=name, stored_name=stored,
                     file_type=ftype, size_bytes=len(data), report=report, version=version)
    db.add(f); db.flush()
    order_svc.audit(db, order, order.business_id, by, "artwork_uploaded", version=version, errors=report["errors"],
                    warnings=report["warnings"])
    order_svc.notify(db, order, "owner", "file", f"{order.enquiry_ref}: artwork v{version} '{name}' uploaded "
                     f"({report['errors']} error(s), {report['warnings']} warning(s))", event_key=f"artwork:{f.id}")
    if report["errors"] or report["warnings"]:
        order_svc.notify(db, order, "customer", "artwork", f"Artwork v{version} check: {report['verdict']}",
                         event_key=f"artwork-check:{f.id}")
    return f


def review(db: Session, order: Order, file_id: int, decision: str, note: str | None, by: str) -> UploadedFile:
    f = db.query(UploadedFile).filter_by(id=file_id, order_id=order.id).first()
    if not f:
        raise ArtworkError("File not found")
    if f.superseded:
        raise ArtworkError("This version was replaced. Review the latest version.")
    f.review_status = "Approved" if decision == "approved" else "Changes requested"
    f.review_note, f.reviewed_by, f.reviewed_at = note, by, datetime.now()
    order_svc.audit(db, order, order.business_id, by, "artwork_reviewed", version=f.version, decision=f.review_status, note=note)
    msg = (f"The shop approved your artwork v{f.version}." if decision == "approved"
           else f"The shop asked for artwork changes (v{f.version}): {note}. Please upload a new version.")
    order_svc.notify(db, order, "customer", "artwork", msg, event_key=f"artwork-review:{f.id}:{f.review_status}")
    if decision != "approved":
        order_svc.add_message(db, order, "owner", msg, "owner")
    return f


def versions(db: Session, order: Order) -> list[dict]:
    return [{"id": f.id, "name": f.original_name, "type": f.file_type, "size": f.size_bytes, "version": f.version,
             "superseded": f.superseded, "review_status": f.review_status, "review_note": f.review_note,
             "reviewed_by": f.reviewed_by, "report": f.report, "at": f.created_at.isoformat()}
            for f in db.query(UploadedFile).filter_by(order_id=order.id).order_by(UploadedFile.version.desc())]
