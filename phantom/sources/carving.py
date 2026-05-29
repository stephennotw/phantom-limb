"""
File Carving results source for Phantom Limb.
Ingests output from file carving tools (Scalpel, PhotoRec, Foremost)
to link recovered content back to ghost nodes.
"""

import csv
import os
from datetime import datetime
from typing import Generator, List, Optional

from phantom.models import EvidenceRecord, EvidenceSource
from phantom.sources.base import BaseSource


# Common file signatures for basic carving identification
FILE_SIGNATURES = {
    b"\x50\x4b\x03\x04": ("ZIP/DOCX/XLSX", ".zip"),
    b"\x25\x50\x44\x46": ("PDF", ".pdf"),
    b"\xff\xd8\xff": ("JPEG", ".jpg"),
    b"\x89\x50\x4e\x47": ("PNG", ".png"),
    b"\x4d\x5a": ("PE Executable", ".exe"),
    b"\x52\x61\x72\x21": ("RAR Archive", ".rar"),
    b"\x37\x7a\xbc\xaf": ("7-Zip Archive", ".7z"),
    b"\xd0\xcf\x11\xe0": ("OLE Document (DOC/XLS/PPT)", ".doc"),
    b"\x7f\x45\x4c\x46": ("ELF Binary", ".elf"),
    b"\x53\x51\x4c\x69": ("SQLite Database", ".sqlite"),
}


class CarvingSource(BaseSource):
    """Ingests file carving results to enrich ghost nodes with recovered content."""

    @property
    def name(self) -> str:
        return "File Carving Source"

    def parse(self, path: str) -> List[EvidenceRecord]:
        path = os.path.abspath(path)
        if not os.path.exists(path):
            self.add_error(f"Path not found: {path}")
            return []

        records = []

        if os.path.isdir(path):
            # Check for known carving tool output structures
            audit_file = os.path.join(path, "audit.txt")
            report_file = os.path.join(path, "report.xml")

            if os.path.exists(audit_file):
                # PhotoRec output
                try:
                    records.extend(self._parse_photorec_dir(path))
                except Exception as e:
                    self.add_error(f"Failed to parse PhotoRec output: {e}")
            elif os.path.exists(report_file):
                # Foremost output
                try:
                    records.extend(self._parse_foremost_dir(path))
                except Exception as e:
                    self.add_error(f"Failed to parse Foremost output: {e}")
            else:
                # Generic directory of carved files
                try:
                    records.extend(self._parse_generic_carved_dir(path))
                except Exception as e:
                    self.add_error(f"Failed to parse carved directory: {e}")
        elif path.lower().endswith(".csv"):
            try:
                records = list(self._parse_csv(path))
            except Exception as e:
                self.add_error(f"Failed to parse carving CSV: {e}")

        self._records.extend(records)
        self.log(f"Processed {len(records)} carved file records")
        return records

    def _parse_csv(self, path: str) -> Generator[EvidenceRecord, None, None]:
        """Parse a generic CSV listing of carved files."""
        with open(path, "r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            for row in reader:
                try:
                    record = EvidenceRecord(source=EvidenceSource.FILE_CARVING)
                    record.source_file = path

                    record.filename = row.get("Filename", row.get("Name",
                                     row.get("FileName", "")))
                    record.original_path = row.get("OriginalPath", row.get("Path", ""))
                    record.file_size = int(row.get("Size", row.get("FileSize", "0")) or "0")

                    record.extra["carved_path"] = row.get("CarvedPath",
                                                  row.get("OutputPath", ""))
                    record.extra["file_type"] = row.get("FileType",
                                                row.get("Type", ""))
                    record.extra["offset"] = row.get("Offset",
                                             row.get("DiskOffset", ""))

                    sha1 = row.get("SHA1", row.get("Sha1", ""))
                    record.sha1 = sha1

                    record.confidence = 0.5  # Carved files have uncertain provenance

                    if record.filename or record.extra.get("carved_path"):
                        yield record
                except (ValueError, KeyError):
                    continue

    def _parse_photorec_dir(self, path: str) -> List[EvidenceRecord]:
        """Parse PhotoRec output directory structure."""
        records = []

        for root, dirs, files in os.walk(path):
            for fname in files:
                if fname.startswith(".") or fname == "audit.txt":
                    continue

                fpath = os.path.join(root, fname)
                try:
                    stat = os.stat(fpath)
                    record = EvidenceRecord(source=EvidenceSource.FILE_CARVING)
                    record.source_file = fpath
                    record.filename = fname
                    record.file_size = stat.st_size

                    # Identify file type from extension or header
                    ext = os.path.splitext(fname)[1].lower()
                    record.extra["carved_path"] = fpath
                    record.extra["file_type"] = ext.lstrip(".")
                    record.extra["carving_tool"] = "PhotoRec"

                    # Try to identify by magic bytes
                    file_type = self._identify_file(fpath)
                    if file_type:
                        record.extra["identified_type"] = file_type

                    record.confidence = 0.5
                    records.append(record)
                except (OSError, IOError):
                    continue

        return records

    def _parse_foremost_dir(self, path: str) -> List[EvidenceRecord]:
        """Parse Foremost output directory structure."""
        records = []

        for root, dirs, files in os.walk(path):
            for fname in files:
                if fname in ("report.xml", "audit.txt"):
                    continue

                fpath = os.path.join(root, fname)
                try:
                    stat = os.stat(fpath)
                    record = EvidenceRecord(source=EvidenceSource.FILE_CARVING)
                    record.source_file = fpath
                    record.filename = fname
                    record.file_size = stat.st_size

                    # Foremost organizes by type in subdirectories
                    type_dir = os.path.basename(root)
                    record.extra["carved_path"] = fpath
                    record.extra["file_type"] = type_dir
                    record.extra["carving_tool"] = "Foremost"

                    record.confidence = 0.5
                    records.append(record)
                except (OSError, IOError):
                    continue

        return records

    def _parse_generic_carved_dir(self, path: str) -> List[EvidenceRecord]:
        """Parse a generic directory of carved files."""
        records = []

        for fname in os.listdir(path):
            fpath = os.path.join(path, fname)
            if not os.path.isfile(fpath):
                continue

            try:
                stat = os.stat(fpath)
                record = EvidenceRecord(source=EvidenceSource.FILE_CARVING)
                record.source_file = fpath
                record.filename = fname
                record.file_size = stat.st_size

                record.extra["carved_path"] = fpath
                ext = os.path.splitext(fname)[1].lower()
                record.extra["file_type"] = ext.lstrip(".")

                file_type = self._identify_file(fpath)
                if file_type:
                    record.extra["identified_type"] = file_type

                record.confidence = 0.4
                records.append(record)
            except (OSError, IOError):
                continue

        return records

    def _identify_file(self, path: str) -> Optional[str]:
        """Identify file type by magic bytes."""
        try:
            with open(path, "rb") as f:
                header = f.read(16)
        except (IOError, OSError):
            return None

        for sig, (name, ext) in FILE_SIGNATURES.items():
            if header.startswith(sig):
                return name
        return None
