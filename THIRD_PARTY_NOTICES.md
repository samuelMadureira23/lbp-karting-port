# Third-party notices

This project is MIT-licensed (see LICENSE). It includes or builds on the following components.
Paths under `src/` are those of the release package: the runtime source ships inside every release zip, not in the repository.

## ps3recomp — MIT
src/ps3recomp is a fork of ps3recomp by Ned Heller / sp00nznet (https://github.com/sp00nznet/ps3recomp).
Copyright (c) 2026 Ned Heller / sp00nznet. Full text: src/ps3recomp/LICENSE. Contributors: src/ps3recomp/CONTRIBUTORS.md.

## ATRAC3/ATRAC3+ decoder (FFmpeg, via PPSSPP) — LGPL-2.1-or-later
src/ps3recomp/third_party/at3_standalone: the ATRAC3/3+ decoders from FFmpeg, in the standalone form vendored by PPSSPP
(ext/at3_standalone, commit ebc151f8f28beca7c07c9ec5d183fc6171c4a1fc), unmodified except that aac_defines.h and PPSSPP's
CMakeLists.txt were dropped; ppsspp_config.h, Common/*.h and at3_bridge.* are small shims written for this project.
Licence text: src/ps3recomp/third_party/at3_standalone/COPYING.LGPLv2.1; each source file keeps its own header.
It is a separable component: replace the directory with another build of the same sources and relink — its source, and the source
of everything it is linked with, ships in every release package and is compiled on the user's machine (LGPL-2.1 section 6).

## minimp3 — CC0 1.0 (public domain dedication)
src/ps3recomp/third_party/minimp3 (https://github.com/lieff/minimp3). Licence: src/ps3recomp/third_party/minimp3/LICENSE.

## stb_image, stb_image_write, stb_truetype — MIT or public domain (your choice)
src/ps3recomp/libs/codec/stb_image.h (v2.30), libs/codec/stb_image_write.h, libs/font/stb_truetype.h — Sean Barrett and
contributors (https://github.com/nothings/stb). Each file carries "ALTERNATIVE A - MIT License / ALTERNATIVE B - Public Domain
(www.unlicense.org)" at its end; the header is kept as is.

## System keys and constants for decrypting the user's own game
launcher/selfdec.py, launcher/rap.py, launcher/sony_update.py and src/ps3recomp/tools/pkg_extract.py contain public platform
constants (the key sets of the PS3 SELF loader by key revision, the fixed constants of the .rap -> RIF conversion and the key of
retail .pkg files). They are the same for every console, are documented publicly
and appear in other open-source projects. They are NOT anyone's personal key:
the user's .rap / RIF / act.dat / idps are never stored in the repository; the launcher reads the user's own .rap at run
time and keeps the derived key in memory only.

## Not included, not distributed
No game data (EBOOT/ELF, packages, audio, video, textures), no console firmware, no Sony SDK material, no generated code
derived from the game. The user supplies their own legally obtained copy; everything derived from it is generated on
their machine. "LittleBigPlanet", "LittleBigPlanet Karting", "PlayStation" and "PS3" are trademarks of their respective owners;
this is an unofficial fan project with no affiliation or endorsement.

## Tools used at build time (not redistributed)
Python, CMake, Ninja, LLVM/clang-cl and the Microsoft C++ toolset are installed from their official sources on the user's
machine (the launcher asks first); none is part of this repository.

## SPU estimate tables with RPCS3's values — RPCS3 is GPL-2.0
Files: spu_helpers.h, edge_d5_hlsl.h and native/n943f_nucleo.cpp, all in src/ps3recomp/runtime/spu/.
EN: The SPU frest/frsqest estimate tables (32 and 64 values) have the same values as those in RPCS3
(https://github.com/RPCS3/rpcs3, GPL-2.0), which is where they came from. The code around them is this project's own. They
reproduce the behaviour of the hardware; we have not measured them on a PS3.
PT: As tabelas de estimativa frest/frsqest do SPU (32 e 64 valores) têm os mesmos valores das do RPCS3
(https://github.com/RPCS3/rpcs3, GPL-2.0), de onde vieram. O código em volta é deste projeto. Elas reproduzem o
comportamento do hardware; não as medimos num PS3.

## RPCS3 as a reference: no code included, except the values of the two tables above
RPCS3 (https://github.com/RPCS3/rpcs3, GPL-2.0) was consulted to learn how the PS3 behaves and to compare results. Source comments
that name an RPCS3 file and line are such references. The release package leaves out every file that contained RPCS3 code; the only
exception we know of is the values of the two SPU tables described in the section above.

The upstream ps3recomp documentation (not in the release package; https://github.com/sp00nznet/ps3recomp/tree/master/docs) says that its
table of PS3 function names and their numeric IDs (NIDs), which the package does include, is "derived from RPCS3's function tables and
Sony SDK headers". It also names RPCS3's rsx_methods.cpp as the reference for its graphics command code. Those are the upstream
author's statements; we have not checked them.
