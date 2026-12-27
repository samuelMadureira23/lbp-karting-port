# LittleBigPlanet Karting PC port

**[Leia em português](README_PT.md)**

An unofficial native Windows port of **LittleBigPlanet Karting** (PS3), made by static recompilation with
[ps3recomp](https://github.com/sp00nznet/ps3recomp). The game's PS3 code is translated to C/C++ and compiled for your
PC; the PS3 system libraries are reimplemented. It is not an emulator.

> ## Status: experimental
> This is an early preview. Races can be played to the end, but expect stutter, bugs and crashes. **Only one track has
> been tested in depth.** See the [CHANGELOG](CHANGELOG.md).

<p align="center">
  <img src="docs/img/largada.jpg" width="49%" alt="The starting grid">
  <img src="docs/img/corrida.jpg" width="49%" alt="Racing on The Wedding">
  <img src="docs/img/giro.jpg" width="49%" alt="A 360 spin">
  <img src="docs/img/historia.jpg" width="49%" alt="Story planet">
</p>
<p align="center"><sub>Screenshots of the port running on PC.</sub></p>

**This project distributes no game files.** You need your own copy of the game and your own license.

## Requirements

- Windows 10 or 11, 64-bit, and a DirectX 12 graphics card with an up-to-date driver.
- **Your own US copy of LittleBigPlanet Karting**, in one of the two editions. Other regions do not work.
  - **Digital (NPUA80848)**: your own `.pkg` files and **your own license** (the `.rap` file), or the game already installed
    in RPCS3.
  - **Disc (BCUS98254)**: the folder with your ISO, already decrypted, or with `PS3_GAME`. No `.rap` is needed. The launcher
    does not handle disc encryption.
- The launcher only uses what you provide; it never downloads, creates or bypasses a license, and the license never leaves
  your PC.
- The game must be on version 1.20. The launcher uses the updates you have, or asks before downloading them from Sony's
  official server.
- [Python 3.11 or newer](https://www.python.org/downloads/) with *tcl/tk* ticked. The launcher is written in Python.
- Internet on the first run: the launcher lists the build tools that are missing, with their source and size, and only
  installs them if you agree.
- 16 GB of RAM recommended, and about 20 GB of free disk space while it builds (the finished folder takes about 3 GB).
- For online play only: [Radmin VPN](https://www.radmin-vpn.com).

### Performance, as measured

Minimum hardware has **not been established**. All our numbers come from one PC (Ryzen 7 7700, 32 GB, RTX 5070), at
**2560x1440**, in one race: *The Wedding*, from the story mode.

- Average between **54 and 61 fps**, depending on how busy the PC was.
- The slowest moments (1% low) were between **29 and 38 fps**. It is not a steady 60 fps.
- The processor is the limit, not the graphics card. A slower CPU will run it slower.

Other tracks, other PCs and integrated graphics have not been measured.

## How to install

Download the zip from the [releases page](../../releases).

1. Extract the zip to a short folder of your own (not inside OneDrive), for example `C:\Games\LBPKarting`.
2. Open **`Abrir Launcher.exe`** ("open launcher"). If Windows SmartScreen warns you, choose *More info* > *Run anyway*.
3. Go to **OPTIONS** > **Prepare** > **PREPARE THE GAME**. It finds the game and the license, and builds the game on your
   PC. This is done once and takes about 20 to 60 minutes (42 minutes on the PC above, while it was also doing other work).
4. Click **PLAY**.

Your original game folder is not changed. Saves are kept in `user\` inside the port's folder. **The first race is slow to settle**:
with the shader cache still empty, the game stopped for 1 to 2 seconds several times in the first race we ran.

Full guide: [docs/COMO_JOGAR_COM_AMIGO_EN.md](docs/COMO_JOGAR_COM_AMIGO_EN.md).

**Do not share the folder after PREPARE** (`work\`, `build\`, `user\`): it contains code generated from *your* game. Share
the original zip instead.

## Controls

Xbox, DualShock 4 and DualSense controllers work and can be remapped in the launcher. Default keyboard layout:

| PS3 | Keyboard | PS3 | Keyboard |
|---|---|---|---|
| Steer / menus | W A S D | Right stick | Arrow keys |
| ✕ | K or Space | ○ | L or Esc |
| □ | J | △ | I |
| R1 | O | L1 | U |
| R2 | P | L2 | Y |
| Start | Enter | Select | Backspace |

In game: **F3** opens the port's menu, **F9** shows the fps.

## Online (experimental)

Online play is an early experiment over Radmin VPN. The server is ours, comes in the package and runs on the host's PC;
nothing goes through Sony's servers. So far, two copies of the game on the **same** PC have raced together. Two separate
PCs have **not** been tested, and the end of an online race does not work yet.

Guide: [docs/COMO_JOGAR_ONLINE_RADMIN.md](docs/COMO_JOGAR_ONLINE_RADMIN.md) (Portuguese).

## What has been tested

The boot, the Pod, the story menu and the race *The Wedding* (story and versus) from the start to the results screen, many
times. **The other tracks, the level editor and split screen have not been checked.**

## Known issues

- The picture can stop for about 0.2 seconds, once in a while, in some races. We know where it happens; it is not fixed.
- The game can close by itself. We saw it once in a test build and have not found the cause.
- Loading or the start of a race can freeze, mostly when the PC is busy. Close the game and open it again.
- On *The Wedding* we work around a background flicker by drawing a little more than the PS3 does.
- Some antivirus programs may block `LBPKarting.exe`, because it was just compiled on your PC.

## Versions

- **`vX.Y.Z-expN`** (pre-release): new changes, less testing.
- **`vX.Y.Z`**: stable. There is no stable public version yet.

The launcher can look for new versions here, checks the SHA-256 of what it downloads and keeps your saves and settings.

## Reporting problems

In the launcher: **OPTIONS** > **Report a problem**. It creates a `.zip` with logs, without game files or your license, and
sends nothing by itself. Attach it to an [Issue](../../issues). See [CONTRIBUTING.md](CONTRIBUTING.md).

## About this repository

It holds the launcher, the build recipe and the local online server. The source of the runtime and of the game project is
shipped inside each release package (`src\`), with its own licenses.

## Credits and license

- [ps3recomp](https://github.com/sp00nznet/ps3recomp) by sp00nznet (MIT), the base of the runtime and recompiler.
- [RPCS3](https://github.com/RPCS3/rpcs3): its source was used as a reference for how the PS3 behaves, and to compare
  results. No RPCS3 code is included in the package, except that two SPU number tables have its values: see
  [THIRD_PARTY_NOTICES](THIRD_PARTY_NOTICES.md).
- The ATRAC3 decoder comes from FFmpeg, through PPSSPP (LGPL-2.1-or-later).

The code in this repository is under the [MIT License](LICENSE). Third-party parts keep their own licenses: see
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

*LittleBigPlanet*, *LittleBigPlanet Karting*, *PlayStation* and *PS3* are trademarks of their owners. This is a fan project,
not affiliated with or endorsed by Sony Interactive Entertainment, Media Molecule or United Front Games.
