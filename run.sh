#!/bin/bash
# Phantom Limb - Deleted Evidence Reconstructor - One-Click Run Script (Linux/Mac)
# ================================================================================

echo ""
echo "  Phantom Limb - Deleted Evidence Reconstructor"
echo "  ==============================================="
echo ""

# Check Python
if ! command -v python3 &> /dev/null; then
    echo "ERROR: Python 3 not found. Please install Python 3.9+"
    exit 1
fi

# Create virtual environment if it doesn't exist
if [ ! -d "venv" ]; then
    echo "Creating virtual environment..."
    python3 -m venv venv
fi

# Activate
source venv/bin/activate

# Run Phantom Limb
if [ $# -eq 0 ]; then
    echo ""
    echo "Usage: ./run.sh [OPTIONS]"
    echo ""
    echo "Quick Start:"
    echo "  ./run.sh --mft-csv MFT.csv --usn-csv J.csv"
    echo "  ./run.sh --mft-csv MFT.csv --recycle-bin ./RecycleBin/"
    echo "  ./run.sh --help"
    echo ""
    python3 -m phantom --help
else
    python3 -m phantom "$@"
fi
