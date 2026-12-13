# SPDX-License-Identifier: Apache-2.0
"""Interacta simulato per le etichette del catalogo (spec 04).

La definizione del post è la facciata vera di ``pynteracta`` (``PostDefinition``), costruita da un
dizionario finto con il modello generato: così ``field_definitions`` e
``workflow_screen_fields`` si comportano come nella libreria. Tutti i valori sono finti
(RNF-003).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from pynteracta.models.facade.communities import PostDefinition
from pynteracta.models.generated import external_v2 as generated

PYNTERACTA_PROFILE = "example-interacta"

POST_FIELDS = [
    {"id": 101, "label": "Example text", "type": 1},
    {"id": 102, "label": "Example list", "type": 7},
    {"id": 103, "label": "Example note", "type": 99},
]
SCREEN_FIELDS = [{"id": 202, "label": "Example choice", "type": 7}]


def post_definition(
    community_id: int,
    *,
    post_fields: list[dict[str, Any]] | None = None,
    screen_fields: list[dict[str, Any]] | None = None,
    workflow: bool = True,
) -> PostDefinition:
    """Una definizione del post finta, con i campi del post e delle schermate del workflow."""
    data: dict[str, Any] = {
        "communityId": community_id,
        "fieldDefinitions": POST_FIELDS if post_fields is None else post_fields,
    }
    if workflow:
        data["workflowDefinition"] = {
            "id": 1,
            "title": "Example workflow",
            "screenFieldMetadatas": SCREEN_FIELDS if screen_fields is None else screen_fields,
        }
    raw = generated.GetPostDefinitionResponseDTOModel.model_validate(data)
    return PostDefinition(raw)


@dataclass
class FakeCommunities:
    """L'API ``communities`` del client: restituisce la definizione o solleva ``error``."""

    owner: FakeInteracta

    def post_definition(self, community_id: int) -> PostDefinition:
        self.owner.requests.append(community_id)
        if self.owner.error is not None:
            raise self.owner.error
        return self.owner.definition or post_definition(community_id)


@dataclass
class FakeInteracta:
    """Fabbrica del client di Interacta finto: registra i profili e le richieste.

    ``error`` è sollevato dalla richiesta della definizione; ``build_error`` dalla costruzione del
    client (per esempio un profilo non valido).
    """

    definition: PostDefinition | None = None
    error: BaseException | None = None
    build_error: BaseException | None = None
    profiles: list[str] = field(default_factory=list)
    requests: list[int] = field(default_factory=list)
    closed: int = 0

    def __call__(self, profile_name: str) -> FakeInteracta:
        self.profiles.append(profile_name)
        if self.build_error is not None:
            raise self.build_error
        return self

    def __enter__(self) -> FakeInteracta:
        return self

    def __exit__(self, *_: object) -> None:
        self.closed += 1

    @property
    def communities(self) -> FakeCommunities:
        return FakeCommunities(self)
