# SPDX-License-Identifier: Apache-2.0
"""Letture tipizzate dei task su un datamart reale (spec 10), parte facoltativa della verifica.

Usa le variabili di ``tests/integration/conftest.py``; senza, i test saltano. Legge soltanto:
controlla gli schemi reali delle viste globali, elenca pochi task modificati di recente e ne
legge uno per id. Le asserzioni guardano tipi e fuso dei campi, mai valori reali, e non
stampano nulla delle righe (RNF-003, RNF-007).
"""

import os
from datetime import UTC, datetime, timedelta

import pytest

from pynteracta_dtm import tasks
from pynteracta_dtm.config import resolve_profile
from pynteracta_dtm.exceptions import TaskNotFoundError

ENV = ("DTM_IT_PROFILE", "DTM_IT_PROJECT", "DTM_IT_READ_DATASET", "DTM_IT_CLIENT_ID")
LIMIT = 5
RECENT = timedelta(days=30)


@pytest.fixture
def live_profile(tmp_path):
    """Il profilo della sessione reale, ricostruito in un file di configurazione temporaneo."""
    missing = [name for name in ENV if not os.environ.get(name)]
    if missing:
        pytest.skip(f"set {', '.join(missing)} to run the live tasks test")
    name, project, dataset, client_id = (os.environ[var] for var in ENV)
    path = tmp_path / "config.toml"
    path.write_text(
        f'[profiles."{name}"]\n'
        f'project = "{project}"\n'
        f'read_dataset = "{dataset}"\n'
        f'google_client_id = "{client_id}"\n',
        encoding="utf-8",
    )
    return resolve_profile(name, config_file=path)


def _check_types(task):
    assert isinstance(task.task_id, int)
    assert isinstance(task.post_id, int)
    assert task.state in {"open", "done"}
    assert (task.state == "done") == (task.completed_at is not None)
    for value in (task.due_at, task.completed_at, task.modified_at):
        assert value is None or value.tzinfo is UTC
    assert task.deleted in {True, False, None}


def test_list_recent_tasks_and_read_one(live_profile):
    since = datetime.now(UTC) - RECENT

    result = tasks.list_tasks(live_profile, tasks.TaskFilter(modified_since=since), limit=LIMIT)

    assert len(result.tasks) <= LIMIT
    assert result.job_id
    assert result.hidden_fields[-4:] == (
        "assignee_first_name",
        "assignee_last_name",
        "assignee_email",
        "assignee_group_name",
    )
    ids = [task.task_id for task in result.tasks]
    assert ids == sorted(ids)
    for task in result.tasks:
        _check_types(task)
        assert task.modified_at is not None
        assert task.modified_at >= since
    if not result.tasks:
        pytest.skip("no task modified in the last 30 days: get_task not tried")

    first = tasks.get_task(live_profile, result.tasks[0].task_id)

    assert first == result.tasks[0]


def test_unknown_task_is_not_found(live_profile):
    with pytest.raises(TaskNotFoundError):
        tasks.get_task(live_profile, -1)
