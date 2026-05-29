"""
MFT source for Phantom Limb.
Extracts deleted file entries from MFT data — the primary source for ghost nodes.
"""

import csv
import os
from datetime import datetime
from typing import Generator, List, Optional

from phantom.models import EvidenceRecord, EvidenceSource, NodeType
from phantom.sources.base import BaseSource


class MftSource(BaseSource):
    """Extracts deleted file/directory records from MFT CSV exports."""

    @property
    def name(self) -> str:
        return "MFT Source"

    def parse(self, path: str) -> List[EvidenceRecord]:
        """Parse MFTECmd CSV for deleted entries."""
        path = os.path.abspath(path)
        if not os.path.exists(path):
            self.add_error(f"File not found: {path}")
            return []

        records = []
        try:
            for record in self._parse_csv(path):
                records.append(record)
                self._records.append(record)
        except Exception as e:
            self.add_error(f"Failed to parse MFT: {e}")

        self.log(f"Extracted {len(records)} deleted entries from MFT")
        return records

    def _parse_timestamp(self, ts_str: str) -> Optional[datetime]:
        if not ts_str or ts_str.strip() == "":
            return None
        ts_str = ts_str.strip()
        for fmt in ["%Y-%m-%dT%H:%M:%S.%f", "%Y-%m-%d %H:%M:%S.%f",
                     "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S"]:
            try:
                return datetime.strptime(ts_str[:26].rstrip("Z"), fmt)
            except ValueError:
                continue
        return None

    def _parse_csv(self, path: str) -> Generator[EvidenceRecord, None, None]:
        with open(path, "r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            for row in reader:
                try:
                    # Only process deleted (not in use) entries
                    in_use = row.get("InUse", "True").lower()
                    if in_use == "true":
                        continue

                    record = EvidenceRecord(source=EvidenceSource.MFT)
                    record.source_file = path

                    parent_path = row.get("ParentPath", "")
                    filename = row.get("FileName", "")
                    record.filename = filename
                    record.parent_path = parent_path
                    record.original_path = f"{parent_path}\\{filename}" if parent_path else filename

                    entry_num = row.get("EntryNumber", "0")
                    record.mft_entry = int(entry_num) if entry_num else 0
                    seq_num = row.get("SequenceNumber", "0")
                    record.mft_sequence = int(seq_num) if seq_num else 0

                    # Use $FN timestamps preferentially (more reliable for deleted files)
                    record.created = (
                        self._parse_timestamp(row.get("Created0x30", "")) or
                        self._parse_timestamp(row.get("Created0x10", ""))
                    )
                    record.modified = (
                        self._parse_timestamp(row.get("LastModified0x30", "")) or
                        self._parse_timestamp(row.get("LastModified0x10", ""))
                    )
                    record.accessed = (
                        self._parse_timestamp(row.get("LastAccess0x30", "")) or
                        self._parse_timestamp(row.get("LastAccess0x10", ""))
                    )

                    # $SI entry_modified often reflects deletion time for deleted entries
                    entry_mod = self._parse_timestamp(row.get("LastRecordChange0x10", ""))
                    if entry_mod:
                        record.deleted = entry_mod

                    size_str = row.get("FileSize", "0")
                    record.file_size = int(size_str) if size_str and size_str.isdigit() else 0

                    is_dir = row.get("IsDirectory", "False").lower() == "true"
                    record.extra["node_type"] = NodeType.DIRECTORY if is_dir else NodeType.FILE
                    record.extra["has_ads"] = row.get("HasAds", "False").lower() == "true"

                    # SI timestamps for comparison (timestomping detection)
                    record.extra["si_created"] = self._parse_timestamp(row.get("Created0x10", ""))
                    record.extra["fn_created"] = self._parse_timestamp(row.get("Created0x30", ""))

                    record.confidence = 0.9  # MFT is high confidence

                    yield record
                except (ValueError, KeyError):
                    continue
