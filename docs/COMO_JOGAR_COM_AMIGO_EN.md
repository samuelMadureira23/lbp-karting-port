# LittleBigPlanet Karting on PC: PREVIEW guide (friends test)

This folder is the **port**: launcher, recompiler and project code. **It contains nothing from the game** (no EBOOT,
packages, audio, textures or keys). **Your PC** builds the game from **your** copy of *LittleBigPlanet Karting* and
**your** license (`.rap`). The game still has known issues (see `README.md`). For online play (LAN/Radmin VPN), see `docs\COMO_JOGAR_ONLINE_RADMIN.md` (Portuguese).

## 1. Requirements
- **Windows 10/11 64-bit**, a **DirectX 12** GPU (updated driver), **4+ core CPU**, **16 GB RAM** (8 GB works, slowly).
- **~20 GB free** on the port's drive, plus ~1 GB on the Windows drive if the launcher has to install tools.
- **Python 3.11+ with tkinter** (python.org, tick "tcl/tk and IDLE").
- **The game**: *LittleBigPlanet Karting* **US digital (NPUA80848)** with its `.rap`, either installed in **RPCS3** (found
  automatically) or as **`.pkg` files** in a folder plus the `.rap`. The port uses **version 1.20**; the launcher applies
  the updates from your folder or asks before downloading them from Sony's server.

## 2. First time: PREPARE (once, 15 to 60 min)
1. Unzip to a short folder of **your own**, without accents (e.g. `D:\LBPKarting`).
2. Run **`Abrir Launcher.exe`** (SmartScreen: *More info → Run anyway*).
3. **OPTIONS → Prepare → PREPARE THE GAME.** Steps: find the game, update to 1.20, license, decrypt the EBOOT (seconds);
   build tools (if any is missing, the launcher lists source and size and **asks first**); build the game (code
   translation, then compiling `LBPKarting.exe`: 15 to 50 min; measured on a Ryzen 7 7700 with 32 GB: 17 min for the whole PREPARE, on an almost idle PC with the tools already installed); shaders (nothing to precompile the first time). The folder takes ~3 GB after PREPARE.
4. If you close it halfway, PREPARE again: it resumes.

## 3. Play
**PLAY** on the launcher's home screen. The first races can stutter while the graphics card
prepares the effects: in one of them, the picture stopped four times, for 0.15 to 0.25 seconds. **F3** = port menu,
**F9** = fps. DualShock 4, DualSense, Xbox pads and the keyboard work (OPTIONS → Controls).

## 4. Trouble
- **Freezes at the race start**: we have not seen this in recent versions. Close the game and heavy programs,
  then start again.
- **PREPARE error**: the message names the step; details in `user\logs\montar.log`. Try again; if it repeats, send the log.
- **Antivirus removed `LBPKarting.exe`**: add the port folder to the exceptions and PREPARE again.
- Send the newest files from `user\logs\` (`last_run.log`, `montar.log`, `preparo_tempos.txt`) when asking for help.

**Do not share the built folder** (`work\`, `build\`, `user\`): after PREPARE it holds code generated from **your** game.
