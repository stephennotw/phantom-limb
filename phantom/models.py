"""
Core data models for Phantom Limb.
Defines the GhostNode (deleted file/folder), evidence provenance, and deletion analysis types.
"""

from dataclasses import dataclass, field
from enum import Enum
from datetime import datetime
from typing import Any, Dict, List, Optional, Set


class DeletionMethod(Enum):
    NORMAL_DELETE = "Normal Delete (Recycle Bin)"
    SHIFT_DELETE = "Shift+Delete (Bypass Recycle Bin)"
    SECURE_WIPE = "Secure Wipe (Overwritten)"
    ANTIFORENSIC_TOOL = "Anti-Forensic Tool"
    RENAME_DELETE = "Renamed then Deleted"
    BULK_DELETE = "Bulk/Batch Deletion"
    UNKNOWN = "Unknown"


class EvidenceSource(Enum):
    MFT = "MFT ($MFT)"
    USN_JOURNAL = "USN Journal ($UsnJrnl)"
    LNK_FILE = "LNK Shortcut File"
    JUMP_LIST = "Jump List"
    SHELLBAG = "Shellbag"
    RECYCLE_BIN = "Recycle Bin ($I file)"
    PREFETCH = "Prefetch"
    AMCACHE = "Amcache"
    SHIMCACHE = "Shimcache"
    FILE_CARVING = "File Carving Result"


class NodeType(Enum):
    FILE = "file"
    DIRECTORY = "directory"
    UNKNOWN = "unknown"


@dataclass
class EvidenceRecord:
    """A single piece of evidence about a deleted file from one source."""
    source: EvidenceSource
    source_file: str = ""
    original_path: str = ""
    filename: str = ""
    parent_path: str = ""
    created: Optional[datetime] = None
    modified: Optional[datetime] = None
    accessed: Optional[datetime] = None
    deleted: Optional[datetime] = None
    file_size: int = 0
    mft_entry: int = 0
    mft_sequence: int = 0
    sha1: str = ""
    extra: Dict[str, Any] = field(default_factory=dict)
    confidence: float = 1.0  # 0.0-1.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "source": self.source.value,
            "source_file": self.source_file,
            "original_path": self.original_path,
            "filename": self.filename,
            "parent_path": self.parent_path,
            "created": self.created.isoformat() if self.created else None,
            "modified": self.modified.isoformat() if self.modified else None,
            "accessed": self.accessed.isoformat() if self.accessed else None,
            "deleted": self.deleted.isoformat() if self.deleted else None,
            "file_size": self.file_size,
            "mft_entry": self.mft_entry,
            "sha1": self.sha1,
            "confidence": self.confidence,
        }


@dataclass
class GhostNode:
    """
    A node in the ghost file tree — represents a deleted file or directory.
    Aggregates evidence from multiple sources with provenance tracking.
    """
    # Identity
    node_id: str = ""
    node_type: NodeType = NodeType.FILE
    filename: str = ""
    original_path: str = ""
    parent_path: str = ""
    parent_id: str = ""

    # Reconstructed timestamps (best available from all sources)
    created: Optional[datetime] = None
    modified: Optional[datetime] = None
    accessed: Optional[datetime] = None
    deleted: Optional[datetime] = None

    # File info
    file_size: int = 0
    mft_entry: int = 0
    mft_sequence: int = 0
    sha1: str = ""

    # Deletion analysis
    deletion_method: DeletionMethod = DeletionMethod.UNKNOWN
    deletion_evidence: str = ""

    # Provenance — which sources provided evidence
    evidence_records: List[EvidenceRecord] = field(default_factory=list)
    source_types: Set[EvidenceSource] = field(default_factory=set)

    # Carved content link
    carved_file_path: Optional[str] = None
    content_recovered: bool = False

    # Children (for directories)
    children: List["GhostNode"] = field(default_factory=list)

    @property
    def evidence_count(self) -> int:
        return len(self.evidence_records)

    @property
    def corroboration_score(self) -> float:
        """How well-corroborated is this ghost node? More sources = higher score."""
        if not self.evidence_records:
            return 0.0
        unique_sources = len(self.source_types)
        # 1 source = 0.3, 2 = 0.6, 3+ = 0.8+
        base = min(unique_sources * 0.3, 0.9)
        # Bonus for high-confidence individual records
        avg_confidence = sum(r.confidence for r in self.evidence_records) / len(self.evidence_records)
        return min(1.0, base * avg_confidence + 0.1)

    def add_evidence(self, record: EvidenceRecord):
        """Add an evidence record and update node properties."""
        self.evidence_records.append(record)
        self.source_types.add(record.source)

        # Update identity from evidence (prefer more specific info)
        if record.original_path and (not self.original_path or len(record.original_path) > len(self.original_path)):
            self.original_path = record.original_path
        if record.filename and not self.filename:
            self.filename = record.filename
        if record.parent_path and not self.parent_path:
            self.parent_path = record.parent_path

        # Update timestamps (prefer earliest created, latest modified, earliest deleted)
        if record.created and (not self.created or record.created < self.created):
            self.created = record.created
        if record.modified and (not self.modified or record.modified > self.modified):
            self.modified = record.modified
        if record.accessed and (not self.accessed or record.accessed > self.accessed):
            self.accessed = record.accessed
        if record.deleted and (not self.deleted or record.deleted < self.deleted):
            self.deleted = record.deleted

        # Update file info
        if record.file_size > 0 and (self.file_size == 0 or record.source == EvidenceSource.MFT):
            self.file_size = record.file_size
        if record.mft_entry > 0:
            self.mft_entry = record.mft_entry
            self.mft_sequence = record.mft_sequence
        if record.sha1 and not self.sha1:
            self.sha1 = record.sha1

    def to_dict(self) -> Dict[str, Any]:
        return {
            "node_id": self.node_id,
            "node_type": self.node_type.value,
            "filename": self.filename,
            "original_path": self.original_path,
            "parent_path": self.parent_path,
            "created": self.created.isoformat() if self.created else None,
            "modified": self.modified.isoformat() if self.modified else None,
            "accessed": self.accessed.isoformat() if self.accessed else None,
            "deleted": self.deleted.isoformat() if self.deleted else None,
            "file_size": self.file_size,
            "mft_entry": self.mft_entry,
            "sha1": self.sha1,
            "deletion_method": self.deletion_method.value,
            "deletion_evidence": self.deletion_evidence,
            "evidence_count": self.evidence_count,
            "sources": [s.value for s in self.source_types],
            "corroboration_score": round(self.corroboration_score, 2),
            "content_recovered": self.content_recovered,
            "children": [c.to_dict() for c in self.children],
            "evidence": [e.to_dict() for e in self.evidence_records],
        }


@dataclass
class DeletionEvent:
    """A deletion event in the destruction timeline."""
    timestamp: datetime
    path: str
    filename: str
    method: DeletionMethod
    ghost_node_id: str = ""
    source: EvidenceSource = EvidenceSource.MFT
    batch_id: Optional[str] = None  # Groups batch deletions

    def to_dict(self) -> Dict[str, Any]:
        return {
            "timestamp": self.timestamp.isoformat(),
            "path": self.path,
            "filename": self.filename,
            "method": self.method.value,
            "source": self.source.value,
            "batch_id": self.batch_id,
        }


@dataclass
class GapFinding:
    """A gap in the reconstruction — evidence that doesn't correlate."""
    description: str
    details: List[str] = field(default_factory=list)
    severity: str = "medium"  # low, medium, high
    suggestion: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "description": self.description,
            "details": self.details,
            "severity": self.severity,
            "suggestion": self.suggestion,
        }


@dataclass
class ReconstructionResult:
    """Full result of a Phantom Limb reconstruction."""
    ghost_nodes: List[GhostNode] = field(default_factory=list)
    deletion_timeline: List[DeletionEvent] = field(default_factory=list)
    gaps: List[GapFinding] = field(default_factory=list)
    sources_loaded: List[str] = field(default_factory=list)
    sources_skipped: List[str] = field(default_factory=list)
    scan_start: Optional[datetime] = None
    scan_end: Optional[datetime] = None
    total_deleted_files: int = 0
    total_deleted_dirs: int = 0
    total_recovered_content: int = 0
    total_evidence_records: int = 0

    @property
    def summary(self) -> Dict[str, Any]:
        return {
            "total_ghost_nodes": len(self.ghost_nodes),
            "total_deleted_files": self.total_deleted_files,
            "total_deleted_dirs": self.total_deleted_dirs,
            "total_recovered_content": self.total_recovered_content,
            "total_evidence_records": self.total_evidence_records,
            "deletion_events": len(self.deletion_timeline),
            "gaps_found": len(self.gaps),
            "sources_loaded": len(self.sources_loaded),
        }

    def to_dict(self) -> Dict[str, Any]:
        return {
            "summary": self.summary,
            "ghost_nodes": [n.to_dict() for n in self.ghost_nodes],
            "deletion_timeline": [e.to_dict() for e in self.deletion_timeline],
            "gaps": [g.to_dict() for g in self.gaps],
            "sources_loaded": self.sources_loaded,
            "sources_skipped": self.sources_skipped,
            "scan_start": self.scan_start.isoformat() if self.scan_start else None,
            "scan_end": self.scan_end.isoformat() if self.scan_end else None,
        }
