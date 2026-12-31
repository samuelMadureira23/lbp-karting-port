# LittleBigPlanet Karting PC port

**[Leia em português](README_PT.md)**

An unofficial native Windows port of **LittleBigPlanet Karting** (PS3), made by static recompilation with
[ps3recomp](https://github.com/sp00nznet/ps3recomp). The game's PS3 code is translated to C/C++ and compiled for your
PC; the PS3 system libraries are reimplemented. It is not an emulator.

> ## Status: first Stable version
> Story and Versus races can be played from the start to the podium. **Only two tracks have been measured in depth**, and
> there are still known issues. See the [CHANGELOG](CHANGELOG.md).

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
**2560x1440**, with the 60 limit on and races driven by the program. The 1% low shows the slowest moments.

| Story mode race | Condition | Average | 1% low |
|---|---|---|---|
| *The Wedding* | little else running | 60 | 42 |
| *The Wedding* | only 4 cores enabled | 59 | 34 |
| *The Wedding* (v0.1.1-exp20) | only 6 cores enabled | 60 | 46 |
| *The Wedding* (v0.1.1-exp20) | only 2 cores enabled, with 4 threads | 43 to 45 | 22 to 23 |
| *The Wedding* (v0.1.1-exp20) | other programs using 4 to 6 cores | 59 to 60 | 32 to 51 |
| *The Wedding* (v0.1.1-exp20) | processor at 95% | 52 | 19 |
| *Serpent's Shrine* (v0.1.1-exp18) | little else running | 60 | 44 to 51 |

- exp18 and exp20 had one more performance change, which this version turned off because it stretched confetti and sparks.
  On their lines, this version may run a little slower.
- The cores are those of the Ryzen 7 7700. An older processor with the same number of cores is slower.
- It is not a steady 60 fps.
- The processor is the limit, not the graphics card. A slower CPU will run it slower.

Other tracks, other PCs and integrated graphics have not been measured.

## How to install

Download the zip from the [releases page](../../releases).

1. Extract the zip to a short folder of your own (not inside OneDrive), for example `C:\Games\LBPKarting`.
2. Open **`Abrir Launcher.exe`** ("open launcher"). If Windows SmartScreen warns you, choose *More info* > *Run anyway*.
3. Go to **OPTIONS** > **Prepare** > **PREPARE THE GAME**. It finds the game and the license, and builds the game on your
   PC. This is done once and takes about 15 to 60 minutes (17 on the PC above, almost idle and with the build tools already
   installed).
4. Click **PLAY**.

Your original game folder is not changed. Saves are kept in `user\` inside the port's folder. **The first races can
stutter** while the graphics card prepares the effects: in one of them, the picture stopped four times, for 0.15 to 0.25
seconds.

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

## Online over Radmin VPN

The server is ours, comes in the package and runs on the host's PC; nothing goes through Sony's servers. Everyone in the
room lands in the same pod, races the level the room's owner picks and comes back together. Replay repeats the level for
everyone.

- If your friend's game closes, they open it again and rejoin the group. In the middle of a race, they can only get in once whoever created the room returns to the pod. If they pick Return to Pod before whoever created the room, the game warns that they will leave the group. It is fine to confirm: they rejoin by themselves once whoever created the room also returns to the pod.
- If whoever created the room closes the game, you both close it and create another one.
- We tested it with two copies of the game open on one PC. In this version: one race, Replay, going back to the pod, and a friend who closes the game mid-race and rejoins the group. In v0.1.1-exp18: 5 levels in a row, one of them a battle, with an automatic driver. The group has **not** been tested on two PCs, or with 3 or 4 players.

Guide: [docs/COMO_JOGAR_ONLINE_RADMIN.md](docs/COMO_JOGAR_ONLINE_RADMIN.md) (Portuguese).

## What has been tested

The boot, the Pod, the story menu and the races *The Wedding* (story and versus) and *Serpent's Shrine* (story), from the
start to the results screen, many times. Also 8 races in a row without closing the game, with no freeze. **We have not
checked the other tracks one by one, the level editor, or split screen in this version.**

## Known issues

- In the first races, the picture can stop for up to about 0.25 seconds. If a track uses an effect that PREPARE has not
  built, the screen can stop for 1 to 3 seconds the first time.
- With other programs using the processor, races stutter more (see the table above).
- The game can close by itself. It happened twice in test builds, on December 23 and 24, and we have not found the cause.
- Online, Quick Play closed one player's game in v0.1.1-exp14. exp15 brought a fix, but we could not reproduce that exact
  case to be sure.
- Loading a track can freeze. The last time we saw it in a published version was v0.1.1-exp8, and exp9 fixed that cause. If
  it happens, close the game, open it again and report it.
- On *Turtle Island*, the water shows grey patches with stepped edges.
- We have not tested AMD or Intel graphics cards.
- DualSense over Bluetooth was tested only with simulated controller data.
- On *The Wedding* we work around a background flicker by drawing a little more than the PS3 does.
- Some antivirus programs may block `LBPKarting.exe`, because it was just compiled on your PC.

## Versions

- **`vX.Y.Z-expN`** (pre-release): new changes, less testing.
- **`vX.Y.Z`**: stable. The first one is v0.1.1.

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
