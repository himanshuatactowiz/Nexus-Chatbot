"""TMS Chatbot placeholder profile (disabled until configured)."""

import os

from app.bots.base import BotProfile
from app.database.schema_manager import DEFAULT_EXCLUDED_FIELDS


def build_tms_profile() -> BotProfile:
    """Construct the TMS bot profile (disabled unless TMS_MONGODB_URI is configured)."""
    tms_uri = os.getenv("TMS_MONGODB_URI", "").strip()
    tms_db = os.getenv("TMS_MONGODB_DB_NAME", "tms_live").strip()
    return BotProfile(
        bot_id="tms",
        display_name="TMS Chatbot",
        enabled=bool(tms_uri and os.getenv("TMS_BOT_ENABLED", "").lower() == "true"),
        mongodb_uri=tms_uri,
        mongodb_db_name=tms_db,
        system_prompt=(
            "You are TMS Assistant, a concise AI assistant for the TMS dashboard."
        ),
        excluded_fields=DEFAULT_EXCLUDED_FIELDS,
        chroma_collection_name="tms_docs",
        role_permissions_enabled=True,
    )
