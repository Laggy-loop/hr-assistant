"""Embedding providers expose the model id that is stored on every chunk.

The retrieval guard refuses a knowledge base whose chunks come from more than
one model; a provider that reports no id leaves every chunk "unknown" and
blinds that guard.
"""

from __future__ import annotations

from hr_assistant.features.qa.adapters.embeddings import (
    EMBED_MODEL_DEFAULT,
    FastembedE5,
    MockEmbedding,
)


def test_mock_provider_labels_its_vectors() -> None:
    assert MockEmbedding().model == "mock"


def test_fastembed_provider_labels_the_configured_model(monkeypatch) -> None:
    monkeypatch.delenv("EMBED_MODEL", raising=False)
    # the constructor only records the id - the weights load on first use
    assert FastembedE5(model="org/model-x").model == "org/model-x"
    assert FastembedE5().model == EMBED_MODEL_DEFAULT


def test_empty_model_env_falls_back_to_the_default(monkeypatch) -> None:
    monkeypatch.setenv("EMBED_MODEL", "")
    assert FastembedE5().model == EMBED_MODEL_DEFAULT
