"""Make a client and shout: the minimal install-to-first-result flow."""

from nestedsdk import Client


def main() -> None:
    """Run the flow."""
    client = Client("https://example.invalid")
    print(client.shout("hello"))


if __name__ == "__main__":
    main()
