"""T-1001: moved to nucleo/prep_tempos.py. This name stays so `import prep_tempos` (and test patches) reach the same module."""
import sys

from nucleo import prep_tempos as _m

sys.modules[__name__] = _m
