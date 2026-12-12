"""Allow ``python3 -m zoo ...`` as an equivalent of the zoo CLI."""

import sys

from zoo.cli import main

if __name__ == "__main__":
    sys.exit(main())
