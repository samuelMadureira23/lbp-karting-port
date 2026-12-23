"""T-1001: moved to nucleo/msvc_portable.py. This name stays so `import msvc_portable` (and test patches) reach the same module."""
import sys

from nucleo import msvc_portable as _m

# T-347: port data. The Karting build has no /DELAYLOAD, so it does not need delayimp.lib (the All-Stars one does, T-1119);
# with it in the list, an older portable MSVC folder would count as incomplete and be downloaded again.
_m.VC_LIBS = tuple(n for n in _m.VC_LIBS if n != "delayimp.lib")

sys.modules[__name__] = _m

if __name__ == "__main__":
    sys.exit(_m.main())
