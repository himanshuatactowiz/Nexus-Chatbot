"""Basic terminal-based chatbot for Phase 3 testing."""

from app.llm.client import OllamaClient, OllamaClientError
from app.llm.prompts import DEFAULT_SYSTEM_PROMPT


def run_terminal_chat() -> None:
    """Run an interactive terminal chat loop with conversation history."""
    client = OllamaClient()

    print(f"Nexus Chatbot (Terminal) | Server: {client.base_url} | Model: {client.model}")
    if not client.is_available():
        print("Error: Could not reach Ollama server. Check OLLAMA_BASE_URL in .env.")
        return

    available_models = client.list_models()
    if available_models and client.model not in available_models:
        print(
            f"Warning: Configured model '{client.model}' was not found on Ollama. "
            f"Available: {', '.join(available_models)}"
        )

    print("Type 'exit' or 'quit' to stop, or 'clear' to reset conversation history.\n")

    messages: list[dict[str, str]] = [
        {"role": "system", "content": DEFAULT_SYSTEM_PROMPT}
    ]

    while True:
        try:
            user_input = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye!")
            break

        if not user_input:
            continue

        command = user_input.lower()
        if command in {"exit", "quit"}:
            print("Goodbye!")
            break
        if command == "clear":
            messages = [{"role": "system", "content": DEFAULT_SYSTEM_PROMPT}]
            print("Conversation history cleared.\n")
            continue

        messages.append({"role": "user", "content": user_input})

        try:
            reply = client.chat(messages)
        except OllamaClientError as exc:
            print(f"Error: {exc}\n")
            messages.pop()
            continue

        messages.append({"role": "assistant", "content": reply})
        print(f"Nexus: {reply}\n")


if __name__ == "__main__":
    run_terminal_chat()
