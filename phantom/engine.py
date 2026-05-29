"""
Phantom Limb Scan Engine.
Orchestrates evidence source loading, ghost tree building, and result generation.
"""

import os
from datetime import datetime
from typing import Dict, List, Optional

from phantom.models import (
    EvidenceRecord,
    GhostNode,
    NodeType,
    ReconstructionResult,
)
from phantom.ghost_tree import GhostTreeBuilder
from phantom.sources.base import BaseSource
from phantom.sources.mft import MftSource
from phantom.sources.usn import UsnSource
from phantom.sources.lnk_files import LnkSource
from phantom.sources.jump_lists import JumpListSource
from phantom.sources.shellbags import ShellbagSource
from phantom.sources.recycle_bin import RecycleBinSource
from phantom.sources.prefetch import PrefetchSource
from phantom.sources.amcache import AmcacheSource
from phantom.sources.carving import CarvingSource


class PhantomEngine:
    """Core engine that orchestrates the deleted evidence reconstruction pipeline."""

    def __init__(
        self,
        mft_csv: Optional[str] = None,
        usn_csv: Optional[str] = None,
        lnk_path: Optional[str] = None,
        jump_list_path: Optional[str] = None,
        shellbags_csv: Optional[str] = None,
        recycle_bin_path: Optional[str] = None,
        prefetch_csv: Optional[str] = None,
        amcache_csv: Optional[str] = None,
        carving_path: Optional[str] = None,
        output_dir: str = ".",
        output_format: str = "html",
        verbose: bool = False,
    ):
        self.mft_csv = mft_csv
        self.usn_csv = usn_csv
        self.lnk_path = lnk_path
        self.jump_list_path = jump_list_path
        self.shellbags_csv = shellbags_csv
        self.recycle_bin_path = recycle_bin_path
        self.prefetch_csv = prefetch_csv
        self.amcache_csv = amcache_csv
        self.carving_path = carving_path
        self.output_dir = output_dir
        self.output_format = output_format
        self.verbose = verbose

    def run(self) -> ReconstructionResult:
        """Execute the full reconstruction pipeline."""
        result = ReconstructionResult(scan_start=datetime.now())

        self._print_banner()

        # Phase 1: Load all evidence sources
        all_records: List[EvidenceRecord] = []

        source_configs = [
            ("MFT", self.mft_csv, MftSource),
            ("USN Journal", self.usn_csv, UsnSource),
            ("LNK Files", self.lnk_path, LnkSource),
            ("Jump Lists", self.jump_list_path, JumpListSource),
            ("Shellbags", self.shellbags_csv, ShellbagSource),
            ("Recycle Bin", self.recycle_bin_path, RecycleBinSource),
            ("Prefetch", self.prefetch_csv, PrefetchSource),
            ("Amcache", self.amcache_csv, AmcacheSource),
            ("File Carving", self.carving_path, CarvingSource),
        ]

        print(f"\n{'='*60}")
        print(f"  Phase 1: Loading Evidence Sources")
        print(f"{'='*60}")

        for name, path, source_class in source_configs:
            if not path:
                result.sources_skipped.append(f"{name}: not provided")
                print(f"  ⏭ {name}: not provided")
                continue

            if not os.path.exists(path):
                result.sources_skipped.append(f"{name}: path not found ({path})")
                print(f"  ✗ {name}: path not found")
                continue

            try:
                source: BaseSource = source_class(verbose=self.verbose)
                records = source.parse(path)
                all_records.extend(records)
                result.sources_loaded.append(f"{name}: {len(records)} records")
                print(f"  ✓ {name}: {len(records)} evidence records")

                for err in source.errors:
                    print(f"    ⚡ {err}")
            except Exception as e:
                result.sources_skipped.append(f"{name}: error — {e}")
                print(f"  ✗ {name}: {e}")

        result.total_evidence_records = len(all_records)
        print(f"\n  Total evidence records: {len(all_records)}")

        if not all_records:
            print("\n  ⚠ No evidence records loaded. Cannot reconstruct.")
            result.scan_end = datetime.now()
            return result

        # Phase 2: Build Ghost Tree
        print(f"\n{'='*60}")
        print(f"  Phase 2: Building Ghost File Tree")
        print(f"{'='*60}")

        builder = GhostTreeBuilder(verbose=self.verbose)
        root_nodes = builder.build(all_records)

        result.ghost_nodes = builder.nodes
        result.deletion_timeline = builder.deletion_events
        result.gaps = builder.gaps

        # Count stats
        result.total_deleted_files = sum(
            1 for n in builder.nodes if n.node_type == NodeType.FILE
        )
        result.total_deleted_dirs = sum(
            1 for n in builder.nodes if n.node_type == NodeType.DIRECTORY
        )
        result.total_recovered_content = sum(
            1 for n in builder.nodes if n.content_recovered
        )

        print(f"\n  Ghost nodes created: {len(builder.nodes)}")
        print(f"  Deleted files: {result.total_deleted_files}")
        print(f"  Deleted directories: {result.total_deleted_dirs}")
        print(f"  Deletion events: {len(result.deletion_timeline)}")

        # Phase 3: Analysis Summary
        print(f"\n{'='*60}")
        print(f"  Phase 3: Analysis")
        print(f"{'='*60}")

        self._print_deletion_methods(builder.nodes)
        self._print_source_coverage(builder.nodes)

        if builder.gaps:
            print(f"\n  Reconstruction Gaps ({len(builder.gaps)}):")
            for gap in builder.gaps:
                icon = {"high": "🔴", "medium": "🟡", "low": "🔵"}.get(gap.severity, "⚪")
                print(f"    {icon} {gap.description}")

        result.scan_end = datetime.now()
        self._print_summary(result)

        return result

    def _print_banner(self):
        banner = r"""
  ____  _                 _                  _     _           _
 |  _ \| |__   __ _ _ __ | |_ ___  _ __ ___ | |   (_)_ __ ___ | |__
 | |_) | '_ \ / _` | '_ \| __/ _ \| '_ ` _ \| |   | | '_ ` _ \| '_ \
 |  __/| | | | (_| | | | | || (_) | | | | | | |___| | | | | | | |_) |
 |_|   |_| |_|\__,_|_| |_|\__\___/|_| |_| |_|_____|_|_| |_| |_|_.__/

  Deleted Evidence Reconstructor v1.0.0
  =======================================
"""
        print(banner)
        print(f"  Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print()

    def _print_deletion_methods(self, nodes: List[GhostNode]):
        """Print deletion method breakdown."""
        from collections import Counter
        methods = Counter(n.deletion_method.value for n in nodes)
        print(f"\n  Deletion Methods:")
        for method, count in methods.most_common():
            print(f"    {method}: {count}")

    def _print_source_coverage(self, nodes: List[GhostNode]):
        """Print evidence source coverage."""
        from collections import Counter
        source_counts = Counter()
        for node in nodes:
            for src in node.source_types:
                source_counts[src.value] += 1

        print(f"\n  Evidence Source Coverage:")
        for source, count in source_counts.most_common():
            print(f"    {source}: {count} nodes")

        # Corroboration stats
        multi_source = sum(1 for n in nodes if len(n.source_types) >= 2)
        print(f"\n  Cross-corroborated nodes: {multi_source}/{len(nodes)} "
              f"({multi_source*100//max(len(nodes),1)}%)")

    def _print_summary(self, result: ReconstructionResult):
        duration = 0
        if result.scan_start and result.scan_end:
            duration = (result.scan_end - result.scan_start).total_seconds()

        print(f"\n{'='*60}")
        print(f"  RECONSTRUCTION COMPLETE")
        print(f"{'='*60}")
        print(f"  Duration: {duration:.1f}s")
        print(f"  Ghost nodes: {len(result.ghost_nodes)}")
        print(f"  Deleted files: {result.total_deleted_files}")
        print(f"  Deleted directories: {result.total_deleted_dirs}")
        print(f"  Deletion timeline events: {len(result.deletion_timeline)}")
        print(f"  Gaps/inconsistencies: {len(result.gaps)}")
        print()
