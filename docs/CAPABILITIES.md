# AULA F108 Pro over 2.4G: what it can do

Source: analysis of `DeviceDriver.exe` 1.0.0.2 (the AULA app), 2026-12-11, plus our own checks on the
keyboard. Status: **checked** means tried on the keyboard with the result seen; **from the driver** means
the format comes from the code and was never sent to the keyboard.

The firmware analysed is 1.07 (from the AULA 1.0.0.3 package), while our keyboard runs 1.13. Addresses and
names like `f_E13E` refer to 1.07.

## Dangerous: read before sending anything of your own

| What | What happens | How we know |
|---|---|---|
| Command `1F` (Reset Keyboard) | Wipes all the keyboard's data | from the driver, not sent. **Never send it** |
| Repeating the last chunk of an upload without a new header | The keyboard hung on "99", only a restart helped | **happened to us** on 2026-12-11 |
| Cutting an upload off at its last chunk | The bar above the arrows and the side strips went dark, only an FN+Esc reset helped | **happened to us**; the cause (a corrupted settings page) is a likely one |
| Uploading more than 141 frames | The write goes past the picture area into the menu graphics. They cannot be read from the keyboard, so there is nothing to restore them from | from firmware 1.07: it does not check the limit. Not tried |
| `07 10`, `09`, `03`, `0D` (settings, macros, key maps) | Overwrite their part completely, and the old values cannot be read from the keyboard | from the driver, not tried |
| `05 10` or screen uploads in a loop | Each one erases pages of the internal flash, which is rated for 20 thousand cycles at least | from firmware 1.07 and the chip's manual |
| `05 01` (side lighting of other models) | Acts as `05 10` here: changes and saves the key lighting mode | from firmware 1.07, not tried |
| Flashing the file from the AULA 1.0.0.3 package | It holds 1.07, a downgrade from 1.13. You cannot save your own firmware first: the chip is read-protected | versions compared, not flashed |
| Trying unknown codes at random | The firmware echoes everything, even what it does not carry out: you cannot tell what happened | seen in the code and in the answers |

If something broke: restart a hung keyboard; lighting that went dark came back after a factory reset (hold
FN+Esc; it wipes all the keyboard's settings). Safe for experiments are `20 01` (charge) and `0B` (painting)
with the codes from the table below: they do not write to flash.

## Transport
- Dongle 05AC:024F, interface **MI_03** (usage page FF60): 33-byte reports.
  `[0]=0 (report id) | [1..31] command and data | [32] = sum of bytes 0..31 & 0xFF`.
- The answer to every command is an echo: an input report whose bytes 1..3 match ours. The driver waits up
  to ~300 ms for the echo and does **not resend** without it.
- Interface **MI_04** (FF59, 65 bytes): the keyboard sends events of its own over it; the driver polls it
  every 200 ms.
- While the keyboard sleeps, the dongle answers nothing. It cannot be woken over the radio, only by a key
  press.

## Commands, computer → keyboard

| Code | What it does | Data | Status |
|---|---|---|---|
| `20 01` | Asks for the charge | answer: byte 4 = charge in % | **checked** (83 %) |
| `0C 10 00 00` | Sets the clock and opens its page on the screen | `01 5A yy mm dd hh mi ss 00 dow … [18..19]=AA 55` | **checked**. On 2026-12-12 it replaced the picture with the clock. The first byte, `01`, looks like a page number, but the code of 1.07 and 1.13 never reads it: the clock opens whatever it holds |
| `7F 03 00` | Header of a screen upload | `01` (slot) + number of chunks (3 bytes LE) | **checked** |
| `80+…` | A chunk of the picture | `[1]=0x80\|i>>16 [2]=i [3]=i>>8 [4..31]=28 bytes` | **checked**. Do not repeat the last chunk. Details in "How a screen upload goes" |
| `05 10 00` | Key lighting, the whole keyboard | `[4]` mode, `[5..7]` colour R G B, `[12]` rainbow 0/1, `[13]` brightness 0–5, `[14]` speed 0–5, `[15]` direction, `[18..19]=AA 55` | **checked**. Each one is saved to the internal flash: pages 0x9800 and 0x8000 (1 KB each) are erased and written, with no "unchanged" check (firmware 1.07). Do not send often |
| `05 10 00 80` + `14 …` | Its own colour for every key | a header, then a table of 576 bytes (or 192) in chunks of 28: `14 length index 28 bytes` | from the driver, the table layout is not worked out |
| `07 10 00 00 01` | Function settings | `[6..8]` three flags (locks for Win/Alt+Tab/Alt+F4, order not established), `[9]` fn_switch, `[10]` **sleep** (0 never, 1 = 1 min, 2 = 5 min, 3 = 30 min), `[12]` key response time, `AA 55` | from the driver |
| `09 length index` | Macros | a table in chunks of 28 bytes | from the driver |
| `0B 1C 00` | "Real-time Lighting": paints the keys **without writing to flash** | `[4]` colour code for cells whose column level is above the row, `[5]` code for the others, `[6]` the slider's value (the firmware does not read it), `[7..27]` levels of 21 columns, 0–6. Codes: 0 off, 6 white, 7 red, 8 orange (255,127,0), 9 yellow (127,127,0), 10 blue, 11 green; 1–3 colour by row; 4–5 take a RAM state we have not worked out | **checked** 2026-12-11: lasts 5–10 s (50 ticks of 200 SysTicks; repeating every 15 s flickered, every 2 s is right), then the saved lighting returns; the side strips and the bar above the arrows are not painted. `Dongle.paint()` |
| `03`/`0D` …, a large table | Key remapping (normal layer / FN layer) | a 576-byte table in chunks | from the driver, not worked out |
| `05 01 00 mode` | Side lighting | on other models. In firmware 1.07 the `05` command does not read byte [1], so `05 01` = `05 10`: it overwrites the key lighting mode in flash and leaves the strips alone | from the firmware. **Do not send** |
| `0F` | End of a full sync (the driver sends it after connecting) | — | from the driver |
| **`1F`** | **Reset Keyboard: wipes all the keyboard's data** | no data | from the driver. **NEVER SEND** |

Lighting modes (`[4]` in `05 10`): 0 off, 1 Static, 2 SingleOn, 3 SingleOff, 4 Glittering, 5 Falling,
6 Colourful, 7 Breath, 8 Spectrum, 9 Outward, 10 Scrolling, 11 Rolling, 12 Rotating, 13 Explode, 14 Launch,
15 Ripples, 16 Flowing, 17 Pulsating, 18 Tilt, 19 Shuttle.

## How a screen upload goes
Addresses and flash behaviour are from firmware 1.07, times were measured on our keyboard on 2026-12-11.

- **Where it lands.** Chunk i is written to the SPI flash at 0x740000 + 28·i. A 4 KB sector is erased when a
  write reaches its first word; the firmware has no other erase.
- **Order.** The chunk with a sector's start may be sent again only before the other chunks of that sector,
  otherwise it erases them.
- **Speed.** Waiting for each echo, ~23 ms per chunk. Without waiting, the radio passes ~1 packet per
  11–12 ms and bursts are lost: a frame takes 37 s (`upload_fast`).
- **What need not be sent.** Erased flash = 0xFF = white in RGB565, so white chunks in an erased sector are
  not sent. A sector where the new bytes only clear bits (text → black) need not be erased: only the chunks
  that differ are sent, unless one of them holds the sector's start. `plan_chunks` works this out.
- **The cost of a picture** is the number of 14-pixel pieces of rows that the drawing touches, not its area.
  A white screen with a 48 px icon is 85 chunks in 2.2 s, a word (Segoe UI Light, 44 px) 7.4 s. On a black
  background any drawing needs the whole erased sector written again.
- **Percentage.** During an upload the screen draws index·100/count, over the picture if the upload is
  partial.
- **The last chunk** (index+1 == count) starts the commit: `f_E13E` (if the flag 0x200000B9 == 0, it writes
  23 bytes of settings to the internal flash, page 0x8000), a redraw and `f_13510` (lighting timers). Once
  it got no echo, we repeated it, and the keyboard hung (see "The hang on 99 and flash wear"). Since then
  it is sent once per header.
- **The header** is sent up to 3 times: once it went unanswered while the keyboard was fine.

## Keyboard → computer
- An echo for every command (MI_03).
- The answer to `20 01` with the charge.
- `05 A6 …` events over MI_04:
  - `05 A6 FF 01` / `05 A6 FE 02`: some state flag (the driver uses it to decide whether to refresh the
    charge in its window). Probably the link between keyboard and dongle; not checked.
  - `05 A6 N`: a key was pressed that the app has assigned a computer action to (start a program, open a
    site and so on). The app itself carries the action out. This is a "button on the keyboard → script on
    the computer" channel.
- `0F 01 01 11` came over MI_04 once, meaning unknown.

## What it cannot do
- **Choose a frame or return from the clock to the picture**: over the radio there is no such command. The page
  switches one way only: `0C` opens the clock (checked 2026-12-12), and the picture comes back with the knob or
  after a new upload. Over the cable, the author of Keyboard Studio says the clock command's page byte does
  choose the page; we have not checked that.
- **Read the settings** from the keyboard: it does not give them out. The source of truth is the app's
  database.
- **The bar above the arrows and the side strips**: in firmware 1.07 only with FN keys (analysis of
  2026-12-11). **On our keyboard (1.13, 2.4G), 2026-12-11:** the bar and the strips were dark, and none of
  the 8 combinations below changed anything. A factory reset helped (holding FN+Esc): they lit up at once.
  The likely cause is a corrupted settings page 0x8000. The last chunk of every screen upload rewrites it
  (`0x5E0C`: `bl f_E13E`), and one upload hung at 99 % and the keyboard was restarted; the bar went dark
  right after that. After the reset, FN+Left Shift (bar) and FN+Right Shift (strips) work on 1.13:
  **checked** by hand. What each combination does on 1.13 is in the table below.
  - **Every picture change on the screen = one erase of page 0x8000** (in 1.07), plus the risk of corrupting
    it if the upload breaks off during the write.
  - What puts them out completely in 1.07 (`f_6620` the bar, `f_e6a4` the strips), whatever mode is chosen:
    `[0x20000041] && ![0x200000E7] && [0x20000114]==0` (the key lighting output `f_B14A` checks the same
    condition; 0xE7 is saved in page 0x8000) or `[0x20000175] != 0` (where it comes from was not found). The
    flag `0x200001DD` (also from page 0x8000) puts out the bar as well.
  - Reset in 1.07: FN+Esc → action 0xD2 (`0x2E78`); held down, it calls `f_1F0C` (factory settings pages) and
    `f_B086`. This wipes all the keyboard's settings.
  - There is no separate controller. The microcontroller itself lights them, as spare cells of the same
    matrix as the keys. The bar: row 3, columns 13–16 and 20 (table 0x1592E). The strips: row 6, columns
    0–13 (0x15881 and 0x15889); left and right always light the same.
  - No command from the computer changes their settings. Checked against the radio dispatcher (0x594A) and
    the USB parser; their cells are not in the tables of `0B` (0x14E7D) or of direct output over USB
    (0x15481).
  - The keys. What they do on our keyboard (1.13), **checked** by hand on 2026-12-11. Next to it, for
    comparison, is the label from the analysis of 1.07 (the combinations were read byte by byte from 4 FN
    tables, the meaning of the variables comes from the analysis). Many labels did not match reality: trust
    the "On 1.13" column.

    | Combination | On 1.13 (observed) | Label from the 1.07 code |
    |---|---|---|
    | FN+Left Shift | colour of the side strips (both Shifts were reported to change the side colours) | effect of the bar |
    | FN+Right Shift | colour of the side strips | effect of the strips |
    | FN+/ | effect of the side strips | colour of the strips |
    | FN+Right Alt | "some effects" of the side strips | brightness of the strips |
    | FN+Z | colour of the bar above the arrows | colour of the bar |
    | FN+Left Alt | brightness of the bar above the arrows | brightness of the bar |
    | FN+Left Ctrl | nothing | speed of the bar (brightness in 3 of the 4 tables) |
    | FN+Right Ctrl | nothing | not assigned |

    None of these 8 changes the effect of the bar itself.

  - Each such key press erases and rewrites page 0x8000 of the internal flash (23 bytes of settings, no
    "unchanged" check). Every screen upload writes the same page. Firmware defaults (0x7006 and 0x7012):
    effect 0, colour 8, brightness 5, speed 3.
- **Reading the screen's flash** (the menu and clock graphics): there is no command, so we never write past
  the picture slot (141 frames).

## FN combinations missing from the manual
The Epomaker manual does not list these. The mode and connection keys come from the notes of
[parsiya/f108-pro](https://github.com/parsiya/f108-pro) (`ai-docs/hid-protocol.md`), FN+B from the
[AULA Studio](https://github.com/bacoinz/AULA-Studio) protocol notes.

| Combination | What it does | Status |
|---|---|---|
| FN+~ | Connection: the 2.4G dongle | lights up while FN is held: **checked** |
| FN+1 / FN+2 / FN+3 | Connection: Bluetooth 1 / 2 / 3 | from f108-pro, not tried |
| FN+4 | Connection: USB-C cable | from f108-pro, not tried |
| FN+Q | Device type: Android | from f108-pro, not tried |
| FN+W | Device type: Windows | lights up red while FN is held: **checked** |
| FN+E | Device type: Mac | from f108-pro, not tried |
| FN+R | Device type: iOS | from f108-pro, not tried |
| FN+B | Power mode of the bar above the arrows | from AULA Studio, not tried |

**Checked on our keyboard (1.13, 2.4G, Windows), 2026-12-13:** while FN is held, W lights up red and ~ lights
up. The firmware marks the active device type and connection, so the screen menu is not needed to see them. We
only held FN and did not press these combinations.

Pressing them changes things: FN+1–4 leave the dongle (FN+~ brings it back), and FN+E switches to Mac mode,
where the F row becomes media keys (FN+W brings Windows back). The same settings are in the screen menu
(Connection Method, System).

## The hang on 99 and flash wear
Analysis of the firmware 1.07 code, 2026-12-12. Our keyboard runs 1.13: this was not checked there.

**Why "the last chunk got no echo".** The firmware queues the echo to any command at the start of handling
(`0x20000150 = 1`), but the main loop (`f_46C4`) sends it, after the handler has returned. Handling the last
chunk is the whole commit: saving settings to the internal flash (`f_E13E`), reloading the picture
(`f_1067C`), restarting the lighting timers (`f_13510`). So the echo of the last chunk comes late. "No echo"
does not mean "the chunk is lost".

**What a repeated last chunk does.** It is handled as another last one: it draws the percentage
index·100/count = 99 over the finished picture and starts the commit again. That explains the "99" on the
screen. Why the keyboard stopped answering after that is not visible in the code. There are two kinds of
endless loop on that path: waiting for the SPI and internal flash with no time limit (`f_6DFC`, `f_136E6`)
and the deliberate one at `0x2086` after a write error in the internal flash. Which of them it was cannot be
learned without a debugger, and it must not be repeated on a keyboard.

**What the code does about it.** It waits up to 3 s for the last chunk's echo and does not repeat the chunk
within one header; if there is no echo, it checks the link (`20 01`) and sends the header and the last chunk
again (`Dongle._commit`).

**Wear.** The SN32F290's internal flash is erased and written in 1 KB pages, rated for **20 thousand cycles at
least, 100 thousand typically** ([Sonix SN32F290 manual](https://www.sonix.com.tw/webapi/fl219244/SN32F297_V1.70_SC.pdf),
p. 278, the FLASH table, row T_EN). If the keyboard has a clone of this chip, the figure may differ.

| What | Page | Erases |
|---|---|---|
| `05 10` (save the lighting) | 0x9800 and 0x8000 | 1 each per command, even with no change (`0x5A3C` and `0x5AE2`) |
| Screen upload, last chunk | 0x8000 | 1 per upload (a second one in a row does not write until ~2000 timer ticks have passed) |
| FN lighting combinations | 0x8000 | 1 per press |
| `0B` (painting) | — | 0 |

The screen's flash (SPI, 16 MB): the chip is not identified. The related Ajazz AK820 Pro has a Puya
PY25Q128HA, rated for 100 thousand cycles per 4 KB sector (its data sheet); for the F108 Pro this is a guess.

## Stop and start an animation without uploading it again
Checked on our keyboard on 2026-12-12. The commands are `python -m aula.dongle stop` and `play` (`switch_frames`,
`white_seam`); the service does not use them. The idea in plain words is in the
[README](../README.md#the-white-dot-a-heavy-animation-run-by-one-byte).

- All the frames stay in flash, only their number in the header changes, the first byte of sector 0: with 1
  the picture stands still, with the full number the animation plays.
- A write to the first byte erases sector 0, so the whole sector has to be sent again. The 28-byte chunks do
  not line up with the 4096-byte sectors: the chunk that ends sector 0 touches the start of sector 1 and
  erases it, and so on in a chain up to sector 7. That is 7 sectors, ~15 s.
- There is no chain if bytes 4088–4095 are white (4 pixels of the first frame: row 7, x 236–239). Erased flash
  is white anyway, so that chunk need not be sent: 139 chunks, one sector, ~2 s.
- The price: each switch also erases the settings page 0x8000. Stopping and starting is 2 erases, so the
  minimum of 20 thousand cycles is enough for ~10 thousand times. Not for frequent events.
