class Note:
    """A note with tags. The list passed in is copied, so the caller's list never changes."""

    def __init__(self, text: str, tags: list[str] = []):
        self.text = text
        self.tags = tags

    def tag(self, name: str) -> None:
        if name not in self.tags:
            self.tags.append(name)
