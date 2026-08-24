from dataclasses import dataclass, field
from typing import Any


@dataclass
class Chunk:
    filename: str
    heading: str
    content: str
    metadata: dict[str, Any] = field(default_factory=dict)
    score: float = 0.0
    priority: int = 0


@dataclass
class Source:
    filename: str
    heading: str


@dataclass
class AgentResponse:
    answer: str
    sources: list[Source] = field(default_factory=list)
    handoff_recommended: bool = False
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    retrieved_chunks: list[Chunk] = field(default_factory=list)
    intent: str = "unknown"

    def to_display_text(self) -> str:
        lines = [f"Agent: {self.answer}"]

        if self.sources:
            lines.append("\nSources:")
            for source in self.sources:
                lines.append(f"- {source.filename} — {source.heading}")

        handoff = "yes" if self.handoff_recommended else "no"
        lines.append(f"\nHuman handoff recommended: {handoff}")

        return "\n".join(lines)


@dataclass
class SessionState:
    session_id: str
    messages: list[dict[str, str]] = field(default_factory=list)
    last_intent: str | None = None
    last_order_id: str | None = None
    last_topic: str | None = None

    def add_message(self, role: str, content: str) -> None:
        self.messages.append({"role": role, "content": content})
        self.messages = self.messages[-8:]