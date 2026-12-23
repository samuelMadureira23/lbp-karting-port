"""T-1001: moved to nucleo/llvm_portable.py. This name stays so `import llvm_portable` (and test patches) reach the same module."""
import sys

from nucleo import llvm_portable as _m

sys.modules[__name__] = _m

if __name__ == "__main__":
    sys.exit(_m.main())
