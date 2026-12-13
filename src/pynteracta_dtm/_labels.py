# SPDX-License-Identifier: Apache-2.0
"""Etichette dei campi lette da Interacta con ``pynteracta`` (spec 04).

Unico punto che costruisce un ``InteractaClient``: una sola richiesta, la definizione del post
della community, da cui vengono i campi del post (``field_definitions``) e quelli delle
schermate del workflow (``workflow_screen_fields``). Le etichette sono facoltative: se non
arrivano, :func:`fetch_labels` restituisce il motivo come testo fisso, senza il testo delle
risposte di Interacta.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from pynteracta.client import InteractaClient

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

_client_factory: Callable[..., Any] = InteractaClient


@dataclass(frozen=True, slots=True)
class FieldInfo:
    """Etichetta e tipo di un campo in Interacta."""

    label: str | None
    type: str | None


@dataclass(frozen=True, slots=True)
class Labels:
    """Le etichette per id del campo: campi del post e campi delle schermate del workflow."""

    post: dict[int, FieldInfo] = field(default_factory=dict)
    workflow: dict[int, FieldInfo] = field(default_factory=dict)


def _infos(fields: Iterable[Any]) -> dict[int, FieldInfo]:
    return {
        f.id: FieldInfo(f.label, f.type.name if f.type is not None else None)
        for f in fields
        if f.id is not None
    }


def fetch_labels(profile_name: str, community_id: int) -> Labels | str:
    """Le etichette dei campi della community, o il motivo per cui non arrivano.

    Args:
        profile_name: il profilo di ``pynteracta`` da usare.
        community_id: la community della vista.
    """
    with _client_factory(profile_name=profile_name) as client:
        definition = client.communities.post_definition(community_id)
        return Labels(
            post=_infos(definition.field_definitions),
            workflow=_infos(definition.workflow_screen_fields),
        )
