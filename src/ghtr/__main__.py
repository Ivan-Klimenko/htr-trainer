"""`python -m ghtr` is the `ghtr` command (the queue runs steps this way, with the worker's own Python)."""
import sys

from .cli import main

sys.exit(main())
