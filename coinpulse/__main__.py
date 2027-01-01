"""Allow running CoinPulse via `python3 -m coinpulse`."""

import sys

from .app import main

if __name__ == "__main__":
    sys.exit(main())
