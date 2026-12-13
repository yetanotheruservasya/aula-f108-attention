# AULA F108 Pro: default layout and key combinations

The factory layout of the F108 Pro on firmware 1.13 and every key combination we know for it. None of them
needs the AULA app or a cable.

"**Checked**" means we tried it by hand on our keyboard: firmware 1.13, the 2.4G dongle, Windows. For
everything else the Status column names the source: the
[Epomaker manual](https://epomaker.com/blogs/manuals/epomaker-x-aula-f108-pro-manual) or the notes linked
there.

**Contents:** [The keyboard](#the-keyboard) · [The Fn layer](#the-fn-layer) · [System](#system) ·
[Device type and connection](#device-type-and-connection) · [Key backlight](#key-backlight) ·
[Light bar](#light-bar-above-the-arrows) · [Side strips](#side-strips) · [F row](#f-row) ·
[Knob and screen menu](#knob-and-screen-menu) · [Sources](#sources)

## The keyboard

![The F108 Pro default layout: 104 keys, the screen and the knob top right, the light bar above the arrows](images/layout-default.svg)

ANSI layout, 104 keys. Apart from the keys:

| Part | What it is |
|---|---|
| Knob | Volume, or moving through the screen menu. See [Knob and screen menu](#knob-and-screen-menu) |
| Screen | 240 × 135: the clock, one picture of up to 141 frames, the settings menu. See [How the screen works](../README.md#how-the-screen-works) |
| Light bar | The strip above the arrows. Only Fn combinations change it: the stock firmware takes no command for it from the computer |
| Side strips | One on each side, always lit the same |
| Menu key | Between Fn and right Ctrl. Opens the context menu, like a right click. The manual labels it Super, but it sends the Menu key code (0x65) |

The factory layout has no remapped keys and no macros. To change them, see
[the programs in RESEARCH.md](RESEARCH.md#programs-instead-of-the-aula-app).

## The Fn layer

![The Fn layer in Windows mode: the keys that do something while Fn is held are orange](images/layout-fn.svg)

Hold Fn and press a key. The picture shows Windows mode. Orange also marks the light bar, the side strips and
the knob, which Fn combinations change.

While Fn is held, W lights up red and ~ lights up on our keyboard (Windows, 2.4G). This most likely marks the
active device type and connection.

### System

| Combination | What it does | Status |
|---|---|---|
| Fn + Esc, held 3 s | Factory reset. By the code of firmware 1.07 it resets all the keyboard's settings | **checked**: brought back the light bar and side strips after they had gone dark |
| Fn + Win | Locks and unlocks the Win key. Windows mode only | manual |

### Device type and connection

These are not in the manual. They come from the [f108-pro notes](https://github.com/parsiya/f108-pro/blob/main/ai-docs/hid-protocol.md).

| Combination | What it does | Status |
|---|---|---|
| Fn + ~ | Connection: the 2.4G dongle | f108-pro. Lights up while Fn is held: **checked** |
| Fn + 1 / 2 / 3 | Connection: Bluetooth 1 / 2 / 3 | f108-pro |
| Fn + 4 | Connection: USB-C cable | f108-pro |
| Fn + Q | Device type: Android | f108-pro |
| Fn + W | Device type: Windows. F1–F12 are F keys | f108-pro. Lights up red while Fn is held: **checked** |
| Fn + E | Device type: Mac. The F row functions work without Fn, see [F row](#f-row) | f108-pro |
| Fn + R | Device type: iOS | f108-pro |

None of these was pressed on our keyboard. Fn + 1–4 leave the dongle, and Fn + ~ brings it back. A change of
connection also sends the screen to the settings menu.

### Key backlight

| Combination | What it does | Status |
|---|---|---|
| Fn + Tab | Next colour | manual |
| Fn + \ | Next effect | manual |
| Fn + ↑ / ↓ | Brightness up / down | manual |
| Fn + ← / → | Effect slower / faster | manual |

Fn + F5 and Fn + F6 also change the brightness: see [F row](#f-row).

### Light bar above the arrows

Six of the eight combinations for the light bar and the side strips work differently from the manual. Fn + Z
and Fn + left Alt are the two that match.

| Combination | What it does | Status |
|---|---|---|
| Fn + Z | Light bar colour | **checked** |
| Fn + left Alt | Light bar brightness | **checked** |
| Fn + left Ctrl | No visible change. The manual says light bar speed | **checked** |
| Fn + B | Switches the light bar's power mode; what exactly changes is not known | [AULA Studio notes](https://github.com/bacoinz/AULA-Studio), not tried |

None of the known combinations changes the light bar's effect or speed.

### Side strips

| Combination | What it does | Status |
|---|---|---|
| Fn + left Shift | Side strip colour. The manual says light bar effect | **checked** |
| Fn + right Shift | Side strip colour. The manual says side strip effect | **checked** |
| Fn + / | Side strip effect. The manual says colour | **checked** |
| Fn + right Alt | Changes the side strip effects in some way; how it differs from Fn + / is not clear. The manual says brightness | **checked** |
| Fn + right Ctrl | No visible change. The manual says speed | **checked** |

None of the known combinations changes the side strips' brightness or speed.

### F row

In Windows mode F1–F12 are ordinary F keys, and the functions below need Fn. In Mac mode it is the other way
round: the functions work without Fn, and Fn + F1…F12 send the F keys. From the manual.

| Key | Windows mode, with Fn | Mac mode, without Fn |
|---|---|---|
| F1 | Browser home page | Screen brightness − |
| F2 | Mail | Screen brightness + |
| F3 | Switch window | Mission Control |
| F4 | Explorer | Minimize app |
| F5 | Key backlight brightness − | Key backlight brightness − |
| F6 | Key backlight brightness + | Key backlight brightness + |
| F7 | Previous track | Previous track |
| F8 | Play / Pause | Play / Pause |
| F9 | Next track | Next track |
| F10 | Mute | Mute |
| F11 | Volume − | Volume − |
| F12 | Volume + | Volume + |

## Knob and screen menu

When the knob's light is on, the knob controls the volume. When it is off, it moves through the screen menu.

| Action | What it does | Status |
|---|---|---|
| Turn | Volume, or moves through the menu | manual |
| Press, volume mode | Mute | [Fitertom's notes](https://github.com/Fitertom/aula-f108-pro-custom-firmware), not tried |
| Press, menu | Selects the item | **checked** |
| Fn + press | Switches between volume and the menu | manual |
| Hold 5 s in Connection Method | Pairing over Bluetooth or 2.4G | manual |

| Menu item | Choices | Also with | Source |
|---|---|---|---|
| Connection Method | Cable, 2.4G, Bluetooth BT1–BT3 | Fn + 4, Fn + ~, Fn + 1–3 | manual |
| System | WIN or MAC. MAC swaps Win and Alt for Command and Option | Fn + W, Fn + E | [Teamplush](https://teamplush.by/product/aula-f108-pro/errors/) (in Russian) |

## Sources

- [Epomaker x AULA F108 Pro manual](https://epomaker.com/blogs/manuals/epomaker-x-aula-f108-pro-manual): the
  combinations marked "manual".
- [f108-pro notes](https://github.com/parsiya/f108-pro/blob/main/ai-docs/hid-protocol.md): device type and
  connection keys; [f108-pro README](https://github.com/parsiya/f108-pro): the screen after a change of
  connection.
- [Fitertom](https://github.com/Fitertom/aula-f108-pro-custom-firmware) and
  [AULA Studio](https://github.com/bacoinz/AULA-Studio): the knob press and Fn + B.
- [Teamplush](https://teamplush.by/product/aula-f108-pro/errors/): the System menu item.
- Key positions and codes: the layout file of the AULA app (`rgb-keyboard.xml`).
- Our checks, 2026-12-11 to 2026-12-13, and the firmware code: [CAPABILITIES.md](CAPABILITIES.md).
