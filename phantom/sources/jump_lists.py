"""
Jump List source for Phantom Limb.
Jump Lists (AutomaticDestinations/CustomDestinations) retain references to
recently/frequently accessed files, persisting after file deletion.
"""

import csv
import os
from datetime import datetime
from typing import Generator, List, Optional

from phantom.models import EvidenceRecord, EvidenceSource
from phantom.sources.base import BaseSource


class JumpListSource(BaseSource):
    """Extracts deleted file references from Windows Jump List exports."""

    @property
    def name(self) -> str:
        return "Jump List Source"

    def parse(self, path: str) -> List[EvidenceRecord]:
        path = os.path.abspath(path)
        if not os.path.exists(path):
            self.add_error(f"Path not found: {path}")
            return []

        records = []
        if os.path.isdir(path):
            for fname in os.listdir(path):
                if fname.lower().endswith(".csv"):
                    fpath = os.path.join(path, fname)
                    try:
                        csv_records = list(self._parse_csv(fpath))
                        records.extend(csv_records)
                    except Exception as e:
                        self.add_error(f"Failed to parse {fname}: {e}")
        else:
            try:
                records = list(self._parse_csv(path))
            except Exception as e:
                self.add_error(f"Failed to parse Jump Lists: {e}")

        self._records.extend(records)
        self.log(f"Extracted {len(records)} Jump List references")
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
        """Parse JLECmd CSV output (Eric Zimmerman's Jump List parser)."""
        with open(path, "r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            for row in reader:
                try:
                    record = EvidenceRecord(source=EvidenceSource.JUMP_LIST)
                    record.source_file = path

                    # Target path from embedded LNK
                    target = row.get("Path", row.get("TargetPath",
                             row.get("LocalPath", "")))
                    record.original_path = target
                    record.filename = os.path.basename(target) if target else ""
                    record.parent_path = os.path.dirname(target) if target else ""

                    # Target timestamps
                    record.created = self._parse_timestamp(
                        row.get("TargetCreated", row.get("CreationTime", "")))
                    record.modified = self._parse_timestamp(
                        row.get("TargetModified", row.get("LastModified", "")))
                    record.accessed = self._parse_timestamp(
                        row.get("TargetAccessed", row.get("LastAccessed", "")))

                    # File size
                    size_str = row.get("FileSize", row.get("TargetFileSize", "0"))
                    record.file_size = int(size_str) if size_str and size_str.isdigit() else 0

                    # Jump List metadata
                    record.extra["app_id"] = row.get("AppId", row.get("ApplicationId", ""))
                    record.extra["app_name"] = row.get("AppIdDescription",
                                               row.get("ApplicationName", ""))
                    record.extra["entry_number"] = row.get("EntryNumber", "")
                    record.extra["interaction_count"] = row.get("InteractionCount", "")
                    record.extra["source_file"] = row.get("SourceFile", "")
                    record.extra["machine_id"] = row.get("MachineId",
                                                 row.get("MachineName", ""))
                    record.extra["volume_serial"] = row.get("VolumeSerialNumber", "")
                    record.extra["arguments"] = row.get("Arguments", "")

                    record.confidence = 0.65  # Jump Lists are indirect references

                    if record.original_path:
                        yield record
                except (ValueError, KeyError):
                    continue
