"""Role-based collection, field, and row-level permissions for Nexus Chatbot."""

from dataclasses import dataclass, field
from typing import Any

from bson import ObjectId
from pymongo.database import Database

from app.database.schema_manager import SchemaManager, _USER_REF_FIELDS

BASIC_USER_FIELDS = frozenset({
    "_id",
    "name",
    "department",
    "designation",
    "status",
    "reportingTo",
    "roleId",
})

ALWAYS_BLOCKED_COLLECTIONS = frozenset({"baulogs", "loginhistories"})

_PARENT_QAFILE_COLLECTIONS = frozenset({"qareports", "clustertrackers"})
_PARENT_TASK_COLLECTIONS = frozenset({"taskcomments", "taskhistories"})


@dataclass(frozen=True)
class AccessContext:
    """Resolved permissions and row-scoping context for an authenticated user."""

    user_id: str
    user_name: str = ""
    role_names: list[str] = field(default_factory=list)
    min_role_level: int = 99
    is_super_admin: bool = False
    is_hr: bool = False
    see_all_rows: bool = False
    can_view_full_users: bool = False
    allowed_collections: set[str] = field(default_factory=set)
    blocked_collections: set[str] = field(default_factory=set)
    visible_user_ids: list[ObjectId] = field(default_factory=list)
    visible_project_ids: list[ObjectId] = field(default_factory=list)
    visible_qafile_ids: list[ObjectId] = field(default_factory=list)
    visible_task_ids: list[ObjectId] = field(default_factory=list)
    collection_user_fields: dict[str, list[str]] = field(default_factory=dict)

    def to_summary(self) -> dict[str, Any]:
        """Return a JSON-serializable summary for the My Access UI panel."""
        return {
            "roles": self.role_names,
            "role_level": self.min_role_level,
            "is_super_admin": self.is_super_admin,
            "allowed_collections": sorted(self.allowed_collections),
            "blocked_collections": sorted(self.blocked_collections),
            "row_scope": "All records" if self.see_all_rows else "Own & reporting team records",
            "user_fields_scope": "Full user profile" if self.can_view_full_users else "Basic directory fields",
        }

    def get_row_filter(self, collection: str) -> dict[str, Any] | None:
        """Return a mandatory MongoDB $match filter for schema-driven row scoping, or None."""
        if self.see_all_rows or collection == "users":
            return None
        if collection == "leaverequests" and self.is_hr:
            return None

        user_fields = self.collection_user_fields.get(collection)
        if user_fields:
            return {"$or": [{f: {"$in": self.visible_user_ids}} for f in user_fields]}
        if collection in _PARENT_QAFILE_COLLECTIONS:
            return {"qaFileId": {"$in": self.visible_qafile_ids}}
        if collection in _PARENT_TASK_COLLECTIONS:
            return {"task": {"$in": self.visible_task_ids}}

        # Collections without person or parent links are restricted to levels 1-4.
        return {"_id": {"$in": []}}


def _collect_reporting_subtree(db: Database, root_oid: ObjectId) -> list[ObjectId]:
    """Traverse reportingTo edges via cycle-safe BFS to find user + all direct/indirect reports."""
    visited: set[ObjectId] = {root_oid}
    frontier: list[ObjectId] = [root_oid]
    while frontier:
        children = list(
            db["users"].find({"reportingTo": {"$in": frontier}}, {"_id": 1})
        )
        next_frontier: list[ObjectId] = []
        for child in children:
            cid = child.get("_id")
            if isinstance(cid, ObjectId) and cid not in visited:
                visited.add(cid)
                next_frontier.append(cid)
        frontier = next_frontier
    return list(visited)


def _has_perm(perms: dict[str, set[str]], module: str, *actions: str) -> bool:
    mod_actions = perms.get(module.lower(), set())
    return any(a.lower() in mod_actions for a in actions)


def _detect_user_fields(db: Database, collection: str, sample_size: int = 10) -> list[str]:
    """Detect user-reference fields present in a collection's schema."""
    try:
        schema = SchemaManager(db, allowed_collections={collection}).get_collection_schema(
            collection, sample_size=sample_size
        )
    except Exception:
        return []
    return [
        field
        for field in schema
        if field != "_id" and field.rsplit(".", 1)[-1] in _USER_REF_FIELDS
    ]


def build_access_context(db: Database, user_doc: dict[str, Any]) -> AccessContext:
    """Resolve roles, allowed collections, field scope, and row-scoping IDs for a user."""
    all_collections = {
        name for name in db.list_collection_names() if not name.startswith("system.")
    }

    role_ids = user_doc.get("roleId") or []
    if isinstance(role_ids, ObjectId):
        role_ids = [role_ids]
    role_docs = list(db["roles"].find({"_id": {"$in": role_ids}})) if role_ids else []

    role_names = [str(r.get("roleName", "")) for r in role_docs if r.get("roleName")]
    levels = [int(r["Rolelevel"]) for r in role_docs if isinstance(r.get("Rolelevel"), int)]
    min_level = min(levels) if levels else 99
    is_super_admin = min_level == 1 or "Super Admin" in role_names

    depts = user_doc.get("department") or []
    if isinstance(depts, str):
        depts = [depts]
    is_hr = "HR" in depts or "HR" in role_names

    # Combine permissions across all roles
    perms: dict[str, set[str]] = {}
    for role in role_docs:
        for entry in role.get("permissions") or []:
            mod = str(entry.get("moduleName", "")).strip().lower()
            acts = {str(a).strip().lower() for a in (entry.get("action") or [])}
            if mod:
                perms.setdefault(mod, set()).update(acts)

    allowed: set[str] = {"users"}  # Basic directory fields always readable for name resolution
    if _has_perm(perms, "Projects", "Read", "View"):
        allowed.add("projects")
    if _has_perm(perms, "Projects", "FeedView"):
        allowed.add("feeds")
    if _has_perm(perms, "Projects", "ClusterTracker"):
        allowed.add("clustertrackers")
    if _has_perm(perms, "QAFiles", "View"):
        allowed.update({"qafiles", "qareports", "qaautoqaattempts"})
    if _has_perm(perms, "QATool", "View"):
        allowed.update({c for c in all_collections if c.startswith("qatool")})
    if _has_perm(perms, "WorkReport", "View"):
        allowed.add("workreports")
    if _has_perm(perms, "Escalations", "View"):
        allowed.add("escalations")
    if _has_perm(perms, "TaskManager", "View"):
        allowed.update({"tasks", "scheduledtasks", "taskcomments", "taskhistories"})
    if _has_perm(perms, "ProxyTracker", "viewAllKeys"):
        allowed.update({c for c in all_collections if c.startswith("feedproxy")})
    if _has_perm(perms, "Role", "View"):
        allowed.update({"roles", "modules"})

    see_all_rows = min_level <= 4
    if "leaverequests" in all_collections:
        allowed.add("leaverequests")

    # Never allow blocked audit/password-bearing collections
    allowed = (allowed & all_collections) - ALWAYS_BLOCKED_COLLECTIONS
    blocked = all_collections - allowed

    can_view_full_users = is_super_admin or _has_perm(perms, "User", "View")

    user_oid = user_doc["_id"]
    visible_user_ids: list[ObjectId] = []
    visible_project_ids: list[ObjectId] = []
    visible_qafile_ids: list[ObjectId] = []
    visible_task_ids: list[ObjectId] = []
    collection_user_fields: dict[str, list[str]] = {}

    if not see_all_rows:
        visible_user_ids = _collect_reporting_subtree(db, user_oid)
        for col in allowed:
            if col == "users":
                continue
            uf = _detect_user_fields(db, col)
            if uf:
                collection_user_fields[col] = uf

        if "projects" in collection_user_fields:
            proj_docs = list(
                db["projects"].find(
                    {"$or": [{f: {"$in": visible_user_ids}} for f in collection_user_fields["projects"]]},
                    {"_id": 1},
                )
            )
            visible_project_ids = [p["_id"] for p in proj_docs]

        if (allowed & _PARENT_QAFILE_COLLECTIONS) and "qafiles" in all_collections:
            qa_fields = collection_user_fields.get("qafiles") or _detect_user_fields(db, "qafiles")
            if qa_fields:
                qa_docs = list(
                    db["qafiles"].find(
                        {"$or": [{f: {"$in": visible_user_ids}} for f in qa_fields]},
                        {"_id": 1},
                    )
                )
                visible_qafile_ids = [q["_id"] for q in qa_docs]

        if (allowed & _PARENT_TASK_COLLECTIONS) and "tasks" in all_collections:
            task_fields = collection_user_fields.get("tasks") or _detect_user_fields(db, "tasks")
            if task_fields:
                task_docs = list(
                    db["tasks"].find(
                        {"$or": [{f: {"$in": visible_user_ids}} for f in task_fields]},
                        {"_id": 1},
                    )
                )
                visible_task_ids = [t["_id"] for t in task_docs]

    return AccessContext(
        user_id=str(user_oid),
        user_name=str(user_doc.get("name", "")),
        role_names=role_names,
        min_role_level=min_level,
        is_super_admin=is_super_admin,
        is_hr=is_hr,
        see_all_rows=see_all_rows,
        can_view_full_users=can_view_full_users,
        allowed_collections=allowed,
        blocked_collections=blocked,
        visible_user_ids=visible_user_ids,
        visible_project_ids=visible_project_ids,
        visible_qafile_ids=visible_qafile_ids,
        visible_task_ids=visible_task_ids,
        collection_user_fields=collection_user_fields,
    )
