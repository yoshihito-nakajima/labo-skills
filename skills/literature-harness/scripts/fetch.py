#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Atlas records from biological databases: command-line entry of adapters/biodb.py.

    python3 <skill>/scripts/fetch.py --root <project> [--only CLASS ...] [--offline] [--markers-only] [--diagrams]
"""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from adapters.biodb import *  # noqa: E402,F401,F403
from adapters.biodb import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
