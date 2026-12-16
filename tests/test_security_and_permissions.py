"""Security, validator bypass, auth, bot switching, and role-permission tests."""

import bcrypt
from bson import ObjectId
from fastapi import HTTPException
from fastapi.testclient import TestClient
import pytest

from app.api.dependencies import get_chat_service, get_current_user
from app.bots.registry import get_bot_profile
from app.core.permissions import ALWAYS_BLOCKED_COLLECTIONS, AccessContext, build_access_context
from app.core.security import (
    AuthenticatedUser,
    authenticate_user,
    create_access_token,
    decode_access_token,
)
from app.database.query_validator import QueryValidationError, QueryValidator
from app.main import app
from app.orchestration.agent import OrchestrationAgent, READ_ONLY_REFUSAL


class _StubCol:
    def __init__(self, docs):
        self._docs = docs

    def find_one(self, query=None, projection=None):
        for d in self._docs:
            if self._matches(d, query or {}):
                return dict(d)
        return None

    def find(self, query=None, projection=None):
        return [dict(d) for d in self._docs if self._matches(d, query or {})]

    @staticmethod
    def _matches(doc, query):
        for k, v in query.items():
            if k == "$or":
                if not any(_StubCol._matches(doc, sub) for sub in v):
                    return False
                continue
            val = doc.get(k)
            if isinstance(v, dict):
                if "$in" in v:
                    targets = v["$in"]
                    if isinstance(val, list):
                        if not any(x in targets for x in val):
                            return False
                    elif val not in targets:
                        return False
                elif "$regex" in v:
                    import re
                    pat = v["$regex"]
                    flags = re.I if "i" in v.get("$options", "") else 0
                    if not isinstance(val, str) or not re.search(pat, val, flags):
                        return False
            elif val != v:
                return False
        return True


class _StubDB:
    def __init__(self, data: dict[str, list[dict]]) -> None:
        self._cols = {k: _StubCol(v) for k, v in data.items()}

    def list_collection_names(self) -> list[str]:
        return list(self._cols.keys())

    def __getitem__(self, name: str) -> _StubCol:
        return self._cols[name]


def test_validator_blocks_union_with_and_nested_lookup_bypass():
    v = QueryValidator(allowed_collections={"projects", "feeds"})

    with pytest.raises(QueryValidationError):
        v.validate("projects", [{"$unionWith": {"coll": "users", "pipeline": []}}])

    with pytest.raises(QueryValidationError):
        v.validate(
            "projects",
            [{
                "$lookup": {
                    "from": "feeds",
                    "pipeline": [{"$lookup": {"from": "users", "pipeline": [], "as": "u"}}],
                    "as": "f",
                }
            }],
        )

    with pytest.raises(QueryValidationError):
        v.validate(
            "projects",
            [{"$lookup": {"from": "feeds", "pipeline": [{"$out": "hacked"}], "as": "f"}}],
        )


def test_write_intent_returns_fixed_read_only_refusal():
    class _DummyLLM:
        model = "stub"

        def chat(self, *args, **kwargs):
            return "write"

    agent = OrchestrationAgent(llm_client=_DummyLLM())
    res = agent.handle_message("u1", "delete project ACT-RKSSAP-2796")
    assert res["answer"] == READ_ONLY_REFUSAL

    res2 = agent.handle_message("u1", "create a task")
    assert res2["answer"] == READ_ONLY_REFUSAL

    from app.orchestration.router import RequestCategory, RequestRouter
    offline_router = RequestRouter(llm_client=None)
    assert offline_router.route("create a task") == RequestCategory.WRITE
    assert offline_router.route("who created project ACT-RKSSAP-2796?") == RequestCategory.DATABASE


def test_bot_registry_resolution():
    assert get_bot_profile(None).bot_id == "nexus"
    assert get_bot_profile("nexus").bot_id == "nexus"

    with pytest.raises(HTTPException) as exc_503:
        get_bot_profile("tms")
    assert exc_503.value.status_code == 503

    with pytest.raises(HTTPException) as exc_404:
        get_bot_profile("unknown_bot")
    assert exc_404.value.status_code == 404


def test_auth_login_disabled_case_insensitive_and_cross_bot_token():
    pw_hash = bcrypt.hashpw(b"Secret123!", bcrypt.gensalt()).decode()
    uid_active = ObjectId()
    uid_disabled = ObjectId()
    role_dev = ObjectId()
    db = _StubDB({
        "users": [
            {
                "_id": uid_active,
                "name": "Dev User",
                "email": "Dev.User@Company.com",
                "password": pw_hash,
                "status": True,
                "roleId": [role_dev],
                "department": ["Development"],
            },
            {
                "_id": uid_disabled,
                "name": "Disabled User",
                "email": "disabled@company.com",
                "password": pw_hash,
                "status": False,
                "roleId": [role_dev],
            },
        ],
        "roles": [
            {
                "_id": role_dev,
                "roleName": "Developer",
                "Rolelevel": 6,
                "permissions": [{"moduleName": "Projects", "action": ["Read"]}],
            }
        ],
        "projects": [],
        "baulogs": [],
        "loginhistories": [],
    })

    user = authenticate_user(db, "dev.user@company.com", "Secret123!", bot_id="nexus", client_ip="1.1.1.1")
    assert user.user_id == str(uid_active)
    assert "projects" in user.access.allowed_collections
    assert "baulogs" not in user.access.allowed_collections
    assert not user.access.see_all_rows

    token = create_access_token(user.user_id, bot_id="nexus")
    assert decode_access_token(token, expected_bot_id="nexus") == user.user_id

    with pytest.raises(HTTPException) as cross_bot:
        decode_access_token(token, expected_bot_id="tms")
    assert cross_bot.value.status_code == 401

    with pytest.raises(HTTPException) as disabled_exc:
        authenticate_user(db, "disabled@company.com", "Secret123!", bot_id="nexus", client_ip="1.1.1.1")
    assert disabled_exc.value.status_code == 403

    for _ in range(5):
        with pytest.raises(HTTPException):
            authenticate_user(db, "dev.user@company.com", "wrong", bot_id="nexus", client_ip="2.2.2.2")
    with pytest.raises(HTTPException) as rate_exc:
        authenticate_user(db, "dev.user@company.com", "Secret123!", bot_id="nexus", client_ip="2.2.2.2")
    assert rate_exc.value.status_code == 429


def test_reporting_cycle_is_safe_and_test_runs_requires_super_admin():
    u1, u2, r_dev, r_sa = ObjectId(), ObjectId(), ObjectId(), ObjectId()
    db = _StubDB({
        "users": [
            {"_id": u1, "name": "U1", "status": True, "reportingTo": u2, "roleId": [r_dev]},
            {"_id": u2, "name": "U2", "status": True, "reportingTo": u1, "roleId": [r_dev]},
        ],
        "roles": [
            {"_id": r_dev, "roleName": "Developer", "Rolelevel": 6, "permissions": []},
            {"_id": r_sa, "roleName": "Super Admin", "Rolelevel": 1, "permissions": []},
        ],
        "projects": [],
        "baulogs": [],
        "loginhistories": [],
    })
    ctx = build_access_context(db, {"_id": u1, "roleId": [r_dev], "department": []})
    assert set(ctx.visible_user_ids) == {u1, u2}
    assert ALWAYS_BLOCKED_COLLECTIONS.isdisjoint(ctx.allowed_collections)

    app.dependency_overrides[get_current_user] = lambda: AuthenticatedUser(
        user_id=str(u1), email="u1@x.com", name="U1", bot_id="nexus", access=ctx
    )
    try:
        with TestClient(app) as client:
            res = client.get("/test-runs/latest")
            assert res.status_code == 403
    finally:
        app.dependency_overrides.clear()


def test_query_generator_ask_does_not_double_validate_unset():
    from app.database.query_generator import QueryGenerator
    from app.database.schema_manager import SchemaManager

    class _AggCol(_StubCol):
        def aggregate(self, pipeline, maxTimeMS=None):
            assert "$unset" in pipeline[0]
            return [{"total": 2}]

        def find(self, query=None, projection=None):
            return self

        def limit(self, n):
            return self._docs[:n]

    class _AggDB(_StubDB):
        def __init__(self):
            self._cols = {"projects": _AggCol([{"_id": ObjectId(), "status": "New"}])}

    class _LLM:
        def chat(self, *args, **kwargs):
            return '{"collection": "projects", "pipeline": [{"$count": "total"}]}'

    db = _AggDB()
    sm = SchemaManager(db)
    qg = QueryGenerator(db=db, llm_client=_LLM(), schema_manager=sm)
    res = qg.ask("how many projects are there")
    assert res["results"] == [{"total": 2}]


def test_query_generator_normalizes_oid_and_passes_current_user():
    from app.database.query_generator import QueryGenerator
    from app.database.schema_manager import SchemaManager

    uid = ObjectId()
    seen = {}

    class _AggCol(_StubCol):
        def aggregate(self, pipeline, maxTimeMS=None):
            seen["pipeline"] = pipeline
            return [{"total": 3}]

        def find(self, query=None, projection=None):
            return self

        def limit(self, n):
            return self._docs[:n]

    class _AggDB(_StubDB):
        def __init__(self):
            self._cols = {"users": _AggCol([{"_id": uid, "name": "Lead", "reportingTo": uid}])}

    class _LLM:
        def __init__(self):
            self.prompts = []

        def chat(self, messages, *args, **kwargs):
            self.prompts.append(messages[1]["content"])
            return (
                '{"collection": "users", "pipeline": '
                f'[{{"$match": {{"reportingTo": {{"$oid": "{uid}"}}}}}}, {{"$count": "total"}}]}}'
            )

    db = _AggDB()
    llm = _LLM()
    qg = QueryGenerator(db=db, llm_client=llm, schema_manager=SchemaManager(db))
    ctx = AccessContext(
        user_id=str(uid),
        user_name="Lead",
        allowed_collections={"users"},
        see_all_rows=False,
    )
    res = qg.ask("how many people are directly under me", access=ctx)
    assert res["results"] == [{"total": 3}]
    assert str(uid) in llm.prompts[0]
    match_stage = next(s["$match"] for s in seen["pipeline"] if "$match" in s)
    assert match_stage["reportingTo"] == uid
    assert isinstance(match_stage["reportingTo"], ObjectId)


def test_query_generator_supports_multi_collection_questions():
    from app.database.query_generator import QueryGenerator
    from app.database.schema_manager import SchemaManager

    uid = ObjectId()

    class _AggCol(_StubCol):
        def __init__(self, docs, count_val):
            super().__init__(docs)
            self._count_val = count_val

        def aggregate(self, pipeline, maxTimeMS=None):
            return [{"total": self._count_val}]

        def find(self, query=None, projection=None):
            return self

        def limit(self, n):
            return self._docs[:n]

    class _AggDB(_StubDB):
        def __init__(self):
            self._cols = {
                "projects": _AggCol([{"_id": ObjectId(), "developers": [uid]}], 9),
                "feeds": _AggCol([{"_id": ObjectId(), "developers": [uid]}], 18),
            }

    class _LLM:
        def chat(self, *args, **kwargs):
            return (
                '{"queries": ['
                '{"collection": "projects", "pipeline": [{"$count": "total"}]}, '
                '{"collection": "feeds", "pipeline": [{"$count": "total"}]}'
                "]}"
            )

    db = _AggDB()
    qg = QueryGenerator(db=db, llm_client=_LLM(), schema_manager=SchemaManager(db))
    ctx = AccessContext(
        user_id=str(uid),
        user_name="Lead",
        allowed_collections={"projects", "feeds"},
        see_all_rows=False,
        visible_user_ids=[uid],
        collection_user_fields={"projects": ["developers"], "feeds": ["developers"]},
    )
    res = qg.ask("how many projects and feeds are there", access=ctx)
    assert res["collection"] == "projects, feeds"
    assert res["results"] == [
        {"_collection": "projects", "total": 9},
        {"_collection": "feeds", "total": 18},
    ]

    from app.models.response import ChatResponse
    model = ChatResponse(
        conversation_id="c1",
        category="database",
        answer="Projects: 9, Feeds: 18",
        data={
            "collection": res["collection"],
            "pipeline": res["pipeline"],
            "row_count": 2,
            "table": {"columns": ["_collection", "total"], "rows": res["results"]},
            "metrics": {},
            "chart": None,
        },
    )
    assert model.data is not None
