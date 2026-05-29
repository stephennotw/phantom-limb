"""
Allow running Phantom Limb as a module: python -m phantom
"""

import sys
from phantom.cli import main

if __name__ == "__main__":
    sys.exit(main() or 0)
