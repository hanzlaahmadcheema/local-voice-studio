"""Package entrypoint allowing 'python -m local_voice_studio'."""

from __future__ import annotations

import sys
from local_voice_studio.cli.main import main

if __name__ == "__main__":
    sys.exit(main())
