"""
api/main.py
API pública do sistema de cobrança.
Responsável por:
  - Gerar pagamentos PIX via Mercado Pago
  - Receber webhooks do MP e ativar o bot automaticamente
  - Polling de backup para pagamentos pendentes
  - Endpoints de consulta de status
"""

import asyncio
import hmac
import hashlib
import json
import os
import httpx

from contextlib import asynccontextmanager
from datetime import datetime

from fastapi import FastAPI, Request, HTTPException, Header
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware

from .config import settings
from .database import db
from .mercadopago import mp
from .notifier import notifier
from .polling import start_polling


# ═══════════════════════════════════════════════════════════════════════════
#  LIFESPAN — inicia polling ao subir a API
# ═══════════════════════════════════════════════════════════════════════════

@asynccontextmanager
async def lifespan(app: FastAPI):
    asyncio.create_task(start_polling())
    yield


app = FastAPI(
    title="Billing API",
    description="API pública de cobrança integrada com Mercado Pago e Discord",
    version="1.0.0",
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ═══════════════════════════════════════════════════════════════════════════
#  ROTA: health check
# ═══════════════════════════════════════════════════════════════════════════

@app.get("/")
async def root():
    return {"status": "online", "service": "Billing API", "version": "1.0.0"}


# ═══════════════════════════════════════════════════════════════════════════
#  ROTA: listar planos
# ═══════════════════════════════════════════════════════════════════════════

@app.get("/plans")
async def get_plans():
    """Retorna todos os planos disponíveis."""
    return {"plans": db.get_plans()}


# ═══════════════════════════════════════════════════════════════════════════
#  ROTA: criar pagamento
# ═══════════════════════════════════════════════════════════════════════════

@app.post("/payments/create")
async def create_payment(request: Request):
    """
    Cria um pagamento PIX para um servidor Discord.

    Body JSON:
    {
        "guild_id": 123456789,
        "guild_name": "Meu Servidor",
        "owner_id": 987654321,
        "owner_name": "Cliente#0001",
        "plan_id": "premium",
        "api_key": "SUA_API_KEY"
    }
    """
    body = await request.json()

    # Valida API key
    if body.get("api_key") != settings.API_KEY:
        raise HTTPException(status_code=401, detail="API key inválida.")

    guild_id   = body.get("guild_id")
    guild_name = body.get("guild_name", str(guild_id))
    owner_id   = body.get("owner_id")
    owner_name = body.get("owner_name", str(owner_id))
    plan_id    = body.get("plan_id")

    if not all([guild_id, owner_id, plan_id]):
        raise HTTPException(status_code=400, detail="Campos obrigatórios: guild_id, owner_id, plan_id.")

    plans = db.get_plans()
    plan = plans.get(plan_id)
    if not plan:
        raise HTTPException(status_code=404, detail=f"Plano '{plan_id}' não encontrado.")

    # Garante que servidor está registrado
    if not db.get_server(guild_id):
        db.create_server(guild_id, guild_name, owner_id, owner_name)

    # Cria pagamento no MP
    payment = await mp.create_payment(
        plan_name=plan["name"],
        amount=plan["price"],
        payer_email=f"user{owner_id}@discord.com",
        external_reference=f"{guild_id}_{plan_id}_{owner_id}"
    )

    if not payment:
        raise HTTPException(status_code=502, detail="Erro ao gerar pagamento no Mercado Pago.")

    db.add_pending_payment(
        payment_id=payment["payment_id"],
        guild_id=guild_id,
        owner_id=owner_id,
        plan_id=plan_id
    )

    return {
        "ok": True,
        "payment_id": payment["payment_id"],
        "plan": plan,
        "pix_copy_paste": payment["pix_copy_paste"],
        "payment_link": payment["payment_link"],
        "qr_code_base64": payment.get("qr_code_base64"),
        "expires_in": "30 minutos"
    }


# ═══════════════════════════════════════════════════════════════════════════
#  ROTA: status do servidor
# ═══════════════════════════════════════════════════════════════════════════

@app.get("/servers/{guild_id}")
async def get_server_status(guild_id: int, api_key: str = ""):
    """Retorna o status do plano de um servidor."""
    if api_key != settings.API_KEY:
        raise HTTPException(status_code=401, detail="API key inválida.")

    server = db.get_server(guild_id)
    if not server:
        raise HTTPException(status_code=404, detail="Servidor não encontrado.")

    active = db.is_server_active(guild_id)
    remaining = db.get_time_remaining(guild_id)

    return {
        "guild_id": guild_id,
        "guild_name": server["guild_name"],
        "owner_id": server["owner_id"],
        "plan_name": server.get("plan_name"),
        "active": active,
        "expires_at": server.get("expires_at"),
        "time_remaining_seconds": int(remaining.total_seconds()) if remaining else 0
    }


# ═══════════════════════════════════════════════════════════════════════════
#  ROTA: ativar / renovar / encerrar manualmente (admin)
# ═══════════════════════════════════════════════════════════════════════════

@app.post("/servers/{guild_id}/activate")
async def activate_server(guild_id: int, request: Request):
    """Ativa manualmente um servidor."""
    body = await request.json()
    if body.get("api_key") != settings.API_KEY:
        raise HTTPException(status_code=401, detail="API key inválida.")

    plan_id = body.get("plan_id")
    plans = db.get_plans()
    plan = plans.get(plan_id)
    if not plan:
        raise HTTPException(status_code=404, detail="Plano não encontrado.")

    db.activate_server(guild_id, plan_id, plan["days"])
    server = db.get_server(guild_id)

    await notifier.notify_activation(
        owner_id=server["owner_id"],
        guild_name=server["guild_name"],
        plan_name=plan["name"],
        days=plan["days"]
    )

    return {"ok": True, "message": f"Servidor {guild_id} ativado no plano {plan['name']}."}


@app.post("/servers/{guild_id}/renew")
async def renew_server(guild_id: int, request: Request):
    """Renova manualmente um servidor por X dias."""
    body = await request.json()
    if body.get("api_key") != settings.API_KEY:
        raise HTTPException(status_code=401, detail="API key inválida.")

    days = int(body.get("days", 30))
    db.renew_server(guild_id, days)
    server = db.get_server(guild_id)

    await notifier.notify_renewal(
        owner_id=server["owner_id"],
        guild_name=server["guild_name"],
        days=days
    )

    return {"ok": True, "message": f"Servidor {guild_id} renovado por {days} dias."}


@app.post("/servers/{guild_id}/deactivate")
async def deactivate_server(guild_id: int, request: Request):
    """Encerra manualmente o plano de um servidor."""
    body = await request.json()
    if body.get("api_key") != settings.API_KEY:
        raise HTTPException(status_code=401, detail="API key inválida.")

    server = db.get_server(guild_id)
    db.deactivate_server(guild_id)

    if server:
        await notifier.notify_deactivation(
            owner_id=server["owner_id"],
            guild_name=server["guild_name"]
        )

    return {"ok": True, "message": f"Plano do servidor {guild_id} encerrado."}


# ═══════════════════════════════════════════════════════════════════════════
#  ROTA: webhook do Mercado Pago
# ═══════════════════════════════════════════════════════════════════════════

@app.post("/webhook/mercadopago")
async def webhook_mercadopago(
    request: Request,
    x_signature: str = Header(None),
    x_request_id: str = Header(None)
):
    """
    Endpoint que o Mercado Pago chama automaticamente quando um pagamento
    é aprovado, rejeitado ou atualizado.

    Configure em: https://www.mercadopago.com.br/developers/panel/webhooks
    URL: https://SUA_API.com/webhook/mercadopago
    """
    raw_body = await request.body()

    # Valida assinatura do webhook (segurança)
    if settings.MP_WEBHOOK_SECRET and x_signature:
        if not _validate_mp_signature(raw_body, x_signature, x_request_id):
            raise HTTPException(status_code=401, detail="Assinatura do webhook inválida.")

    try:
        data = json.loads(raw_body)
    except Exception:
        raise HTTPException(status_code=400, detail="Body inválido.")

    event_type = data.get("type")
    event_action = data.get("action")

    # Só processa eventos de pagamento aprovado
    if event_type == "payment" and event_action in ("payment.created", "payment.updated"):
        payment_id = str(data.get("data", {}).get("id", ""))
        if payment_id:
            asyncio.create_task(_process_payment(payment_id))

    return {"ok": True}


def _validate_mp_signature(body: bytes, signature: str, request_id: str) -> bool:
    """Valida a assinatura HMAC enviada pelo Mercado Pago."""
    try:
        parts = dict(p.split("=", 1) for p in signature.split(",") if "=" in p)
        ts = parts.get("ts", "")
        v1 = parts.get("v1", "")
        manifest = f"id:{{}};request-id:{request_id};ts:{ts};"
        expected = hmac.new(
            settings.MP_WEBHOOK_SECRET.encode(),
            manifest.encode(),
            hashlib.sha256
        ).hexdigest()
        return hmac.compare_digest(expected, v1)
    except Exception:
        return False


async def _process_payment(payment_id: str):
    """Consulta o pagamento no MP e ativa o servidor se aprovado."""
    status = await mp.check_payment_status(payment_id)

    if status != "approved":
        return

    pending = db.get_pending_payment(payment_id)
    if not pending:
        # Pode ser um pagamento não registrado — tenta pelo external_reference
        return

    guild_id = pending["guild_id"]
    owner_id = pending["owner_id"]
    plan_id  = pending["plan_id"]
    plans    = db.get_plans()
    plan     = plans.get(plan_id)

    if not plan:
        return

    db.activate_server(guild_id, plan_id, plan["days"])
    db.remove_pending_payment(payment_id)

    server = db.get_server(guild_id)
    guild_name = server["guild_name"] if server else str(guild_id)

    await notifier.notify_payment_confirmed(
        owner_id=owner_id,
        guild_name=guild_name,
        plan_name=plan["name"],
        days=plan["days"]
    )

    print(f"[Webhook] ✅ Pagamento {payment_id} aprovado — servidor {guild_id} ativado.")
