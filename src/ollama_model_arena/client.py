"""The Ollama HTTP API, reached with the standard library."""

import json
import time
import urllib.error
import urllib.request

DEFAULT_HOST = "http://localhost:11434"
TIMEOUT_SECONDS = 600


class OllamaError(Exception):
    """An Ollama request failed; `status` is the HTTP code, or None if unreachable."""

    def __init__(self, message, status=None):
        """Keep the server's message and the HTTP status."""
        super().__init__(message)
        self.status = status


def request(host, path, payload=None):
    """Send one request and return the decoded JSON body.

    A payload makes it a POST. HTTP errors carry Ollama's own `error` text.
    """
    data = None if payload is None else json.dumps(payload).encode()
    req = urllib.request.Request(
        f"{host}{path}", data=data, headers={"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_SECONDS) as response:
            return json.loads(response.read())
    except urllib.error.HTTPError as failure:
        body = failure.read().decode(errors="replace")
        try:
            message = json.loads(body).get("error", body)
        except json.JSONDecodeError:
            message = body
        raise OllamaError(message, failure.code) from None
    except (urllib.error.URLError, OSError) as failure:
        raise OllamaError(f"cannot reach Ollama at {host}: {failure}") from None


def server_version(host):
    """Return the Ollama server version string."""
    return request(host, "/api/version")["version"]


def installed_models(host):
    """Return the names of the locally installed models."""
    return [model["name"] for model in request(host, "/api/tags")["models"]]


def model_info(host, model):
    """Return a model's capabilities, family, size, quantization, and context length.

    Ollama keys the context length by architecture, as `llama.context_length`;
    it is None when the model reports none.
    """
    body = request(host, "/api/show", {"model": model})
    details = body.get("details", {})
    facts = body.get("model_info", {})
    architecture = facts.get("general.architecture")
    return {
        "capabilities": body.get("capabilities", []),
        "family": details.get("family"),
        "parameter_size": details.get("parameter_size"),
        "quantization": details.get("quantization_level"),
        "context_length": facts.get(f"{architecture}.context_length"),
    }


def chat_function(host, model, options, think=None):
    """Return a chat callable bound to one model and its sampling options.

    The callable takes messages and tools, and returns the assistant message
    and the request's wall-clock milliseconds. `think` is sent only when set,
    so a model left alone keeps its own default.
    """

    def chat(messages, tools):
        """Send one non-streaming chat turn."""
        payload = {
            "model": model,
            "messages": messages,
            "stream": False,
            "options": options,
        }
        if tools:
            payload["tools"] = tools
        if think is not None:
            payload["think"] = think
        started = time.perf_counter()
        body = request(host, "/api/chat", payload)
        elapsed_ms = (time.perf_counter() - started) * 1000
        return body["message"], elapsed_ms

    return chat
