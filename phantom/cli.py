"""
Phantom Limb CLI - Command-line interface for the Deleted Evidence Reconstructor.
"""

import os
import sys
import argparse
from typing import List, Optional

from phantom.engine import PhantomEngine
from phantom.report import ReportGenerator


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="phantom",
        description=(
            "Phantom Limb - Deleted Evidence Reconstructor\n"
            "Cross-correlates orphaned metadata to reconstruct a ghost directory "
            "tree of deleted files with provenance tracking."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Reconstruct from MFT and USN Journal
  python -m phantom --mft-csv MFT.csv --usn-csv J.csv

  # Full reconstruction with all sources
  python -m phantom \\
    --mft-csv MFT.csv \\
    --usn-csv J.csv \\
    --lnk-path ./lnk_exports/ \\
    --jump-lists ./jump_list_exports/ \\
    --shellbags-csv Shellbags.csv \\
    --recycle-bin ./RecycleBin/ \\
    --prefetch-csv Prefetch.csv \\
    --amcache-csv Amcache.csv \\
    --output-dir ./report \\
    --format both

  # Include carved file results
  python -m phantom --mft-csv MFT.csv --carving-path ./carved_files/ --format html
""",
    )

    # Data sources
    data_group = parser.add_argument_group("Evidence Sources")
    data_group.add_argument(
        "--mft-csv",
        dest="mft_csv",
        help="Path to MFTECmd CSV output (primary source for deleted file entries)",
    )
    data_group.add_argument(
        "--usn-csv",
        dest="usn_csv",
        help="Path to MFTECmd $J CSV output (USN Journal — deletion timestamps)",
    )
    data_group.add_argument(
        "--lnk-path",
        dest="lnk_path",
        help="Path to LNK files directory or LECmd CSV output",
    )
    data_group.add_argument(
        "--jump-lists",
        dest="jump_list_path",
        help="Path to JLECmd CSV output or Jump List directory",
    )
    data_group.add_argument(
        "--shellbags-csv",
        dest="shellbags_csv",
        help="Path to SBECmd CSV output (Shellbags)",
    )
    data_group.add_argument(
        "--recycle-bin",
        dest="recycle_bin_path",
        help="Path to $Recycle.Bin directory or RBCmd CSV output",
    )
    data_group.add_argument(
        "--prefetch-csv",
        dest="prefetch_csv",
        help="Path to PECmd CSV output",
    )
    data_group.add_argument(
        "--amcache-csv",
        dest="amcache_csv",
        help="Path to AmcacheParser CSV output",
    )
    data_group.add_argument(
        "--carving-path",
        dest="carving_path",
        help="Path to file carving results (PhotoRec/Foremost output or CSV)",
    )

    # Output
    output_group = parser.add_argument_group("Output")
    output_group.add_argument(
        "--output-dir", "-o",
        default=".",
        dest="output_dir",
        help="Directory to save reports (default: current directory)",
    )
    output_group.add_argument(
        "--format", "-f",
        choices=["html", "json", "both"],
        default="html",
        help="Output format (default: html)",
    )
    output_group.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="Enable verbose output",
    )

    return parser


def main(args: Optional[List[str]] = None):
    """Main entry point for Phantom Limb CLI."""
    parser = build_parser()
    parsed = parser.parse_args(args)

    # Validate at least one source is provided
    has_source = any([
        parsed.mft_csv,
        parsed.usn_csv,
        parsed.lnk_path,
        parsed.jump_list_path,
        parsed.shellbags_csv,
        parsed.recycle_bin_path,
        parsed.prefetch_csv,
        parsed.amcache_csv,
        parsed.carving_path,
    ])

    if not has_source:
        print("Error: No evidence sources specified. Provide at least one source.")
        print("       Use --help for options.")
        sys.exit(1)

    # Run engine
    engine = PhantomEngine(
        mft_csv=parsed.mft_csv,
        usn_csv=parsed.usn_csv,
        lnk_path=parsed.lnk_path,
        jump_list_path=parsed.jump_list_path,
        shellbags_csv=parsed.shellbags_csv,
        recycle_bin_path=parsed.recycle_bin_path,
        prefetch_csv=parsed.prefetch_csv,
        amcache_csv=parsed.amcache_csv,
        carving_path=parsed.carving_path,
        output_dir=parsed.output_dir,
        output_format=parsed.format,
        verbose=parsed.verbose,
    )

    result = engine.run()

    # Generate report
    report_gen = ReportGenerator(result, parsed.output_dir)
    output_path = report_gen.generate(parsed.format)

    print(f"\n  📄 Report saved to: {output_path}")

    return 0


if __name__ == "__main__":
    sys.exit(main() or 0)
