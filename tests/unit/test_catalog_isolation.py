# SPDX-License-Identifier: Apache-2.0
"""Il catalogo legge solo metadati: nessun job, nessuna riga, nessuna scrittura (04-C11, 04-C14)."""

from __future__ import annotations

import pytest
from bigquery_fakes import FORBIDDEN_METHODS, READ_DATASET, FakeBigQueryClient, ForbiddenCall

from pynteracta_dtm import catalog
from pynteracta_dtm._bigquery import READ_RETRY, READ_TIMEOUT, bigquery_errors


@pytest.mark.criterio("04-C11")
@pytest.mark.parametrize("method", sorted(FORBIDDEN_METHODS))
def test_the_fake_fails_on_writes_jobs_and_rows_even_through_error_translation(method):
    client = FakeBigQueryClient()

    with pytest.raises(ForbiddenCall), bigquery_errors("somewhere"):
        getattr(client, method)("anything")

    assert client.forbidden == [method]


@pytest.mark.criterio("04-C11")
def test_list_calls_carry_the_read_retry_and_timeout(catalog_profile, fake_bigquery):
    catalog.list_objects(catalog_profile())

    reads = [c for c in fake_bigquery.calls if c.method != "close"]
    assert [c.target for c in reads] == [READ_DATASET, "example_custom"]
    assert all(c.retry is READ_RETRY and c.timeout == READ_TIMEOUT for c in reads)
