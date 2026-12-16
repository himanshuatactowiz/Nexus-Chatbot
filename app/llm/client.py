"""HTTP client for communicating with the local Ollama inference server."""

from typing import Any

import httpx

from app.core.config import settings


class OllamaClientError(Exception):
    """Raised when an Ollama API request fails or returns an invalid response."""


class OllamaClient:
    """Lightweight synchronous client for Ollama's REST API."""

    def __init__(
        self,
        base_url: str | None = None,
        model: str | None = None,
        timeout: int | None = None,
    ) -> None:
        self.base_url = (base_url or settings.ollama_base_url).rstrip("/")
        self.model = model or settings.ollama_model
        self.timeout = timeout if timeout is not None else settings.ollama_timeout

    def list_models(self) -> list[str]:
        """Return the names of models available on the Ollama server."""
        data = self._request("GET", "/api/tags")
        models = data.get("models", [])
        return [m["name"] for m in models if "name" in m]

    def is_available(self) -> bool:
        """Return True if the Ollama server is reachable."""
        try:
            self.list_models()
            return True
        except OllamaClientError:
            return False

    def chat(
        self,
        messages: list[dict[str, str]],
        model: str | None = None,
        temperature: float | None = None,
        think: bool | None = None,
        num_predict: int | None = None,
        num_ctx: int | None = None,
        keep_alive: str | None = "30m",
    ) -> str:
        """Send chat messages to Ollama and return the assistant's reply text."""
        payload: dict[str, Any] = {
            "model": model or self.model,
            "messages": messages,
            "stream": False,
        }
        if think is not None:
            payload["think"] = think
        if keep_alive is not None:
            payload["keep_alive"] = keep_alive

        options: dict[str, Any] = {}
        if temperature is not None:
            options["temperature"] = temperature
        if num_predict is not None:
            options["num_predict"] = num_predict
        if num_ctx is not None:
            options["num_ctx"] = num_ctx
        if options:
            payload["options"] = options

        data = self._request("POST", "/api/chat", json=payload)
        message = data.get("message")
        if not isinstance(message, dict) or "content" not in message:
            raise OllamaClientError("Unexpected response format from Ollama /api/chat.")
        return str(message["content"])

    def _request(
        self,
        method: str,
        path: str,
        json: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Execute an HTTP request against the Ollama server and parse JSON."""
        url = f"{self.base_url}{path}"
        try:
            with httpx.Client(
                timeout=self.timeout,
                headers={"ngrok-skip-browser-warning": "true"},
            ) as client:
                response = client.request(method, url, json=json)
                response.raise_for_status()
                return response.json()
        except httpx.TimeoutException as exc:
            raise OllamaClientError(
                f"Ollama request timed out after {self.timeout}s ({url})."
            ) from exc
        except httpx.HTTPStatusError as exc:
            raise OllamaClientError(
                f"Ollama returned HTTP {exc.response.status_code} for {url}: {exc.response.text}"
            ) from exc
        except httpx.HTTPError as exc:
            raise OllamaClientError(f"Could not connect to Ollama at {url}: {exc}") from exc
        except ValueError as exc:
            raise OllamaClientError(f"Invalid JSON response from Ollama at {url}.") from exc
