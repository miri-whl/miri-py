"""Read a packet's metadata, grouped under its own topic."""

from nestedsdk import Client


def main() -> None:
    """Run the flow."""
    print(Client("https://example.invalid").shout("packet"))


if __name__ == "__main__":
    main()
