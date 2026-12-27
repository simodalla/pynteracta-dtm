# SPDX-License-Identifier: Apache-2.0
"""``views deploy`` dalla riga di comando (spec 07).

In fondo, ``--refresh`` e gli avvisi sulle colonne non aggiornate (spec 13).
"""

from __future__ import annotations

import json

import pytest
import typer
from bigquery_fakes import CUSTOM_DATASET, FakeObject, FakeQuery, column, table_rows
from google.api_core import exceptions as api_exceptions

from pynteracta_dtm import _views, deploy
from pynteracta_dtm.cli import views as cli
from pynteracta_dtm.cli._common import (
    EXIT_AUTH,
    EXIT_BIGQUERY,
    EXIT_CONFIG,
    EXIT_GENERIC,
    EXIT_INVALID_VIEWS,
    EXIT_REFUSED,
    EXIT_SUCCESS,
    EXIT_UNCERTAIN,
    EXIT_USAGE,
)
from pynteracta_dtm.exceptions import AuthenticationError
from pynteracta_dtm.views import ViewCheck

# --- Presentazione ---------------------------------------------------------------------------


def view(name, action, **values):
    return deploy.ViewDeploy(name, action, **values)


def plan_of(*views, **values):
    return deploy.DeployPlan("example-project", "example_custom", views, **values)


@pytest.mark.criterio("07-C09")
def test_plan_shows_order_actions_differences_columns_and_downstream(capsys):
    changes = deploy.ColumnChanges(("example_old",), (), (("example_n", "INTEGER", "STRING"),))
    plan = plan_of(
        view("example_b", "replace", changed=("sql",), diff="-old\n+new", columns=changes),
        view("example_a", "create", recheck=True, reason="Not found: [b]x[/b]", diff="+SELECT 1"),
        view("example_c", "mark", warnings=("look at it",)),
        view("example_d", "unchanged", over_limit=True),
        downstream=("example_x", "example_y"),
        warnings=("not known",),
    )

    cli._print_plan(plan)

    shown = capsys.readouterr()
    assert table_rows(shown.out) == [
        ["1", "example_b", "replace", "sql", ""],
        ["2", "example_a", "create (to be checked again)", "", "Not found: [b]x[/b]"],
        ["3", "example_c", "mark", "", ""],
        ["4", "example_d", "unchanged", "", ""],
    ]
    for text in (
        "\n-old\n+new\n",
        "\n+SELECT 1\n",
        "Columns of 'example_b': removed 'example_old'; "
        "type changed 'example_n' (INTEGER to STRING)",
        "'example_x', 'example_y'",
    ):
        assert text in shown.out
    assert shown.err.splitlines() == [
        "Warning: 'example_c': look at it",
        "Warning: 'example_d' would process more bytes than max_bytes_billed",
        "Warning: not known",
    ]


@pytest.mark.criterio("07-C09")
def test_report_shows_outcomes_and_downstream(capsys):
    changes = deploy.ColumnChanges((), ("example_new",))
    report = deploy.DeployReport(
        (
            view("example_a", "create", outcome="created"),
            view("example_b", "replace", outcome="replaced", recheck=True, columns=changes),
            view("example_c", "replace", outcome="uncertain", reason="slow", found="published"),
            view("example_d", "mark", outcome="uncertain", reason="slow", found="unknown"),
        ),
        (ViewCheck("example_x", "invalid", "dry_run", "[bad]"),),
        warnings=("not known", "not checked"),
    )

    cli._print_report(report)
    cli._warn_report(plan_of(warnings=("not known",)), report)

    shown = capsys.readouterr()
    assert table_rows(shown.out) == [
        ["1", "example_a", "created", ""],
        ["2", "example_b", "replaced", ""],
        ["3", "example_c", "uncertain", "slow: the new version is published"],
        ["4", "example_d", "uncertain", "slow: it is not known if the new version is published"],
        ["example_x", "invalid", "[bad]"],
    ]
    assert "Columns of 'example_b': added 'example_new'" in shown.out
    assert shown.err.splitlines() == ["Warning: not checked"]


@pytest.mark.criterio("07-C09")
@pytest.mark.parametrize(
    ("actions", "text"),
    [
        (["create"], "Publish 1 view to dataset 'example_custom' (1 new)?"),
        (
            ["create", "replace", "replace", "mark", "unchanged"],
            "Publish 4 views to dataset 'example_custom' (1 new, 2 replaced, 1 only marked)?",
        ),
        (["refresh"], "Publish 1 view to dataset 'example_custom' (1 refreshed)?"),
        (
            ["create", "refresh", "refresh", "mark"],
            "Publish 4 views to dataset 'example_custom' (1 new, 2 refreshed, 1 only marked)?",
        ),
    ],
)
def test_question_has_the_counts(actions, text):
    assert cli._question(plan_of(*(view(f"v{n}", a) for n, a in enumerate(actions)))) == text


@pytest.mark.criterio("07-C10")
@pytest.mark.parametrize(
    ("values", "code"),
    [
        ({}, EXIT_SUCCESS),
        ({"stopped": "session"}, EXIT_AUTH),
        ({"stopped": "uncertain"}, EXIT_UNCERTAIN),
        ({"stopped": "failed"}, EXIT_BIGQUERY),
        ({"stopped": "bigquery"}, EXIT_BIGQUERY),
        ({"stopped": "refused"}, EXIT_REFUSED),
        ({"stopped": "invalid"}, EXIT_INVALID_VIEWS),
        ({"stopped": "interrupted"}, EXIT_GENERIC),
        ({"downstream_error": "bigquery"}, EXIT_BIGQUERY),
        ({"downstream_error": "session"}, EXIT_AUTH),
        ({"downstream": "valid"}, EXIT_SUCCESS),
        ({"downstream": "invalid"}, EXIT_INVALID_VIEWS),
        ({"stopped": "uncertain", "downstream_error": "session"}, EXIT_UNCERTAIN),
        ({"stopped": "uncertain", "downstream_error": "bigquery"}, EXIT_UNCERTAIN),
        ({"stopped": "refused", "downstream_error": "bigquery"}, EXIT_BIGQUERY),
        ({"stopped": "refused", "downstream": "invalid"}, EXIT_REFUSED),
        ({"stopped": "failed", "downstream": "invalid"}, EXIT_BIGQUERY),
        ({"stopped": "interrupted", "downstream": "invalid"}, EXIT_INVALID_VIEWS),
    ],
    ids=str,
)
def test_exit_code_of_a_report(values, code):
    downstream = values.pop("downstream", None)
    checks = () if downstream is None else (ViewCheck("example_x", downstream),)

    assert cli._deploy_code(deploy.DeployReport((), checks, **values)) == code


# --- Comando ---------------------------------------------------------------------------------

OLD = "SELECT 1 AS example_n"
NEW = "SELECT 2 AS example_n"


def mark(sql):
    return {_views.MARKER_LABEL: _views.fingerprint(sql, None)}


def sql_of(client, name):
    return client.datasets[CUSTOM_DATASET][name].view_query


@pytest.fixture
def repo(deploy_bigquery, content_repo):
    """``example_a`` da sostituire, usata da ``example_user``, ed ``example_b`` da creare."""
    view = FakeObject(view_query=OLD, labels=mark(OLD))
    deploy_bigquery.add(CUSTOM_DATASET, "example_a", view)
    user = f"SELECT 1 AS example_n FROM {CUSTOM_DATASET}.example_a"
    deploy_bigquery.add(CUSTOM_DATASET, "example_user", FakeObject(view_query=user))
    content_repo.write("example_a", NEW)
    content_repo.write("example_b", NEW)
    return content_repo


# Conferma


@pytest.mark.criterio("07-C09")
def test_yes_publishes_after_one_question(deploy_bigquery, repo):
    result = repo.run("views", "deploy", terminal=True, answer="y\n")

    assert result.exit_code == EXIT_SUCCESS, result.stderr
    question = "Publish 2 views to dataset 'example_custom' (1 new, 1 replaced)? [y/N]"
    assert result.stderr.count(question) == 1
    assert "?" not in result.stdout
    for text in (f"-{OLD}", f"+{NEW}", "'example_user'"):
        assert text in result.stdout
    assert [row[1:3] for row in table_rows(result.stdout)[:4]] == [
        ["example_a", "replace"],
        ["example_b", "create"],
        ["example_a", "replaced"],
        ["example_b", "created"],
    ]
    assert [write.name for write in deploy_bigquery.writes] == ["example_a", "example_b"]


@pytest.mark.criterio("07-C09")
@pytest.mark.parametrize("answer", ["n\n", "\n", ""], ids=["no", "enter", "end-of-input"])
def test_anything_else_writes_nothing(deploy_bigquery, repo, answer):
    result = repo.run("views", "deploy", terminal=True, answer=answer)

    assert result.exit_code == EXIT_GENERIC
    assert "example_a" in result.stdout
    assert "Nothing was published" in result.stderr
    assert deploy_bigquery.writes == []


@pytest.mark.criterio("07-C09")
def test_interrupted_question_writes_nothing(deploy_bigquery, repo, monkeypatch):
    def interrupted(*_, **__):
        raise typer.Abort

    monkeypatch.setattr(typer, "confirm", interrupted)

    result = repo.run("views", "deploy", terminal=True)

    assert result.exit_code == EXIT_GENERIC
    assert "Nothing was published" in result.stderr
    assert deploy_bigquery.writes == []


@pytest.mark.criterio("07-C09")
@pytest.mark.parametrize("output", ["table", "json"])
def test_warnings_come_out_once(deploy_bigquery, repo, output):
    old = FakeObject(view_query="SELECT 1", legacy=True)
    deploy_bigquery.add(CUSTOM_DATASET, "example_old", old)
    sql = f"SELECT 2 AS example_n FROM {CUSTOM_DATASET}.example_c"
    deploy_bigquery.add(CUSTOM_DATASET, "example_c", FakeObject(view_query=OLD))
    repo.write("example_b", sql)
    repo.write("example_c", NEW)

    result = repo.run("views", "deploy", "--yes", "example_a", "example_b", output=output)

    assert result.exit_code == EXIT_SUCCESS, result.stderr
    assert result.stderr.count("whether 'example_old' depends") == 1
    assert result.stderr.count("'example_b': it depends on 'example_c'") == 1


@pytest.mark.criterio("07-C09")
@pytest.mark.parametrize(
    "options", [{}, {"terminal": True, "output": "json"}], ids=["no-terminal", "json"]
)
def test_question_that_cannot_be_asked_exits_2(deploy_bigquery, repo, options):
    result = repo.run("views", "deploy", **options)

    assert result.exit_code == EXIT_USAGE
    assert "--yes" in result.stderr
    assert "--dry-run" in result.stderr
    assert result.stdout == ""
    assert deploy_bigquery.built == 0


@pytest.mark.criterio("07-C09")
def test_what_was_shown_is_published_even_if_the_file_changes(deploy_bigquery, repo, monkeypatch):
    def confirm(*_, **__):
        repo.write("example_a", "SELECT 3 AS example_changed")
        return True

    monkeypatch.setattr(typer, "confirm", confirm)

    result = repo.run("views", "deploy", terminal=True)

    assert f"+{NEW}" in result.stdout
    assert sql_of(deploy_bigquery, "example_a") == NEW


@pytest.mark.criterio("07-C03")
@pytest.mark.parametrize("files", [True, False])
def test_nothing_to_publish_asks_nothing(deploy_bigquery, content_repo, files):
    if files:
        content_repo.write("example_a", OLD)
        view = FakeObject(view_query=OLD, labels=mark(OLD))
        deploy_bigquery.add(CUSTOM_DATASET, "example_a", view)

    result = content_repo.run("views", "deploy", terminal=True)

    assert result.exit_code == EXIT_SUCCESS, result.stderr
    assert "Nothing to publish" in result.stderr
    assert "?" not in result.stderr
    assert deploy_bigquery.writes == []


# Solo il piano


@pytest.mark.criterio("07-C10")
def test_dry_run_shows_the_plan_only(deploy_bigquery, repo):
    result = repo.run("views", "deploy", "--dry-run", terminal=True)

    assert result.exit_code == EXIT_SUCCESS, result.stderr
    assert f"+{NEW}" in result.stdout
    assert "?" not in result.stderr
    assert deploy_bigquery.writes == []


@pytest.mark.criterio("07-C10")
@pytest.mark.parametrize("option", ["--dry-run", "--yes"])
@pytest.mark.parametrize("output", ["table", "json"])
def test_plan_with_problems_is_shown_and_exits_7_or_9(deploy_bigquery, repo, option, output):
    deploy_bigquery.add(CUSTOM_DATASET, "example_t", FakeObject(type="TABLE"))
    repo.write("example_t", NEW)

    refused = repo.run("views", "deploy", option, output=output)
    repo.write("example_bad", "DROP TABLE x")
    invalid = repo.run("views", "deploy", option, output=output)

    assert (refused.exit_code, invalid.exit_code) == (EXIT_REFUSED, EXIT_INVALID_VIEWS)
    for text in ("example_bad", "example_t", "TABLE", "DROP"):
        assert text in invalid.stdout
    assert "Nothing was published" in invalid.stderr
    assert deploy_bigquery.writes == []
    if output == "json":
        assert list(json.loads(invalid.stdout)) == ["views", "downstream", "warnings"]


@pytest.mark.criterio("07-C10")
def test_dry_run_and_yes_exclude_each_other(deploy_bigquery, repo):
    result = repo.run("views", "deploy", "--dry-run", "--yes")

    assert result.exit_code == EXIT_USAGE
    assert deploy_bigquery.built == 0


# Errori d'uso, profilo e sessione


@pytest.mark.criterio("12-C05")
def test_y_is_yes(deploy_bigquery, repo):
    refused = repo.run("views", "deploy", "--dry-run", "-y")
    assert refused.exit_code == EXIT_USAGE
    assert deploy_bigquery.writes == []

    result = repo.run("views", "deploy", "-y")

    assert result.exit_code == EXIT_SUCCESS, result.stderr
    assert "?" not in result.stderr
    assert [write.name for write in deploy_bigquery.writes] == ["example_a", "example_b"]


@pytest.mark.criterio("07-C04")
@pytest.mark.criterio("07-C05")
@pytest.mark.parametrize("option", ["--adopt", "--force"])
def test_options_without_names_exit_2(deploy_bigquery, repo, option):
    result = repo.run("views", "deploy", "--yes", option)

    assert result.exit_code == EXIT_USAGE
    assert "names" in result.stderr
    assert deploy_bigquery.built == 0


@pytest.mark.criterio("07-C08")
def test_unknown_name_exits_2(deploy_bigquery, repo):
    result = repo.run("views", "deploy", "--yes", "missing")

    assert result.exit_code == EXIT_USAGE
    assert "missing" in result.stderr


@pytest.mark.criterio("07-C22")
@pytest.mark.parametrize("field", ["project", "custom_dataset", "content_dir"])
def test_missing_field_exits_3(deploy_bigquery, repo, field):
    lines = repo.config.read_text(encoding="utf-8").split("\n")
    start = lines.index("[profiles.example]")
    lines.pop(next(n for n, x in enumerate(lines) if n > start and x.startswith(field)))
    repo.config.write_text("\n".join(lines), encoding="utf-8")

    result = repo.run("views", "deploy", "--yes")

    assert result.exit_code == EXIT_CONFIG
    assert f"'{field}'" in result.stderr
    assert deploy_bigquery.built == 0


@pytest.mark.criterio("07-C22")
@pytest.mark.usefixtures("memory_keychain")
def test_missing_session_exits_4(content_repo):
    content_repo.write("example_a", NEW)

    result = content_repo.run("views", "deploy", "--yes")

    assert result.exit_code == EXIT_AUTH, result.stderr
    assert "auth login" in result.stderr
    assert result.stdout == ""


@pytest.mark.criterio("07-C22")
def test_bigquery_error_in_the_plan_exits_5_without_output(deploy_bigquery, repo):
    deploy_bigquery.errors[CUSTOM_DATASET] = api_exceptions.InternalServerError("no")

    result = repo.run("views", "deploy", "--yes", output="json")

    assert (result.exit_code, result.stdout) == (EXIT_BIGQUERY, "")
    assert deploy_bigquery.writes == []


@pytest.mark.criterio("07-C22")
def test_session_that_expires_after_the_first_write_exits_4(deploy_bigquery, repo):
    deploy_bigquery.write_errors["example_b"] = (AuthenticationError("session expired"), False)

    result = repo.run("views", "deploy", "--yes")

    assert result.exit_code == EXIT_AUTH
    assert "auth login" in result.stderr
    assert [row[1:3] for row in table_rows(result.stdout)[2:4]] == [
        ["example_a", "replaced"],
        ["example_b", "not_attempted"],
    ]


# Esiti dopo le scritture


@pytest.mark.criterio("07-C11")
@pytest.mark.criterio("07-C12")
@pytest.mark.criterio("07-C22")
@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (api_exceptions.BadRequest("no"), (EXIT_BIGQUERY, "failed")),
        (api_exceptions.Forbidden("no"), (EXIT_BIGQUERY, "failed")),
        (api_exceptions.ServiceUnavailable("no"), (EXIT_UNCERTAIN, "uncertain")),
        (KeyboardInterrupt(), (EXIT_UNCERTAIN, "uncertain")),
    ],
    ids=["refused", "denied", "server", "interrupted"],
)
@pytest.mark.parametrize("output", ["table", "json"])
def test_stop_shows_the_report(deploy_bigquery, repo, error, expected, output):
    code, outcome = expected
    deploy_bigquery.write_errors["example_b"] = (error, False)

    result = repo.run("views", "deploy", "--yes", output=output)

    assert result.exit_code == code
    assert "Error: the deploy stopped" in result.stderr
    if output == "json":
        data = json.loads(result.stdout)
        shown = [(view["name"], view["outcome"]) for view in data["views"]]
    else:
        shown = [(row[1], row[2]) for row in table_rows(result.stdout)[2:4]]
    assert shown == [("example_a", "replaced"), ("example_b", outcome)]
    if isinstance(error, api_exceptions.Forbidden):
        assert "create and update views in the custom dataset" in result.stdout


@pytest.mark.criterio("07-C13")
def test_view_changed_during_the_question_exits_9(deploy_bigquery, repo, monkeypatch):
    def confirm(*_, **__):
        deploy_bigquery.edit("example_a", view_query="SELECT 5 AS example_n")
        return True

    monkeypatch.setattr(typer, "confirm", confirm)

    result = repo.run("views", "deploy", terminal=True)

    assert result.exit_code == EXIT_REFUSED
    assert sql_of(deploy_bigquery, "example_a") == "SELECT 5 AS example_n"


@pytest.mark.criterio("07-C07")
def test_deferred_view_still_refused_exits_7(deploy_bigquery, repo):
    repo.write("example_c", f"SELECT 2 AS example_c FROM {CUSTOM_DATASET}.example_b")
    error = api_exceptions.BadRequest("Example reason")
    deploy_bigquery.dry_runs["AS example_c"] = FakeQuery(dry_run_error=error)

    result = repo.run("views", "deploy", "--yes")

    assert result.exit_code == EXIT_INVALID_VIEWS
    assert "to be checked again" in result.stdout
    assert [write.name for write in deploy_bigquery.writes] == ["example_a", "example_b"]


@pytest.mark.criterio("07-C16")
@pytest.mark.parametrize(
    ("error", "code"),
    [
        (api_exceptions.BadRequest("Example reason"), EXIT_INVALID_VIEWS),
        (ConnectionError("down"), EXIT_BIGQUERY),
    ],
    ids=["invalid", "not-checked"],
)
def test_downstream_problems_do_not_undo_the_deploy(deploy_bigquery, repo, error, code):
    deploy_bigquery.dry_runs["`example_user`"] = FakeQuery(dry_run_error=error)

    result = repo.run("views", "deploy", "--yes")

    assert result.exit_code == code
    assert "example_user" in (result.stdout if code == EXIT_INVALID_VIEWS else result.stderr)
    assert sql_of(deploy_bigquery, "example_a") == NEW


@pytest.mark.criterio("07-C04")
@pytest.mark.criterio("07-C05")
@pytest.mark.parametrize(
    ("labels", "option", "text"),
    [({}, "--adopt", "--adopt"), (mark(NEW), "--force", "views pull")],
    ids=["unmarked", "edited"],
)
def test_protected_view_needs_its_option(deploy_bigquery, content_repo, labels, option, text):
    (other,) = {"--adopt", "--force"} - {option}
    view = FakeObject(view_query=OLD, labels=labels)
    deploy_bigquery.add(CUSTOM_DATASET, "example_a", view)
    content_repo.write("example_a", "SELECT 3 AS example_n")

    plain = content_repo.run("views", "deploy", "--yes")
    wrong = content_repo.run("views", "deploy", "--yes", "example_a", other)
    assert deploy_bigquery.writes == []
    right = content_repo.run("views", "deploy", "--yes", "example_a", option)

    codes = (plain.exit_code, wrong.exit_code, right.exit_code)
    assert codes == (EXIT_REFUSED, EXIT_REFUSED, EXIT_SUCCESS)
    assert text in plain.stdout


@pytest.mark.criterio("07-C14")
@pytest.mark.criterio("07-C15")
@pytest.mark.criterio("07-C01")
@pytest.mark.criterio("07-C02")
def test_names_publish_only_those_views(deploy_bigquery, repo):
    repo.write("example_bad", "DROP TABLE x")

    result = repo.run("views", "deploy", "--yes", "example_a", "example_b")

    assert result.exit_code == EXIT_SUCCESS, result.stderr
    assert [write.name for write in deploy_bigquery.writes] == ["example_a", "example_b"]


@pytest.mark.criterio("07-C09")
def test_help_says_that_deploy_writes(content_repo):
    group = content_repo.run("views", "--help").stdout
    command = content_repo.run("views", "deploy", "--help").stdout

    assert "only read" not in group
    assert "deploy" in group
    for option in ("--dry-run", "--yes", "--adopt", "--force"):
        assert option in command


# --- Colonne non aggiornate ------------------------------------------------------------------

BEFORE = [column("example_old")]
AFTER = [column("example_new")]
LISTED = "removed 'example_old'; added 'example_new'"
STALE = (
    "Warning: 'example_a': BigQuery still lists the old columns of the published view, which "
    f"already returns the new ones: {LISTED}. To update them: views deploy --refresh example_a"
)
STILL = (
    "Warning: 'example_a': BigQuery did not update its columns after the write: save the view "
    "again from the BigQuery console"
)
NOT_CHECKED = (
    "Warning: 'example_a': its columns were not checked again after the write: check them with "
    "'views check'"
)
NO_FILE = (
    f"Warning: 'example_user': BigQuery still lists its old columns ({LISTED}) and it has no "
    "file: save it again where it is managed"
)
QUESTION = "Publish 1 view to dataset 'example_custom' (1 refreshed)? [y/N]"
CHANGED = {"removed": ["example_old"], "added": ["example_new"], "retyped": []}


def lines(text):
    """Le righe dello standard error, senza quelle spezzate dal terminale simulato."""
    return [line for line in text.splitlines() if line.startswith("Warning:")]


@pytest.fixture
def stale(deploy_bigquery, content_repo):
    """``example_a`` gestita e uguale al file, con le colonne non aggiornate."""
    view = FakeObject(view_query=OLD, labels=mark(OLD), columns=BEFORE)
    deploy_bigquery.add(CUSTOM_DATASET, "example_a", view)
    deploy_bigquery.query_result = FakeQuery(columns=AFTER)
    content_repo.write("example_a", OLD)
    return content_repo


@pytest.mark.criterio("13-C05")
@pytest.mark.parametrize("options", [("--yes",), ("--dry-run",), ()])
def test_refresh_without_names_exits_2(deploy_bigquery, stale, options):
    result = stale.run("views", "deploy", "--refresh", *options, terminal=True)

    assert result.exit_code == EXIT_USAGE
    assert "--adopt, --force and --refresh need the names of the views" in result.stderr
    assert result.stdout == ""
    assert deploy_bigquery.built == 0


@pytest.mark.criterio("13-C04")
@pytest.mark.parametrize("options", [("--yes",), ("--dry-run",), ()], ids=["yes", "dry-run", "ask"])
def test_stale_columns_without_refresh_are_only_a_warning(deploy_bigquery, stale, options):
    result = stale.run("views", "deploy", *options, terminal=True)

    assert result.exit_code == EXIT_SUCCESS, result.stderr
    assert table_rows(result.stdout)[0][1:3] == ["example_a", "unchanged"]
    assert f"Columns of 'example_a': {LISTED}" in result.stdout
    assert lines(result.stderr) == [STALE]
    assert "?" not in result.stderr
    assert "Nothing to publish" in result.stderr
    assert deploy_bigquery.writes == []


@pytest.mark.criterio("13-C04")
@pytest.mark.parametrize("option", ["--yes", "--dry-run"])
def test_json_of_stale_columns_without_refresh(deploy_bigquery, stale, option):
    result = stale.run("views", "deploy", option, output="json")

    assert result.exit_code == EXIT_SUCCESS, result.stderr
    (view,) = json.loads(result.stdout)["views"]
    assert (view["action"], view["columns"], view["stale_schema"]) == ("unchanged", CHANGED, True)
    assert view["warnings"] == [STALE.removeprefix("Warning: 'example_a': ")]
    assert lines(result.stderr) == [STALE]
    assert deploy_bigquery.writes == []


@pytest.mark.criterio("13-C23")
def test_refresh_asks_once_and_shows_the_columns(deploy_bigquery, stale):
    result = stale.run("views", "deploy", "example_a", "--refresh", terminal=True, answer="y\n")

    assert result.exit_code == EXIT_SUCCESS, result.stderr
    assert result.stderr.count(QUESTION) == 1
    assert "?" not in result.stdout
    assert f"Columns of 'example_a': {LISTED}" in result.stdout
    assert [row[1:3] for row in table_rows(result.stdout)] == [
        ["example_a", "refresh"],
        ["example_a", "refreshed"],
    ]
    # L'avviso con il rimedio non serve a chi lo sta già applicando.
    assert lines(result.stderr) == []
    assert [write.name for write in deploy_bigquery.writes] == ["example_a"]
    assert deploy_bigquery.datasets[CUSTOM_DATASET]["example_a"].columns == AFTER


@pytest.mark.criterio("13-C23")
@pytest.mark.parametrize("answer", ["n\n", "\n", ""], ids=["no", "enter", "end-of-input"])
def test_refresh_that_is_not_confirmed_writes_nothing(deploy_bigquery, stale, answer):
    result = stale.run("views", "deploy", "example_a", "--refresh", terminal=True, answer=answer)

    assert result.exit_code == EXIT_GENERIC
    assert result.stderr.count(QUESTION) == 1
    assert "Nothing was published" in result.stderr
    assert deploy_bigquery.writes == []


@pytest.mark.criterio("13-C23")
@pytest.mark.parametrize("output", ["table", "json"])
def test_dry_run_with_refresh_shows_the_plan_only(deploy_bigquery, stale, output):
    result = stale.run(
        "views", "deploy", "example_a", "--refresh", "--dry-run", terminal=True, output=output
    )

    assert result.exit_code == EXIT_SUCCESS, result.stderr
    assert "?" not in result.stderr
    assert deploy_bigquery.writes == []
    if output == "json":
        data = json.loads(result.stdout)
        assert list(data) == ["views", "downstream", "warnings"]
        (view,) = data["views"]
        assert (view["action"], view["outcome"]) == ("refresh", None)
        assert (view["columns"], view["stale_schema"]) == (CHANGED, True)
    else:
        assert table_rows(result.stdout) == [["1", "example_a", "refresh", "", ""]]


@pytest.mark.criterio("13-C23")
def test_json_of_a_refresh_is_one_object(deploy_bigquery, stale):
    result = stale.run("views", "deploy", "example_a", "--refresh", "--yes", output="json")

    assert result.exit_code == EXIT_SUCCESS, result.stderr
    data = json.loads(result.stdout)
    assert list(data) == ["views", "downstream", "stopped", "downstream_error", "warnings"]
    (view,) = data["views"]
    assert (view["name"], view["action"], view["outcome"]) == ("example_a", "refresh", "refreshed")
    assert (view["columns"], view["stale_schema"], view["warnings"]) == (CHANGED, False, [])
    assert result.stderr == ""
    assert [write.name for write in deploy_bigquery.writes] == ["example_a"]


@pytest.mark.criterio("13-C11")
@pytest.mark.parametrize("output", ["table", "json"])
def test_stale_outcome_is_a_warning_and_exits_0(deploy_bigquery, stale, output):
    deploy_bigquery.keeps_columns.add("example_a")

    result = stale.run("views", "deploy", "example_a", "--refresh", "--yes", output=output)

    assert result.exit_code == EXIT_SUCCESS, result.stderr
    assert lines(result.stderr) == [STILL]
    assert "Error" not in result.stderr
    if output == "json":
        (view,) = json.loads(result.stdout)["views"]
        assert (view["outcome"], view["stale_schema"]) == ("stale", True)
    else:
        assert table_rows(result.stdout)[1][1:3] == ["example_a", "stale"]
    assert [write.name for write in deploy_bigquery.writes] == ["example_a"]


@pytest.mark.criterio("13-C20")
@pytest.mark.parametrize("output", ["table", "json"])
def test_columns_not_checked_again_are_a_warning_and_exit_0(deploy_bigquery, stale, output):
    deploy_bigquery.read_errors_after["example_a"] = api_exceptions.ServiceUnavailable("down")

    result = stale.run("views", "deploy", "example_a", "--refresh", "--yes", output=output)

    assert result.exit_code == EXIT_SUCCESS, result.stderr
    assert lines(result.stderr) == [NOT_CHECKED]
    if output == "json":
        (view,) = json.loads(result.stdout)["views"]
        assert (view["outcome"], view["stale_schema"]) == ("refreshed", None)
    else:
        assert table_rows(result.stdout)[1][1:3] == ["example_a", "refreshed"]


@pytest.mark.criterio("13-C13")
@pytest.mark.parametrize("output", ["table", "json"])
def test_stale_columns_of_a_downstream_view_are_a_warning(deploy_bigquery, repo, output):
    deploy_bigquery.datasets[CUSTOM_DATASET]["example_user"].columns = BEFORE
    deploy_bigquery.dry_runs["`example_user`"] = FakeQuery(columns=AFTER)

    result = repo.run("views", "deploy", "--yes", output=output)

    assert result.exit_code == EXIT_SUCCESS, result.stderr
    assert lines(result.stderr) == [NO_FILE]
    if output == "json":
        (found,) = json.loads(result.stdout)["downstream"]
        assert (found["name"], found["columns"], found["stale_schema"]) == (
            "example_user",
            CHANGED,
            True,
        )
    else:
        assert "Published views that depend on the replaced or refreshed ones: 'example_user'" in (
            result.stdout
        )
        assert "Views that depend on the replaced or refreshed ones" in result.stdout
        assert table_rows(result.stdout)[-1] == ["example_user", "valid", ""]
    assert [write.name for write in deploy_bigquery.writes] == ["example_a", "example_b"]


@pytest.mark.criterio("13-C13")
@pytest.mark.parametrize(
    ("error", "code", "text"),
    [
        (
            api_exceptions.BadRequest("Example reason"),
            EXIT_INVALID_VIEWS,
            "a view that depends on the replaced or refreshed ones is not valid any more",
        ),
        (
            ConnectionError("down"),
            EXIT_BIGQUERY,
            "the views that depend on the replaced or refreshed ones were not all checked",
        ),
    ],
    ids=["invalid", "not-checked"],
)
def test_downstream_problems_after_a_refresh(deploy_bigquery, stale, error, code, text):
    user = f"SELECT 1 AS example_n FROM {CUSTOM_DATASET}.example_a"
    deploy_bigquery.add(CUSTOM_DATASET, "example_user", FakeObject(view_query=user))
    deploy_bigquery.dry_runs["`example_user`"] = FakeQuery(dry_run_error=error)

    result = stale.run("views", "deploy", "example_a", "--refresh", "--yes")

    assert result.exit_code == code
    assert f"Error: {text}" in " ".join(result.stderr.split())
    assert table_rows(result.stdout)[1][1:3] == ["example_a", "refreshed"]
    if code == EXIT_BIGQUERY:
        assert "which depend on the replaced or refreshed ones, were not checked" in " ".join(
            result.stderr.split()
        )


@pytest.mark.criterio("13-C13")
def test_report_warns_about_what_the_plan_did_not_say(capsys):
    plan = plan_of(
        view("example_a", "refresh", warnings=("said",)),
        view("example_b", "refresh"),
        warnings=("not known",),
    )
    report = deploy.DeployReport(
        (
            view("example_a", "refresh", outcome="stale", warnings=("said", "still old")),
            view("example_b", "refresh", outcome="refreshed", warnings=("not checked again",)),
        ),
        (
            ViewCheck("example_x", "valid", warnings=("no file",)),
            ViewCheck("example_y", "valid"),
        ),
        warnings=("not known", "not checked"),
    )

    cli._warn_report(plan, report)

    assert capsys.readouterr().err.splitlines() == [
        "Warning: 'example_a': still old",
        "Warning: 'example_b': not checked again",
        "Warning: 'example_x': no file",
        "Warning: not checked",
    ]


@pytest.mark.criterio("13-C23")
def test_help_has_refresh(content_repo):
    command = " ".join(content_repo.run("views", "deploy", "--help").stdout.split())

    assert "--refresh" in command
    assert "Update the columns that BigQuery lists for the named views" in command
