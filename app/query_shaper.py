"""Route → concrete decision. Pure logic, no embeddings, no LLM."""

from dataclasses import dataclass


@dataclass
class Decision:
    action: str            # "chat_reply" | "meta_reply" | "retrieve_and_answer"
    route: str
    shaped_query: str      # the query that goes to retrieval ("" if no retrieval)
    use_history: bool
    use_retrieval: bool


def shape(route, message, history):
    """
    route   : one of chat/meta/follow_up/research
    message : raw user message
    history : list of memory.Turn (may be empty)
    """
    if route == "chat":
        return Decision(
            action="chat_reply",
            route=route,
            shaped_query="",
            use_history=False,
            use_retrieval=False,
        )

    if route == "meta":
        return Decision(
            action="meta_reply",
            route=route,
            shaped_query="",
            use_history=True,
            use_retrieval=False,
        )

    if route == "follow_up" and history:
        # Glue the previous shaped query onto the follow-up so retrieval sees
        # the topic. Cap the glued query to keep it reasonable.
        prev = history[-1].shaped_query or history[-1].question
        glued = f"{prev} — {message}"
        if len(glued) > 400:
            glued = glued[:400]
        return Decision(
            action="retrieve_and_answer",
            route=route,
            shaped_query=glued,
            use_history=True,
            use_retrieval=True,
        )

    # research (and follow_up without history, demoted)
    return Decision(
        action="retrieve_and_answer",
        route="research" if route == "follow_up" else route,
        shaped_query=message,
        use_history=True,
        use_retrieval=True,
    )