"""
LNK (Windows Shortcut) file source for Phantom Limb.
LNK files retain references to target files even after the target is deleted.
Extracts target path, timestamps, volume serial, and file size from .lnk files.
"""

import csv
import os
import struct
from datetime import datetime, timedelta
from typing import Generator, List, Optional

from phantom.models import EvidenceRecord, EvidenceSource
from phantom.sources.base import BaseSource

# LNK file magic
LNK_MAGIC = b"\x4c\x00\x00\x00"
LNK_CLSID = b"\x01\x14\x02\x00\x00\x00\x00\x00\xc0\x00\x00\x00\x00\x00\x00\x46"

EPOCH_DIFF = 116444736000000000


def filetime_to_datetime(ft: int) -> Optional[datetime]:
    if ft <= 0 or ft < EPOCH_DIFF:
        return None
    try:
        us = (ft - EPOCH_DIFF) // 10
        return datetime(1970, 1, 1) + timedelta(microseconds=us)
    except (ValueError, OverflowError, OSError):
        return None


class LnkSource(BaseSource):
    """Extracts deleted file references from Windows LNK shortcut files."""

    @property
    def name(self) -> str:
        return "LNK File Source"

    def parse(self, path: str) -> List[EvidenceRecord]:
        path = os.path.abspath(path)
        if not os.path.exists(path):
            self.add_error(f"Path not found: {path}")
            return []

        records = []

        if os.path.isdir(path):
            # Parse directory of LNK files or LECmd CSV
            for fname in os.listdir(path):
                fpath = os.path.join(path, fname)
                if fname.lower().endswith(".csv"):
                    try:
                        csv_records = list(self._parse_lecmd_csv(fpath))
                        records.extend(csv_records)
                    except Exception as e:
                        self.add_error(f"Failed to parse CSV {fname}: {e}")
                elif fname.lower().endswith(".lnk"):
                    try:
                        rec = self._parse_lnk_binary(fpath)
                        if rec:
                            records.append(rec)
                    except Exception as e:
                        self.add_error(f"Failed to parse LNK {fname}: {e}")
        elif path.lower().endswith(".csv"):
            records = list(self._parse_lecmd_csv(path))
        elif path.lower().endswith(".lnk"):
            rec = self._parse_lnk_binary(path)
            if rec:
                records.append(rec)

        self._records.extend(records)
        self.log(f"Extracted {len(records)} LNK file references")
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

    def _parse_lecmd_csv(self, path: str) -> Generator[EvidenceRecord, None, None]:
        """Parse LECmd CSV output."""
        with open(path, "r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            for row in reader:
                try:
                    record = EvidenceRecord(source=EvidenceSource.LNK_FILE)
                    record.source_file = path

                    # Target path
                    target = row.get("TargetPath", row.get("LocalPath",
                             row.get("target_path", "")))
                    record.original_path = target
                    record.filename = os.path.basename(target) if target else ""
                    record.parent_path = os.path.dirname(target) if target else ""

                    # Target timestamps
                    record.created = self._parse_timestamp(
                        row.get("TargetCreated", row.get("TargetCreationDate", "")))
                    record.modified = self._parse_timestamp(
                        row.get("TargetModified", row.get("TargetLastWriteDate", "")))
                    record.accessed = self._parse_timestamp(
                        row.get("TargetAccessed", row.get("TargetLastAccessDate", "")))

                    # File size
                    size_str = row.get("FileSize", row.get("TargetFileSize", "0"))
                    record.file_size = int(size_str) if size_str and size_str.isdigit() else 0

                    # LNK source info
                    record.extra["lnk_source"] = row.get("SourceFile", row.get("SourcePath", ""))
                    record.extra["lnk_created"] = self._parse_timestamp(
                        row.get("SourceCreated", row.get("CreationDate", "")))
                    record.extra["volume_serial"] = row.get("VolumeSerialNumber",
                                                   row.get("VolumeSN", ""))
                    record.extra["volume_label"] = row.get("VolumeLabel", "")
                    record.extra["machine_id"] = row.get("MachineId",
                                                 row.get("NetBIOSName", ""))
                    record.extra["arguments"] = row.get("Arguments", "")
                    record.extra["working_dir"] = row.get("WorkingDirectory", "")

                    record.confidence = 0.7  # LNK references may be stale

                    if record.original_path:
                        yield record
                except (ValueError, KeyError):
                    continue

    def _parse_lnk_binary(self, path: str) -> Optional[EvidenceRecord]:
        """Parse a binary .lnk file."""
        try:
            with open(path, "rb") as f:
                data = f.read()
        except (IOError, OSError):
            return None

        if len(data) < 76:
            return None

        # Verify LNK header
        if data[:4] != LNK_MAGIC:
            return None
        if data[4:20] != LNK_CLSID:
            return None

        record = EvidenceRecord(source=EvidenceSource.LNK_FILE)
        record.source_file = path

        # Link flags at offset 20
        flags = struct.unpack_from("<I", data, 20)[0]
        has_link_target_id = bool(flags & 0x01)
        has_link_info = bool(flags & 0x02)
        has_name = bool(flags & 0x04)

        # File attributes at offset 24
        file_attrs = struct.unpack_from("<I", data, 24)[0]

        # Target timestamps
        record.created = filetime_to_datetime(struct.unpack_from("<Q", data, 28)[0])
        record.accessed = filetime_to_datetime(struct.unpack_from("<Q", data, 36)[0])
        record.modified = filetime_to_datetime(struct.unpack_from("<Q", data, 44)[0])

        # File size at offset 52
        record.file_size = struct.unpack_from("<I", data, 52)[0]

        # Parse LinkInfo section for local path
        offset = 76

        # Skip LinkTargetIDList if present
        if has_link_target_id:
            if offset + 2 > len(data):
                return record
            id_list_size = struct.unpack_from("<H", data, offset)[0]
            offset += 2 + id_list_size

        # Parse LinkInfo for local path
        if has_link_info:
            if offset + 4 > len(data):
                return record
            link_info_size = struct.unpack_from("<I", data, offset)[0]

            if offset + 28 <= len(data) and link_info_size >= 28:
                link_info_flags = struct.unpack_from("<I", data, offset + 8)[0]

                if link_info_flags & 0x01:  # VolumeIDAndLocalBasePath
                    local_base_offset = struct.unpack_from("<I", data, offset + 16)[0]
                    local_path_start = offset + local_base_offset

                    if local_path_start < len(data):
                        # Read null-terminated string
                        end = data.find(b"\x00", local_path_start)
                        if end > local_path_start:
                            try:
                                local_path = data[local_path_start:end].decode("ascii", errors="replace")
                                record.original_path = local_path
                                record.filename = os.path.basename(local_path)
                                record.parent_path = os.path.dirname(local_path)
                            except Exception:
                                pass

                    # Volume serial number
                    vol_id_offset = struct.unpack_from("<I", data, offset + 12)[0]
                    vol_start = offset + vol_id_offset
                    if vol_start + 16 <= len(data):
                        vol_serial = struct.unpack_from("<I", data, vol_start + 8)[0]
                        record.extra["volume_serial"] = f"{vol_serial:08X}"

        record.extra["lnk_source"] = path
        record.confidence = 0.7

        if record.original_path or record.created:
            return record
        return None
