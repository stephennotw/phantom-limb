"""
Base class for all Phantom Limb evidence sources.
"""

from abc import ABC, abstractmethod
from typing import List

from phantom.models import EvidenceRecord


class BaseSource(ABC):
    """Abstract base for evidence source parsers."""

    def __init__(self, verbose: bool = False):
        self.verbose = verbose
        self._records: List[EvidenceRecord] = []
        self._errors: List[str] = []

    @property
    @abstractmethod
    def name(self) -> str:
        pass

    @property
    def records(self) -> List[EvidenceRecord]:
        return self._records

    @property
    def errors(self) -> List[str]:
        return self._errors

    @abstractmethod
    def parse(self, path: str) -> List[EvidenceRecord]:
        """Parse the source and return evidence records for deleted files."""
        pass

    def log(self, msg: str):
        if self.verbose:
            print(f"  [{self.name}] {msg}")

    def add_error(self, msg: str):
        self._errors.append(msg)
