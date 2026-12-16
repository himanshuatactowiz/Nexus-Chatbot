"""Registry resolving ?bot= query parameters to BotProfile instances."""

from fastapi import HTTPException, status

from app.bots.base import BotProfile
from app.bots.nexus import build_nexus_profile
from app.bots.tms import build_tms_profile


def list_bot_profiles() -> dict[str, BotProfile]:
    """Return all registered bot profiles keyed by bot_id."""
    return {
        "nexus": build_nexus_profile(),
        "tms": build_tms_profile(),
    }


def get_bot_profile(bot: str | None = None) -> BotProfile:
    """Resolve a bot identifier (?bot=) to an enabled BotProfile or raise HTTP 404/503."""
    bot_id = (bot or "nexus").strip().lower()
    profiles = list_bot_profiles()
    profile = profiles.get(bot_id)
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Unknown bot '{bot_id}'.",
        )
    if not profile.enabled:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Bot '{bot_id}' is not configured yet.",
        )
    return profile
