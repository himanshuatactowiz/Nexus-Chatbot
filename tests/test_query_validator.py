"""Tests for MongoDB QueryValidator safety rules."""

import pytest

from app.database.query_validator import QueryValidationError, QueryValidator


def test_validator_injects_limit_and_clamps_excessive_limit():
    validator = QueryValidator(allowed_collections={"projects"}, max_limit=50)

    without_limit = validator.validate("projects", [{"$match": {"status": "active"}}])
    assert without_limit[-1] == {"$limit": 50}

    clamped = validator.validate("projects", [{"$limit": 500}])
    assert clamped[-1] == {"$limit": 50}
    assert "$unset" in clamped[0]


def test_validator_blocks_disallowed_collection_and_system():
    validator = QueryValidator(allowed_collections={"projects"})

    with pytest.raises(QueryValidationError):
        validator.validate("users", [{"$count": "total"}])

    with pytest.raises(QueryValidationError):
        validator.validate("system.users", [{"$count": "total"}])


def test_validator_blocks_write_stages_and_operators():
    validator = QueryValidator()

    for bad_stage in (
        [{"$out": "stolen"}],
        [{"$merge": {"into": "stolen"}}],
        [{"$match": {"$where": "this.a > 1"}}],
    ):
        with pytest.raises(QueryValidationError):
            validator.validate("projects", bad_stage)


def test_validator_blocks_sensitive_fields():
    validator = QueryValidator()

    with pytest.raises(QueryValidationError):
        validator.validate("users", [{"$project": {"password": 1}}])

    with pytest.raises(QueryValidationError):
        validator.validate("users", [{"$match": {"auth.token": "abc"}}])
