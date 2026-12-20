# SPDX-License-Identifier: Apache-2.0
"""Controllo delle esportazioni dichiarate con la prova a secco: ``check_exports`` (spec 09)."""

from __future__ import annotations

import pytest
import requests
from bigquery_fakes import CUSTOM_DATASET
from exports_helpers import (
    CSV,
    READ,
    TABLE,
    by_name,
    declaration,
    dry_runs,
    program,
    refuse,
    table_source,
    view_source,
)
from google.api_core import exceptions as api_exceptions
from structlog.testing import capture_logs
from tables_helpers import ESTIMATE, SOURCE

from pynteracta_dtm import exports
from pynteracta_dtm.exceptions import (
    AuthenticationError,
    BigQueryError,
    ConfigurationError,
    UnknownExportError,
)
from pynteracta_dtm.exports import ExportCheck

LIMIT = 500


@pytest.fixture
def repo(content_repo, exports_bigquery, clock):
    """Un repository con la vista d'origine pubblicata e la sua lettura programmata."""
    view_source(content_repo, exports_bigquery)
    return content_repo


@pytest.mark.criterio("09-C05")
def test_a_valid_declaration_reads_the_published_source(repo, exports_bigquery):
    repo.write_export("example_e", CSV)

    (result,) = exports.check_exports(repo.profile())

    limit = repo.profile().settings.max_bytes_billed
    assert result == ExportCheck("example_e", "valid", estimated_bytes=ESTIMATE, limit=limit)
    (call,) = dry_runs(exports_bigquery)
    assert call.target == READ.format(SOURCE)
    assert call.config.dry_run is True
    assert call.config.maximum_bytes_billed == limit
    assert exports_bigquery.jobs == []
    assert exports_bigquery.methods()[-1] == "close"


@pytest.mark.criterio("09-C03")
def test_a_table_is_read_like_a_view(repo, exports_bigquery):
    table_source(repo, exports_bigquery)
    repo.write_export("example_e", declaration(TABLE))

    (result,) = exports.check_exports(repo.profile())

    assert result.outcome == "valid"
    assert [call.target for call in dry_runs(exports_bigquery)] == [READ.format(TABLE)]


@pytest.mark.criterio("09-C05")
@pytest.mark.parametrize(
    "error",
    [
        api_exceptions.NotFound(
            "Not found: Table example", errors=[{"reason": "notFound", "message": "Gone"}]
        ),
        api_exceptions.BadRequest(
            "Unrecognized name", errors=[{"reason": "invalidQuery", "message": "Gone"}]
        ),
    ],
    ids=["not-published", "broken"],
)
def test_a_dry_run_refused_by_bigquery_makes_it_not_valid(repo, exports_bigquery, error):
    repo.write("example_gone", "SELECT 1 AS example_id")
    program(exports_bigquery, "example_gone", dry_run_error=error)
    repo.write_export("example_a", declaration("example_gone"))
    repo.write_export("example_b", CSV)

    results = by_name(exports.check_exports(repo.profile()))

    assert (results["example_a"].outcome, results["example_a"].reason) == ("invalid", "Gone")
    assert results["example_b"].outcome == "valid"


@pytest.mark.criterio("09-C05")
@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("source = ", "not valid TOML"),
        ('format = "csv"\n', "'source' is missing"),
        (f'source = "{SOURCE}"\n', "'format' is missing"),
        (CSV + "example_key = 1\n", "unknown key 'example_key'"),
        (declaration(fmt="xlsx"), "'format' must be one of"),
        (CSV + 'dated = "yes"\n', "'dated' must be true or false"),
        (CSV + 'dated = true\ntimezone = "Example/Nowhere"\n', "is not a known time zone"),
        (CSV + 'timezone = "Europe/Rome"\n', "allowed only with dated = true"),
        (CSV + "max_bytes_billed = 0\n", "must be a positive integer"),
        (declaration("example_missing"), "has neither a file in views/ nor a declaration"),
        (declaration("example_bad"), "the file of the source view 'example_bad' is not valid"),
    ],
)
def test_local_problems_and_valid_ones_together(repo, exports_bigquery, text, reason):
    repo.write("example_bad", "DELETE FROM `example-project`.`example_custom`.`example_x`")
    repo.write_export("example_a", text)
    repo.write_export("example_b", CSV)

    results = by_name(exports.check_exports(repo.profile()))

    assert results["example_a"].outcome == "invalid"
    assert reason in results["example_a"].reason
    assert results["example_b"] == ExportCheck(
        "example_b", "valid", estimated_bytes=ESTIMATE, limit=results["example_b"].limit
    )
    assert len(dry_runs(exports_bigquery)) == 1


@pytest.mark.criterio("09-C06")
def test_two_exports_of_the_same_file_are_both_not_valid(repo, exports_bigquery, clock):
    repo.write_export("example_e", CSV + "dated = true\n")
    repo.write_export("example_e_2026-12-18", CSV)
    repo.write_export("example_other", CSV)

    results = by_name(exports.check_exports(repo.profile()))

    assert [r.outcome for r in results.values()] == ["invalid", "invalid", "valid"]
    assert "'example_e_2026-12-18'" in results["example_e"].reason
    assert "'example_e'" in results["example_e_2026-12-18"].reason
    assert len(dry_runs(exports_bigquery)) == 1
    (alone,) = exports.check_exports(repo.profile(), ["example_e"])
    assert alone.outcome == "valid"


@pytest.mark.criterio("09-C06")
def test_the_day_of_the_duplicates_can_be_given(repo, exports_bigquery, clock):
    repo.write_export("example_e", CSV + "dated = true\n")
    repo.write_export("example_e_2026-12-18", CSV)

    tomorrow = clock.now.replace(day=19)
    results = exports.check_exports(repo.profile(), now=tomorrow)

    assert [r.outcome for r in results] == ["valid", "valid"]


@pytest.mark.criterio("09-C08")
def test_an_estimate_over_the_limit_is_a_warning(repo):
    repo.write_export("example_e", CSV)

    (result,) = exports.check_exports(repo.profile(max_bytes_billed=str(LIMIT)))

    assert (result.outcome, result.over_limit, result.limit) == ("valid", True, LIMIT)
    assert result.warnings == (f"the estimate ({ESTIMATE} bytes) is over the limit of 500 bytes",)


@pytest.mark.criterio("09-C08")
def test_a_dry_run_stopped_at_the_limit_is_a_warning_too(repo, exports_bigquery):
    error = api_exceptions.BadRequest(
        "Query exceeded limit for bytes billed",
        errors=[{"reason": "bytesBilledLimitExceeded", "message": "limit"}],
    )
    program(exports_bigquery, dry_run_error=error)
    repo.write_export("example_e", CSV)

    (result,) = exports.check_exports(repo.profile())

    assert (result.outcome, result.over_limit, result.estimated_bytes) == ("valid", True, None)
    assert any("is over the limit" in warning for warning in result.warnings)


@pytest.mark.criterio("09-C08")
def test_the_limit_of_the_declaration_is_used_only_when_lower(repo, exports_bigquery):
    table_source(repo, exports_bigquery)
    repo.write_export("example_low", declaration(max_bytes_billed=LIMIT))
    repo.write_export("example_high", declaration(TABLE, max_bytes_billed=999999999999999))

    results = by_name(exports.check_exports(repo.profile()))

    profile_limit = repo.profile().settings.max_bytes_billed
    assert (results["example_low"].limit, results["example_low"].over_limit) == (LIMIT, True)
    assert results["example_high"].limit == profile_limit
    assert results["example_high"].over_limit is False
    limits = {call.target: call.config.maximum_bytes_billed for call in dry_runs(exports_bigquery)}
    assert limits == {READ.format(SOURCE): LIMIT, READ.format(TABLE): profile_limit}
    (warning,) = results["example_high"].warnings
    assert "higher than the limit of the profile" in warning


@pytest.mark.criterio("09-C21")
@pytest.mark.parametrize(("fmt", "library"), [("yaml", "ruamel.yaml"), ("parquet", "pyarrow")])
def test_a_missing_format_library_stops_before_the_client(
    repo, exports_bigquery, no_extra, fmt, library
):
    no_extra(library)
    repo.write_export("example_a", CSV)
    repo.write_export("example_b", declaration(fmt=fmt))

    with pytest.raises(ConfigurationError) as raised:
        exports.check_exports(repo.profile())

    assert f"pip install 'pynteracta-dtm[{fmt}]'" in str(raised.value)
    assert exports_bigquery.built == 0
    (other,) = exports.check_exports(repo.profile(), ["example_a"])
    assert other.outcome == "valid"


@pytest.mark.criterio("09-C21")
def test_an_unknown_name_before_the_network(repo, exports_bigquery):
    repo.write_export("example_e", CSV)

    with pytest.raises(UnknownExportError, match="example_x"):
        exports.check_exports(repo.profile(), ["example_e", "example_x"])

    assert exports_bigquery.built == 0


@pytest.mark.criterio("09-C16")
def test_no_client_without_declarations_to_try(repo, exports_bigquery):
    assert exports.check_exports(repo.profile()) == []
    repo.exports.mkdir()
    assert exports.check_exports(repo.profile()) == []
    repo.write_export("example_bad", "source = ")

    (result,) = exports.check_exports(repo.profile())

    assert result.outcome == "invalid"
    assert exports_bigquery.built == 0


@pytest.mark.criterio("09-C12")
def test_check_does_not_need_the_export_directory(repo):
    repo.write_export("example_e", CSV)
    profile = repo.profile()

    assert profile.settings.export_dir is None
    assert [r.outcome for r in exports.check_exports(profile)] == ["valid"]


@pytest.mark.criterio("09-C05")
def test_names_select_the_declarations(repo):
    repo.write_export("example_a", CSV)
    repo.write_export("example_b", CSV)

    results = exports.check_exports(repo.profile(), ["example_b", "example_b"])

    assert [r.name for r in results] == ["example_b"]


@pytest.mark.criterio("09-C21")
@pytest.mark.parametrize(
    "error",
    [api_exceptions.InternalServerError("no"), requests.ConnectionError("down")],
    ids=["server", "network"],
)
@pytest.mark.parametrize("where", ["list", "dry-run"])
def test_another_bigquery_error_is_raised(repo, exports_bigquery, error, where):
    repo.write_export("example_e", CSV)
    if where == "list":
        exports_bigquery.errors[CUSTOM_DATASET] = error
    else:
        program(exports_bigquery, dry_run_error=error)

    with pytest.raises(BigQueryError):
        exports.check_exports(repo.profile())

    assert exports_bigquery.jobs == []
    assert exports_bigquery.methods()[-1] == "close"


@pytest.mark.criterio("09-C21")
def test_a_refused_session_is_raised(repo, exports_bigquery):
    program(exports_bigquery, dry_run_error=AuthenticationError("the Google session expired"))
    repo.write_export("example_e", CSV)

    with pytest.raises(AuthenticationError):
        exports.check_exports(repo.profile())


@pytest.mark.criterio("09-C18")
def test_the_check_logs_names_outcomes_and_counts(repo, exports_bigquery):
    refuse(exports_bigquery, "example_gone", "REASON-SECRET-0001")
    repo.write("example_gone", "SELECT 1 AS example_id")
    repo.write_export("example_a", declaration("example_gone"))
    repo.write_export("example_b", CSV)

    with capture_logs() as events:
        exports.check_exports(repo.profile())

    (done,) = [event for event in events if event["event"] == "exports.checked"]
    assert (done["count"], done["valid"], done["invalid"]) == (2, 1, 1)
    assert done["dataset"] == CUSTOM_DATASET
    each = [event for event in events if event["event"] == "exports.checked.export"]
    assert [(e["export"], e["outcome"]) for e in each] == [
        ("example_a", "invalid"),
        ("example_b", "valid"),
    ]
    assert "REASON-SECRET-0001" not in repr(events)


@pytest.mark.criterio("09-C19")
def test_the_check_as_json(repo, exports_bigquery):
    repo.write_export("example_a", "source = ")
    repo.write_export("example_b", declaration(max_bytes_billed=999999999999999))

    data = exports.to_json(exports.check_exports(repo.profile()))

    assert list(data) == ["exports"]
    assert [list(item) for item in data["exports"]] == [
        ["name", "outcome", "reason", "warnings"]
    ] * 2
    assert data["exports"][0] == {
        "name": "example_a",
        "outcome": "invalid",
        "reason": "the declaration is not valid TOML",
        "warnings": [],
    }
    assert data["exports"][1]["outcome"] == "valid"
    assert len(data["exports"][1]["warnings"]) == 1
