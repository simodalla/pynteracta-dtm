# SPDX-License-Identifier: Apache-2.0
"""Traduzione degli errori di BigQuery condivisa da ``auth`` e ``catalog`` (spec 04, T01).

I primi test fissano i messaggi della prova del login (03-C04) così come sono prima del passaggio
al modulo comune: sono test di caratterizzazione.
"""

from __future__ import annotations

import google_fakes as gf
import pytest
from google.api_core import exceptions as api_exceptions
from google.cloud import bigquery
from google.oauth2.credentials import Credentials

from pynteracta_dtm import _bigquery, auth
from pynteracta_dtm.exceptions import (
    AuthenticationError,
    BigQueryError,
    ConfigurationError,
    CostLimitError,
)

WHERE = f"dataset '{gf.READ_DATASET}' of project '{gf.PROJECT}'"


@pytest.mark.criterio("03-C04")
@pytest.mark.parametrize(
    ("error", "message"),
    [
        (
            api_exceptions.Forbidden("denied"),
            f"BigQuery denied access to the {WHERE}: check that the account can read the datamart",
        ),
        (api_exceptions.NotFound("missing"), f"BigQuery did not find the {WHERE}"),
        (
            api_exceptions.ServiceUnavailable("down"),
            f"BigQuery did not respond for the {WHERE} (ServiceUnavailable)",
        ),
        (ConnectionError("network"), f"BigQuery did not respond for the {WHERE} (ConnectionError)"),
    ],
    ids=["forbidden", "not-found", "unavailable", "network"],
)
def test_probe_messages_are_fixed_texts(monkeypatch, error, message):
    def get_dataset(self, *args, **kwargs):
        raise error

    monkeypatch.setattr(bigquery.Client, "get_dataset", get_dataset)

    with pytest.raises(BigQueryError) as raised:
        auth._probe_dataset(gf.PROJECT, gf.READ_DATASET, Credentials(token="fake-token"))

    assert str(raised.value) == message
    assert raised.value.__cause__ is None
    assert raised.value.__suppress_context__


@pytest.mark.criterio("03-C04")
@pytest.mark.parametrize("error", [AuthenticationError("session"), ConfigurationError("profile")])
def test_probe_lets_session_and_configuration_errors_through(monkeypatch, error):
    def get_dataset(self, *args, **kwargs):
        raise error

    monkeypatch.setattr(bigquery.Client, "get_dataset", get_dataset)

    with pytest.raises(type(error)):
        auth._probe_dataset(gf.PROJECT, gf.READ_DATASET, Credentials(token="fake-token"))


@pytest.mark.criterio("04-C11")
def test_probe_uses_the_read_retry_and_timeout(monkeypatch):
    seen = {}

    def get_dataset(self, ref, *, retry, timeout):
        seen.update(retry=retry, timeout=timeout)

    monkeypatch.setattr(bigquery.Client, "get_dataset", get_dataset)

    auth._probe_dataset(gf.PROJECT, gf.READ_DATASET, Credentials(token="fake-token"))

    assert seen == {"retry": _bigquery.READ_RETRY, "timeout": _bigquery.READ_TIMEOUT}


@pytest.mark.criterio("04-C09")
def test_not_found_message_can_be_replaced():
    with (
        pytest.raises(BigQueryError) as raised,
        _bigquery.bigquery_errors("the place", not_found="nothing here"),
    ):
        raise api_exceptions.NotFound("missing")

    assert str(raised.value) == "nothing here"


# --- Spec 05: superamento del tetto ai byte e motivo di BigQuery ----------------------------

LIMIT = 10
limit_reasons = [{"reason": "bytesBilledLimitExceeded", "message": "Query exceeded limit"}]


@pytest.mark.criterio("05-C03")
@pytest.mark.parametrize(
    "error",
    [
        api_exceptions.BadRequest("limit", errors=limit_reasons),
        api_exceptions.Forbidden("limit", errors=limit_reasons),
    ],
    ids=["bad-request", "forbidden"],
)
def test_bytes_billed_limit_becomes_cost_limit_error(error):
    with pytest.raises(CostLimitError) as raised, _bigquery.bigquery_errors("query", limit=LIMIT):
        raise error

    assert raised.value.limit == LIMIT
    assert raised.value.estimated_bytes is None
    assert raised.value.__cause__ is None


@pytest.mark.criterio("05-C17")
def test_report_reason_adds_the_first_bigquery_reason():
    error = api_exceptions.BadRequest(
        "Syntax error", errors=[{"reason": "invalidQuery", "message": "Syntax error at [1:8]"}]
    )

    with (
        pytest.raises(BigQueryError) as raised,
        _bigquery.bigquery_errors("query", report_reason=True),
    ):
        raise error

    assert str(raised.value) == "BigQuery refused the query: Syntax error at [1:8]"


@pytest.mark.criterio("05-C17")
def test_without_report_reason_bad_request_keeps_the_fixed_text():
    error = api_exceptions.BadRequest(
        "Syntax error", errors=[{"reason": "invalidQuery", "message": "Syntax error at [1:8]"}]
    )

    with pytest.raises(BigQueryError) as raised, _bigquery.bigquery_errors("query"):
        raise error

    assert str(raised.value) == "BigQuery did not respond for the query (BadRequest)"


# --- Spec 06: il motivo di BigQuery, anche fuori dalla traduzione degli errori ---------------


@pytest.mark.criterio("06-C07")
@pytest.mark.parametrize(
    "errors", [(), [{"reason": "invalidQuery"}]], ids=["no-errors", "no-message"]
)
def test_report_reason_falls_back_to_the_exception_text(errors):
    with (
        pytest.raises(BigQueryError) as raised,
        _bigquery.bigquery_errors("query", report_reason=True),
    ):
        raise api_exceptions.BadRequest("Syntax error", errors=errors)

    assert str(raised.value) == "BigQuery refused the query: Syntax error"


@pytest.mark.criterio("06-C07")
@pytest.mark.parametrize("kind", [api_exceptions.BadRequest, api_exceptions.NotFound])
def test_refusal_reason_is_the_first_reason_or_the_exception_text(kind):
    reasons = [
        {"reason": "invalidQuery", "message": "Unrecognized name: example_a at [1:8]"},
        {"reason": "other", "message": "second"},
    ]

    assert _bigquery.refusal_reason(kind("text", errors=reasons)) == (
        "Unrecognized name: example_a at [1:8]"
    )
    assert _bigquery.refusal_reason(kind("text", errors=[{"reason": "x"}])) == "text"
    assert _bigquery.refusal_reason(kind("text")) == "text"


# --- Errori delle scritture (spec 07) --------------------------------------------------------

VIEW = "view 'example_a' in dataset 'example_custom' of project 'example-project'"


def _api(kind, message="Example reason", reason="invalid"):
    return kind(message, errors=[{"reason": reason, "message": message}])


@pytest.mark.criterio("07-C13")
@pytest.mark.parametrize(
    ("error", "creating", "text"),
    [
        (_api(api_exceptions.Conflict), True, "appeared after the plan"),
        (_api(api_exceptions.PreconditionFailed), False, "changed after the plan"),
        (_api(api_exceptions.Conflict), False, "changed after the plan"),
        (_api(api_exceptions.NotFound), False, "deleted after the plan"),
    ],
    ids=["created-meanwhile", "changed", "concurrent", "deleted"],
)
def test_write_on_something_that_changed_is_refused(error, creating, text):
    failure = _bigquery.write_failure(error, VIEW, creating=creating)

    assert failure.kind == "refused"
    assert text in failure.reason


@pytest.mark.criterio("07-C11")
@pytest.mark.parametrize(
    "kind",
    [
        api_exceptions.BadRequest,
        api_exceptions.Unauthorized,
        api_exceptions.TooManyRequests,
        api_exceptions.RequestRangeNotSatisfiable,
    ],
)
def test_write_that_bigquery_refuses_has_failed(kind):
    failure = _bigquery.write_failure(_api(kind), VIEW, creating=False)

    assert (failure.kind, failure.reason) == ("failed", "Example reason")


@pytest.mark.criterio("07-C11")
def test_view_created_in_a_missing_dataset_has_failed():
    failure = _bigquery.write_failure(_api(api_exceptions.NotFound), VIEW, creating=True)

    assert (failure.kind, failure.reason) == ("failed", "Example reason")


@pytest.mark.criterio("07-C22")
@pytest.mark.parametrize(
    "error",
    [api_exceptions.Forbidden("no"), _api(api_exceptions.Forbidden, reason="accessDenied")],
    ids=["plain", "reason"],
)
def test_denied_write_asks_for_the_permission_to_write_views(error):
    failure = _bigquery.write_failure(error, VIEW, creating=True)

    assert failure.kind == "failed"
    assert "create and update views in the custom dataset" in failure.reason


@pytest.mark.criterio("07-C22")
def test_forbidden_for_another_reason_keeps_it():
    error = _api(api_exceptions.Forbidden, "Too many updates", "rateLimitExceeded")

    failure = _bigquery.write_failure(error, VIEW, creating=True)

    assert (failure.kind, failure.reason) == ("failed", "Too many updates")


@pytest.mark.criterio("07-C22")
def test_errors_before_the_write_is_sent():
    session = _bigquery.write_failure(AuthenticationError("expired"), VIEW, creating=True)
    network = _bigquery.write_failure(BigQueryError("no token"), VIEW, creating=True)

    assert (session.kind, session.reason) == ("session", "expired")
    assert (network.kind, network.reason) == ("failed", "no token")


@pytest.mark.criterio("07-C12")
@pytest.mark.parametrize(
    "error",
    [
        ConnectionError("SECRET"),
        TimeoutError("SECRET"),
        ValueError("SECRET"),
        KeyboardInterrupt(),
        api_exceptions.from_http_status(408, "SECRET"),
        api_exceptions.InternalServerError("SECRET"),
        api_exceptions.ServiceUnavailable("SECRET"),
        api_exceptions.GatewayTimeout("SECRET"),
        api_exceptions.RetryError("SECRET", None),
    ],
    ids=lambda error: type(error).__name__,
)
def test_every_other_write_error_is_uncertain(error):
    failure = _bigquery.write_failure(error, VIEW, creating=False)

    assert failure.kind == "uncertain"
    assert type(error).__name__ in failure.reason
    assert "SECRET" not in failure.reason
    assert VIEW in failure.reason


TABLE = "table 'example_t' in dataset 'example_custom' of project 'example-project'"


@pytest.mark.criterio("08-C21")
@pytest.mark.parametrize(
    "error",
    [api_exceptions.Forbidden("no"), _api(api_exceptions.Forbidden, reason="accessDenied")],
    ids=["plain", "reason"],
)
def test_denied_table_write_asks_for_the_permissions_on_tables_and_jobs(error):
    failure = _bigquery.write_failure(error, TABLE, creating=True, kind="table")

    assert failure.kind == "failed"
    assert "create and update tables and run query jobs in the custom dataset" in failure.reason


@pytest.mark.criterio("08-C16")
@pytest.mark.parametrize(
    ("error", "creating", "text"),
    [
        (_api(api_exceptions.Conflict), True, "an object with this name appeared after the plan"),
        (_api(api_exceptions.PreconditionFailed), False, "the table changed after the plan"),
        (_api(api_exceptions.NotFound), False, "the table was deleted after the plan"),
    ],
    ids=["created-meanwhile", "changed", "deleted"],
)
def test_table_that_changed_after_the_plan_is_refused(error, creating, text):
    failure = _bigquery.write_failure(error, TABLE, creating=creating, kind="table")

    assert (failure.kind, failure.reason) == ("refused", text)
