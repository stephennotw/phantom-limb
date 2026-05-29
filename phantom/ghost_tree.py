"""
Ghost Tree Builder for Phantom Limb.
Cross-correlates evidence records from all sources to build a unified
directory tree of deleted files, with provenance tracking and deduplication.
"""

import hashlib
import os
from collections import defaultdict
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Set, Tuple

from phantom.models import (
    DeletionEvent,
    DeletionMethod,
    EvidenceRecord,
    EvidenceSource,
    GapFinding,
    GhostNode,
    NodeType,
)


# Timestamp tolerance for matching records from different sources
TIMESTAMP_TOLERANCE = timedelta(seconds=30)

# Minimum corroboration to include a ghost node (0.0-1.0)
MIN_CORROBORATION = 0.0  # Include everything by default


class GhostTreeBuilder:
    """
    Builds a ghost directory tree from cross-correlated evidence records.
    Deduplicates entries, resolves conflicts, and establishes parent-child relationships.
    """

    def __init__(self, verbose: bool = False):
        self.verbose = verbose
        self._nodes: Dict[str, GhostNode] = {}  # node_id -> GhostNode
        self._path_index: Dict[str, str] = {}  # normalized_path -> node_id
        self._mft_index: Dict[str, str] = {}  # "entry:seq" -> node_id
        self._filename_index: Dict[str, List[str]] = defaultdict(list)  # filename -> [node_ids]
        self._deletion_events: List[DeletionEvent] = []
        self._gaps: List[GapFinding] = []

    @property
    def nodes(self) -> List[GhostNode]:
        return list(self._nodes.values())

    @property
    def deletion_events(self) -> List[DeletionEvent]:
        return sorted(self._deletion_events, key=lambda e: e.timestamp)

    @property
    def gaps(self) -> List[GapFinding]:
        return self._gaps

    def build(self, records: List[EvidenceRecord]) -> List[GhostNode]:
        """
        Build the ghost tree from all evidence records.
        Returns root-level ghost nodes (with children populated).
        """
        self._log(f"Building ghost tree from {len(records)} evidence records")

        # Phase 1: Create or merge ghost nodes from each record
        for record in records:
            self._process_record(record)

        self._log(f"Phase 1 complete: {len(self._nodes)} ghost nodes created")

        # Phase 2: Establish parent-child relationships
        self._build_hierarchy()
        self._log("Phase 2 complete: hierarchy built")

        # Phase 3: Detect deletion methods
        self._analyze_deletion_methods()
        self._log("Phase 3 complete: deletion methods analyzed")

        # Phase 4: Build deletion timeline
        self._build_deletion_timeline()
        self._log(f"Phase 4 complete: {len(self._deletion_events)} deletion events")

        # Phase 5: Find gaps and inconsistencies
        self._find_gaps()
        self._log(f"Phase 5 complete: {len(self._gaps)} gaps found")

        # Return root-level nodes (those without parents in our tree)
        roots = self._get_root_nodes()
        self._log(f"Ghost tree complete: {len(roots)} root nodes, {len(self._nodes)} total nodes")

        return roots

    def _log(self, msg: str):
        if self.verbose:
            print(f"  [GhostTree] {msg}")

    def _normalize_path(self, path: str) -> str:
        """Normalize a path for consistent comparison."""
        if not path:
            return ""
        # Normalize separators and case
        path = path.replace("/", "\\").strip().rstrip("\\")
        return path.lower()

    def _generate_node_id(self, record: EvidenceRecord) -> str:
        """Generate a deterministic node ID for matching."""
        # Prefer MFT entry+sequence as the canonical ID
        if record.mft_entry > 0:
            return f"mft:{record.mft_entry}:{record.mft_sequence}"

        # Fall back to normalized path
        norm_path = self._normalize_path(record.original_path)
        if norm_path:
            return f"path:{hashlib.md5(norm_path.encode()).hexdigest()[:12]}"

        # Last resort: filename + size
        key = f"{record.filename}:{record.file_size}"
        return f"file:{hashlib.md5(key.encode()).hexdigest()[:12]}"

    def _find_matching_node(self, record: EvidenceRecord) -> Optional[str]:
        """Find an existing ghost node that matches this record."""
        # Match by MFT entry + sequence
        if record.mft_entry > 0:
            mft_key = f"{record.mft_entry}:{record.mft_sequence}"
            if mft_key in self._mft_index:
                return self._mft_index[mft_key]

        # Match by normalized path
        norm_path = self._normalize_path(record.original_path)
        if norm_path and norm_path in self._path_index:
            return self._path_index[norm_path]

        # Match by filename + approximate timestamps
        if record.filename:
            candidates = self._filename_index.get(record.filename.lower(), [])
            for candidate_id in candidates:
                candidate = self._nodes[candidate_id]
                if self._records_match(record, candidate):
                    return candidate_id

        return None

    def _records_match(self, record: EvidenceRecord, node: GhostNode) -> bool:
        """Check if a record likely refers to the same file as an existing node."""
        # Same filename required
        if record.filename.lower() != node.filename.lower():
            return False

        # If both have sizes and they match
        if record.file_size > 0 and node.file_size > 0:
            if record.file_size != node.file_size:
                return False

        # If both have SHA1 and they match
        if record.sha1 and node.sha1:
            return record.sha1.lower() == node.sha1.lower()

        # If both have timestamps, check proximity
        rec_ts = record.created or record.modified
        node_ts = node.created or node.modified
        if rec_ts and node_ts:
            if abs(rec_ts - node_ts) < TIMESTAMP_TOLERANCE:
                return True

        # If parent paths match
        if record.parent_path and node.parent_path:
            if self._normalize_path(record.parent_path) == self._normalize_path(node.parent_path):
                return True

        return False

    def _process_record(self, record: EvidenceRecord):
        """Process a single evidence record — create or merge into ghost node."""
        # Find existing matching node
        existing_id = self._find_matching_node(record)

        if existing_id:
            # Merge into existing node
            node = self._nodes[existing_id]
            node.add_evidence(record)
            # Update indexes
            self._update_indexes(node)
        else:
            # Create new ghost node
            node_id = self._generate_node_id(record)

            # Ensure unique ID
            if node_id in self._nodes:
                suffix = 1
                while f"{node_id}_{suffix}" in self._nodes:
                    suffix += 1
                node_id = f"{node_id}_{suffix}"

            node_type = record.extra.get("node_type", NodeType.FILE)
            if isinstance(node_type, str):
                node_type = NodeType(node_type) if node_type in [t.value for t in NodeType] else NodeType.FILE

            node = GhostNode(
                node_id=node_id,
                node_type=node_type,
                filename=record.filename,
                original_path=record.original_path,
                parent_path=record.parent_path,
            )
            node.add_evidence(record)
            self._nodes[node_id] = node
            self._update_indexes(node)

    def _update_indexes(self, node: GhostNode):
        """Update lookup indexes for a ghost node."""
        # Path index
        norm_path = self._normalize_path(node.original_path)
        if norm_path:
            self._path_index[norm_path] = node.node_id

        # MFT index
        if node.mft_entry > 0:
            mft_key = f"{node.mft_entry}:{node.mft_sequence}"
            self._mft_index[mft_key] = node.node_id

        # Filename index
        if node.filename:
            fn_lower = node.filename.lower()
            if node.node_id not in self._filename_index[fn_lower]:
                self._filename_index[fn_lower].append(node.node_id)

    def _build_hierarchy(self):
        """Establish parent-child relationships between ghost nodes."""
        # Build a path -> node_id map for directories
        dir_index: Dict[str, str] = {}
        for node_id, node in self._nodes.items():
            if node.node_type == NodeType.DIRECTORY:
                norm_path = self._normalize_path(node.original_path)
                if norm_path:
                    dir_index[norm_path] = node_id

        # Assign parents
        for node_id, node in self._nodes.items():
            if not node.parent_path:
                continue

            norm_parent = self._normalize_path(node.parent_path)
            if norm_parent in dir_index:
                parent_id = dir_index[norm_parent]
                if parent_id != node_id:  # Don't parent to self
                    node.parent_id = parent_id
                    parent_node = self._nodes[parent_id]
                    # Avoid duplicate children
                    if not any(c.node_id == node_id for c in parent_node.children):
                        parent_node.children.append(node)

    def _analyze_deletion_methods(self):
        """Determine how each file was deleted based on evidence patterns."""
        for node in self._nodes.values():
            sources = node.source_types

            # Recycle Bin evidence = normal delete
            if EvidenceSource.RECYCLE_BIN in sources:
                node.deletion_method = DeletionMethod.NORMAL_DELETE
                node.deletion_evidence = "File found in Recycle Bin ($I file)"
                continue

            # Check USN Journal for deletion patterns
            usn_records = [r for r in node.evidence_records if r.source == EvidenceSource.USN_JOURNAL]
            has_rename = any(r.extra.get("is_rename") for r in usn_records)
            has_delete = any(r.extra.get("is_delete") for r in usn_records)

            if has_rename and has_delete:
                # Renamed then deleted = could be anti-forensic
                rename_records = [r for r in usn_records if r.extra.get("rename_type") == "new_name"]
                if any("$recycle" in (r.filename or "").lower() for r in rename_records):
                    node.deletion_method = DeletionMethod.NORMAL_DELETE
                    node.deletion_evidence = "USN shows rename to Recycle Bin then deletion"
                else:
                    node.deletion_method = DeletionMethod.RENAME_DELETE
                    node.deletion_evidence = "USN shows rename followed by deletion (possible anti-forensic)"
            elif has_delete and not has_rename:
                # Direct delete without Recycle Bin rename = Shift+Delete or programmatic
                if EvidenceSource.RECYCLE_BIN not in sources:
                    node.deletion_method = DeletionMethod.SHIFT_DELETE
                    node.deletion_evidence = "File deleted without Recycle Bin involvement (Shift+Delete or API)"

            # If MFT shows the entry is deleted but no USN or Recycle evidence
            if node.deletion_method == DeletionMethod.UNKNOWN:
                mft_records = [r for r in node.evidence_records if r.source == EvidenceSource.MFT]
                if mft_records:
                    node.deletion_method = DeletionMethod.UNKNOWN
                    node.deletion_evidence = "MFT entry marked as not-in-use; deletion method undetermined"

    def _build_deletion_timeline(self):
        """Build a chronological timeline of all deletion events."""
        for node in self._nodes.values():
            if not node.deleted:
                continue

            event = DeletionEvent(
                timestamp=node.deleted,
                path=node.original_path or node.filename,
                filename=node.filename,
                method=node.deletion_method,
                ghost_node_id=node.node_id,
            )

            # Determine primary evidence source for this deletion
            delete_records = [
                r for r in node.evidence_records
                if r.deleted
            ]
            if delete_records:
                event.source = delete_records[0].source

            self._deletion_events.append(event)

        # Detect batch deletions (many files deleted within short window)
        self._detect_batch_deletions()

    def _detect_batch_deletions(self):
        """Identify groups of files deleted together (batch deletion)."""
        if len(self._deletion_events) < 5:
            return

        events = sorted(self._deletion_events, key=lambda e: e.timestamp)
        window = timedelta(minutes=2)
        batch_id = 0

        i = 0
        while i < len(events):
            window_end = events[i].timestamp + window
            j = i
            while j < len(events) and events[j].timestamp <= window_end:
                j += 1

            batch_size = j - i
            if batch_size >= 5:
                batch_id += 1
                batch_label = f"batch_{batch_id}"
                for k in range(i, j):
                    events[k].batch_id = batch_label

                    # Update the ghost node's deletion method
                    node = self._nodes.get(events[k].ghost_node_id)
                    if node and node.deletion_method in (DeletionMethod.UNKNOWN, DeletionMethod.SHIFT_DELETE):
                        node.deletion_method = DeletionMethod.BULK_DELETE
                        node.deletion_evidence = (
                            f"Part of batch deletion ({batch_size} files in {window.total_seconds():.0f}s)"
                        )
                i = j
            else:
                i += 1

    def _find_gaps(self):
        """Identify reconstruction gaps and inconsistencies."""
        # Gap 1: Nodes with only one evidence source (low corroboration)
        single_source = [n for n in self._nodes.values() if len(n.source_types) == 1]
        if single_source:
            count = len(single_source)
            self._gaps.append(GapFinding(
                description=f"{count} ghost nodes have evidence from only one source",
                details=[
                    f"These files could not be cross-referenced across multiple artifacts.",
                    f"Single-source nodes: {count}/{len(self._nodes)} ({count*100//max(len(self._nodes),1)}%)",
                ],
                severity="low",
                suggestion=(
                    "Provide additional artifact sources (MFT, USN, Prefetch, Amcache) "
                    "to improve cross-correlation and confidence."
                ),
            ))

        # Gap 2: Nodes with conflicting timestamps
        conflicting = []
        for node in self._nodes.values():
            if len(node.evidence_records) < 2:
                continue
            created_times = [r.created for r in node.evidence_records if r.created]
            if len(created_times) >= 2:
                spread = max(created_times) - min(created_times)
                if spread > timedelta(hours=1):
                    conflicting.append((node, spread))

        if conflicting:
            self._gaps.append(GapFinding(
                description=f"{len(conflicting)} ghost nodes have conflicting timestamps across sources",
                details=[
                    f"{n.filename}: {spread} spread between sources"
                    for n, spread in conflicting[:10]
                ],
                severity="medium",
                suggestion=(
                    "Conflicting timestamps may indicate timestomping or "
                    "different files with the same name. Review manually."
                ),
            ))

        # Gap 3: Orphaned directories (dirs with no children)
        orphaned_dirs = [
            n for n in self._nodes.values()
            if n.node_type == NodeType.DIRECTORY and not n.children
        ]
        if orphaned_dirs and len(orphaned_dirs) > 5:
            self._gaps.append(GapFinding(
                description=f"{len(orphaned_dirs)} deleted directories have no reconstructed children",
                details=[
                    f"Directory: {n.original_path or n.filename}" for n in orphaned_dirs[:10]
                ],
                severity="medium",
                suggestion=(
                    "The contents of these directories may have been securely wiped "
                    "or not captured by available artifact sources."
                ),
            ))

        # Gap 4: Files with no deletion timestamp
        no_deletion_ts = [
            n for n in self._nodes.values()
            if not n.deleted and n.node_type == NodeType.FILE
        ]
        if no_deletion_ts:
            self._gaps.append(GapFinding(
                description=f"{len(no_deletion_ts)} deleted files have no deletion timestamp",
                details=[
                    f"Without a deletion timestamp, these files cannot be placed "
                    f"accurately in the destruction timeline.",
                ],
                severity="low",
                suggestion=(
                    "USN Journal is the primary source for deletion timestamps. "
                    "If USN data is unavailable, MFT $SI LastRecordChange can approximate."
                ),
            ))

        # Gap 5: Large batch deletions detected
        batch_events = [e for e in self._deletion_events if e.batch_id]
        if batch_events:
            batches: Dict[str, int] = defaultdict(int)
            for e in batch_events:
                batches[e.batch_id] += 1
            largest = max(batches.values())
            self._gaps.append(GapFinding(
                description=f"Detected {len(batches)} batch deletion event(s) (largest: {largest} files)",
                details=[
                    f"Batch {bid}: {count} files deleted together"
                    for bid, count in sorted(batches.items(), key=lambda x: -x[1])[:5]
                ],
                severity="high",
                suggestion=(
                    "Batch deletions may indicate deliberate evidence destruction. "
                    "Correlate with anti-forensic tool execution from Canary analysis."
                ),
            ))

    def _get_root_nodes(self) -> List[GhostNode]:
        """Get top-level nodes (those without parents in the tree)."""
        child_ids = set()
        for node in self._nodes.values():
            for child in node.children:
                child_ids.add(child.node_id)

        roots = [
            node for node in self._nodes.values()
            if node.node_id not in child_ids
        ]

        # Sort: directories first, then by path
        roots.sort(key=lambda n: (
            0 if n.node_type == NodeType.DIRECTORY else 1,
            n.original_path or n.filename,
        ))

        return roots
