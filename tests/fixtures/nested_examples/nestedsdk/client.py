"""The one class this SDK offers."""


class Client:
    """Talks to the service.

    Attributes:
        base_url: Where the service lives.
    """

    def __init__(self, base_url: str) -> None:
        """Store the service address.

        Args:
            base_url: Where the service lives.
        """
        self.base_url = base_url

    def shout(self, text: str) -> str:
        """Return the text, loudly.

        Args:
            text: What to shout.

        Returns:
            The text uppercased.
        """
        return text.upper()
