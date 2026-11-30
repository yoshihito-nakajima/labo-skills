#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Read a vendor's product pages with a browser engine: command-line entry of adapters/vendor_browser.py."""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from adapters.vendor_browser import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
