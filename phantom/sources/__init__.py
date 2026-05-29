"""
Evidence source parsers for Phantom Limb.
Each source extracts deleted file references from different forensic artifacts.
"""

from phantom.sources.mft import MftSource
from phantom.sources.usn import UsnSource
from phantom.sources.lnk_files import LnkSource
from phantom.sources.jump_lists import JumpListSource
from phantom.sources.shellbags import ShellbagSource
from phantom.sources.recycle_bin import RecycleBinSource
from phantom.sources.prefetch import PrefetchSource
from phantom.sources.amcache import AmcacheSource
from phantom.sources.carving import CarvingSource

__all__ = [
    "MftSource",
    "UsnSource",
    "LnkSource",
    "JumpListSource",
    "ShellbagSource",
    "RecycleBinSource",
    "PrefetchSource",
    "AmcacheSource",
    "CarvingSource",
]
