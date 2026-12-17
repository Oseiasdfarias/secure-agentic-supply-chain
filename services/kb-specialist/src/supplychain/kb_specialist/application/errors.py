class KnowledgeBaseUnavailableError(Exception):
    """The vector store or the embedding model failed (details stay in the cause, never in the message)."""

    def __init__(self) -> None:
        super().__init__("knowledge base unavailable")


class KeywordIndexMissingError(Exception):
    """The index predates hybrid search (P09): it has no keyword field until it is ingested again."""

    def __init__(self) -> None:
        super().__init__("keyword index missing")
