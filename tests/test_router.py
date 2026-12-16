"""Tests for dynamic request routing and collection-aware query schema selection."""

from bson import ObjectId

from app.analytics.chart_generator import ChartGenerator
from app.analytics.reports import ReportGenerator
from app.api.routes.test_runs import load_latest_test_run
from app.database.query_generator import QueryGenerator
from app.database.query_validator import QueryValidationError, QueryValidator
from app.database.schema_manager import SchemaManager
from app.llm.client import OllamaClientError
from app.orchestration.router import RequestCategory, RequestRouter


class _FakeLLMClient:
    def __init__(self, reply: str | list[str] = "database", fail: bool = False) -> None:
        self.reply = reply
        self.fail = fail
        self.calls: list[list[dict[str, str]]] = []

    def chat(self, messages, model=None, temperature=None) -> str:
        self.calls.append(messages)
        if self.fail:
            raise OllamaClientError("offline")
        if isinstance(self.reply, list):
            return self.reply.pop(0)
        return self.reply


class _FakeSchemaManager:
    def __init__(self, collections: list[str]) -> None:
        self.allowed_collections = set(collections)
        self.excluded_fields = set()
        self._collections = collections
        self.requested: list[str] = []

    def list_collections(self) -> list[str]:
        return list(self._collections)

    def get_collection_schema(self, name: str, sample_size: int = 20) -> dict[str, list[str]]:
        self.requested.append(name)
        return {"_id": ["ObjectId"], "projectCode": ["str"], "nested.field": ["str"]}

    def get_database_schema(self, sample_size: int = 20) -> dict[str, dict[str, list[str]]]:
        return {name: self.get_collection_schema(name) for name in self._collections}


def test_dynamic_llm_routing_includes_collections_and_strips_think_tags():
    llm = _FakeLLMClient(reply="<think>Looks like a project code in projects</think>\ndatabase")
    router = RequestRouter(llm_client=llm, collections=["projects", "feeds"])

    category = router.route("Tell me about ACT-RKSSAP-2796")

    assert category == RequestCategory.DATABASE
    assert len(llm.calls) == 1
    system_msg = llm.calls[0][0]["content"]
    assert "feeds, projects" in system_msg


def test_router_falls_back_to_keywords_on_llm_error():
    llm = _FakeLLMClient(fail=True)
    router = RequestRouter(llm_client=llm)

    assert router.route("status of project ACT-RKSSAP-2796") == RequestCategory.DATABASE
    assert router.route("how to configure setup") == RequestCategory.DOCUMENTATION
    assert router.route("hello there") == RequestCategory.GENERAL


def test_query_generator_narrows_large_collection_list():
    collections = [
        "projects", "feeds", "tasks", "users", "workreports", "qareports", "escalations"
    ]
    sm = _FakeSchemaManager(collections)
    llm = _FakeLLMClient(
        reply=[
            '<think>pick projects</think>["projects"]',
            '{"collection": "projects", "pipeline": [{"$match": {"projectCode": "ACT-RKSSAP-2796"}}]}',
        ]
    )
    qg = QueryGenerator(db=None, llm_client=llm, schema_manager=sm)

    query = qg.generate_query("Tell me about ACT-RKSSAP-2796")

    assert query["collection"] == "projects"
    assert sm.requested == ["projects"]


def test_query_generator_includes_conversation_history():
    sm = _FakeSchemaManager(["projects", "feeds"])
    llm = _FakeLLMClient(
        reply='{"collection": "projects", "pipeline": [{"$match": {"projectCode": "ACT-RKSSAP-2796"}}]}'
    )
    qg = QueryGenerator(db=None, llm_client=llm, schema_manager=sm)

    qg.generate_query(
        "how many feeds are under that project",
        history=[{"role": "user", "content": "Tell me about ACT-RKSSAP-2796"}],
    )

    assert "ACT-RKSSAP-2796" in llm.calls[0][1]["content"]


def test_query_validator_allows_safe_lookup_and_blocks_disallowed_target():
    validator = QueryValidator(allowed_collections={"projects", "feeds"})
    ok = validator.validate(
        "projects",
        [
            {"$match": {"projectCode": "ACT-RKSSAP-2796"}},
            {
                "$lookup": {
                    "from": "feeds",
                    "localField": "_id",
                    "foreignField": "projectId",
                    "as": "feeds",
                }
            },
        ],
    )
    assert ok[0] == {"$unset": sorted(validator.excluded_fields)}
    assert ok[2]["$lookup"]["from"] == "feeds"
    assert ok[2]["$lookup"]["pipeline"][0] == {"$unset": sorted(validator.excluded_fields)}

    try:
        validator.validate(
            "projects",
            [{"$lookup": {"from": "system.users", "localField": "_id", "foreignField": "id", "as": "x"}}],
        )
        assert False, "Expected QueryValidationError for system.users"
    except QueryValidationError:
        pass


class _FakeCollection:
    def __init__(self, docs: list[dict]) -> None:
        self._docs = docs

    def find(self):
        return self

    def limit(self, n: int):
        return self._docs[:n]

    def distinct(self, field: str):
        seen = []
        for d in self._docs:
            val = d.get(field)
            items = val if isinstance(val, list) else [val]
            for item in items:
                if item is not None and item not in seen:
                    seen.append(item)
        return seen


class _FakeDB:
    def __init__(self, collections: dict[str, list[dict]]) -> None:
        self._collections = {k: _FakeCollection(v) for k, v in collections.items()}

    def list_collection_names(self) -> list[str]:
        return list(self._collections.keys())

    def __getitem__(self, name: str) -> _FakeCollection:
        return self._collections[name]


def test_schema_manager_rich_schema_includes_list_types_refs_and_enums():
    oid = ObjectId()
    db = _FakeDB(
        {
            "projects": [
                {"_id": oid, "status": "On-Hold", "department": ["Development"], "developers": [oid]},
                {"_id": ObjectId(), "status": "Developed", "department": ["R&D"], "developers": [oid]},
            ],
            "users": [
                {"_id": oid, "name": "Ravindrapal Rathore", "originalPassword": "secret"}
            ],
            "escalations": [
                {"_id": ObjectId(), "project": oid, "assignTo": [oid]}
            ],
        }
    )
    sm = SchemaManager(db)
    rich_proj = sm.get_rich_collection_schema("projects")
    rich_users = sm.get_rich_collection_schema("users")
    rich_esc = sm.get_rich_collection_schema("escalations")

    assert rich_proj["developers"] == {"types": ["list[ObjectId]"], "ref": "users._id"}
    assert rich_proj["status"] == {"types": ["str"], "values": ["Developed", "On-Hold"]}
    assert rich_proj["department"] == {"types": ["list[str]"], "values": ["Development", "R&D"]}
    assert rich_esc["project"] == {"types": ["ObjectId"], "ref": "projects._id"}
    assert rich_esc["assignTo"] == {"types": ["list[ObjectId]"], "ref": "users._id"}
    assert "originalPassword" not in rich_users


def test_report_and_chart_skip_single_count_misinterpretation():
    llm = _FakeLLMClient(reply="There are 31 active QA users.")
    rg = ReportGenerator(llm_client=llm)
    report = rg.generate_report(
        "How many active users are in the QA department?",
        [{"activeQaUsers": 31}],
        explain=True,
    )
    assert "Aggregated query result" in llm.calls[0][1]["content"]
    assert report["summary_text"] == "There are 31 active QA users."

    cg = ChartGenerator()
    assert cg.generate_chart([{"activeQaUsers": 31}]) is None
    assert cg.generate_chart([{"status": "Open", "__v": 0}, {"status": "Closed", "__v": 1}]) is None


def test_load_latest_test_run_reads_report(tmp_path):
    report = tmp_path / "report.json"
    report.write_text(
        '{"run_at": "2026-12-16T10:00:00Z", "total": 1, "passed": 1, '
        '"results": [{"id": "q1", "passed": true}]}',
        encoding="utf-8",
    )
    loaded = load_latest_test_run(report)
    assert loaded["total"] == 1
    assert loaded["passed"] == 1
    assert loaded["results"][0]["id"] == "q1"
