"""Base dataclass describing a switchable chatbot profile."""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class BotProfile:
    """Configuration profile for a single chatbot instance."""

    bot_id: str
    display_name: str
    enabled: bool
    mongodb_uri: str
    mongodb_db_name: str
    system_prompt: str
    query_rules: str = ""
    selector_hints: str = ""
    user_ref_fields: frozenset[str] = field(default_factory=frozenset)
    collection_ref_map: dict[str, str] = field(default_factory=dict)
    excluded_fields: frozenset[str] = field(default_factory=frozenset)
    chroma_collection_name: str = "nexus_docs"
    role_permissions_enabled: bool = True
