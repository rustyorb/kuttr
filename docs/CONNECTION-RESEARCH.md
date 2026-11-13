# BN-60 connection findings — 2026-11-06

## Sources supplied by the user

`Manual_bengal_en.pdf`, particularly PDF pages 17–18 (connections), 19–24 (panel and VLCD), 26 (direct HP-GL transmission), and 34 (specification):

- BN-60, 600 mm maximum cut width, 719 mm maximum media width.
- USB 1.1, parallel, RS-232. USB connection disables serial.
- HP-GL/HP-GL/2; software resolution 0.025 mm (40 units/mm); buffer 500 KB.
- Saved force range 0–400 g, default 80 g; several blade offsets; VLCD normally controls them.
- The manual explicitly describes sending cutter-language files directly, independent of the licensed design application.
- The manual's example X measurement is feed length and Y is the roller spacing. The app therefore defaults to swapped axes, but the physical pen test must confirm orientation.

`Profile1.xml` (PlotCalc profile):

- Names GCC Bengal BN-60, language HPGL, relative mode, initializer `IN;`, width 600, turn enabled, nominal knife offset 250 (profile units not independently documented).
- Lists speed values 10–420 and forces 10–400. These values alone do not establish wire-command units.
- It lists 4,000,000 for memory, which conflicts with the manual's 500 KB. The app uses the manual and caps jobs at 450 KB.
- Most of its 99 KB is an illustration of the cutter, not protocol documentation. `GCC Bengal BN-60.svg` is also a machine illustration, not a USB driver.

`scpro2-01490.exe` (SignCut Pro 2 installer):

- Authenticode signature was valid, signer Whisqu Graphic Aktiebolag. Inspected as an archive; not installed or executed.
- Extracted the nested `scpro2_x64.exe` archive and its `Resources/drivers.pak`, a ZIP containing `gcc.xml`. Local inspection copy: `research/gcc-signcut.xml`.
- Global GCC profile specifies 0.025 mm X/Y resolution.
- Bengal model entry specifies absolute coordinates, USB vendor 3851 (`0x0F0B`), product 10 (`0x000A`), output pipe 3, `ActAsPrinterDriver=0`, `ForcedMovement=1`.
- Model commands: initializer `IN;PA;SP1`, bounds query `OH`, up/down `PU`/`PD`, velocity `VS`, force `FS`, page feed `!PG`, comma delimiter, semicolon terminator.
- These are compatibility facts from a third-party implementation, not proof of the user's firmware or USB mode. Speed/force command units and offset control are not resolved by this XML. The app's initial transport does not send vendor-specific pressure/offset changes or page feeds.

## Public driver and USB-mode information

GCC manufacturer's [download area](https://www.gccworld.com/download.php?sid=driver) is the primary place to check current manufacturer drivers. No current compatibility claim is made solely from the age of the cutter.

The [Synergy 17 GCC support page](https://www.synergy17.com/support.html) distributes GCC's V2.30-03 USB/ETH/COM driver bundle and VLCD2/VLCD3. It explicitly lists Bengal and Windows 10. Research copies were downloaded into `research/`, not installed:

- [GCC driver bundle](https://www.synergy17.com/downloads/GCC/drivers/Cutter_Driver_V2.30-03.zip)
- [VLCD2 package](https://www.synergy17.com/downloads/GCC/drivers/VLCD2.zip)
- [GCC USB-mode instructions](https://www.synergy17.com/downloads/GCC/manuals/HowToChangeUSBMode.pdf)

The GCC-authored USB-mode sheet says that Expert/Sable/Bengal models without LCD use this panel sequence:

1. Enter offline mode with ON/OFF LINE.
2. Press PAUSE and ORIGIN SET together.
3. CUT TEST selects Common USB mode; DATA CLEAR selects GCC USB mode.
4. ORIGIN SET saves the choice.

Common mode: Repeat LED on, Data Clear LED on, Cut Test LED flashing. GCC mode: Repeat on, Data Clear flashing, Cut Test on. The later Bengal manual says to reconnect USB after switching. Confirm that this particular firmware supports this sequence before changing it. No mode change was performed during development.

VLCD2's supplied `usbapi.dll` is a 32-bit vendor wrapper. Read-only inspection found device paths `\\.\EZNUS0` and exports including OpenUSBDeviceEx, SendDataToUSBDevice, ReceiveDataFromUSBDevice, and vendor requests. It uses DeviceIoControl, not an ordinary printer stream. This explains why the old vendor mode may need a different transport. The DLL is not bundled or loaded by PEELRIOT. Do not invoke guessed IOCTLs against connected hardware.

## Implemented versus unverified

Implemented: explicit RAW HP-GL submission to an installed GCC/Bengal Windows printer queue using [Microsoft's documented sequence](https://learn.microsoft.com/en-us/windows/win32/printdocs/sending-data-directly-to-a-printer). [WritePrinter documentation](https://learn.microsoft.com/en-us/windows/win32/printdocs/writeprinter) confirms that RAW jobs must describe their own device-language settings. No Windows print-dialog rasterization is used.

Discovery reads the printer list and present USB/PnP identities without issuing motion commands. Ordinary office/PDF/fax printers cannot be selected as automatic fallback destinations. Prepared jobs are immutable server-side and single-submit; a failed/partial transfer is never automatically retried.

Initially unverified at the build: actual USB enumeration, installed driver, firmware, selected mode, successful transfer, measured scale/orientation, clean vinyl cutting, blade-offset behavior, and direct legacy USB handling. The connected-device update below supersedes the initial enumeration and driver findings. Physical communication and cutting are still unverified.

## Connected-device update — 2026-11-06

- The connected GCC interface enumerates as `USB\VID_0F0B&PID_002A`, class 07/subclass 01/protocol 02, using Microsoft's `usbprint` service. Windows reports its PnP state as OK.
- Windows' USB print monitor maps this exact device instance to `USB002`. This was checked against the monitor's `Device Id` registry value, rather than inferred from the port number. The USBPRINT child says `UnknownPrinter` / `No Printer Attached`; that identification label remains unresolved and is not a confirmed transfer failure or success.
- Installed the already-present, Microsoft-signed **Generic / Text Only** inbox printer driver and created **PEELRIOT - GCC Bengal BN-60** on the verified port, with `winprint` and exact `RAW` data type. No legacy GCC installer was run. The RAW route uses PEELRIOT's HP-GL bytes rather than Windows-rendered artwork; see [Microsoft RAW data documentation](https://learn.microsoft.com/en-us/windows-hardware/drivers/print/raw-data-type).
- Setup is implemented in `tools/Connect-Cutter.ps1`; `-CheckOnly` validates the connected identity, port mapping, and inbox catalog signature without installing anything. Actual setup requires Windows administrator elevation. Result: `research/connection-setup.json`.
- PEELRIOT's own discovery now recognizes this queue. The queue is not marked offline, reports no spooler status flags, and has no queued jobs. These software observations do not read the cutter's physical ERROR light or prove that the cutter accepts commands.
- A separate unidentified USB device on another port reports “Link in Compliance Mode.” It is not the enumerated GCC USB interface. Its physical identity has not been established.
- Prepared `test-jobs/first-pen-test.kuttr` and `.plt`: asymmetric 40 × 20 mm outline on a 60 × 60 mm work area, with physical pen-up travel returning to the origin. **No job or motion command has been sent.** The user selected “Not ready yet.” Wait for readiness before submitting.
- The supplied manual's section 5.2.1 lists “Lever up or no media” among flashing-ERROR warnings. The actual panel lights must be observed before diagnosing this particular warning. Plain paper with a pen, or with the blade holder removed for a motion-only test, is sufficient for the initial check.

## Next hardware session

### Subsequent motion attempt and read-only probe — 2026-11-06

The user later explicitly asked to send a job. Submitted one 70-byte **blade-up-only** 40 × 20 mm boundary through the dedicated queue, Windows job ID 2. Commands were limited to `PA` and `PU`; no blade-down, reset, force, speed, or vendor commands were sent. Windows accepted it and the queue cleared. **The user observed no movement**, including after a separate job they submitted themselves. Queue acceptance is therefore not evidence of successful cutter operation. See `research/blade-up-test-20261106T203131Z.json`.

Rechecking still finds the GCC interface and dedicated queue. The device remains listed as `USB Printing Support`, with `No Printer Attached` / `UnknownPrinter` as its USBPRINT child. A read-only device query using Microsoft's documented `IOCTL_USBPRINT_GET_LPT_STATUS` succeeds with one byte `00`; `IOCTL_USBPRINT_GET_1284_ID` fails with Windows error 23 (CRC). Probe code and output: `research/probe_usb_status.py` and `research/usb-status-probe.json`. The probe never calls WriteFile, sends HP-GL, resets the device, or invokes vendor commands.

Under the [USB printer-class specification](https://www.usb.org/sites/default/files/usbprint11a021811.pdf), status zero means Select and Not Error are both clear. Interpretation on this cutter remains conditional on its firmware implementing that standard correctly. The failed ID query is consistent with the generic Windows device naming; it does **not** by itself establish a damaged cable or the cause of the ignored motion jobs. References: [Microsoft identity query](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/usbprint/ni-usbprint-ioctl_usbprint_get_1284_id), [Microsoft status query](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/usbprint/ni-usbprint-ioctl_usbprint_get_lpt_status), and [Microsoft SDK control-code definitions](https://raw.githubusercontent.com/microsoft/win32metadata/main/generation/WinSDK/RecompiledIdlHeaders/shared/usbprint.h).

The next required physical observation is whether POWER is lit, ON/OFF LINE is lit, and ERROR is off, steady, or flashing (including the other indicator pattern if flashing). An async question about ERROR and ONLINE was sent. No further job should be submitted blindly; the current device/queue observations do not prove that the main cutter controller is powered and ready. Also consider that previously transmitted data may be buffered in the cutter before changing its readiness state.

### Panel warning identified

The user subsequently reports POWER and ON/OFF LINE green, ERROR blinking regularly, and REPEAT / DATA CLEAR / CUT TEST all off. Visually inspected the original manual's PDF page 30 (printed 5-2), rendered to `research/warning-indicators.png`. This exact combination is **Warning 3: Lever up or no media**. It is not the chart's communication-error pattern (that pattern has ONLINE off and DATA CLEAR on). This identifies the current panel warning but does not yet prove USB motion transfer works.

Next action: with the cutter powered off, remove the blade holder for the initial motion-only test, load plain paper under both pinch rollers, place the rollers over the white-marked grit areas, and lower the rear levers to clamp the sheet. Powering on may perform automatic media sizing, so keep the carriage and rollers clear. Wait for the user to confirm that the warning clears before another motion test. The Windows cutter queue was checked again and contains no pending jobs.

Read the connected device's hardware IDs and Windows driver first. If it exposes a usable GCC printer queue, test that path. If it exposes the old `0F0B:000A` vendor interface without a queue, check its firmware's Common USB mode and the matching signed GCC driver; avoid installing a generic driver over another device. Keep the original dongle/software intact until the new workflow has a successful measured pen test and vinyl test.

The first generated design should be the asymmetric 40 × 20 mm shape, with a pen or blade holder removed. Confirm feed direction, orientation, and dimensions before cutting vinyl. Do not send any physical job automatically merely because the USB device has appeared.

### Later readiness and USB enumeration failure — 2026-11-06

The user reported movement that went beyond the paper, then reloaded a letter-size sheet (8.5 × 11 inches) and confirmed the cutter was on, green, and positioned. Whether that movement was a submitted job or automatic media sizing remains unresolved. The blade holder is installed; do not assume it has been removed. The user authorized another test. A planned 10 × 10 mm blade-up square, within 20 mm of the set origin, was stopped by the live-device check before any submission because the GCC device was absent. No additional test was sent.

After the user closed PEELRIOT and requested another attempt, Windows still had no present GCC VID_0F0B device. The previously verified physical connection (port 8, hub 3) instead enumerated as `USB\\VID_0000&PID_0002\\5&BE65D1A&0&8`, **Unknown USB Device (Device Descriptor Request Failed)**, problem code 43. The distinct port-17 Link in Compliance Mode error remains separate. No running PEELRIOT executable or workspace Python process was returned by the process check. The dedicated printer queue persists on USB002 and is empty; its existence does not establish a live USB connection.

Asked the user to leave the cutter powered on, disconnect its USB cable at the computer for about ten seconds, and reconnect directly to another computer USB port. Recheck the live GCC identity and USB print-monitor port mapping after reconnection; a new physical port can change USB002. Do not submit to the old mapping blindly. Current planned motion remains one small blade-up test, already authorized by the user, once the exact live destination is verified.

### User verified app output and recovered USB — 2026-11-06

The user clarified that an earlier PEELRIOT job successfully drove the cutter. That is physical evidence supplied by the user. The later Code 43 snapshots describe a separate USB failure. Following the cable move, Code 43 appeared on hub 3 port 7 and the user saw the printer offline. An administrator PnP restart of only the failed port-7 device restored the live GCC `0F0B:002A` device. The user then saw the printer idle.

The USB002 monitor registry still records the old port-8 instance, even though the present `USBPRINT` child ending in `&USB002` has the live port-7 GCC instance as its PnP parent. This live parent relationship verified the destination. The existing queue was online and empty. Submitted one 65-byte 10 × 10 mm blade-up check, Windows job ID 5, and the queue cleared. The physical response to this separate test has not been reported. See `research/letter-blade-up-test-20261106T212044Z.json`.

### Origin corner observed — 2026-11-09

The user ran a blade-up boundary job (paper mode) for lettering placed at the lower-left of the app's 200 × 300 mm sheet and watched the carriage trace it at the **lower-right** of the material; the vinyl feeds along the sheet's long axis exactly as the app draws it. The machine origin is therefore the lower-right corner as the operator faces the cutter, with the across axis growing to the left and feed growing away from the operator. That is a 90° rotation of the editor frame, not a reflection, so lettering should come out readable without any mirroring.

Change made the same day: `prepare_job` now emits `across = (width − x) × 40` (previously `x × 40`); feed is unchanged. The canvas origin marker moved to the lower-right corner and the README tells the user to set ORIGIN at the lower-right of the entered area. Still unverified: the asymmetric 40 × 20 mm pen test, which confirms placement and handedness in one pass.

### First vinyl cut, blade pressure, sheet orientation — 2026-11-09

After the rebuild with the lower-right origin, the user cut vinyl. Lettering placed at the lower-right of the app's 200 × 300 mm sheet came out at the front-right of the machine ("dead right"), so **placement is now confirmed**. Two things followed:

1. **Too much pressure.** The blade cut into the backing at the cutter's saved force. The user asked for an adjustable pressure. Sources already in `research/` were checked before adding it: SignCut's `gcc.xml` names `FS` as the force command and `VS` as velocity for the Bengal model; `Profile1.xml` (PlotCalc) lists forces 10–400 in steps of 10, matching the manual's 0–400 g (default 80 g). A strings pass over GCC's own `VLCD2.exe` (Delphi, read-only, not run) shows it sends plain HP-GL for its test pattern (`VS30;SP1;PR;PU0,0;`, `PD0,0,…`, `PU;`, `OH;`) and GCC **dot commands** for stored settings: reads `.R1:` `.R3:` `.R4:` `.R5:`, writes `.C1;0;:` `.C1;16;`…`.C1;22;` (beside the strings "Light" / "Heavy", so likely offset or force presets), `.C6;0;` `.C6;1;` `.C6;2;:`, and `.D6;`. `prepare_job` now emits `FS<grams>;` after `PA;PU;` only when the user enters a pressure (10–400 g, cut mode only); nothing else changed. **Unverified:** whether this firmware honours `FS` inside a RAW job and whether it persists after the job. If the next cut is unchanged, the firmware ignores inline `FS` and the dot-command route (vendor USB interface, `usbapi.dll`) is the lead. The vendor driver installer (`Cutter_Plotter_driver_USB_V2.30-03.exe`) is compressed, so its strings were noise.
2. **Sheet orientation.** The user's material lay 300 mm along the front of the machine and 200 mm in travel, but the sheet was entered as width 200 / length 300. The axis mapping is right; the field names were not clear enough. Labels now read "Width · along the front" and "Length · vinyl travel", the hint names the front-right origin, and a ⇄ Swap button exchanges the two values.

Open question put to the user: does the lettering read normally, upright, as they face the machine? A yes confirms handedness without the pen test.

### Cutting speed exposed — 2026-11-09

The user asked for a speed control beside pressure. The manual's VLCD page for the Bengal lists Force, Media Weight, Offset, Poll Size, Quality, Smooth, Media Type, Auto Unroll and Scaling, but no speed. The unit therefore rests on two other sources: SignCut's profile names `VS` for the Bengal, and PlotCalc's profile lists speeds 10–420 in steps of 10, where 420 per axis is the spec sheet's 600 mm/s diagonal (420 × √2 ≈ 594), so the value is taken as **mm/s**. VLCD2's own test pattern begins `VS30;`. `prepare_job` emits `VS<n>;` after `FS` only when a speed is entered, cut mode only. Unverified until a cut: that the firmware honours inline `VS`, and that its unit is mm/s rather than cm/s. If a low value produces no visible slowdown, cm/s is the next hypothesis.

User report, same day: the working blade pressure for the current adhesive vinyl is **70 g** (entered in the app). Whether that number is what the firmware applied, or the cut simply looked right at that setting, was not separated; it is the value to start from.

### Pressure and speed confirmed — 2026-11-09, 12:55

The user cut adhesive vinyl with the 12:48 build and reported: "75 AND 300 seems to be the money spot. perfect cutting." Blade pressure 75 g (`FS75;`) and speed 300 mm/s (`VS300;`), both sent inline after `PA;PU;` in a RAW job through the Windows queue. This settles the two open questions from earlier today: the firmware **honours inline `FS` and `VS`**, and 300 produced a clean cut at a pace the user accepted, so the mm/s reading of `VS` stands (300 cm/s would exceed the machine). The dot-command route is no longer needed for force or speed. Handedness was not stated in words, but lettering that cuts "perfect" and is not reported mirrored reads upright; the asymmetric pen test remains the formal confirmation. Commissioning is effectively complete: placement, feed direction, force and speed are all observed on real material.

### USB cable fault, port moves and a lying connection dialog — 2026-11-09, 15:31–15:50

The user reported "suddenly its not cutting.. it sent to the queue but its just sitting there", then "i touch the cable barely and its connecting and disconnecting", then moved the cable twice and ended on a direct (non-hub) port. Windows' view, read while it happened:

- The job (1540 bytes, `PEELRIOT — cut`, 15:31:24) sat on the queue with zero pages printed. The cutter interface had re-enumerated at 15:31:39, fifteen seconds *after* the send, as a new instance `USB\VID_0F0B&PID_002A\6&1FA74EB7&0&6` under a different root hub (`Port_#0006.Hub_#0004`), that is, a different physical socket. Windows created `USB003` for it. The queue stayed on `USB002`, whose device (`5&BE65D1A&0&8`) was now a phantom, and Windows set the queue's *work offline* attribute. Three earlier GCC instances (`5&BE65D1A&0&1`, `&7`, `&8`) were all phantoms behind `USB002`.
- Each further cable move produced another instance. The last, `5&BE65D1A&0&11` (direct port 11 on the first controller), got a present `USBPRINT\UNKNOWNPRINTER\6&8A78424&0&USB002` child whose `Device Parameters\PortName` is **USB002**, while the USB print monitor's registry (`Monitors\USB Monitor\Ports\USB002\Device Id`) still named the old port-8 instance. **The monitor registry goes stale when Windows reuses a port name; the present USBPRINT child's PortName, together with its PnP parent, is the live link between queue and device.** The 2026-11-06 entry above had already seen this ("USB002 monitor registry still records the old port-8 instance") without drawing the rule.
- Repairs applied by hand, each unelevated (the queue's DACL grants the user full control): `Remove-PrintJob` on the waiting jobs (ids 8 and 9; 6 had already gone), `Set-Printer -PortName` to the live port (USB003, later back to USB002), and `Set-CimInstance WorkOffline=$false`, which Windows does not clear by itself once the port has changed. Waiting jobs were cancelled rather than released: a job waiting on a dead port fires the moment that port comes back, long after the user has walked away, and the app's own rule is that a failed transfer is prepared again, never retried implicitly.
- The app's connection dialog claimed "Cutter queue found" and listed an "OK" USB device throughout. The label only meant that a queue with GCC in its name exists; the "device" was the queue's own `SWD\PRINTENUM\{…}` software node, which matched the `FriendlyName -match 'Bengal|GCC'` filter and is always OK. The user: "then your app is lying." Correct.
- `tools\Connect-Cutter.ps1 -CheckOnly` stopped at "A queue with this name already points to a different port or driver", the right symptom and no help.
- Still present and separate: `Unknown USB Device (Link in Compliance Mode)` on `Port_#0017.Hub_#0003`, arrived 11:41, a USB 3 link that failed training. Not the cutter.

Changes made the same afternoon (`bengal/devices.py`, `/api/repair`, the connection and cut dialogs): discovery joins `Get-Printer`, `Get-PnpDevice -PresentOnly` (GCC interfaces, their USBPRINT children with PortName and parent, and failing USB devices) and the monitor registry as a fallback, and states one of: connected on USBnnn / cutter moved to USBnnn while the queue still points to USBmmm / no cutter on USB / cutter present but no queue. `send_raw` refuses to queue bytes when no GCC device is present or the queue's port has nothing behind it. **Repair connection** (`repair_queue`) cancels jobs waiting on the dead port, moves the queue to the live port and clears work-offline; it never sends. The physical cause, a USB cable that disconnects when touched, is the user's to replace; the app now survives it.

## 2026-11-12 — file locations

No hardware was touched. The vendor files this log names by bare file name (`Profile1.xml`, `GCC Bengal BN-60.svg`, `scpro2-01490.exe`, the WinPlotCalc zip, `manual-extracted.txt`) were moved from the project root to `research/vendor/`. Earlier entries are left as written.

### Per-square pressure matrix: no visible difference — 2026-11-13, 15:48

First job from the 0.4.0 build. The stored job (history id `20261113-154828-532bbf`, 26 paths, 5,371 bytes) began `PA;PU;FS82;VS350;` and carried `FS72;`, `FS92;`, `FS102;` and `FS62;` before the squares for those pressures, with `FS82;` restored between them and at the end. The user's report: all five squares "peeled off fine", and on the backing paper the 102 g square and the 62 g square "look the same".

What this does and does not show:
- The commands were in the bytes handed to the queue. That is read from the stored job, not assumed.
- It does **not** show that the firmware applied them. A 62 to 102 g spread may sit inside the range this vinyl tolerates, or the firmware may ignore `FS` once cutting has begun, or it may ignore inline `FS` altogether and cut at its saved force.
- It also weakens the 2026-11-09 entry above. "Pressure and speed confirmed" rested on a cut that looked right at `FS75;`, after a cut at the saved force had gone into the backing. The note written that same day said the two readings "were not separated". They still are not: no cut so far has shown two different inline `FS` values producing two different results.

The experiment that separates the three cases, agreed as the next step:
1. One job, wide spread: the matrix from 20 to 140 g. If the 20 g square does not cut through and the 140 g square scores the backing, `FS` is honoured between paths.
2. If all squares again look alike: a single test square sent alone with the job pressure set to 20 g. If that cuts through like the rest, inline `FS` is not honoured at all and force is whatever VLCD stored (default 80 g); the dot-command route recorded on 2026-11-09 (`.C1;...`) would then be the only software way to set it, and it is not implemented. If it does not cut through, `FS` works at the start of a job only, and the matrix should be sent as one job per pressure with the operator starting each.
