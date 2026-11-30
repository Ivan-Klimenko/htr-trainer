"""Georgian handwriting recognition: one package for the desk records, catalogue, tests, training sets, cards,
training, reading and scoring."""
import warnings
from importlib.metadata import version

# PyTorch warns once at import that NumPy is not installed; the package does not use NumPy, and the owner reads this
# command's output. Only this one named warning is silenced.
warnings.filterwarnings("ignore", message="Failed to initialize NumPy", category=UserWarning)

__version__ = version("ghtr")
