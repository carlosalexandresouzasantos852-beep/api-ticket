"""
api/polling.py
Backup de polling: verifica pagamentos pendentes de tempos em tempos.
Garante ativação mesmo se o webhook do MP falhar.
"""

import asyncio
from datetime import datetime, timedelta

from .config import settings
from .database import db
from .mercadopago import mp
from .notifier import notifier

# Quantas horas um pagamento pendente pode ficar sem ser processado
# antes de ser removido automaticamente
PAYMENT_EXPIRY_HOURS = 2

# Avisa o dono quando faltam X horas para o plano vencer
EXPIRY_WARN_HOURS = 24


async def process_pending_payments():
    """Verifica todos os pagamentos pendentes e ativa os aprovados."""
    pending = db.get_all_pending()

    for payment_id, info in list(pending.items()):
        try:
            # Remove pagamentos muito antigos (expirados no MP)
            created_at = datetime.fromisoformat(info["created_at"])
            if datetime.utcnow() - created_at > timedelta(hours=PAYMENT_EXPIRY_HOURS):
                db.remove_pending_payment(payment_id)
                print(f"[Polling] Pagamento {payment_id} expirado — removido.")
                continue

            status = await mp.check_payment_status(payment_id)

            if status == "approved":
                guild_id = info["guild_id"]
                owner_id = info["owner_id"]
                plan_id  = info["plan_id"]
                plans    = db.get_plans()
                plan     = plans.get(plan_id)

                if not plan:
                    db.remove_pending_payment(payment_id)
                    continue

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

                print(f"[Polling] ✅ Pagamento {payment_id} aprovado — servidor {guild_id} ativado.")

            elif status == "rejected":
                db.remove_pending_payment(payment_id)
                print(f"[Polling] ❌ Pagamento {payment_id} rejeitado — removido.")

        except Exception as e:
            print(f"[Polling] Erro ao processar pagamento {payment_id}: {e}")


async def check_expiring_servers():
    """
    Verifica servidores próximos de vencer e avisa os donos.
    Avisa quando faltam EXPIRY_WARN_HOURS horas.
    """
    servers = db.get_all_servers()
    now = datetime.utcnow()

    for sid, server in servers.items():
        if not server.get("active") or not server.get("expires_at"):
            continue

        try:
            expires = datetime.fromisoformat(server["expires_at"])
            remaining = expires - now
            hours_left = remaining.total_seconds() / 3600

            # Avisa quando entra na janela de X horas (com margem de 1h pro loop não avisar duas vezes)
            if EXPIRY_WARN_HOURS >= hours_left > (EXPIRY_WARN_HOURS - 1):
                await notifier.notify_expiring_soon(
                    owner_id=server["owner_id"],
                    guild_name=server["guild_name"],
                    hours_left=int(hours_left)
                )
                print(f"[Polling] ⚠️ Aviso de vencimento enviado — servidor {sid}.")

            # Se já venceu, desativa e notifica
            elif hours_left <= 0:
                db.deactivate_server(int(sid))
                await notifier.notify_expired(
                    owner_id=server["owner_id"],
                    guild_name=server["guild_name"]
                )
                print(f"[Polling] ❌ Servidor {sid} expirou — desativado.")

        except Exception as e:
            print(f"[Polling] Erro ao checar servidor {sid}: {e}")


async def start_polling():
    """Loop principal do polling. Roda em background."""
    print(f"[Polling] Iniciado — intervalo: {settings.POLLING_INTERVAL}s")
    while True:
        try:
            await process_pending_payments()
            await check_expiring_servers()
        except Exception as e:
            print(f"[Polling] Erro geral: {e}")
        await asyncio.sleep(settings.POLLING_INTERVAL)
