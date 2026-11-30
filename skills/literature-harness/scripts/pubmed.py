#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""PubMed search into the search ledger: command-line entry of adapters/pubmed.py."""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from adapters.pubmed import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
