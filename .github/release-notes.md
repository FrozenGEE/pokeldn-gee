# pokeldn 0.83.1

> **GEE 编译版平台说明**：本分支仅支持 **Windows（x64）** 与 **Android（arm64）**；macOS、Linux、iPhone/iPad 不支持。

This desktop app trades with seven Pokemon game families on a Switch or Switch 2
through an ESP32 radio connected by USB. Nothing is installed on the console.

## What is new

- **Serial speed settings**: Settings -> Advanced -> Serial speed now offers Automatic (default),
  115200 (no speed switch), 230400, 460800, 921600, and 1500000, and applies consistently to both
  Radio Test and session runs.
- **Clearer baud-switch errors**: when a manual speed switch fails to reconnect, the app reports the
  failed switch directly and routes to Settings -> Advanced -> Serial speed.

## New in 0.83.0

- **Archipelago multiworld for FireRed and LeafGreen** (`bin/frlg_ap_host.py`): a resident mod, RFU/LDN bridge,
  `pokeldn_frlg.apworld`, and pixel-art web tracker that connect a retail Switch or emulator to an Archipelago
  MultiServer over local wireless.
- **Form sprites in Pokemon previews**: regional and alternate forms now resolve to the right sprites in the app
  and on ESP32 screens.
- **Localized plugins**: plugin tool names, summaries, and console steps are translated when registered.
- **Kanto 3D**: ROM calls now return the current call's result.

The radio firmware stays at 1.16.0 and the controller firmware at 1.3.0.

pokeldn is an unofficial fan project, not affiliated with Nintendo or The Pokemon Company. It is not
meant for commercial or promotional use; see the License section of the README.

## Downloads

| Computer | File |
|---|---|
| Windows, x64 | `pokeldn-windows-x64.zip` |
| Android, arm64 | `pokeldn-android-arm64.apk` |

Each app includes PKHeX.Core and firmware for classic ESP32, ESP32-S2, ESP32-S3, ESP32-C3 and ESP32-C6. Python, .NET
and ESP-IDF are bundled or unnecessary for running the app. Supply your own `prod.keys`.
The separate `pokeldn-radio*.bin` (wireless; `-ble` for Bluetooth wireless) and `pokeldn-pad*.bin` (controller) files are merged
firmware images for manual flashing at address `0x0`; the app selects the right image for the
connected chip; `pokeldn-radio-e32r40t.bin`, `pokeldn-radio-ideaspark19.bin`, `pokeldn-radio-szpi.bin`, `pokeldn-radio-sticks3.bin` and `pokeldn-radio-atomecho.bin` are for those boards.
`SHA256SUMS` covers all twenty downloads.

Code signing policy: free code signing provided by [SignPath.io](https://about.signpath.io), certificate by
[SignPath Foundation](https://signpath.org); [what is signed, team roles and privacy](https://decryptu.github.io/pokeldn/code_signing.html).

## First run

1. On Windows (x64), extract the archive and run `pokeldn.exe` inside the extracted `pokeldn` folder.
   If SmartScreen stops the app, choose More info, then Run anyway. On Android (arm64), install the APK.
2. Choose `prod.keys` when prompted.
3. Connect one supported board with a USB data cable. S3, C3 and C6 boards use native USB Serial/JTAG; S2 boards use native USB.
   On Windows, a classic ESP32 needs its USB chip's driver first (CP210x or CH340); the Board page
   links both, says how to install them and names the one missing.
   A board that ships an external antenna, such as the Seeed Studio XIAO ESP32C3 or XIAO ESP32S3,
   needs it attached; larger S3 boards such as the N8R2 and N16R8 have an onboard antenna.
4. On Board, choose Install beside Wireless. The app checks the board on its own and shows Up to date.
5. On Games, choose a game and a tool, build an offer or select a Pokemon file, and follow the
   console instructions before starting.

Received Pokemon are saved in `Documents/pokeldn/Received`, with a configurable folder in Settings.

## Supported features

- Trades in both directions: FireRed/LeafGreen, Let's Go Pikachu/Eevee, Sword/Shield, Brilliant
  Diamond/Shining Pearl, Legends Arceus, Scarlet/Violet and Legends Z-A.
- Sword/Shield trades in both directions with no board, over the game's LAN mode.
- Mystery Gift: FireRed/LeafGreen and Sword/Shield.
- Mods that run inside FireRed/LeafGreen.
- Tera Raids in both roles and the Union Circle as a guest: Scarlet/Violet.
- Max Raids and Dynamax Adventures in both roles: Sword/Shield.
- Legal Pokemon preparation with PKHeX.Core, board detection and flashing, and session recordings.
- An ESP32-S3 as a wired Switch controller or a classic ESP32 as a Bluetooth one, with macros.
- Online trade over public relays, and a GTS for banked Pokemon.

## Platform notes

This GEE fork supports Windows (x64) and Android (arm64) only. macOS, Linux, and iPhone/iPad are not supported.

[Setup and protocol documentation](https://decryptu.github.io/pokeldn/) contains the per-game
requirements. Attach the latest session recording from Settings to an
[issue](https://github.com/Decryptu/pokeldn/issues) when reporting a problem.
