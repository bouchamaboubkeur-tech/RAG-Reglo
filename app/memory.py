"""Rolling conversation memory for the chatbot."""

from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Optional


@dataclass
class Turn:
    question: str
    route: str
    shaped_query: str
    answer: str
    cited_chunk_ids: List[str] = field(default_factory=list)
    timestamp: str = ""


class Memory:
    def __init__(self, window=3):
        self.window = window
        self.turns: List[Turn] = []
        self.rag_turns: List[Turn] = []

    def append(self, turn: Turn):
        if not turn.timestamp:
            turn.timestamp = datetime.now().strftime("%H:%M:%S")
        self.turns.append(turn)
        if len(self.turns) > self.window:
            self.turns = self.turns[-self.window:]
        if turn.route in ("follow_up", "research"):
            self.rag_turns.append(turn)
            if len(self.rag_turns) > self.window:
                self.rag_turns = self.rag_turns[-self.window:]

    def last(self) -> Optional[Turn]:
        return self.turns[-1] if self.turns else None

    def has_history(self) -> bool:
        return bool(self.turns)

    def clear(self):
        self.turns = []
        self.rag_turns = []

    def rag_history(self, n=None) -> List[Turn]:
        return self.rag_turns[-n:] if n is not None else self.rag_turns

    def recent(self, n=None):
        n = n or self.window
        return self.turns[-n:]