"""
api/__init__.py
Módulo da Billing API.

Exporta os principais componentes para uso direto:
    from api.database import db
    from api.mercadopago import mp
    from api.notifier import notifier
    from api.config import settings
"""

from .config import settings
from .database import db
from .mercadopago import mp
from .notifier import notifier

__all__ = [
    "settings",
    "db",
    "mp",
    "notifier",
]
