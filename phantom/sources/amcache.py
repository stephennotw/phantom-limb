"""
Amcache source for Phantom Limb.
Amcache tracks program installation and execution, preserving SHA1 hashes
and file paths even after the executable is deleted.
"""

import csv
import os
from datetime import datetime
from typing import Generator, List, Optional

from phantom.models import EvidenceRecord, EvidenceSource
from phantom.sources.base import BaseSource


class AmcacheSource(BaseSource):
    """Extracts deleted executable references from Amcache exports."""

    @property
    def name(self) -> str:
        return "Amcache Source"

    def parse(self, path: str) -> List[EvidenceRecord]:
        path = os.path.abspath(path)
        if not os.path.exists(path):
            self.add_error(f"Path not found: {path}")
            return []

        records = []
        try:
            if path.lower().endswith(".csv"):
                records = list(self._parse_csv(path))
            elif os.path.isdir(path):
                for fname in os.listdir(path):
                    if fname.lower().endswith(".csv"):
                        fpath = os.path.join(path, fname)
                        try:
                            csv_records = list(self._parse_csv(fpath))
                            records.extend(csv_records)
                        except Exception as e:
                            self.add_error(f"Failed to parse {fname}: {e}")
        except Exception as e:
            self.add_error(f"Failed to parse Amcache: {e}")

        self._records.extend(records)
        self.log(f"Extracted {len(records)} Amcache execution references")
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
        """Parse AmcacheParser CSV output."""
        with open(path, "r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            for row in reader:
                try:
                    record = EvidenceRecord(source=EvidenceSource.AMCACHE)
                    record.source_file = path

                    full_path = row.get("FullPath", row.get("Path",
                                row.get("FilePath", "")))
                    filename = row.get("FileName", row.get("Name", ""))

                    if not filename and full_path:
                        filename = os.path.basename(full_path)

                    record.filename = filename
                    record.original_path = full_path or filename
                    record.parent_path = os.path.dirname(full_path) if full_path else ""

                    record.created = self._parse_timestamp(
                        row.get("FileKeyLastWriteTimestamp",
                        row.get("Created", "")))
                    record.modified = self._parse_timestamp(
                        row.get("LinkDate", row.get("LastModified",
                        row.get("CompileTime", ""))))

                    size_str = row.get("Size", row.get("FileSize", "0"))
                    record.file_size = int(size_str) if size_str and size_str.isdigit() else 0

                    sha1 = row.get("SHA1", row.get("Sha1", ""))
                    if sha1 and sha1.startswith("0000"):
                        sha1 = sha1[4:]  # Strip leading zeros from Amcache SHA1
                    record.sha1 = sha1

                    record.extra["publisher"] = row.get("Publisher",
                                                row.get("CompanyName", ""))
                    record.extra["product_name"] = row.get("ProductName", "")
                    record.extra["version"] = row.get("FileVersion",
                                              row.get("BinaryVersion", ""))
                    record.extra["pe_header_hash"] = row.get("PeHeaderHash", "")
                    record.extra["program_id"] = row.get("ProgramId", "")
                    record.extra["is_pe"] = row.get("IsPeFile", "").lower() == "true"
                    record.extra["binary_type"] = row.get("BinaryType", "")

                    record.confidence = 0.8

                    if record.filename:
                        yield record
                except (ValueError, KeyError):
                    continue
