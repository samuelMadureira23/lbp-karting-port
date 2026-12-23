"""T-1001: moved to nucleo/pathnorm.py. This name stays so `import pathnorm` (and test patches) reach the same module."""
import sys

from nucleo import pathnorm as _m

sys.modules[__name__] = _m
