"""Setup script for Phantom Limb - Deleted Evidence Reconstructor."""

from setuptools import setup, find_packages

setup(
    name="phantom-limb",
    version="1.0.0",
    description="Deleted Evidence Reconstructor - Cross-correlates orphaned metadata to reconstruct ghost file trees",
    packages=find_packages(),
    python_requires=">=3.9",
    install_requires=[],
    entry_points={
        "console_scripts": [
            "phantom=phantom.cli:main",
        ],
    },
)
