class KnowledgeBaseUnavailableError(Exception):
    """The vector store or the embedding model failed (details stay in the cause, never in the message)."""

    def __init__(self) -> None:
        super().__init__("knowledge base unavailable")
