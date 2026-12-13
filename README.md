# AULA F108 Pro: Windows notifications → keys and screen

<p align="center">
  <img src="assets/cat.gif" width="480" alt="Pixel-art cat in orange glasses training an ML model at a keyboard">
  <br>
  <em>What our keyboard's 240×135 screen plays. The white dot that blinks at the top right is not a bug:
  <a href="#the-white-dot-a-heavy-animation-run-by-one-byte">it lets one byte run the whole animation</a>.</em>
</p>

A service for Windows. When an app from your list sends a notification while its window is not in front,
the keys of an AULA F108 Pro keyboard turn the attention colour, and its 240×135 screen can show the app's
name (off by default, see [How the screen works](#how-the-screen-works)). The attention ends when the app's
window comes to the front or its notifications are gone from the notification centre. It works through the
2.4G dongle.

Any apps will do, up to 10, and the service treats them all alike. Claude, Telegram and WhatsApp in
[`attention/attention.example.json`](attention/attention.example.json) are an example. At first start the service copies
it to `attention\attention.json`: put your apps there (see [Connect an app](#connect-an-app)). That copy is not in git,
so updates leave it alone.

> **At your own risk.** This is an unofficial project, not connected with AULA. The protocol was worked out
> from the vendor's app and firmware and checked on one keyboard: F108 Pro, firmware 1.13, Windows 11.
> Uploading pictures once hung it and put out part of its lighting, so that is off by default. Painting the
> keys (the default mode) does not write to flash. **If you change the code or send commands of your own,
> read [Dangerous](#dangerous) first:** some commands wipe all the keyboard's settings.

## Files

| Folder or file | What it is |
|---|---|
| [`attention/`](attention) | The service. `service.py`: the main loop, key lighting and the commands; `notifications.py`: notifications through the official `UserNotificationListener` (WinRT); `windows.py`: the app in front and the time without input; `cards.py`: app cards for the screen; `config.py`: reading and checking the settings |
| [`attention/attention.example.json`](attention/attention.example.json) | An example of its settings: the list of apps, the attention colour, `screen` (cards on the screen), font and letter height. Your own settings are `attention\attention.json`, made from it at first start and not in git |
| [`aula/`](aula) | The keyboard itself, the service is not needed for it. `dongle.py`: the 2.4G dongle protocol, lighting without flash writes (`0B`), fast screen upload (`upload_fast`, `upload_plan`, `plan_chunks`), stopping and starting an animation (`switch_frames`, `white_seam`). `cable.py`: screen upload over the cable. `screen_record.py`: a record of the picture now on the screen, which cannot be read back from the keyboard |
| [`scripts/autostart.ps1`](scripts/autostart.ps1) | Start the service at Windows logon (the `HKCU\...\Run` key); `-Remove` takes it out |
| [`docs/`](docs) | What we know about the keyboard, see [below](#more-about-this-keyboard); `docs/images/`, the pictures for these pages and this one |
| [`assets/cat.gif`](assets/cat.gif) | The cat above: 12 frames, ready to upload |
| [`tests/`](tests) | Checks without a keyboard: upload plans on a model of the flash, settings, who waits and what goes to the keys and the screen, with a fake dongle and a fake cable |
| `state\` | Not in git, the service makes it: its log `attention.log`, its status, the record of the screen `current.bin` |

Claude Code hooks are no longer used: the first version (`claude_screen.py`) and the "animation while Claude
works" mode were removed on 2026-12-12 and remain in the git history. If you set them up from an earlier
README, delete every hook that runs `attention.py hook` from `%USERPROFILE%\.claude\settings.json`: that
command no longer exists, so each call will end with an error.

## Run

```powershell
python -m venv --system-site-packages .venv
.venv\Scripts\python.exe -m pip install pillow numpy winrt-runtime winrt-Windows.UI.Notifications.Management winrt-Windows.UI.Notifications winrt-Windows.Foundation winrt-Windows.Foundation.Collections winrt-Windows.ApplicationModel winrt-Windows.Storage.Streams
.venv\Scripts\pythonw.exe -m attention run
```

Run the commands in the repository folder. `.venv\Scripts\python.exe -m attention status` shows the state,
the log goes to `state\attention.log`. The service picks up changes in `attention\attention.json` by itself, no
restart needed. To start it at Windows logon:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\autostart.ps1
```

Notification events arrive at once only in a process with package identity, for example Python from the
Microsoft Store. Without it the service reads the list of notifications once a second.

### Updating from the old layout

Until 2026-12-13 every file lay in the repository folder itself. To update such a copy:

1. Stop the service (`pythonw.exe` in Task Manager) and copy your `attention.json` out of the repository
   folder: the update removes it from there.
2. Undo your changes to it, so that git can update the folder, and update:

   ```powershell
   git checkout -- attention.json
   git pull
   ```

3. Put your copy back as `attention\attention.json`. It is not in git any more, so later updates leave it alone.
4. Run `scripts\autostart.ps1` again, if you use it: the old autostart entry starts `attention.py`, which is
   gone, and Windows does not say that it failed.
5. Start the service. The log is now `state\attention.log` (the old `attention.log` stays as it was), the status
   is `state\status.json`.

## Connect an app

1. Find its AUMID, the app's name inside Windows. It is in the `AppID` column:

   ```powershell
   Get-StartApps | Where-Object Name -like '*Chrome*'
   ```

2. Add an entry to `apps` in `attention\attention.json`:

   ```json
   {"name": "Chrome", "aumid": "Chrome", "rgb": [66, 133, 244]}
   ```

3. Save the file. The service reads it again within a couple of seconds and logs `config: reloaded`, or
   `not loaded` and the reason if the file has a mistake (the old settings stay in force).

4. Check it: when a notification comes, the keys light up; when you open the app's window, they go out
   within 5–10 seconds and the log says `in front, not waiting`. If the window is open and that line is not
   there, add `exe`.

| Field | What for |
|---|---|
| `name` | Required. The name for the log and for the card on the screen. Different apps must differ in letters or digits |
| `aumid` | Required. The service recognises the app's notifications and its window by it |
| `exe` | The program's file names without a folder: `["program.exe"]`. Needed only if Windows does not tell the AUMID of its window. One file can belong to one app only |
| `rgb` | Colour of the name on the card, dark grey by default |

The app must send ordinary Windows notifications, the kind you see in the notification centre. If it draws
pop-ups of its own, the service will not see them.

## Tests

```powershell
.venv\Scripts\python.exe -m unittest discover -s tests -v
```

They take a few seconds and need no keyboard: the pictures are made up, the flash is modelled on the rules
of firmware 1.07 (a write to a sector's first word erases the sector, a write only clears bits), and an
attempt to open the dongle or the cable fails the test. The service writes its files to a temporary folder,
not to `state`. Two of them start the service the way the autostart does, in a separate Python,
only to print its help.

## How the screen works

The picture is stored in the keyboard's flash row by row and is erased in 4 KB sectors. Erased flash is
0xFF, which is white in RGB565. That is why the cards are drawn on white, and only the 14-pixel pieces of
rows that the letters touch are sent. The time of a change depends on the height and width of the name, not
on how thick the letters are: "Claude" in Bahnschrift SemiLight Condensed 36 px appears in about 4 s. A
whole frame takes about 33 s.

Changing the picture is off by default: `"screen": false` in `attention\attention.json`. The service then only paints
the keys, and the screen keeps the last picture uploaded. The reason: the last chunk of every upload makes
the keyboard rewrite its settings page. Once an upload broke off right there, and the light bar above the
arrows and the side strips went dark until a factory reset (holding FN+Esc). `"screen": true` turns the
changes on: the screen shows the card of the app that started waiting last, at once if one already has.

An upload starts only when the keyboard answers over the radio or is connected by cable. If an upload
fails, the service tries again after 10 seconds, then after a minute, and after the third failure in a row
only when an app starts waiting again and not sooner than in 10 minutes: every try wears the flash.

### Put your own picture on the screen

The cat, for example:

```powershell
.venv\Scripts\python.exe -m aula.dongle upload assets\cat.gif
```

A still picture takes about half a minute over 2.4G, the cat's 12 frames about 6.5 minutes. With the keyboard
switched to the cable, `-m aula.cable upload` does the same. A GIF is resized to 240×135 and may have up to 40
frames. Do not interrupt an upload (see [Dangerous](#dangerous)).

The picture stays until the next card, so to keep it leave `"screen": false`. With `"screen": true` stop the
service first, so that two uploads do not run at the same time. The service does not see a picture uploaded
with the AULA app: delete `state\current.bin` after that, or pieces of that picture will stay on the next
card.

## The white dot: a heavy animation run by one byte

The cat weighs 778 KB and takes 6.5 minutes to upload over the radio. Stopping it or starting it again takes
2.5 seconds:

```powershell
.venv\Scripts\python.exe -m aula.dongle stop
.venv\Scripts\python.exe -m aula.dongle play
```

<p align="center">
  <img src="docs/images/dot.png" width="480" alt="The top right corner of the cat's first frame enlarged: four white pixels at the edge, outlined in orange">
  <br>
  <em>The dot: 4 pixels of the first frame, row 7, at the right edge.</em>
</p>

1. **One byte decides.** All the frames stay in the keyboard's flash. The first byte of the picture is the
   number of frames: 1 and the cat freezes, 12 and it moves. Nothing else has to change.
2. **But flash cannot rewrite one byte.** Writing to the start of a 4 KB sector erases the whole sector, so
   those 4 KB have to be sent again. That would still be quick.
3. **And the pieces do not fit.** The radio carries 28 bytes at a time, and 4096 does not divide by 28. The
   piece that ends the first sector spills into the second one and erases it. The second one has to be sent
   again too, its last piece erases the third, and so on until a sector starts exactly on a piece: 7 sectors
   for one byte.
4. **The dot breaks the chain.** Erased flash is white. If the last 8 bytes of the first sector are white,
   they are right as soon as the sector is erased, and the piece that spills over need not be sent at all.
   8 bytes are 4 pixels.

| To change one byte | Pieces sent | Sectors erased | Time |
|---|---|---|---|
| Upload the cat again | 27,773 | 190 | 6.5 min |
| Send the first sector without the dot | 1,017 | 7 | 15 s |
| With the dot | 139 | 1 | 2.5 s |

The dot need not be drawn beforehand: the first `stop` puts it into any animation uploaded with
`aula.dongle`. Each `stop` and `play` also makes the keyboard rewrite its settings page, like any upload, so do
not tie them to something that happens all the time (see [flash wear](docs/CAPABILITIES.md#the-hang-on-99-and-flash-wear)).

## Dangerous

Ways to break the keyboard. Details and how we know are in [CAPABILITIES.md](docs/CAPABILITIES.md).

- **`1F` resets the keyboard.** It wipes all its data. Never send it.
- **Do not repeat the last chunk of an upload** without a new header: that hung our keyboard. Its answer
  comes late, it is not lost. Do not add a retry there.
- **Do not cut an upload off at the end:** after that the bar above the arrows and the side strips went
  dark, and only a factory reset helped (hold FN+Esc).
- **No more than 141 frames.** Beyond them lie the menu graphics, and there is nothing to restore them from.
  Do not remove the check in `aula.cable.check_bin`.
- **Do not send `05 10` or screen uploads in a loop:** each one wears the internal flash.
- **`07 10`, `09`, `03`, `0D`** overwrite settings, macros and key maps, and the old ones cannot be read
  from the keyboard. We have not tried them.
- **Do not flash** the file from the AULA 1.0.0.3 package: it holds 1.07, older than our 1.13, and you cannot
  save your own firmware first.
- **Do not try unknown codes at random:** the keyboard acknowledges any code, even one it does not carry out.

The official store's warranty [does not cover](https://www.aulagaming.com/pages/warranty-policy) driver and
firmware problems.

## More about this keyboard

In [`docs/`](docs):

- [LAYOUT.md](docs/LAYOUT.md): the default layout and every key combination, with pictures, including those
  missing from the manual.
- [RESEARCH.md](docs/RESEARCH.md): our guide to setting up, tuning and modding the F108 Pro: key combinations,
  switches, other programs, custom firmware, common problems.
- [LINKS.md](docs/LINKS.md): the same material as a list of links.
- [CAPABILITIES.md](docs/CAPABILITIES.md): the protocol research: the command map, what was checked, what comes
  from code, what is dangerous, flash wear.

## Licence and credits

[MIT](LICENSE). The cable upload protocol and the picture format come from
[parsiya/f108-pro](https://github.com/parsiya/f108-pro) (also MIT). AULA's apps, drivers and firmware are not
included here. Product names belong to their owners.
