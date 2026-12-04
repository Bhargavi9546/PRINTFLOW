"""Role-based permissions, enforced on the backend.
Use:  user: User = Depends(require("approve_orders"))"""
from fastapi import Depends, HTTPException

from .auth import current_user

ROLE_LABELS = {"owner": "Owner", "manager": "Manager", "order_staff": "Order Staff", "production": "Production Staff"}

PERMISSIONS = {
    # permission: roles allowed
    "view_orders": {"owner", "manager", "order_staff", "production"},
    "approve_orders": {"owner", "manager"},
    "adjust_quotes": {"owner", "manager"},
    "cancel_orders": {"owner", "manager"},
    "update_production": {"owner", "manager", "production"},
    "manage_schedule": {"owner", "manager"},
    "review_artwork": {"owner", "manager", "order_staff"},
    "view_payments": {"owner", "manager", "order_staff"},
    "record_payments": {"owner", "manager", "order_staff"},
    "refund_payments": {"owner"},
    "edit_invoices": {"owner", "manager"},
    "view_inventory": {"owner", "manager", "production"},
    "update_stock": {"owner", "manager", "production"},
    "manage_inventory": {"owner", "manager"},
    "manage_suppliers": {"owner", "manager"},
    "receive_purchases": {"owner", "manager", "production"},
    "view_customers": {"owner", "manager", "order_staff"},
    "view_insights": {"owner", "manager"},
    "manage_pricing": {"owner"},
    "manage_profile": {"owner"},
    "manage_employees": {"owner"},
    "manage_machines": {"owner", "manager"},
}


def can(user, perm: str) -> bool:
    return bool(user and user.active and user.role in PERMISSIONS.get(perm, set()))


def require(perm: str):
    def dep(user=Depends(current_user)):
        if not can(user, perm):
            raise HTTPException(403, f"Your role ({ROLE_LABELS.get(user.role, user.role)}) is not allowed to do this")
        return user
    return dep


def permissions_for(role: str) -> list[str]:
    return sorted(p for p, roles in PERMISSIONS.items() if role in roles)
