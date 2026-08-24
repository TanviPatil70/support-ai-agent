import argparse
import uuid

from app.agent import SupportAgent
from app.observability import build_trace, trace_as_json
from app.session import SessionStore


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Aster & Row Support Agent"
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Print a structured trace after every response.",
    )
    args = parser.parse_args()

    agent = SupportAgent()
    session_store = SessionStore()

    session_id = str(uuid.uuid4())
    session = session_store.get(session_id)

    print("Aster & Row Support Agent")
    print("Type 'exit' to quit.")
    print("Type '/clear' to start a new conversation.\n")

    while True:
        try:
            message = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye.")
            break

        if not message:
            continue

        if message.lower() in {"exit", "quit"}:
            print("Goodbye.")
            break

        if message.lower() == "/clear":
            session_store.clear(session_id)
            session = session_store.get(session_id)
            print("Conversation context cleared.\n")
            continue

        response = agent.respond(message, session)

        print()
        print(response.to_display_text())
        print()

        if args.debug:
            trace = build_trace(
                session_id=session_id,
                user_message=message,
                history=session.messages,
                response=response,
            )

            print("DEBUG TRACE")
            print(trace_as_json(trace))
            print()


if __name__ == "__main__":
    main()