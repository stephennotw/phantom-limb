"""
Recycle Bin source for Phantom Limb.
Parses $I files from the Recycle Bin to recover original paths and deletion timestamps.
$I files (Vista+) contain: file size, deletion timestamp, and original path.
"""

import csv
import os
import struct
from datetime import datetime, timedelta
from typing import Generator, List, Optional

from phantom.models import EvidenceRecord, EvidenceSource, DeletionMethod
from phantom.sources.base import BaseSource

EPOCH_DIFF = 116444736000000000


def filetime_to_datetime(ft: int) -> Optional[datetime]:
    if ft <= 0 or ft < EPOCH_DIFF:
        return None
    try:
        us = (ft - EPOCH_DIFF) // 10
        return datetime(1970, 1, 1) + timedelta(microseconds=us)
    except (ValueError, OverflowError, OSError):
        return None


class RecycleBinSource(BaseSource):
    """Extracts deleted file info from Recycle Bin $I files or RBCmd CSV exports."""

    @property
    def name(self) -> str:
        return "Recycle Bin Source"

    def parse(self, path: str) -> List[EvidenceRecord]:
        path = os.path.abspath(path)
        if not os.path.exists(path):
            self.add_error(f"Path not found: {path}")
            return []

        records = []

        if os.path.isdir(path):
            # Could be a $Recycle.Bin directory or directory of CSV exports
            for root, dirs, files in os.walk(path):
                for fname in files:
                    fpath = os.path.join(root, fname)
                    if fname.lower().endswith(".csv"):
                        try:
                            csv_records = list(self._parse_rbcmd_csv(fpath))
                            records.extend(csv_records)
                        except Exception as e:
                            self.add_error(f"Failed to parse CSV {fname}: {e}")
                    elif fname.startswith("$I"):
                        try:
                            rec = self._parse_i_file(fpath)
                            if rec:
                                records.append(rec)
                        except Exception as e:
                            self.add_error(f"Failed to parse {fname}: {e}")
        elif path.lower().endswith(".csv"):
            try:
                records = list(self._parse_rbcmd_csv(path))
            except Exception as e:
                self.add_error(f"Failed to parse CSV: {e}")
        elif os.path.basename(path).startswith("$I"):
            rec = self._parse_i_file(path)
            if rec:
                records.append(rec)

        self._records.extend(records)
        self.log(f"Extracted {len(records)} Recycle Bin entries")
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

    def _parse_rbcmd_csv(self, path: str) -> Generator[EvidenceRecord, None, None]:
        """Parse RBCmd CSV output (Eric Zimmerman's Recycle Bin parser)."""
        with open(path, "r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            for row in reader:
                try:
                    record = EvidenceRecord(source=EvidenceSource.RECYCLE_BIN)
                    record.source_file = path

                    original_path = row.get("OriginalPath", row.get("FileName",
                                    row.get("original_path", "")))
                    record.original_path = original_path
                    record.filename = os.path.basename(original_path) if original_path else ""
                    record.parent_path = os.path.dirname(original_path) if original_path else ""

                    record.deleted = self._parse_timestamp(
                        row.get("DeletedOn", row.get("DeletionDate",
                        row.get("DeletedDate", ""))))

                    size_str = row.get("FileSize", row.get("Size", "0"))
                    record.file_size = int(size_str) if size_str and size_str.isdigit() else 0

                    record.extra["recycle_bin_path"] = row.get("SourceName",
                                                      row.get("RecycleBinPath", ""))
                    record.extra["user_sid"] = row.get("UserSid",
                                               row.get("SID", ""))
                    record.extra["deletion_method"] = DeletionMethod.NORMAL_DELETE
                    record.extra["i_file"] = row.get("SourceFile",
                                             row.get("IFile", ""))

                    record.confidence = 0.95  # Recycle Bin is very reliable

                    if record.original_path:
                        yield record
                except (ValueError, KeyError):
                    continue

    def _parse_i_file(self, path: str) -> Optional[EvidenceRecord]:
        """Parse a raw $I file from the Recycle Bin."""
        try:
            with open(path, "rb") as f:
                data = f.read()
        except (IOError, OSError):
            return None

        if len(data) < 28:
            return None

        record = EvidenceRecord(source=EvidenceSource.RECYCLE_BIN)
        record.source_file = path

        # $I file format (Vista+):
        # Offset 0: Header version (8 bytes) — 1 for Vista/7, 2 for Win10+
        # Offset 8: File size (8 bytes)
        # Offset 16: Deletion timestamp (8 bytes FILETIME)
        # Offset 24: Original path (variable, Unicode)
        try:
            version = struct.unpack_from("<Q", data, 0)[0]
            record.file_size = struct.unpack_from("<Q", data, 8)[0]
            deletion_ft = struct.unpack_from("<Q", data, 16)[0]
            record.deleted = filetime_to_datetime(deletion_ft)

            if version == 1:
                # Vista/7: Path is 520 bytes (260 chars) starting at offset 24
                if len(data) >= 24 + 520:
                    path_bytes = data[24:24 + 520]
                    original_path = path_bytes.decode("utf-16-le", errors="replace").rstrip("\x00")
                    record.original_path = original_path
            elif version == 2:
                # Win10+: Path length at offset 24 (4 bytes), then path
                if len(data) >= 28:
                    path_len = struct.unpack_from("<I", data, 24)[0]
                    path_start = 28
                    path_end = path_start + path_len * 2
                    if path_end <= len(data):
                        path_bytes = data[path_start:path_end]
                        original_path = path_bytes.decode("utf-16-le", errors="replace").rstrip("\x00")
                        record.original_path = original_path
            else:
                return None

        except (struct.error, UnicodeDecodeError):
            return None

        record.filename = os.path.basename(record.original_path) if record.original_path else ""
        record.parent_path = os.path.dirname(record.original_path) if record.original_path else ""
        record.extra["deletion_method"] = DeletionMethod.NORMAL_DELETE
        record.extra["i_file"] = path
        record.confidence = 0.95

        # Try to find corresponding $R file (actual deleted content)
        r_file = path.replace("$I", "$R", 1)
        if os.path.exists(r_file):
            record.extra["r_file"] = r_file
            record.extra["content_available"] = True

        if record.original_path:
            return record
        return None
