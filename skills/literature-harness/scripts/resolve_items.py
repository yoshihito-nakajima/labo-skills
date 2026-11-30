#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Resolve compound items to ChEMBL: command-line entry of adapters/chem_items.py."""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from adapters.chem_items import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
