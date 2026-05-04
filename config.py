"""
api/config.py
Configurações carregadas via variáveis de ambiente.
Crie um arquivo .env na raiz com essas variáveis.
"""

import os
from dotenv import load_dotenv

load_dotenv()


class Settings:
    # ── Mercado Pago ──────────────────────────────────────────────────────
    MP_ACCESS_TOKEN: str = os.getenv("MP_ACCESS_TOKEN", "")
    MP_WEBHOOK_SECRET: str = os.getenv("MP_WEBHOOK_SECRET", "")

    # URL publica da API
    WEBHOOK_URL: str = os.getenv("WEBHOOK_URL", "") + "/webhook/mercadopago"

    # ── Discord Bot (para notificações via DM) ────────────────────────────
    DISCORD_BOT_TOKEN: str = os.getenv("DISCORD_BOT_TOKEN", "")

    # ── Segurança da API ──────────────────────────────────────────────────
    # Chave que o bot usa para chamar a API. Gere uma string aleatória longa.
    API_KEY: str = os.getenv("API_KEY", "troque-por-uma-chave-segura")

    # ── Polling ───────────────────────────────────────────────────────────
    # Intervalo de checagem de pagamentos pendentes (segundos)
    POLLING_INTERVAL: int = int(os.getenv("POLLING_INTERVAL", "30"))

    # ── Dados ─────────────────────────────────────────────────────────────
    DATA_FILE: str = os.getenv("DATA_FILE", "data.json")


settings = Settings()
