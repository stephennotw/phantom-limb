"""
Shellbag source for Phantom Limb.
Shellbags record folder navigation history and persist after folder deletion.
"""

import csv
import os
from datetime import datetime
from typing import Generator, List, Optional

from phantom.models import EvidenceRecord, EvidenceSource, NodeType
from phantom.sources.base import BaseSource


class ShellbagSource(BaseSource):
    """Extracts deleted directory references from Shellbag exports."""

    @property
    def name(self) -> str:
        return "Shellbag Source"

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
            self.add_error(f"Failed to parse shellbags: {e}")

        self.log(f"Extracted {len(records)} shellbag directory references")
        return records

    def _parse_timestamp(self, ts_str: str) -> Optional[datetime]:
        if not ts_str or ts_str.strip() == "":
            return None
        ts_str = ts_str.strip()
        for fmt in ["%Y-%m-%dT%H:%M:%S.%f", "%Y-%m-%d %H:%M:%S.%f",
                     "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S",
                     "%m/%d/%Y %H:%M:%S", "%m/%d/%Y %I:%M:%S %p"]:
            try:
                return datetime.strptime(ts_str[:26].rstrip("Z"), fmt)
            except ValueError:
                continue
        return None

    def _parse_csv(self, path: str) -> Generator[EvidenceRecord, None, None]:
        """Parse SBECmd CSV output."""
        with open(path, "r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            for row in reader:
                try:
                    record = EvidenceRecord(source=EvidenceSource.SHELLBAG)
                    record.source_file = path

                    abs_path = row.get("AbsolutePath", row.get("Path",
                               row.get("Value", "")))
                    record.original_path = abs_path
                    record.filename = os.path.basename(abs_path.rstrip("\\")) if abs_path else ""
                    record.parent_path = os.path.dirname(abs_path.rstrip("\\")) if abs_path else ""

                    record.modified = self._parse_timestamp(
                        row.get("LastWriteTime", row.get("LastWrite", "")))
                    record.extra["first_explored"] = self._parse_timestamp(
                        row.get("FirstExplored", ""))
                    record.extra["last_explored"] = self._parse_timestamp(
                        row.get("LastExplored", ""))

                    mft_str = row.get("MFTEntry", "0")
                    record.mft_entry = int(mft_str) if mft_str and mft_str.isdigit() else 0
                    seq_str = row.get("MFTSequenceNumber", "0")
                    record.mft_sequence = int(seq_str) if seq_str and seq_str.isdigit() else 0

                    record.extra["node_type"] = NodeType.DIRECTORY
                    record.extra["registry_key"] = row.get("RegistryKey", "")
                    record.extra["slot"] = row.get("SlotNumber", "")

                    record.confidence = 0.6

                    if record.original_path:
                        yield record
                except (ValueError, KeyError):
                    continue
