"""
Prefetch source for Phantom Limb.
Prefetch files reference DLLs and files loaded by executables.
If those referenced files are deleted, Prefetch preserves evidence they existed.
"""

import csv
import os
from datetime import datetime
from typing import Generator, List, Optional

from phantom.models import EvidenceRecord, EvidenceSource
from phantom.sources.base import BaseSource


class PrefetchSource(BaseSource):
    """Extracts file references from Prefetch data — evidence of deleted executables."""

    @property
    def name(self) -> str:
        return "Prefetch Source"

    def parse(self, path: str) -> List[EvidenceRecord]:
        path = os.path.abspath(path)
        if not os.path.exists(path):
            self.add_error(f"Path not found: {path}")
            return []

        records = []
        try:
            if path.lower().endswith(".csv"):
                records = list(self._parse_pecmd_csv(path))
            elif os.path.isdir(path):
                for fname in os.listdir(path):
                    if fname.lower().endswith(".csv"):
                        fpath = os.path.join(path, fname)
                        try:
                            csv_records = list(self._parse_pecmd_csv(fpath))
                            records.extend(csv_records)
                        except Exception as e:
                            self.add_error(f"Failed to parse {fname}: {e}")
        except Exception as e:
            self.add_error(f"Failed to parse Prefetch: {e}")

        self._records.extend(records)
        self.log(f"Extracted {len(records)} Prefetch execution references")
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

    def _parse_pecmd_csv(self, path: str) -> Generator[EvidenceRecord, None, None]:
        """Parse PECmd CSV output."""
        with open(path, "r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            for row in reader:
                try:
                    record = EvidenceRecord(source=EvidenceSource.PREFETCH)
                    record.source_file = path

                    exe_name = row.get("ExecutableName", row.get("SourceFilename", ""))
                    source_path = row.get("SourcePath", row.get("FullPath", ""))

                    record.filename = exe_name
                    record.original_path = source_path or exe_name

                    # Last run times
                    last_run = self._parse_timestamp(
                        row.get("LastRun", row.get("SourceCreated", "")))
                    record.accessed = last_run

                    # Parse additional run times if available
                    run_times = []
                    for i in range(8):
                        rt = self._parse_timestamp(row.get(f"PreviousRun{i}", ""))
                        if rt:
                            run_times.append(rt)
                    if last_run:
                        run_times.insert(0, last_run)

                    record.extra["run_times"] = run_times
                    record.extra["run_count"] = row.get("RunCount", "0")

                    # Files referenced by this prefetch entry
                    files_loaded = row.get("FilesLoaded", row.get("ReferencedFiles", ""))
                    if files_loaded:
                        record.extra["referenced_files"] = [
                            f.strip() for f in files_loaded.split(",") if f.strip()
                        ]

                    # Directories referenced
                    dirs_loaded = row.get("DirectoriesReferenced", row.get("Directories", ""))
                    if dirs_loaded:
                        record.extra["referenced_dirs"] = [
                            d.strip() for d in dirs_loaded.split(",") if d.strip()
                        ]

                    record.extra["pf_hash"] = row.get("Hash", row.get("PrefetchHash", ""))
                    record.extra["source_file_pf"] = row.get("SourceFile", "")

                    record.confidence = 0.75

                    if record.filename:
                        yield record
                except (ValueError, KeyError):
                    continue
