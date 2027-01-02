"""Run the website builder: `python -m scripts.website`."""

import sys

from .build import main

if __name__ == "__main__":
    sys.exit(main())
