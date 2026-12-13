# AULA F108 Pro: tuning, mods and setup

Project research, 2026-12-12. Translated from our guide in Russian.

It was put together for one particular keyboard: firmware 1.13, used over the 2.4G dongle, Windows 11. "Our
keyboard" below means that one. What we checked on it is said to be checked; the rest comes from the linked
sources.

The most useful changes without risk are new switches and keycaps, other programs, and the things that work
over the dongle. Opening the case and flashing firmware are noticeably riskier, and tape on the board is out of
the question here because of the batteries.

**Contents:** [Where to start](#where-to-start) · [What is inside](#what-is-inside) ·
[Key combinations and the knob](#key-combinations-and-the-knob) · [Sound and feel](#sound-and-feel) ·
[Programs](#programs-instead-of-the-aula-app) · [The screen](#the-screen) ·
[Custom firmware](#custom-firmware) · [Ways to use it](#ways-to-use-it) ·
[What can break the keyboard](#what-can-break-the-keyboard) · [Common problems](#common-problems) ·
[Videos](#videos) · [What is still unchecked](#what-is-still-unchecked)

## Where to start

The order goes from what can be undone to what is risky. The first three steps need neither a screwdriver nor
new firmware.

1. **Set up what is already there.** WIN mode in the screen menu, the Win lock, brightness, sleep. The
   combinations are in the table below.
2. **Remap keys.** Give the keys you do not need (Scroll Lock, Pause) to F13–F24 and attach actions to them in
   Windows.
3. **Replace switches and keycaps.** The board is hot-swap, so the case stays closed. This changes the sound and
   feel the most.
4. **Tune the stabilizers.** Only if the space bar or Enter rattles: the case will almost certainly have to be
   opened.
5. **An FR4 plate, foam under the switches.** A full teardown for a shade of sound. The case already has five
   layers of damping.
6. **Custom firmware.** Only with the official 1.13 file in hand, so that you can go back.

## What is inside

| Part | What is there | What it means for mods |
|---|---|---|
| Board | Hot-swap, 3 and 5 pins, LEDs on the south side | Almost all MX-compatible switches fit |
| Plate | Polycarbonate with flex cuts | Soft typing, muted sound |
| Mounting | Gasket, ABS case | The F108 without Pro is held by clips, with no screws. The Pro is probably the same |
| Stabilizers | Plate-mounted | Screw-in ones will not fit |
| Damping | 5 layers: foam under the plate, a pad under the switches, PET, bottom foam, silicone | Hardly any room for more |
| Battery | 4000 + 4000 mAh | The second bay is taken, so the "add a cell" mod, popular with the F108 without Pro, does not apply |
| Screen | 1.14″, 240 × 135 | Up to 141 frames of animation |
| Polling | 1000 Hz over the cable and 2.4G, 125 Hz over Bluetooth | For games, the cable or the dongle |
| Processor | Sonix SN32F290 | QMK and VIA are not supported |
| Size | 445 × 139 × 41 mm | ANSI layout, 104 keys, ordinary keycap sets fit |

Sources: [Epomaker's manual](https://epomaker.com/blogs/manuals/epomaker-x-aula-f108-pro-manual),
[Tech4Gamers' review](https://tech4gamers.com/epomaker-x-aula-f108-pro-review/),
[AuRoN89's look at the hardware](https://github.com/AuRoN89/AULA-F108-PRO-Reverse-Engineering).

The sources disagree on the weight: from 930 g at AULA to 1.5 kg at Epomaker. On battery life too: AULA says
[about 10 hours with lighting and 100 without](https://www.aulagaming.com/pages/aula-f108-pro-details), while
Tech4Gamers measured 60–70 hours with the lighting and the screen on.

## Key combinations and the knob

The eight combinations for the side strips and the bar above the arrows were checked by hand on firmware 1.13,
and some of them differ from the manual. Trust the right column. Every known combination, including those missing
from the manual, are in [LAYOUT.md](LAYOUT.md).

| Combination | In the [manual](https://epomaker.com/blogs/manuals/epomaker-x-aula-f108-pro-manual) | On firmware 1.13 |
|---|---|---|
| Fn + Tab | Lighting colour | As in the manual, not checked |
| Fn + `\` | Lighting effect | As in the manual, not checked |
| Fn + ↑ / ↓ | Lighting brightness | As in the manual, not checked |
| Fn + ← / → | Effect speed | As in the manual, not checked |
| Fn + left Shift | Bar effect | Colour of the side strips |
| Fn + left Ctrl | Bar speed | Nothing |
| Fn + left Alt | Bar brightness | Bar brightness |
| Fn + Z | Bar colour | Bar colour |
| Fn + right Shift | Side strip effect | Colour of the side strips |
| Fn + right Ctrl | Side strip speed | Nothing |
| Fn + right Alt | Side strip brightness | Changes the side strip effects |
| Fn + `/` | Side strip colour | Side strip effect |
| Fn + Win | Win lock | As in the manual, not checked |
| Fn + Esc, held | Factory reset (3 s) | Works, brought back the strips that had gone dark |

- **The knob.** Fn + press switches it between volume and the screen menu. If the knob's light is on, it controls
  the volume.
- **Connection.** The mode is chosen in the screen menu. Holding the knob for 5 seconds starts pairing over
  Bluetooth or 2.4G.
- **If F1–F12 work as media keys,** choose WIN under System: in Mac mode the F row is inverted.
- **The bar and the side strips** are controlled only by these combinations: the stock firmware has no command
  for them from the computer.

## Sound and feel

New switches give more than any foam and can be undone completely. Whatever needs the case open is better done
in one go.

| Mod | What it gives | Case opened | Risk |
|---|---|---|---|
| Other switches | Sound, force, silence | No | Low: pins can bend |
| Other keycaps | Pitch, looks, grip | No | None |
| Lubing switches | Smoother travel, less spring noise | No | Low, but that is 104 switches to take apart |
| Stabilizers: wire, Holee, lube | Stops the space bar and Enter from rattling | Most likely yes | Medium |
| FR4 plate | Stiffer and brighter | Yes | Medium |
| PE foam under the switches | A "marbly", clicking sound | Yes | Medium: static, how the pins sit |
| Tape on the board | Much like PE foam | Yes | **Do not do it: there are batteries in the case** |

### Switches

The factory ones depend on the batch: LEOBOG Reaper, Graywood V3, Wind Spirit, Caramel Latte and others. All are
linear and lubed at the factory, so lubing them again makes sense last of all.

- **Quieter, for an office.** One owner replaced Caramel Latte with Gazzew Bobagum (silent linear) and Durock
  Shrimp (silent tactile): [a sound comparison](https://www.youtube.com/watch?v=PJBHv_ckuts).
- **Quieter and lighter.** Outemu Peach V3 in an F108 without Pro:
  [a report with a teardown, in Korean](https://blog.naver.com/progagmer/223825882307).
- **A soft, deep sound.** [HMX Cream Tea](https://www.youtube.com/watch?v=Ps0upvD3yRI) and
  [HMX Tequila](https://www.youtube.com/watch?v=Vx8SEgez3g4): sound tests on the F108 Pro.
- **How to replace them.** Pull straight up with the puller, and check that both pins are straight before putting
  a switch in.
  [Epomaker's instructions](https://epomaker.com/blogs/guides/diy-guide-how-to-remove-and-replace-your-mechanical-keyboard-switches).

Start with 10 switches on the letters: you will know whether you like the sound before you buy a full set.

### Lube

[Switch and Click](https://switchandclick.com/what-lube-to-use-for-mechanical-keyboard-switches/) recommends
Krytox 205g0 for linear switches and stabilizers, Krytox 105 for springs only, and Tribosys 3203 for tactile
switches. Clicky switches are not lubed.

### Stabilizers

The main cause of rattling is usually a bent wire, not a lack of lube, writes
[Attack Shark](https://attackshark.com/blogs/knowledges/fix-keyboard-stabilizer-rattle-holee-mod).

1. Put the wire on glass and tap its ends. If the other end jumps, straighten it little by little.
2. Holee: glue one thin strip of fabric plaster inside the stem. Two layers make the key sluggish.
3. Lube the stems with Krytox 205g0 and the ends of the wire with thick dielectric grease. Do not flood the
   housing: the excess will run down onto the board.
4. Let them wear in for 200–500 presses, then judge the sound.

### Opening the case

We found no step-by-step teardown of the F108 Pro itself. The closest material is on related models.

- **F108 without Pro:** no screws, the top frame comes off its clips with a plastic pry tool.
  [APH Networks](https://aphnetworks.com/reviews/epomaker-x-aula-f108/3) calls the teardown difficult and does not
  recommend it to beginners.
- **F108 Pro:** [a video by HyperHob](https://www.youtube.com/watch?v=3p6lIAJHu08) with a mod, where the author is
  not sure about the stabilizers.
- **F75 Pro:** [AULA's own teardown](https://www.youtube.com/watch?v=2EwUDBapAgg). The main points: no sharp
  tools, and pull the ribbon cable with a force of no more than 1 N.
- **When closing the case,** line up the power switch with its window, or it will break easily. The warning comes
  from [a video about the F75](https://www.youtube.com/watch?v=PIxo7i6Xrv4).
- **Warranty.** Epomaker voids its one-year warranty for a teardown or for replacing internal parts.

### Plate, foam and tape

- **FR4.** Mila Marie shows the replacement: [the process](https://www.youtube.com/watch?v=BqRsXVeQqGg),
  [the sound](https://www.youtube.com/watch?v=IFtFeEHLfXY). We could not find an F108 Pro plate sold separately.
- **PE foam.** Hot-swap boards need a 0.5 mm sheet, otherwise the pins do not reach the sockets. White foam
  gathers static. [Instructions](https://switchandclick.com/pe-foam-mod/).
- **Tape.** The author of [a tape mod guide](https://switchandclick.com/how-to-tempest-tape-mod-your-keyboard/)
  warns directly: do not do it on keyboards with a battery, a fire is possible.

## Programs instead of the AULA app

For the dongle, AULA Studio is the one: by its description, everything except the screen works without the cable.
All these programs are unofficial, only a handful of people have downloaded them, and most have no digital
signature.

| Program | System | What it does | Without the cable |
|---|---|---|---|
| [AULA Studio](https://github.com/bacoinz/AULA-Studio) | Windows | Screen, lighting, keys, macros, light to music, profiles, sleep, response time | Everything except the screen |
| [Keyboard Studio](https://github.com/donglover69/sonix-keyboard-studio) | Windows | The fullest set: up to 100 macros, a command line, choosing the screen's page | Charge only |
| [F108 Studio](https://github.com/utotoy/F108-pro-software) | Windows | Simple and careful: checks every write, has a reset and a key test | Effects only, experimental |
| [f108-pro](https://github.com/parsiya/f108-pro) | Windows, WSL | A command line, key maps in YAML. Many others are built on its protocol | No |
| [A fork of f108-pro](https://github.com/ScherbakovAl/f108-pro) | Linux | The same plus a web interface and automatic clock sync | Partly |
| [luzes-rgb](https://github.com/AndreLuigiB/luzes-rgb) | Linux | Live animations, music, repeating the monitor's colours | Effects only |
| [aula-studio](https://github.com/sarequl/aula-studio) | macOS | GIFs and videos on the screen, lighting, keys | No |
| [Web driver](https://github.com/KEfcds/aula-f108pro-webdriver) | Chrome, Edge | Lighting and the clock right from the browser | Experimental |
| [BatteryHub](https://github.com/battery-hub/battery-hub) | Windows | Charge in the tray, the F108 Pro dongle is on its list | Yes |

- **Only one program works at a time.** Before you start any of them, close the AULA app and stop the notification
  service of this project.
- **Writing a key map replaces the whole layer.** The old one cannot be read over the dongle, so write it down
  first.
- **Russian for the AULA app:** [TvoyTezka's translation](https://github.com/TvoyTezka/aula-f108pro-russian-localization),
  checked by its author on version 1.0.0.1.
- **OpenRGB and SignalRGB.** There is no official support. There is
  [an OpenRGB build](https://github.com/hcode10/OpenRGB-With-AulaF108Pro-support) for the stock firmware over the
  cable, and [a SignalRGB script](https://github.com/hcode10/Aula-F108Pro-SignalRGB).

## The screen

The screen stores one animation: 240 × 135, up to 141 frames. Never upload more than 141: the rest overwrites the
menu graphics, and [one owner](https://parsiya.net/blog/ai-borked-keyboard/) could not bring them back completely.

- **Preparing a GIF.** [Giftuner](https://github.com/gnb1202/F108-Giftuner) cuts videos and GIFs to the right size
  and number of frames. [AULA GIF](https://github.com/panasico/aula-gif) also uploads them over the cable.
- **The official way.** The AULA app, the TFT Screen section, over the cable only:
  [a video guide](https://www.youtube.com/watch?v=smr050IXlok).
- **Without the cable.** This project uploads over the dongle: a frame in 30–40 seconds, 12 frames in 6.5 minutes.
  See [How the screen works](../README.md#how-the-screen-works).

### The clock page can be opened from the computer

The author of Keyboard Studio [writes](https://github.com/donglover69/sonix-keyboard-studio) that the clock sync
command carries a page number and switches the screen as well, and that this was checked on the F108 Pro. In that
program it is `kbstudio time --slot N`.

The dongle protocol has the same byte in the same place, and [`aula/dongle.py`](../aula/dongle.py) already has it as the `slot` parameter.
We checked it on 2026-12-12 on firmware 1.13: the cat was on the screen, and the command with number 2, sent over
the dongle, replaced it with the clock. In the code of firmware 1.07 and 1.13 this command always opens the clock
and does not read the number. So it cannot bring the picture back: only the knob or a new upload can.

### Animation speed

Authors disagree on the unit of a frame's delay. In [`aula/cable.py`](../aula/cable.py) and in parsiya's program it is 20 ms, while
[Keyboard Studio](https://github.com/donglover69/sonix-keyboard-studio) and
[QuotaDeck](https://github.com/guyster323/F108pro_Usage_monitor) arrived at 2 ms. If an animation runs noticeably
faster on the keyboard than in the original GIF, the second is right.

## Custom firmware

There are two custom builds for firmware 1.13, and the file they need has been found. Both are built from the
official 1.13 updater, which is also what you need to go back. The risk remains: nobody has tested recovery from a
failed flash.

| Project | Based on | What it adds | Tested by its author |
|---|---|---|---|
| [XanterProject](https://github.com/XanterProject/aula-f108-pro-custom-firmware) | **1.13** | Drawing on the screen from the computer, direct control of every LED, a menu for the strips, charge on the bar | One keyboard over the cable, rollback checked. 2.4G not tested |
| [Fitertom](https://github.com/Fitertom/aula-f108-pro-custom-firmware) | **1.13** | Control of the LEDs over the cable and 2.4G, an OpenRGB controller, a menu for the strips, pause on the knob | One keyboard |
| [Claude on the screen](https://github.com/FROWNINGdev/aula-f108-claude-screen) | 1.11 | A live Claude Code card, the knob switches desktops | One keyboard, cable only |
| [ISO mod](https://github.com/90PabloRomero/aula-f108pro-iso-mod) | 1.11 | Light to music, volume on the bar, the ISO layout | One keyboard |
| [mantikafasi](https://github.com/mantikafasi/aula-f108-pro-patched-firmware) | 1.08 | The track's name and progress on the clock page | One keyboard |
| [Standby UI](https://github.com/azizerorahman/aula-f108pro-standby-ui) | 1.07 | A new look for the screen: a large clock, menus | One keyboard, an experiment |
| [Funkeys firmware](https://funkeys.co.kr/bbs/board.php?bo_table=download&wr_id=392) | Korean | Fn+Pause turns off all lights, Fn+Menu turns off the screen, Fn+N switches NKRO to 6KRO | Korean keyboards only, the distributor warns that others may break |

- **Where to get 1.13.** The author of the ISO mod [writes](https://github.com/90PabloRomero/aula-f108pro-iso-mod)
  that AULA does not publish this version. Fitertom's page has
  [an open question](https://github.com/Fitertom/aula-f108-pro-custom-firmware/issues/1) about it, and another user
  answered with a Google Drive link: the archive `AULA_F108_Pro_Driver_and_Firmware.zip`, 11.3 MB. Inside is
  `AULA_F108_Pro_Firmware.exe` with the right SHA-256 and firmware 1.13, checked on 2026-12-12. The file has no
  digital signature.
- **How to recognise the right file.** XanterProject gives the SHA-256 of the official `F108PRO firmware.exe`:
  `69d925913fc52746db7b8c89027aabebb431b595c8fe556d72386ee0b5ba2072`.
- **You cannot save your own firmware.** The chip is protected from reading, so no copy can be taken from the
  keyboard.
- **Flashing resets the settings:** key maps, macros, lighting. The picture on the screen usually stays.
- **Flash** over the cable only, without a hub, with the AULA app closed. The way back is described in
  [ROLLBACK.md](https://github.com/XanterProject/aula-f108-pro-custom-firmware/blob/HEAD/docs/ROLLBACK.md).
- **The file from the AULA 1.0.0.3 package will not do:** it holds version 1.07, older than the current one.

## Ways to use it

The first seven need no custom firmware. Only the first one was checked on our keyboard, the rest are described
from the programs' documentation. Catching the knob in AutoHotkey and the F13–F24 block are ideas without confirmed
examples.

| Use | How | Needs |
|---|---|---|
| The keys glow orange when Claude, Telegram or WhatsApp is waiting | [This project](../README.md), already works. Up to 10 apps | 2.4G |
| A block of your own buttons | Assign Scroll Lock, Pause and the number pad to F13–F23 (only Keyboard Studio has F24), attach actions in AutoHotkey or PowerToys | AULA Studio |
| Pasting templates, a series of presses with one key | A macro is stored in the keyboard itself and works without a program | AULA Studio |
| The knob switches desktops or zoom | The knob sends ordinary "volume up" and "volume down", which AutoHotkey can catch. Volume buttons on other devices will trigger it too | 2.4G |
| Light to music | AULA Studio listens to the computer's sound, no microphone needed | 2.4G or the cable |
| Claude, Codex and Cursor limits on the screen | [QuotaDeck](https://github.com/guyster323/F108pro_Usage_monitor) draws them as a GIF. Each update wears the screen's memory | The cable |
| Several devices | The cable, 2.4G and three Bluetooth channels, switched with the knob in the menu | — |
| A live Claude Code card with the current action | [aula-f108-claude-screen](https://github.com/FROWNINGdev/aula-f108-claude-screen) | Firmware 1.11, the cable |
| The track's name on the screen | [XanterProject](https://github.com/XanterProject/aula-f108-pro-custom-firmware) | Custom firmware |
| The light repeats the monitor's colours | OpenRGB with the [Fitertom](https://github.com/Fitertom/aula-f108-pro-custom-firmware) build, on Linux [luzes-rgb](https://github.com/AndreLuigiB/luzes-rgb) | Custom firmware or Linux |

### Ready sets of settings

- **Working with text.** Silent linear switches, static light, Caps Lock remapped to Ctrl or to switching the
  language, sleep after 5 minutes.
- **Games.** 2.4G or the cable, Win, Alt+Tab and Alt+F4 locked, the shortest response time, WASD in another colour.
- **Longest battery life.** Turn off the key lighting, the bar and the side strips, lower the screen's brightness.
  Without light AULA promises about 100 hours.
- **Mac.** MAC mode in the System menu: Win and Alt swap places, the F row becomes media keys.
- **Linux over the dongle.** The dongle presents itself as an Apple keyboard, so F1–F12 work as media keys.
  `options hid_apple fnmode=2` helps: [a discussion](https://deskthority.net/viewtopic.php?p=524933). The author of
  the f108-pro fork [sets 0](https://github.com/ScherbakovAl/f108-pro).

## What can break the keyboard

- **More than 141 frames on the screen.** Overwrites the menu, and there is nowhere to get the original graphics
  from.
- **An upload cut off at the very end.** On our keyboard the bar and the side strips went dark after that. A reset
  with Fn + Esc helped.
- **Repeating the last packet of an upload.** Our keyboard hung on "99", and only a restart helped. The answer to
  the last packet comes late, and the packet must not be repeated.
- **Command `1F`.** By the driver's code, it wipes all the keyboard's data. The authors of custom firmware connect
  it with entering the bootloader. Never send it.
- **Commands `07 10`, `09`, `03` and `0D`.** By the driver's code, they overwrite the settings, macros and key map
  completely. The old values cannot be read from the keyboard.
- **Codes at random.** The keyboard answers even unknown commands, so the answer does not tell you what happened.
- **Frequent writes of lighting or pictures.** Uploading a picture, stopping an animation and saving the lighting
  each erase a page of the processor's memory. It is rated for at least 20 thousand erases. For frequent colour
  changes use command `0B`, which does not touch that memory.
- **Fast charging.** AULA [asks](https://aulastar.com/faq/504.html) to charge from a computer's USB port, without
  QC or PD adapters.
- **Firmware for another region.** The Korean and Chinese builds are not interchangeable.
- **A failure while flashing.** Nobody has tested recovery from it. Flash over the cable, without a hub, with the
  battery charged, and do not unplug until the success message.
- **The firmware from the AULA 1.0.0.3 package.** It holds version 1.07, older than the current 1.13.
- **Tape on the board.** There are batteries in the case, a fire is possible.
- **Losing the warranty.** AULA's official store
  [does not cover](https://www.aulagaming.com/pages/warranty-policy) taking the keyboard apart yourself or problems
  with the driver or firmware.

Details of the commands are in [CAPABILITIES.md](CAPABILITIES.md).

## Common problems

| What happened | What to do |
|---|---|
| The knob changes the volume instead of the menu | Fn + press the knob |
| F1–F12 work as media keys | Screen menu, System, WIN |
| Does not turn on even from the cable | Check the switch on the bottom, use a port on the computer instead of a hub, charge for half an hour |
| 2.4G drops out | Pair again by holding the knob for 5 seconds, put the dongle in a USB 2.0 port away from other receivers |
| Not visible over Bluetooth | Choose a channel and hold the knob for 5 seconds until the pairing message |
| One key does not press or does not light up | Take the switch out, straighten the pins, put it back |
| The bar and the strips went dark, the light behaves oddly | Hold Fn + Esc. It resets all settings |
| The screen switched to another page by itself | The AULA app does that at every start, take it out of autostart |

Sources: [Teamplush](https://teamplush.by/product/aula-f108-pro/errors/),
[AULA FAQ](https://aulastar.com/faq/504.html),
[Keyboard Studio](https://github.com/donglover69/sonix-keyboard-studio).

## Videos

The videos were picked by title and description, we did not watch them.

| Topic | Video |
|---|---|
| Modding the F108 Pro | [The HyperHob](https://www.youtube.com/watch?v=3p6lIAJHu08) |
| Full teardown and cleaning of the F108, 24 minutes, in Korean | [순순한리뷰](https://www.youtube.com/watch?v=yutoWuYiMtU) |
| Replacing the plate with FR4 | [Mila Marie](https://www.youtube.com/watch?v=BqRsXVeQqGg) |
| Replacing switches and keycaps on AULA keyboards | [Ultra Value Tech](https://www.youtube.com/watch?v=VJveD8U-q0g) |
| Uploading a GIF with the AULA app | [Mila Marie](https://www.youtube.com/watch?v=smr050IXlok) |
| The knob does not switch settings | [Nabin Shrestha](https://www.youtube.com/watch?v=ZGK4pCTTIdI) |
| Review in Russian | [1001 channel](https://www.youtube.com/watch?v=bxTSDI1e-k0) |
| Screen, build, sound, 7 minutes | [Haranero Studios](https://www.youtube.com/watch?v=Zw8k9lAb7VE) |
| A month of use | [Eli Euley](https://www.youtube.com/watch?v=o2QS_fi_ZoQ) |
| Criticism after a month, in Korean: the space bar broke | [정곰](https://www.youtube.com/watch?v=yrIVf1oD24k) |
| AULA's official tutorials | [Playlist](https://www.youtube.com/playlist?list=PLQP3HvHRgJolukB79vEEyctBM55zF7Gdt) |

## What is still unchecked

- Which switches are in our keyboard. The box says it, or look under any keycap.
- None of the third-party programs has been run with our keyboard.
- Keys F13–F24: the programs' code supports them, we have not tried them on our keyboard.
- The teardown of the F108 Pro itself: where the clips and the battery connector are.
- Our search found no 4PDA or Reddit threads about modding the F108 Pro.
