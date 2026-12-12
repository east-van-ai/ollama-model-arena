"""The Ollama client's reading of `/api/show`."""

from ollama_model_arena import client


def show(monkeypatch, body):
    """Answer every request with the given `/api/show` body."""
    monkeypatch.setattr(client, "request", lambda host, path, payload=None: body)


def test_model_info_reads_the_context_length(monkeypatch):
    """The context length sits under the model's architecture."""
    show(
        monkeypatch,
        {
            "capabilities": ["completion", "tools"],
            "details": {"family": "phi3", "parameter_size": "3.8B"},
            "model_info": {
                "general.architecture": "phi3",
                "phi3.context_length": 131072,
                "llama.context_length": 1,
            },
        },
    )
    assert client.model_info("h", "m")["context_length"] == 131072


def test_model_info_without_a_context_length(monkeypatch):
    """A model reporting no context length gives None."""
    show(monkeypatch, {"capabilities": [], "details": {}})
    assert client.model_info("h", "m")["context_length"] is None
