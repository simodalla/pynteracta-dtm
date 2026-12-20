# SPDX-License-Identifier: Apache-2.0
"""Piano delle esportazioni: azioni, avvisi sull'origine e tetto ai byte (spec 09)."""

from __future__ import annotations

import dataclasses
from datetime import UTC, date, datetime

import pytest
from bigquery_fakes import CUSTOM_DATASET, PROJECT, FakeObject
from exports_helpers import (
    CSV,
    READ,
    TABLE,
    by_name,
    declaration,
    dry_runs,
    refuse,
    table_source,
    view_source,
)
from structlog.testing import capture_logs
from tables_helpers import ESTIMATE, SOURCE, SOURCE_SQL, publish_source

from pynteracta_dtm import _views, export_run, exports
from pynteracta_dtm.exceptions import ConfigurationError, UnknownExportError
from pynteracta_dtm.export_run import DeclaredExport, ExportPlan

LIMIT = 500
OTHER_SQL = "SELECT 2 AS example_id FROM `example-project`.`example_read`.`example_x`"
METADATA = {"list_tables", "get_table", "dry_run", "close"}


@pytest.fixture
def out(tmp_path):
    """La cartella dei file esportati, che non esiste ancora."""
    return tmp_path / "missing" / "out"


@pytest.fixture
def repo(content_repo, exports_bigquery, clock):
    """Un repository con la vista d'origine pubblicata e la sua lettura programmata."""
    view_source(content_repo, exports_bigquery)
    return content_repo


def plan_of(repo, out, *names, **overrides):
    return export_run.plan_exports(repo.profile(export_dir=str(out), **overrides), names)


@pytest.mark.criterio("09-C15")
def test_a_valid_export_is_to_be_written(repo, exports_bigquery, out):
    repo.write_export("example_e", CSV)

    plan = plan_of(repo, out)

    limit = repo.profile().settings.max_bytes_billed
    assert plan == ExportPlan(
        PROJECT,
        CUSTOM_DATASET,
        out,
        (
            DeclaredExport(
                "example_e",
                SOURCE,
                "view",
                "csv",
                "example_e.csv",
                None,
                "write",
                estimated_bytes=ESTIMATE,
                limit=limit,
            ),
        ),
    )
    (item,) = plan.exports
    assert (item.outcome, item.reason, item.failure) == (None, None, None)
    assert (item.rows, item.bytes_billed, item.job_id, item.warnings) == (None, None, None, ())
    assert (plan.executable, plan.empty) == (True, False)
    assert "_contents" not in repr(plan)


@pytest.mark.criterio("09-C15")
@pytest.mark.criterio("09-C22")
def test_the_plan_sends_only_metadata_reads_and_dry_runs(repo, exports_bigquery, out):
    table_source(repo, exports_bigquery)
    repo.write_export("example_a", CSV)
    repo.write_export("example_b", declaration(TABLE, "json"))

    plan = plan_of(repo, out)

    assert plan.executable
    assert set(exports_bigquery.methods()) == METADATA
    assert exports_bigquery.methods()[-1] == "close"
    assert exports_bigquery.jobs == []
    assert exports_bigquery.forbidden == []
    assert all(call.config.maximum_bytes_billed for call in dry_runs(exports_bigquery))
    assert not out.exists()
    assert not out.parent.exists()


@pytest.mark.criterio("09-C03")
def test_a_source_declared_in_tables_is_a_table(repo, exports_bigquery, out):
    table_source(repo, exports_bigquery)
    repo.write_export("example_e", declaration(TABLE, "parquet"))

    (item,) = plan_of(repo, out).exports

    assert (item.source, item.source_kind, item.format) == (TABLE, "table", "parquet")
    assert (item.action, item.file, item.warnings) == ("write", "example_e.parquet", ())
    assert [call.target for call in dry_runs(exports_bigquery)] == [READ.format(TABLE)]


@pytest.mark.criterio("09-C04")
def test_the_plan_has_the_file_and_the_day_of_the_clock(repo, out, clock):
    clock.now = datetime(2026, 12, 18, 23, 30, tzinfo=UTC)
    repo.write_export("example_plain", CSV)
    repo.write_export("example_rome", CSV + 'dated = true\ntimezone = "Europe/Rome"\n')
    repo.write_export("example_utc", declaration(fmt="yaml", dated="true"))

    found = by_name(plan_of(repo, out).exports)

    assert (found["example_plain"].file, found["example_plain"].day) == ("example_plain.csv", None)
    assert found["example_rome"].day == date(2026, 12, 19)
    assert found["example_rome"].file == "example_rome_2026-12-19.csv"
    assert found["example_utc"].day == date(2026, 12, 18)
    assert found["example_utc"].file == "example_utc_2026-12-18.yaml"


@pytest.mark.criterio("09-C04")
def test_the_instant_can_be_given(repo, out):
    repo.write_export("example_e", CSV + "dated = true\n")

    plan = export_run.plan_exports(
        repo.profile(export_dir=str(out)), now=datetime(2027, 1, 2, 3, tzinfo=UTC)
    )

    assert plan.exports[0].file == "example_e_2027-01-02.csv"


# --- Avvisi sull'origine ---------------------------------------------------------------------

HINT = "compare it with 'views diff' and publish it with 'views deploy'"


def _different(client):
    publish_source(client, SOURCE, OTHER_SQL)


def _unmarked(client):
    publish_source(client, SOURCE, SOURCE_SQL, marked=False)


def _edited(client):
    labels = {_views.MARKER_LABEL: _views.fingerprint(OTHER_SQL, None)}
    client.add(CUSTOM_DATASET, SOURCE, FakeObject("VIEW", view_query=SOURCE_SQL, labels=labels))


def _legacy(client):
    labels = {_views.MARKER_LABEL: _views.fingerprint(SOURCE_SQL, None)}
    obj = FakeObject("VIEW", view_query=SOURCE_SQL, labels=labels, legacy=True)
    client.add(CUSTOM_DATASET, SOURCE, obj)


def _table_instead(client):
    client.add(CUSTOM_DATASET, SOURCE, FakeObject("TABLE"))


def _unmarked_table(client):
    client.add(CUSTOM_DATASET, TABLE, FakeObject("TABLE"))


def _view_instead(client):
    publish_source(client, TABLE, SOURCE_SQL)


@pytest.mark.criterio("09-C07")
@pytest.mark.parametrize(
    "case",
    [
        (SOURCE, _different, f"the source view '{SOURCE}' is published different from its file"),
        (SOURCE, _unmarked, f"the source view '{SOURCE}' was not published by pynteracta-dtm"),
        (SOURCE, _edited, f"the source view '{SOURCE}' was changed by hand after it was published"),
        (SOURCE, _legacy, f"the source view '{SOURCE}' is written in legacy SQL"),
        (SOURCE, _table_instead, f"the source '{SOURCE}' is published as an object of type TABLE"),
        (TABLE, _unmarked_table, f"the source table '{TABLE}' was not created by pynteracta-dtm"),
        (TABLE, _view_instead, f"the source '{TABLE}' is published as an object of type VIEW"),
    ],
    ids=["different", "unmarked", "edited", "legacy", "table-for-view", "table", "view-for-table"],
)
def test_a_source_not_aligned_with_the_repository_is_a_warning(repo, exports_bigquery, out, case):
    source, change, warning = case
    table_source(repo, exports_bigquery)
    change(exports_bigquery)
    repo.write_export("example_e", declaration(source))

    (item,) = plan_of(repo, out).exports
    (checked,) = exports.check_exports(repo.profile())

    assert item.action == "write"
    (found,) = item.warnings
    assert found.startswith(warning)
    is_view = found.startswith("the source view")
    assert found.endswith(HINT) is is_view
    assert (checked.outcome, checked.warnings) == ("valid", ())


@pytest.mark.criterio("09-C07")
def test_an_aligned_source_gives_no_warning(repo, exports_bigquery, out):
    table_source(repo, exports_bigquery)
    repo.write_export("example_a", CSV)
    repo.write_export("example_b", declaration(TABLE))

    assert [item.warnings for item in plan_of(repo, out).exports] == [(), ()]


@pytest.mark.criterio("09-C07")
def test_a_source_missing_from_the_list_of_objects_gives_no_warning(repo, exports_bigquery, out):
    # BigQuery ha accettato la prova a secco: non c'è nulla da confrontare con il repository.
    del exports_bigquery.datasets[CUSTOM_DATASET][SOURCE]
    repo.write_export("example_e", CSV)

    (item,) = plan_of(repo, out).exports

    assert (item.action, item.warnings) == ("write", ())


# --- Tetto e tutto o niente ------------------------------------------------------------------


@pytest.mark.criterio("09-C08")
def test_an_estimate_over_the_limit_is_not_to_be_written(repo, exports_bigquery, out):
    repo.write_export("example_e", CSV)

    plan = plan_of(repo, out, max_bytes_billed=str(LIMIT))

    (item,) = plan.exports
    assert (item.action, item.limit, item.estimated_bytes) == ("over_limit", LIMIT, ESTIMATE)
    assert item.reason == "the estimate is over the limit of 500 bytes"
    assert plan.executable is False
    assert exports_bigquery.jobs == []


@pytest.mark.criterio("09-C08")
def test_the_limit_of_the_declaration_is_used_only_when_lower(repo, exports_bigquery, out):
    table_source(repo, exports_bigquery)
    repo.write_export("example_low", declaration(max_bytes_billed=LIMIT))
    repo.write_export("example_high", declaration(TABLE, max_bytes_billed=999999999999999))

    found = by_name(plan_of(repo, out).exports)

    profile_limit = repo.profile().settings.max_bytes_billed
    assert (found["example_low"].action, found["example_low"].limit) == ("over_limit", LIMIT)
    assert (found["example_high"].action, found["example_high"].limit) == ("write", profile_limit)
    (warning,) = found["example_high"].warnings
    assert "higher than the limit of the profile" in warning
    limits = {call.target: call.config.maximum_bytes_billed for call in dry_runs(exports_bigquery)}
    assert limits == {READ.format(SOURCE): LIMIT, READ.format(TABLE): profile_limit}


@pytest.mark.criterio("09-C09")
def test_every_problem_is_in_the_plan_and_nothing_is_run(repo, exports_bigquery, out):
    refuse(exports_bigquery, "example_gone", "Gone")
    repo.write("example_gone", "SELECT 1 AS example_id")
    repo.write_export("example_a", "source = ")
    repo.write_export("example_b", declaration("example_gone", "json"))
    repo.write_export("example_c", declaration(max_bytes_billed=LIMIT))
    repo.write_export("example_d", CSV)

    plan = plan_of(repo, out)

    assert [(item.name, item.action) for item in plan.exports] == [
        ("example_a", "invalid"),
        ("example_b", "invalid"),
        ("example_c", "over_limit"),
        ("example_d", "write"),
    ]
    unreadable, refused, *_ = plan.exports
    assert unreadable == DeclaredExport(
        "example_a", None, None, None, None, None, "invalid", reason=unreadable.reason
    )
    assert "not valid TOML" in unreadable.reason
    assert (refused.source, refused.source_kind, refused.format) == ("example_gone", "view", "json")
    assert (refused.file, refused.reason) == ("example_b.json", "Gone")
    assert plan.executable is False
    assert exports_bigquery.jobs == []
    assert not out.exists()


@pytest.mark.criterio("09-C09")
def test_the_names_of_the_good_ones_give_a_plan_that_can_run(repo, exports_bigquery, out):
    repo.write_export("example_a", "source = ")
    repo.write_export("example_c", declaration(max_bytes_billed=LIMIT))
    repo.write_export("example_d", CSV)
    repo.write_export("example_e", declaration(fmt="json"))

    plan = plan_of(repo, out, "example_e", "example_d")

    assert [(item.name, item.action) for item in plan.exports] == [
        ("example_d", "write"),
        ("example_e", "write"),
    ]
    assert plan.executable


@pytest.mark.criterio("09-C06")
def test_two_exports_of_the_same_file_are_not_valid_in_the_plan(repo, exports_bigquery, out):
    repo.write_export("example_e", CSV + "dated = true\n")
    repo.write_export("example_e_2026-12-18", CSV)

    plan = plan_of(repo, out)

    assert [item.action for item in plan.exports] == ["invalid", "invalid"]
    assert all("would write the same file" in item.reason for item in plan.exports)
    assert {item.file for item in plan.exports} == {"example_e_2026-12-18.csv"}
    assert dry_runs(exports_bigquery) == []
    assert plan_of(repo, out, "example_e").executable


# --- Profilo e casi vuoti --------------------------------------------------------------------


@pytest.mark.criterio("09-C12")
def test_without_the_export_directory_nothing_is_asked(repo, exports_bigquery):
    repo.write_export("example_e", CSV)

    with pytest.raises(ConfigurationError) as raised:
        export_run.plan_exports(repo.profile())

    assert "'export_dir'" in str(raised.value)
    assert "PYNTERACTA_DTM_EXPORT_DIR" in str(raised.value)
    assert "--export-dir" in str(raised.value)
    assert exports_bigquery.built == 0


@pytest.mark.criterio("09-C21")
def test_an_unknown_name_before_the_network(repo, exports_bigquery, out):
    repo.write_export("example_e", CSV)

    with pytest.raises(UnknownExportError, match="example_x"):
        plan_of(repo, out, "example_x")

    assert exports_bigquery.built == 0


@pytest.mark.criterio("09-C16")
def test_without_declarations_the_plan_is_empty(repo, exports_bigquery, out):
    plan = plan_of(repo, out)

    assert plan == ExportPlan(PROJECT, CUSTOM_DATASET, out, ())
    assert (plan.executable, plan.empty) == (True, True)
    assert exports_bigquery.built == 0


@pytest.mark.criterio("09-C16")
def test_no_client_when_nothing_is_valid_locally(repo, exports_bigquery, out):
    repo.write_export("example_a", "source = ")

    plan = plan_of(repo, out)

    assert (plan.executable, plan.empty) == (False, False)
    assert exports_bigquery.built == 0


@pytest.mark.criterio("09-C20")
def test_the_types_are_frozen_dataclasses(repo, out):
    for kind in (DeclaredExport, ExportPlan):
        assert dataclasses.is_dataclass(kind)
        assert kind.__dataclass_params__.frozen
    plan = plan_of(repo, out)
    with pytest.raises(dataclasses.FrozenInstanceError):
        plan.project = "example-other"


@pytest.mark.criterio("09-C18")
def test_the_plan_logs_names_actions_and_counts(repo, exports_bigquery, out):
    refuse(exports_bigquery, "example_gone", "REASON-SECRET-0001")
    repo.write("example_gone", "SELECT 1 AS example_id")
    repo.write_export("example_a", declaration("example_gone"))
    repo.write_export("example_b", CSV)

    with capture_logs() as events:
        plan_of(repo, out)

    (done,) = [event for event in events if event["event"] == "exports.planned"]
    assert (done["count"], done["write"], done["invalid"]) == (2, 1, 1)
    assert done["dataset"] == CUSTOM_DATASET
    text = repr(events)
    assert "REASON-SECRET-0001" not in text
    assert str(out) not in text
    assert "SELECT" not in text
