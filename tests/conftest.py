import sys
from pathlib import Path

# Make the custom component importable as a top-level module ("import bthome")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "components"))
