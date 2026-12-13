# AULA F108 Pro: useful links

Programs, custom firmware, mods and videos for this keyboard. Every link was opened on 2026-12-12. The details
and advice are in [RESEARCH.md](RESEARCH.md).

**We have not run any of these programs or flashed any of this firmware.** What they can do is described from
their own pages, and the videos were picked by title and description. All of it is unofficial unless it says
AULA or Epomaker.

## Programs instead of the AULA app

Run one program at a time: close the AULA app and stop the attention service first. Writing a key map replaces the
whole layer, and the old one cannot be read over the dongle, so write it down before you start.

| Program | System | What it does | Over the dongle |
|---|---|---|---|
| [AULA Studio](https://github.com/bacoinz/AULA-Studio) | Windows | Screen, lighting, keys, macros, light to music, profiles, sleep | everything except the screen |
| [Keyboard Studio](https://github.com/donglover69/sonix-keyboard-studio) | Windows | The fullest set: up to 100 macros, a command line, choosing the screen's page | charge only |
| [F108 Studio](https://github.com/utotoy/F108-pro-software) | Windows | Simple and careful: checks every write, has a reset and a key test | effects only, experimental |
| [f108-pro](https://github.com/parsiya/f108-pro) | Windows, WSL | A command line, key maps in YAML. Many others build on its protocol, our [`aula/cable.py`](../aula/cable.py) too | no |
| [f108-pro, a fork](https://github.com/ScherbakovAl/f108-pro) | Linux | The same plus a web page and automatic clock sync | partly |
| [luzes-rgb](https://github.com/AndreLuigiB/luzes-rgb) | Linux | Live animations, music, repeating the monitor's colours | effects only |
| [aula-studio](https://github.com/sarequl/aula-studio) | macOS | GIFs and videos on the screen, lighting, keys | no |
| [Web driver](https://github.com/KEfcds/aula-f108pro-webdriver) | Chrome, Edge | Lighting and the clock from the browser | experimental |
| [BatteryHub](https://github.com/battery-hub/battery-hub) | Windows | Charge in the tray | yes |
| [OpenRGB build](https://github.com/hcode10/OpenRGB-With-AulaF108Pro-support), [SignalRGB script](https://github.com/hcode10/Aula-F108Pro-SignalRGB) | Windows | Lighting together with other devices, on the stock firmware | no |

Russian language for the AULA app: [TvoyTezka's translation](https://github.com/TvoyTezka/aula-f108pro-russian-localization).

## The screen

- [F108 Giftuner](https://github.com/gnb1202/F108-Giftuner): cuts a video or a GIF to the right size and number
  of frames.
- [AULA GIF](https://github.com/panasico/aula-gif): does that and uploads the result over the cable.
- [QuotaDeck](https://github.com/guyster323/F108pro_Usage_monitor): shows Claude, Codex and Cursor limits, over
  the cable. Each update writes to the screen's flash.
- [AI borked my keyboard](https://parsiya.net/blog/ai-borked-keyboard/): what happened after an upload of more
  than 141 frames. Read it before you write an uploader of your own.

## Custom firmware

**Flashing can break the keyboard, and nobody has tested recovery from a failed flash.** It also wipes key maps,
macros and lighting settings. Read [Dangerous](../README.md#dangerous) first, and check which version your keyboard
runs: each project fits one version only.

| Project | Based on | What it adds | Tested by its author |
|---|---|---|---|
| [XanterProject](https://github.com/XanterProject/aula-f108-pro-custom-firmware) | 1.13 | Drawing on the screen from the computer, control of every LED, a menu for the side strips | on one keyboard, over the cable, rollback too |
| [Fitertom](https://github.com/Fitertom/aula-f108-pro-custom-firmware) | 1.13 | Control of every LED over the cable and 2.4G, an OpenRGB controller, a menu for the side strips | on one keyboard |
| [aula-f108-claude-screen](https://github.com/FROWNINGdev/aula-f108-claude-screen) | 1.11 | A live Claude Code card | on one keyboard, cable only |
| [ISO mod](https://github.com/90PabloRomero/aula-f108pro-iso-mod) | 1.11 | Light to music, volume on the light bar, the ISO layout | on one keyboard |
| [mantikafasi](https://github.com/mantikafasi/aula-f108-pro-patched-firmware) | 1.08 | The track's name and progress on the clock page | on one keyboard |
| [Standby UI](https://github.com/azizerorahman/aula-f108pro-standby-ui) | 1.07 | A new look for the screen: a large clock, menus | on one keyboard, an experiment |
| [Funkeys](https://funkeys.co.kr/bbs/board.php?bo_table=download&wr_id=392) | Korean | Extra Fn combinations | for Korean keyboards only: the distributor warns that others may break |

- [How to roll back](https://github.com/XanterProject/aula-f108-pro-custom-firmware/blob/HEAD/docs/ROLLBACK.md)
  to the stock 1.13, by XanterProject.
- [Where to find the stock 1.13](https://github.com/Fitertom/aula-f108-pro-custom-firmware/issues/1): AULA does
  not publish it. Check the SHA-256 of any file you find against the one in XanterProject's README.

## Hardware and manuals

- [Epomaker's manual](https://epomaker.com/blogs/manuals/epomaker-x-aula-f108-pro-manual). Some Fn combinations
  differ on firmware 1.13: see the table in [CAPABILITIES.md](CAPABILITIES.md).
- [AULA's product page](https://www.aulagaming.com/pages/aula-f108-pro-details) and
  [warranty terms](https://www.aulagaming.com/pages/warranty-policy).
- [What is inside](https://github.com/AuRoN89/AULA-F108-PRO-Reverse-Engineering): chips and boards, by AuRoN89.
- [Review by Tech4Gamers](https://tech4gamers.com/epomaker-x-aula-f108-pro-review/), with battery life measured.
- Common problems: [AULA FAQ](https://aulastar.com/faq/504.html),
  [Teamplush](https://teamplush.by/product/aula-f108-pro/errors/) (in Russian).
- [F keys on Linux](https://deskthority.net/viewtopic.php?p=524933): the dongle presents itself as an Apple
  keyboard, so F1–F12 work as media keys until `hid_apple` is set up.

## Switches, sound and opening the case

- [How to replace switches](https://epomaker.com/blogs/guides/diy-guide-how-to-remove-and-replace-your-mechanical-keyboard-switches),
  by Epomaker. The board is hot-swap, so the case stays closed.
- Sound tests on the F108 Pro: [HMX Cream Tea](https://www.youtube.com/watch?v=Ps0upvD3yRI),
  [HMX Tequila](https://www.youtube.com/watch?v=Vx8SEgez3g4),
  [silent switches against the stock ones](https://www.youtube.com/watch?v=PJBHv_ckuts).
- [Outemu Peach V3 in the F108 without Pro](https://blog.naver.com/progagmer/223825882307), in Korean.
- [Which lube for which switch](https://switchandclick.com/what-lube-to-use-for-mechanical-keyboard-switches/).
- [Why stabilizers rattle](https://attackshark.com/blogs/knowledges/fix-keyboard-stabilizer-rattle-holee-mod).
- [PE foam](https://switchandclick.com/pe-foam-mod/): for hot-swap boards a 0.5 mm sheet.
- [Opening the F108 without Pro](https://aphnetworks.com/reviews/epomaker-x-aula-f108/3): clips, no screws, and
  not for beginners.
- Opening an F75, a smaller model: [AULA's own teardown of the F75 Pro](https://www.youtube.com/watch?v=2EwUDBapAgg),
  [the power switch to watch out for](https://www.youtube.com/watch?v=PIxo7i6Xrv4).

**Do not do the tape mod on this keyboard.** It has batteries inside, and the
[guide's own author](https://switchandclick.com/how-to-tempest-tape-mod-your-keyboard/) warns of a fire.

## Videos

| About | Video |
|---|---|
| Modding the F108 Pro | [The HyperHob](https://www.youtube.com/watch?v=3p6lIAJHu08) |
| Full teardown and cleaning of the F108, 24 minutes, in Korean | [순순한리뷰](https://www.youtube.com/watch?v=yutoWuYiMtU) |
| An FR4 plate instead of the stock one | Mila Marie: [the process](https://www.youtube.com/watch?v=BqRsXVeQqGg), [the sound](https://www.youtube.com/watch?v=IFtFeEHLfXY) |
| Replacing switches and keycaps on AULA keyboards | [Ultra Value Tech](https://www.youtube.com/watch?v=VJveD8U-q0g) |
| Uploading a GIF with the AULA app | [Mila Marie](https://www.youtube.com/watch?v=smr050IXlok) |
| The knob does not switch settings | [Nabin Shrestha](https://www.youtube.com/watch?v=ZGK4pCTTIdI) |
| Review in Russian | [1001 channel](https://www.youtube.com/watch?v=bxTSDI1e-k0) |
| Screen, build and sound, 7 minutes | [Haranero Studios](https://www.youtube.com/watch?v=Zw8k9lAb7VE) |
| After a month of use | [Eli Euley](https://www.youtube.com/watch?v=o2QS_fi_ZoQ) |
| Two weak points after a month, in Korean | [정곰](https://www.youtube.com/watch?v=yrIVf1oD24k) |
| AULA's own tutorials | [playlist](https://www.youtube.com/playlist?list=PLQP3HvHRgJolukB79vEEyctBM55zF7Gdt) |
