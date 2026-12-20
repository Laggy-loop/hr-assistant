"""A typed LLM error must reach the API as itself (SRS FR-LLM-08).

The answer graph catches provider errors inside a node, carries their code to
the API layer and re-raises the matching class there. A class missing from that
mapping would surface as a generic "provider unavailable" - so every class in
the taxonomy is checked against it.
"""

from __future__ import annotations

import pytest

from hr_assistant.core.errors import AppError
from hr_assistant.features.qa.graph import _llm_error_class
from hr_assistant.platform.llm import errors
from hr_assistant.platform.llm.errors import LLMNotConfigured

# raised while BUILDING the adapter - before a graph exists, so there is no
# node that could carry its code to the API layer
NOT_RAISED_INSIDE_A_GRAPH = {LLMNotConfigured}

TYPED_ERRORS = sorted(
    (
        obj
        for obj in vars(errors).values()
        if isinstance(obj, type)
        and issubclass(obj, AppError)
        and obj is not AppError
        and obj not in NOT_RAISED_INSIDE_A_GRAPH
        and obj.__module__ == errors.__name__
    ),
    key=lambda c: c.code,
)


def test_the_taxonomy_is_not_empty() -> None:
    assert len(TYPED_ERRORS) >= 8


@pytest.mark.parametrize("error_class", TYPED_ERRORS, ids=lambda c: c.code)
def test_each_typed_error_is_raised_as_itself(error_class: type[AppError]) -> None:
    assert _llm_error_class(error_class.code) is error_class
    assert error_class.status in (422, 502, 503, 504)
    assert error_class.title, "every typed error names the problem in Persian"
