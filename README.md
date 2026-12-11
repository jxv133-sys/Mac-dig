# mac-dig

Digispark (ATtiny85) flasher for Apple Silicon macOS. Compiles a `.ino` payload and auto-flashes it the moment the board is plugged in. Comes with a CLI (`flash.sh`) and a local web GUI (`gui.py`).

The Digispark enumerates as a USB HID keyboard. Use it only on devices you own or are authorized to test.

## Requirements

Install `arduino-cli` with Homebrew:

```bash
brew install arduino-cli
```

`micronucleus` is not in Homebrew, so build it from source (native arm64 on Apple Silicon):

```bash
brew install libusb libusb-compat pkg-config
git clone --depth 1 https://github.com/micronucleus/micronucleus
cd micronucleus/commandline
make
cp micronucleus "$(brew --prefix)/bin/"
micronucleus --help   # sanity check
```

(`make install` copies to `/usr/local/bin`, which isn't on PATH by default on Apple Silicon — hence the `cp` to Homebrew's bin.)

One-time Arduino setup for the Digispark board package. Use ArminJo's maintained fork of the Digistump core: the original Digistump index pulls avr-gcc 4.8.1, a 32-bit macOS binary that fails on modern macOS with `bad CPU type in executable`. The fork uses avr-gcc 7.3.0, an Intel binary that runs under Rosetta 2.

```bash
softwareupdate --install-rosetta --agree-to-license
arduino-cli config init
arduino-cli config add board_manager.additional_urls \
  https://raw.githubusercontent.com/ArminJo/DigistumpArduino/master/package_digistump_index.json
arduino-cli core update-index
arduino-cli core install digistump:avr
```

The default board FQBN is `digistump:avr:digispark-tiny`.

## CLI — `flash.sh`

```bash
./flash.sh payloads/example.ino            # compile + flash once
./flash.sh payloads/example.ino --watch    # recompile+reflash on every save; flash board after board
./flash.sh --compile-only payloads/x.ino   # build the .hex only, no flash
```

Flags:

| Flag | Effect |
|------|--------|
| `--watch` | After each flash, loop and re-arm; recompiles when the file changes |
| `--compile-only` | Build the hex and stop (no micronucleus) |
| `--fqbn <fqbn>` | Override board (default `digistump:avr:digispark-tiny`) |
| `--help` | Show usage |

Flashing is pull-to-plug: the script arms `micronucleus`, then you plug the board in when it says so. There is a ~60s window; replug to retry. `--compile-only` writes the hex next to the source (`payloads/x.hex`).

## GUI — `gui.py`

```bash
python3 gui.py
```

Opens `http://127.0.0.1:8765` (localhost only, Python stdlib only — no dependencies). Edit a payload, **Compile**, then **Flash** and plug the board in when the live log prompts. Payloads are read from and saved to `payloads/`.

## Payloads

`.ino` sketches in `payloads/`. Each uses `DigiKeyboard` to send keystrokes after a startup delay that lets the host enumerate the device:

- `mac-test.ino` — start here on a Mac: turns the onboard LED solid on and types `hello from digispark N` every 3 s into the focused window until unplugged.
- `example.ino` — opens a new browser tab and runs a search. Uses Ctrl+T, so on a Mac the tab doesn't open (Mac needs Cmd+T, `MOD_GUI_LEFT`).
- `chromebook.ino` — ChromeOS demo: opens an editable `data:` page and types into it.

New payload template:

```cpp
#include "DigiKeyboard.h"

void setup() {
  DigiKeyboard.delay(4000);       // let the host enumerate the keyboard
  DigiKeyboard.sendKeyStroke(0);  // sync the channel
  // keystrokes here
}

void loop() {}
```

## Troubleshooting

- `arduino-cli not on PATH` — `brew install arduino-cli`.
- `micronucleus not on PATH` — build it from source (see Requirements); `brew install micronucleus` fails with *No available formula*.
- Flash times out — replug within the window; on Apple Silicon use the USB-C→USB-A adapter.
- `Device not configured` lines during flashing are macOS reconnect noise; ignored by the GUI.
- `bad CPU type in executable` (avr-g++ 4.8.1) — the original Digistump core is installed. Switch to the fork:
  ```bash
  arduino-cli core uninstall digistump:avr
  arduino-cli config remove board_manager.additional_urls https://raw.githubusercontent.com/digistump/arduino-boards-index/master/package_digistump_index.json
  arduino-cli config add board_manager.additional_urls https://raw.githubusercontent.com/ArminJo/DigistumpArduino/master/package_digistump_index.json
  arduino-cli core update-index
  arduino-cli core install digistump:avr
  ```
  If it then fails with a different `bad CPU type`, install Rosetta 2: `softwareupdate --install-rosetta --agree-to-license`.
- Compile fails — the CLI prints the last lines of the compiler log; the GUI streams errors into its log pane.
