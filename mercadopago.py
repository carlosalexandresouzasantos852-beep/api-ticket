"""
api/mercadopago.py
Integração com a API do Mercado Pago.
"""

import uuid
import httpx
from typing import Optional
import os
from dotenv import load_dotenv

from .config import settings

load_dotenv()

MP_API_BASE = os.getenv("MP_API_BASE")  # <- coloque a base da API aqui
MP_ACCESS_TOKEN = os.getenv("MP_ACCESS_TOKEN")  # <- coloque seu Access Token aqui


class MercadoPago:

    async def create_payment(
        self,
        plan_name: str,
        amount: float,
        payer_email: str = "cliente@email.com",
        external_reference: str = None
    ) -> Optional[dict]:
        """Cria um pagamento PIX e retorna os dados do PIX."""
        if not external_reference:
            external_reference = str(uuid.uuid4())

        payload = {
            "transaction_amount": round(float(amount), 2),
            "description": f"Plano {plan_name}",
            "payment_method_id": "pix",
            "payer": {"email": payer_email},
            "external_reference": external_reference,
            "notification_url": settings.WEBHOOK_URL  # MP vai chamar esse endpoint
        }

        headers = {
            "Authorization": f"Bearer {settings.MP_ACCESS_TOKEN}",
            "Content-Type": "application/json",
            "X-Idempotency-Key": external_reference
        }

        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(
                f"{MP_API_BASE}/v1/payments",
                json=payload,
                headers=headers
            )

        if resp.status_code not in (200, 201):
            print(f"[MP] Erro ao criar pagamento: {resp.status_code} — {resp.text}")
            return None

        data = resp.json()
        pix = data.get("point_of_interaction", {}).get("transaction_data", {})

        return {
            "payment_id": str(data["id"]),
            "external_reference": external_reference,
            "pix_copy_paste": pix.get("qr_code"),
            "qr_code_base64": pix.get("qr_code_base64"),
            "payment_link": pix.get("ticket_url"),
            "amount": amount,
            "status": data.get("status")
        }

    async def check_payment_status(self, payment_id: str) -> Optional[str]:
        """Consulta o status de um pagamento. Retorna: 'approved', 'pending', 'rejected', etc."""
        headers = {"Authorization": f"Bearer {settings.MP_ACCESS_TOKEN}"}

        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(
                f"{MP_API_BASE}/v1/payments/{payment_id}",
                headers=headers
            )

        if resp.status_code != 200:
            return None

        return resp.json().get("status")


mp = MercadoPago()
