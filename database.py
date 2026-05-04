"""
api/database.py
Banco de dados em JSON — mesma lógica do billing/database.py,
adaptada para rodar standalone na API.
"""

import json
import os
from datetime import datetime, timedelta
from typing import Optional

from .config import settings


class Database:

    def _load(self) -> dict:
        if not os.path.exists(settings.DATA_FILE):
            self._save(self._default())
        with open(settings.DATA_FILE, "r", encoding="utf-8") as f:
            return json.load(f)

    def _save(self, data: dict):
        with open(settings.DATA_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=4, ensure_ascii=False)

    def _default(self) -> dict:
        return {
            "plans": {
                "basico":  {"name": "Básico",  "price": 29.90, "days": 30},
                "premium": {"name": "Premium", "price": 59.90, "days": 30},
            },
            "servers": {},
            "pending_payments": {}
        }

    # ── Planos ─────────────────────────────────────────────────────────────

    def get_plans(self) -> dict:
        return self._load()["plans"]

    def set_plan(self, plan_id: str, name: str, price: float, days: int = 30):
        data = self._load()
        data["plans"][plan_id] = {"name": name, "price": price, "days": days}
        self._save(data)

    def remove_plan(self, plan_id: str) -> bool:
        data = self._load()
        if plan_id in data["plans"]:
            del data["plans"][plan_id]
            self._save(data)
            return True
        return False

    def update_plan_price(self, plan_id: str, new_price: float) -> bool:
        data = self._load()
        if plan_id in data["plans"]:
            data["plans"][plan_id]["price"] = new_price
            self._save(data)
            return True
        return False

    # ── Servidores ─────────────────────────────────────────────────────────

    def get_server(self, guild_id: int) -> Optional[dict]:
        return self._load()["servers"].get(str(guild_id))

    def create_server(self, guild_id: int, guild_name: str, owner_id: int, owner_name: str):
        data = self._load()
        data["servers"][str(guild_id)] = {
            "guild_id": guild_id,
            "guild_name": guild_name,
            "owner_id": owner_id,
            "owner_name": owner_name,
            "plan_id": None,
            "plan_name": None,
            "active": False,
            "expires_at": None,
            "activated_at": None
        }
        self._save(data)

    def activate_server(self, guild_id: int, plan_id: str, days: int):
        data = self._load()
        sid = str(guild_id)
        plan = data["plans"].get(plan_id)
        if not plan:
            return False
        now = datetime.utcnow()
        expires = now + timedelta(days=days)
        data["servers"][sid]["active"] = True
        data["servers"][sid]["plan_id"] = plan_id
        data["servers"][sid]["plan_name"] = plan["name"]
        data["servers"][sid]["activated_at"] = now.isoformat()
        data["servers"][sid]["expires_at"] = expires.isoformat()
        self._save(data)
        return True

    def renew_server(self, guild_id: int, days: int) -> bool:
        data = self._load()
        sid = str(guild_id)
        server = data["servers"].get(sid)
        if not server:
            return False
        try:
            current = datetime.fromisoformat(server["expires_at"])
            base = max(current, datetime.utcnow())
        except (TypeError, ValueError):
            base = datetime.utcnow()
        data["servers"][sid]["active"] = True
        data["servers"][sid]["expires_at"] = (base + timedelta(days=days)).isoformat()
        self._save(data)
        return True

    def deactivate_server(self, guild_id: int) -> bool:
        data = self._load()
        sid = str(guild_id)
        if sid in data["servers"]:
            data["servers"][sid].update({
                "active": False,
                "plan_id": None,
                "plan_name": None,
                "expires_at": None
            })
            self._save(data)
            return True
        return False

    def is_server_active(self, guild_id: int) -> bool:
        server = self.get_server(guild_id)
        if not server or not server.get("active"):
            return False
        if server.get("expires_at"):
            expires = datetime.fromisoformat(server["expires_at"])
            if datetime.utcnow() > expires:
                self.deactivate_server(guild_id)
                return False
        return True

    def get_time_remaining(self, guild_id: int) -> Optional[timedelta]:
        server = self.get_server(guild_id)
        if not server or not server.get("expires_at"):
            return None
        expires = datetime.fromisoformat(server["expires_at"])
        remaining = expires - datetime.utcnow()
        return remaining if remaining.total_seconds() > 0 else timedelta(0)

    def get_all_servers(self) -> dict:
        return self._load()["servers"]

    # ── Pagamentos pendentes ───────────────────────────────────────────────

    def add_pending_payment(self, payment_id: str, guild_id: int, owner_id: int, plan_id: str):
        data = self._load()
        data["pending_payments"][payment_id] = {
            "guild_id": guild_id,
            "owner_id": owner_id,
            "plan_id": plan_id,
            "created_at": datetime.utcnow().isoformat()
        }
        self._save(data)

    def get_pending_payment(self, payment_id: str) -> Optional[dict]:
        return self._load()["pending_payments"].get(payment_id)

    def remove_pending_payment(self, payment_id: str):
        data = self._load()
        if payment_id in data["pending_payments"]:
            del data["pending_payments"][payment_id]
            self._save(data)

    def get_all_pending(self) -> dict:
        return self._load()["pending_payments"]


db = Database()
