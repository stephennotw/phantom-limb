"""
USN Journal source for Phantom Limb.
Extracts file creation/deletion/rename events to trace deleted file lifecycle.
"""

import csv
import os
from datetime import datetime
from typing import Generator, List, Optional

from phantom.models import EvidenceRecord, EvidenceSource, NodeType
from phantom.sources.base import BaseSource


class UsnSource(BaseSource):
    """Extracts deleted file evidence from USN Journal CSV exports."""

    @property
    def name(self) -> str:
        return "USN Journal Source"

    def parse(self, path: str) -> List[EvidenceRecord]:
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
            self.add_error(f"Failed to parse USN Journal: {e}")

        self.log(f"Extracted {len(records)} deletion-related USN entries")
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
                    reasons_str = row.get("UpdateReasons", row.get("Reason", ""))
                    reasons_lower = reasons_str.lower()

                    # We want deletion events, rename events (rename before delete),
                    # and close events for deleted files
                    is_delete = "delete" in reasons_lower
                    is_rename = "rename" in reasons_lower
                    is_create = "create" in reasons_lower and "file_create" in reasons_lower

                    if not (is_delete or is_rename or is_create):
                        continue

                    record = EvidenceRecord(source=EvidenceSource.USN_JOURNAL)
                    record.source_file = path
                    record.filename = row.get("Name", row.get("FileName", ""))

                    ts_str = row.get("UpdateTimestamp", row.get("Timestamp", ""))
                    ts = self._parse_timestamp(ts_str)

                    if is_delete:
                        record.deleted = ts
                    elif is_create:
                        record.created = ts
                    elif is_rename:
                        record.modified = ts

                    entry_str = row.get("EntryNumber", row.get("MFTEntry", "0"))
                    record.mft_entry = int(entry_str) if entry_str and entry_str.isdigit() else 0
                    seq_str = row.get("SequenceNumber", row.get("MFTSequence", "0"))
                    record.mft_sequence = int(seq_str) if seq_str and seq_str.isdigit() else 0

                    parent_entry = row.get("ParentEntryNumber", row.get("ParentEntry", "0"))
                    record.extra["parent_entry"] = int(parent_entry) if parent_entry and parent_entry.isdigit() else 0
                    record.extra["reasons"] = reasons_str
                    record.extra["is_delete"] = is_delete
                    record.extra["is_rename"] = is_rename
                    record.extra["is_create"] = is_create

                    # Check for rename old/new name pattern
                    if "rename_old" in reasons_lower:
                        record.extra["rename_type"] = "old_name"
                    elif "rename_new" in reasons_lower:
                        record.extra["rename_type"] = "new_name"

                    record.confidence = 0.8
                    yield record
                except (ValueError, KeyError):
                    continue
