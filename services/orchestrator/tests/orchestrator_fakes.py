class FakeChatAgent:
    """ChatAgent fake: records prompts, returns a canned answer or raises."""

    def __init__(self, answer: str = "ok", error: Exception | None = None) -> None:
        self.prompts: list[str] = []
        self._answer = answer
        self._error = error

    def answer(self, prompt: str) -> str:
        self.prompts.append(prompt)
        if self._error is not None:
            raise self._error
        return self._answer
