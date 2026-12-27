import sys
from pathlib import Path

# Let tests import the shared helpers in this folder (e.g. `from synth import make_song`).
sys.path.insert(0, str(Path(__file__).parent))
