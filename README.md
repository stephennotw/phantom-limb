<div align="center">

# 👻 Phantom Limb

### Deleted Evidence Reconstructor

[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![No Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen.svg)]()
[![Platform](https://img.shields.io/badge/platform-windows%20%7C%20linux%20%7C%20macos-lightgrey.svg)]()

**Cross-correlates orphaned metadata from 9 forensic artifact sources to reconstruct a ghost directory tree of deleted files — complete with provenance tracking, deletion method analysis, and a destruction timeline.**

[Getting Started](#quick-start) · [Supported Inputs](#supported-input-formats) · [Architecture](#architecture)

</div>

---

## What It Does

When files are deleted, their metadata footprints persist across multiple Windows artifacts. Phantom Limb collects these scattered references and pieces them together:

| Source | What It Provides |
|--------|-----------------|
| **MFT** | Deleted file entries with $SI/$FN timestamps, sizes, MFT entry numbers |
| **USN Journal** | Deletion timestamps, rename-before-delete patterns, bulk deletion detection |
| **LNK Files** | Target paths/timestamps of shortcuts pointing to now-deleted files |
| **Jump Lists** | Recently/frequently used file references that persist after deletion |
| **Shellbags** | Folder navigation history — reveals deleted directories the user browsed |
| **Recycle Bin** | Original paths, deletion timestamps, and recoverable content ($I/$R files) |
| **Prefetch** | Execution evidence for deleted executables |
| **Amcache** | SHA1 hashes and metadata for deleted programs |
| **File Carving** | Recovered content from unallocated space (PhotoRec/Foremost/Scalpel) |

## Key Features

- **Ghost File Tree**: Reconstructed directory hierarchy of deleted files with parent-child relationships
- **Provenance Tracking**: Every ghost node shows exactly which sources provided evidence
- **Corroboration Scoring**: Files confirmed by multiple sources get higher confidence scores
- **Deletion Method Analysis**: Determines HOW files were deleted (Recycle Bin, Shift+Delete, bulk, rename+delete)
- **Destruction Timeline**: Chronological view of all deletion events with batch detection
- **Reconstruction Gaps**: Identifies inconsistencies and missing evidence
- **Beautiful HTML Report**: Interactive dark-themed report with tabbed views

## Quick Start

### One-Click Run (Windows)
```
run.bat --mft-csv MFT.csv --usn-csv J.csv --format both
```

### One-Click Run (Linux/Mac)
```bash
chmod +x run.sh
./run.sh --mft-csv MFT.csv --usn-csv J.csv
```

### Full Reconstruction
```bash
python -m phantom \
  --mft-csv MFT.csv \
  --usn-csv J.csv \
  --lnk-path ./lnk_exports/ \
  --jump-lists ./jump_list_exports/ \
  --shellbags-csv Shellbags.csv \
  --recycle-bin ./RecycleBin/ \
  --prefetch-csv Prefetch.csv \
  --amcache-csv Amcache.csv \
  --carving-path ./carved_files/ \
  --output-dir ./report \
  --format both
```

## Supported Input Formats

| Artifact | Tool to Export | Format |
|----------|---------------|--------|
| MFT | [MFTECmd](https://github.com/EricZimmerman/MFTECmd) | CSV |
| USN Journal | MFTECmd (`$J` parsing) | CSV |
| LNK Files | [LECmd](https://github.com/EricZimmerman/LECmd) / raw .lnk files | CSV, .lnk |
| Jump Lists | [JLECmd](https://github.com/EricZimmerman/JLECmd) | CSV |
| Shellbags | [SBECmd](https://github.com/EricZimmerman/SBECmd) | CSV |
| Recycle Bin | [RBCmd](https://github.com/EricZimmerman/RBCmd) / raw $I files | CSV, $I files |
| Prefetch | [PECmd](https://github.com/EricZimmerman/PECmd) | CSV |
| Amcache | [AmcacheParser](https://github.com/EricZimmerman/AmcacheParser) | CSV |
| File Carving | PhotoRec / Foremost / Scalpel | Directory, CSV |

## Output

- **HTML Report**: Interactive ghost tree, destruction timeline, and gap analysis
- **JSON Report**: Machine-readable structured output
- **Deletion Methods**: Normal Delete, Shift+Delete, Bulk Delete, Rename+Delete, Secure Wipe
- **Corroboration Scores**: 0-100% confidence based on number of corroborating sources

## Requirements

- Python 3.9+
- **Zero external dependencies** — uses only Python standard library
- Works with CSV exports from Eric Zimmerman's forensic tools

## Architecture

```
phantom/
├── sources/         # Evidence source parsers (9 sources)
│   ├── mft.py              # MFT deleted entries
│   ├── usn.py              # USN Journal deletion events
│   ├── lnk_files.py        # LNK shortcut file parser
│   ├── jump_lists.py       # Jump List parser
│   ├── shellbags.py        # Shellbag directory references
│   ├── recycle_bin.py       # $I file and RBCmd CSV parser
│   ├── prefetch.py         # Deleted executable references
│   ├── amcache.py          # Deleted program metadata + SHA1
│   └── carving.py          # File carving result ingestion
├── models.py        # GhostNode, EvidenceRecord, DeletionEvent models
├── ghost_tree.py    # Cross-correlation and ghost tree builder
├── engine.py        # Scan orchestration engine
├── report.py        # HTML/JSON report generator
└── cli.py           # Command-line interface
```

## License

MIT — see [LICENSE](LICENSE) for details.
