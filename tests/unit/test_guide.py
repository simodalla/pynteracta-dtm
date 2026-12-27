# SPDX-License-Identifier: Apache-2.0
"""La guida per gli agenti: ``guide`` (spec 06, 07, 08, 09, 10, 12 e 13)."""

from __future__ import annotations

import json
import re
from importlib.resources import files

import pytest
from typer.main import get_command
from typer.testing import CliRunner

from pynteracta_dtm import __version__, _exports, _tables, content
from pynteracta_dtm.cli import _common, app
from pynteracta_dtm.cli._common import EXIT_SUCCESS
from pynteracta_dtm.cli.tasks import SHORT_FIELDS

# I comandi citati stanno in codice: "`views check …`" o "pynteracta-dtm views check …".
GROUPS = {"auth", "catalog", "config", "content", "export", "tables", "tasks", "views"}
CITED = re.compile(
    r"(?:pynteracta-dtm |`)((?:auth|catalog|config|content|export|tables|tasks|views) [a-z]+)\b"
)
CITED_ROOT = re.compile(r"pynteracta-dtm (?:--output json )?([a-z]+)\b")

runner = CliRunner()


def known_commands():
    root = get_command(app).commands
    nested = {f"{g} {name}" for g in GROUPS for name in root[g].commands}
    return nested | set(root)


@pytest.fixture
def unreadable_config(tmp_path, monkeypatch, fake_bigquery):
    """Un file di configurazione non valido: chi lo leggesse uscirebbe con un errore."""
    path = tmp_path / "broken.toml"
    path.write_text("not toml [", encoding="utf-8")
    yield ["--config-file", str(path)]
    assert fake_bigquery.built == 0


@pytest.mark.criterio("06-C02")
def test_prints_the_guide_without_reading_the_profile(unreadable_config):
    result = runner.invoke(app, [*unreadable_config, "guide"])

    assert result.exit_code == EXIT_SUCCESS, result.stderr
    assert result.stdout == content.guide_text()
    assert result.stdout.startswith("# ")
    assert result.stderr == ""


@pytest.mark.criterio("06-C02")
@pytest.mark.criterio("06-C15")
def test_json_has_the_version_and_the_text(unreadable_config):
    result = runner.invoke(app, [*unreadable_config, "--output", "json", "guide"])

    assert result.exit_code == EXIT_SUCCESS
    assert json.loads(result.stdout) == {"version": __version__, "guide": content.guide_text()}


@pytest.mark.criterio("06-C02")
@pytest.mark.parametrize(
    "item",
    [
        "catalog list",
        "catalog schema",
        "catalog fields",
        "query",
        "preview",
        "content init",
        "views pull",
        "views check",
        "views diff",
        "views deploy",
        "AGENTS.md",
        "/* pynteracta-dtm",
        "description",
        "max_rows",
        "hidden_columns",
        "max_bytes_billed",
    ],
)
def test_guide_covers(item):
    assert item in content.guide_text()


@pytest.mark.criterio("06-C02")
def test_every_command_in_the_guide_exists():
    text = content.guide_text()
    cited = set(CITED.findall(text)) | set(CITED_ROOT.findall(text))

    assert cited
    assert cited <= known_commands()


@pytest.mark.criterio("06-C02")
def test_guide_lists_every_exit_code():
    codes = {v for name, v in vars(_common).items() if name.startswith("EXIT_")}
    rows = re.findall(r"(?m)^\| (\d+) \|", content.guide_text())

    assert [int(row) for row in rows] == sorted(codes)


@pytest.mark.criterio("06-C02")
def test_the_example_in_the_guide_is_a_valid_view_file(tmp_path):
    (example,) = re.findall(r"```sql\n(.*?)```", content.guide_text(), re.DOTALL)
    path = tmp_path / "example_open_tasks.sql"
    path.write_text(example, encoding="utf-8")

    view = content.read_view_file(path)

    assert view.description
    assert view.sql.startswith("SELECT")


# --- Pubblicazione (spec 07) -----------------------------------------------------------------


def section(title):
    """Il testo di una sezione della guida, su una riga sola."""
    (found,) = re.findall(rf"(?ms)^##+ {title}\n(.*?)(?=^##+ |\Z)", content.guide_text())
    return " ".join(found.split())


@pytest.mark.criterio("07-C23")
def test_the_workflow_goes_from_exploring_to_deploying():
    steps = re.findall(r"\d\. (.*?)(?= \d\. |$)", section("Workflow"))

    order = ["Explore", "views/", "views check", "views diff", "--dry-run", "views deploy"]
    assert len(steps) == len(order)
    for step, text in zip(steps, order, strict=True):
        assert text in step


@pytest.mark.criterio("07-C23")
def test_the_guide_says_when_an_agent_can_use_the_options():
    text = section("Deploy")

    for option in ("--dry-run", "--yes", "--adopt", "--force"):
        assert f"`{option}`" in text
    assert "only after the person has seen the plan and said yes" in text
    assert "only if the person asks for it after seeing the plan" in text


@pytest.mark.criterio("07-C23")
def test_the_guide_forbids_running_again_after_an_uncertain_write():
    assert "exits with 10" in section("Deploy")
    assert "do not run it again" in section("Deploy")


@pytest.mark.criterio("07-C23")
def test_the_guide_does_not_say_that_the_tool_cannot_publish():
    text = " ".join(content.guide_text().split())

    for old in ("not by this tool", "never write to BigQuery", "does not say who made"):
        assert old not in text


@pytest.mark.criterio("07-C23")
def test_the_template_of_agents_md_asks_who_approves_the_plan():
    path = files("pynteracta_dtm") / "resources" / "content_agents.md"
    _, _, text = path.read_text(encoding="utf-8").partition("## Review and publication\n")

    assert "views deploy" in text
    assert "approves the plan" in text


@pytest.mark.criterio("08-C23")
@pytest.mark.parametrize(
    "item",
    [
        "tables/",
        "source",
        'mode = "replace"',
        'mode = "history"',
        "date_column",
        "snapshot_date",
        "timezone",
        "retention_days",
        "max_bytes_billed",
        "tables check",
        "tables materialize",
    ],
)
def test_the_tables_section_covers(item):
    assert item in section("Materialized tables")


@pytest.mark.criterio("08-C23")
def test_the_guide_says_when_an_agent_can_materialize():
    text = section("Materialized tables")

    for option in ("--dry-run", "--yes"):
        assert f"`{option}`" in text
    assert "only after the person has seen the plan and said yes" in text
    assert "running it again does not duplicate" in text


@pytest.mark.criterio("08-C23")
def test_the_guide_explains_the_exit_codes_of_materialize():
    text = section("Materialized tables")

    for code in ("6", "7", "9"):
        assert f"exits with {code}" in text
    assert "exits with 10, it is not known whether a write happened: do not run it again" in text
    codes = section("Exit codes")
    assert "`tables check`" in codes
    assert "`tables materialize`" in codes


def toml_example(title):
    """L'esempio di dichiarazione di una sezione della guida, così com'è scritto."""
    (found,) = re.findall(rf"(?ms)^## {title}\n(.*?)(?=^## |\Z)", content.guide_text())
    (example,) = re.findall(r"(?s)```toml\n(.*?)```", found)
    return example


@pytest.mark.criterio("08-C23")
def test_the_example_declaration_in_the_guide_is_valid(tmp_path):
    example = toml_example("Materialized tables")
    path = tmp_path / "example_open_tasks_history.toml"
    path.write_text(example, encoding="utf-8")

    declaration = _tables.read_declaration(path)

    assert (declaration.mode, declaration.zone, declaration.retention_days) == (
        "history",
        "Europe/Rome",
        400,
    )


# --- Esportazioni dichiarate (spec 09) -------------------------------------------------------


@pytest.mark.criterio("09-C24")
def test_the_guide_cites_the_export_commands():
    cited = set(CITED.findall(content.guide_text()))

    assert {"export check", "export run"} <= cited
    assert cited <= known_commands()


@pytest.mark.criterio("09-C24")
@pytest.mark.parametrize(
    "item",
    [
        "exports/<name>.toml",
        "`source`",
        "`format`",
        '"csv"',
        '"json"',
        '"yaml"',
        '"parquet"',
        "`dated`",
        "`timezone`",
        "`max_bytes_billed`",
        "<name>.<extension>",
        "<name>_<YYYY-MM-DD>.<extension>",
        "`export_dir`",
        "`export check`",
        "`export run`",
        "`--dry-run`",
        "`written`",
        "`failed`",
        "`not_attempted`",
    ],
)
def test_the_exports_section_covers(item):
    assert item in section("Exports")


@pytest.mark.criterio("09-C24")
def test_what_you_work_with_names_the_exports():
    text = section("What you work with")

    assert "`exports/`" in text
    assert "`export_dir`" in text
    assert "`export run`" in text


@pytest.mark.criterio("09-C24")
def test_the_guide_says_when_an_agent_can_export():
    text = section("Exports")

    assert "Run `export run` without `--dry-run` only when the person asks for it" in text
    assert "Do not read the exported files on your own initiative" in text
    assert "You can always use `export check` and `export run --dry-run`" in text
    assert "`--yes`" not in text


@pytest.mark.criterio("09-C24")
def test_the_guide_explains_the_exit_codes_of_the_exports():
    text = section("Exports")

    for code in ("4", "6", "7"):
        assert f"exits with {code}" in text
    assert "the first export that failed, in name order" in text
    rows = dict(re.findall(r"(?m)^\| (\d+) \| (.*) \|$", content.guide_text()))
    assert "`export run`" in rows["6"]
    assert "`export check`" in rows["7"]
    assert "`export run`" in rows["7"]


@pytest.mark.criterio("09-C24")
def test_the_example_export_in_the_guide_is_valid(tmp_path):
    path = tmp_path / "example_open_tasks_export.toml"
    path.write_text(toml_example("Exports"), encoding="utf-8")

    declaration = _exports.read_declaration(path)

    assert (declaration.source, declaration.format) == ("example_open_tasks", "csv")
    assert (declaration.dated, declaration.timezone) == (True, "Europe/Rome")
    assert str(declaration.zone) == "Europe/Rome"


# --- Letture tipizzate dei task (spec 10) ----------------------------------------------------


@pytest.mark.criterio("10-C16")
def test_the_guide_cites_the_task_commands():
    cited = set(CITED.findall(content.guide_text()))

    assert {"tasks list", "tasks get"} <= cited
    assert cited <= known_commands()


@pytest.mark.criterio("10-C16")
@pytest.mark.parametrize(
    "item",
    [
        "`tasks list`",
        "`tasks get`",
        "`--state`",
        "`--community`",
        "`--assignee-user`",
        "`--assignee-group`",
        "`--post`",
        "`--due-from`",
        "`--due-to`",
        "`--modified-since`",
        "`--include-deleted`",
        "`--timezone`",
        "`--export`",
        "`--names`",
        "`due_at`",
        "`hidden_columns`",
        "`max_rows`",
    ],
)
def test_the_tasks_section_covers(item):
    assert item in section("Tasks")


@pytest.mark.criterio("10-C16")
def test_the_guide_says_names_only_when_asked():
    text = section("Tasks")

    assert "Use `--names` only when the person asks for names or emails" in text


@pytest.mark.criterio("10-C16")
def test_the_guide_explains_the_exit_codes_of_the_tasks():
    text = section("Tasks")
    rows = dict(re.findall(r"(?m)^\| (\d+) \| (.*) \|$", content.guide_text()))

    assert "exits with 7" in text
    assert "exits with 1" in text
    assert "`tasks get`" in rows["1"]
    assert "`tasks list`" in rows["7"]
    assert "`tasks get`" in rows["7"]


# --- Formato di uscita e scelta dei campi (spec 12) ------------------------------------------


@pytest.mark.criterio("12-C18")
def test_the_guide_advises_the_variable_of_the_output():
    text = section("What you work with")

    assert "Set `PYNTERACTA_DTM_OUTPUT=json`" in text
    assert "`--output json`, or `-o json`, before or after the command" in text
    assert "after the command wins" in text


@pytest.mark.criterio("12-C18")
def test_the_examples_put_the_output_in_the_two_positions():
    text = content.guide_text()

    assert "pynteracta-dtm --output json catalog list" in text
    assert "pynteracta-dtm catalog list --output json" in text


@pytest.mark.criterio("12-C18")
@pytest.mark.parametrize("title", ["Explore", "Tasks", "Limits"])
def test_the_guide_describes_the_choice_of_fields(title):
    assert "`--fields`" in section(title)


@pytest.mark.criterio("12-C18")
def test_the_examples_choose_the_fields_of_tasks_and_preview():
    text = content.guide_text()

    assert re.search(r"(?m)^pynteracta-dtm preview .*--fields ", text)
    assert re.search(r"(?m)^pynteracta-dtm .*tasks list .*--fields ", text)
    assert re.search(r"(?m)^pynteracta-dtm .*tasks get .*--fields ", text)


@pytest.mark.criterio("12-C18")
def test_the_guide_lists_the_fields_of_the_table_of_tasks():
    text = section("Tasks")
    (listed,) = re.findall(r"the table of `tasks list` shows only (.*?);", text)

    assert tuple(re.findall(r"`(\w+)`", listed)) == SHORT_FIELDS
    assert "and with `--names` also" in listed
    assert "JSON and exported files have all the fields" in text


# --- Colonne non aggiornate (spec 13) --------------------------------------------------------


def bullet(title, start):
    """Il punto elenco di una sezione che comincia con ``start``, su una riga sola."""
    (found,) = re.findall(rf"(?ms)^##+ {title}\n(.*?)(?=^##+ |\Z)", content.guide_text())
    (item,) = re.findall(rf"(?ms)^- {re.escape(start)}.*?(?=^- |\n\n|\Z)", found)
    return " ".join(item.split())


@pytest.mark.criterio("13-C16")
def test_the_guide_tells_the_two_warnings_about_columns_apart():
    text = section("Reading the result of `views check`")

    for name in ("`columns`", "`stale_schema`", "`removed`", "`added`", "`retyped`"):
        assert name in text
    # Il file che cambierebbe le colonne, e le colonne non aggiornate.
    assert "would lose, gain or change type" in text
    assert "still lists the old columns" in text
    assert "`SELECT *`" in text
    for command in ("`catalog schema`", "`preview --fields`"):
        assert command in text


@pytest.mark.criterio("13-C16")
def test_the_guide_says_what_to_tell_the_person_about_stale_columns():
    text = section("Reading the result of `views check`")

    assert "Tell the person which columns changed" in text
    assert "`views deploy --refresh`" in text
    assert "do not run it on your own" in text


@pytest.mark.criterio("13-C16")
def test_the_guide_says_when_an_agent_can_refresh():
    text = bullet("Deploy", "`--refresh`")

    assert "needs the names of the views" in text
    for option in ("`--adopt`", "`--force`"):
        assert option in text
    assert "Use it only if the person asks for it after seeing the plan" in text


@pytest.mark.criterio("13-C16")
def test_the_guide_explains_the_action_and_the_outcomes_of_a_refresh():
    text = section("Deploy")

    for name in ("`refresh`", "`refreshed`", "`stale`", "`stale_schema`"):
        assert name in text
    assert "it is not an error" in text
    assert "replaced or refreshed ones (`downstream`)" in text
    assert "The views in `downstream` are never written" in text
