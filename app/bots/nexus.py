"""Nexus Chatbot profile."""

from app.bots.base import BotProfile
from app.core.config import settings
from app.database.schema_manager import (
    DEFAULT_EXCLUDED_FIELDS,
    _COLLECTION_REF_MAP,
    _USER_REF_FIELDS,
)
from app.llm.prompts import DEFAULT_SYSTEM_PROMPT

NEXUS_QUERY_RULES = (
    "1. When filtering by a referenced entity (e.g. a developer/user name on a project, "
    "or a projectCode on feeds/qafiles), use $lookup (matching localField to foreignField) "
    "instead of matching a name string against an ObjectId field.\n"
    "2. On 'projects', 'createdBy' is only the record creator — actual team members are "
    "stored in role arrays (developers, teamLead, bauPerson, primaryprojectManager, "
    "secondaryprojectManager, csprojectManager, projectCoordinator, QaManager, "
    "primaryQATeamLead, secondaryQATeamLead, primaryQaPerson, secondaryQaPerson). "
    "If the question specifies a role (e.g. 'as a developer', 'team lead', 'QA'), filter "
    "ONLY on that specific field; only combine role arrays with $addFields + $concatArrays "
    "(using $ifNull: ['$field', []]) when no specific role is named (e.g. 'handled by').\n"
    "3. When matching human names or partial text, use case-insensitive $regex "
    '(e.g. {"$regex": "ravindrapal.*rathor", "$options": "i"}) rather than exact equality.\n'
    "4. When a field provides 'values', ONLY filter using values from that list.\n"
)

NEXUS_SELECTOR_HINTS = (
    "If the question mentions a person's name (developer, QA, manager), include 'users' "
    "alongside the main collection. If it mentions delays, include 'qafiles', 'feeds', "
    "or 'projects' as needed. "
)


def build_nexus_profile() -> BotProfile:
    """Construct the Nexus bot profile from current settings."""
    return BotProfile(
        bot_id="nexus",
        display_name="Nexus Chatbot",
        enabled=True,
        mongodb_uri=settings.mongodb_uri,
        mongodb_db_name=settings.mongodb_db_name,
        system_prompt=DEFAULT_SYSTEM_PROMPT,
        query_rules=NEXUS_QUERY_RULES,
        selector_hints=NEXUS_SELECTOR_HINTS,
        user_ref_fields=_USER_REF_FIELDS,
        collection_ref_map=dict(_COLLECTION_REF_MAP),
        excluded_fields=DEFAULT_EXCLUDED_FIELDS,
        chroma_collection_name="nexus_docs",
        role_permissions_enabled=True,
    )
