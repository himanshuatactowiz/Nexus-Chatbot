"""Bot profile registry and configuration."""

from app.bots.base import BotProfile
from app.bots.registry import get_bot_profile, list_bot_profiles

__all__ = ["BotProfile", "get_bot_profile", "list_bot_profiles"]
