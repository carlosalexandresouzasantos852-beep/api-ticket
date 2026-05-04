"""
api/notifier.py
Envia notificações via DM do Discord usando o token do bot.
A API não precisa do discord.py — usa a REST API diretamente via httpx.
"""

import httpx
from typing import Optional

from .config import settings
import os
from dotenv import load_dotenv

load_dotenv()

DISCORD_API = os.getenv("DISCORD_API")  # <- coloque a URL da API do Discord aqui


class Notifier:

    async def _send_dm(self, user_id: int, content: str = None, embed: dict = None) -> bool:
        """Abre um canal DM e envia a mensagem."""
        headers = {
            "Authorization": f"Bot {settings.DISCORD_BOT_TOKEN}",
            "Content-Type": "application/json"
        }

        # Passo 1: cria o canal DM
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.post(
                f"{DISCORD_API}/users/@me/channels",
                json={"recipient_id": str(user_id)},
                headers=headers
            )

        if resp.status_code not in (200, 201):
            print(f"[Notifier] Erro ao abrir DM com {user_id}: {resp.status_code} {resp.text}")
            return False

        channel_id = resp.json()["id"]

        # Passo 2: envia a mensagem
        payload = {}
        if content:
            payload["content"] = content
        if embed:
            payload["embeds"] = [embed]

        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.post(
                f"{DISCORD_API}/channels/{channel_id}/messages",
                json=payload,
                headers=headers
            )

        if resp.status_code not in (200, 201):
            print(f"[Notifier] Erro ao enviar DM: {resp.status_code} {resp.text}")
            return False

        return True

    async def notify_payment_confirmed(
        self, owner_id: int, guild_name: str, plan_name: str, days: int
    ):
        embed = {
            "title": "✅ Pagamento confirmado!",
            "description": (
                f"Seu pagamento foi aprovado e o bot foi ativado com sucesso!\n\n"
                f"🏠 **Servidor:** {guild_name}\n"
                f"📦 **Plano:** {plan_name}\n"
                f"⏳ **Válido por:** {days} dias\n\n"
                f"Obrigado pela confiança! 🎉"
            ),
            "color": 0x57F287  # verde
        }
        await self._send_dm(owner_id, embed=embed)

    async def notify_activation(
        self, owner_id: int, guild_name: str, plan_name: str, days: int
    ):
        embed = {
            "title": "✅ Plano ativado!",
            "description": (
                f"🏠 **Servidor:** {guild_name}\n"
                f"📦 **Plano:** {plan_name}\n"
                f"⏳ **Válido por:** {days} dias\n\n"
                f"Aproveite! 🎉"
            ),
            "color": 0x57F287
        }
        await self._send_dm(owner_id, embed=embed)

    async def notify_renewal(self, owner_id: int, guild_name: str, days: int):
        embed = {
            "title": "🔄 Plano renovado!",
            "description": (
                f"🏠 **Servidor:** {guild_name}\n"
                f"⏳ **Mais {days} dias** adicionados ao seu plano. ✅"
            ),
            "color": 0x5865F2  # azul
        }
        await self._send_dm(owner_id, embed=embed)

    async def notify_deactivation(self, owner_id: int, guild_name: str):
        embed = {
            "title": "🚫 Plano encerrado",
            "description": (
                f"🏠 **Servidor:** {guild_name}\n"
                f"Seu plano foi encerrado. Entre em contato para reativar."
            ),
            "color": 0xED4245  # vermelho
        }
        await self._send_dm(owner_id, embed=embed)

    async def notify_expiring_soon(self, owner_id: int, guild_name: str, hours_left: int):
        embed = {
            "title": "⚠️ Plano vencendo em breve!",
            "description": (
                f"🏠 **Servidor:** {guild_name}\n"
                f"⏰ Seu plano vence em **{hours_left} horas**.\n"
                f"Renove agora para não perder o acesso!"
            ),
            "color": 0xFEE75C  # amarelo
        }
        await self._send_dm(owner_id, embed=embed)

    async def notify_expired(self, owner_id: int, guild_name: str):
        embed = {
            "title": "❌ Plano vencido",
            "description": (
                f"🏠 **Servidor:** {guild_name}\n"
                f"Seu plano venceu e o bot foi bloqueado.\n"
                f"Entre em contato com o suporte para reativar."
            ),
            "color": 0xED4245
        }
        await self._send_dm(owner_id, embed=embed)


notifier = Notifier()
