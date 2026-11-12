# PEELRIOT — handoff, 2026-11-09 15:56 (SCANNING)

Written before a PC restart. Read `CLAUDE.md` first (commands, architecture, send-path rules), then this, then `docs/CONNECTION-RESEARCH.md` for the dated hardware log.

## State

- Source and the packaged build agree: `dist\PEELRIOT\PEELRIOT.exe` was built **15:53** from the current source. The owner opens **one icon**, `PEELRIOT.lnk`, which runs that exe. Any later source change needs a rebuild, and the rebuild fails while the exe is open (`tasklist | findstr PEELRIOT`).
- 67 tests pass (`python -m pytest tests` from the venv, ~9 s). `tests/frozen_check.py`, which also imports PDF, DXF and HP-GL, outlines text in all three plus SVG, and runs a two-colour trace, passes against the 15:53 exe.
- Git repository since 2026-11-12: private GitHub repo `rustyorb/kuttr`, branch `main` (see the last addendum).
- Cutter: GCC Bengal BN-60 on queue **PEELRIOT - GCC Bengal BN-60** (Generic / Text Only, RAW). Its port is whatever `USB00n` Windows gave the current device instance (USB002 at 15:50, after USB002 → USB003 → USB002 during the cable trouble below). The owner has cut vinyl with it today and reported **75 g / 300 mm/s as "the money spot, perfect cutting"**, which confirms inline `FS` and `VS` work. Commissioning is done on real material; only the formal pen test (handedness, measured size) is outstanding.
- **His USB cable is faulty**: "i touch the cable barely and its connecting and disconnecting." Replacing it is his; the app now survives the port moves it causes.

## Done today (all verified in tests and against the dev server)

1. **Origin is the lower-right corner** of the sheet as the operator faces the machine. `prepare_job` now emits `across = (width − x) × 40`, feed unchanged. Confirmed by a real cut: lettering at the app's lower-right came out front-right.
2. **Zoom and pan**: wheel zooms at the cursor (1× to 16×), drag empty sheet to pan, toolbar − / + / fit, keys `-` `+` `0`.
3. **Blade pressure** (`FS<grams>`, 10–400) and **Speed** (`VS<mm/s>`, 10–420) fields under THE MATERIAL. Empty = nothing sent, cutter keeps its stored value. Cut mode only; boundary jobs never send them. The owner's working pressure on the current adhesive vinyl: **70 g**.
4. **Sheet fields** renamed "Width · along the front" / "Length · vinyl travel", hint names the front-right origin, **⇄ Swap** exchanges them. His material lies 300 along the front × 200 travel.
5. **Corner handles scale** (proportional by default, Shift flips), **rotate handle** above the selection turns to any angle (Shift snaps 15°). Rotation is baked into the polylines; no rotation property.
6. **Off-sheet artwork** is always in view; the readiness line and object list name the object and its direction ("TEST is below the dashed margin"). Sheet changes and Swap warn when something falls outside.
7. Build script tolerates PyInstaller's stderr log under captured output. Manual rebuild that always works, from Git Bash in the project folder:
   ```
   ./.venv/Scripts/python.exe tools/make_icon.py && ./.venv/Scripts/python.exe -m PyInstaller --noconfirm --windowed --name PEELRIOT --icon assets/peelriot.ico --add-data 'web;web' --add-data 'Manual_bengal_en.pdf;.' --collect-all webview --collect-submodules fontTools --collect-all pymupdf --collect-all ezdxf --hidden-import cv2 --hidden-import shapely app.py > build-peelriot.log 2>&1
   ```
8. **Line shape** (Shape → Line): a 50 mm open path; Width is its length, the rotate handle its angle. `validateProject` accepts a zero height (or width) so a line survives a save/load; only a 0 × 0 object is rejected. Added after the restart for the speed test (three lines at empty / 100 / 300).
9. **Vector formats** (`bengal/formats.py`, `/api/import/vector` with name + base64): PDF and PDF-compatible AI via PyMuPDF 2.1 (first page, page background dropped, text and images reported as skipped), DXF via ezdxf 1.4.5 (model space, INSERT/DIMENSION exploded, units honoured, off/frozen layers skipped, binary DXF too), HP-GL by a small parser (PA/PR/PU/PD, AA/AR/CI arcs, labels skipped; SC and PE refused with the reason). DXF and HP-GL are y-up and get flipped. A `.plt` written by `prepare_job` reimports at size. Build line gained `--collect-all pymupdf --collect-all ezdxf` (no hooks exist); dist is 345 MB.
10. **Trace upgrade**: threshold Auto (Otsu split, shown as the midpoint of the class means), source Automatic / dark / light / opaque (transparent PNGs detected), Soften edges (blur + bilinear upscale before thresholding; a plain blur-and-threshold is still pixel-locked, a test caught that), Ignore specks under N mm, and **Colors 2–6**: k-means layers, background by border vote left uncut, one object per colour placed aligned (`addLayers`), filled with its colour on the canvas, `color` kept through save/load. Sliders auto-update after 350 ms.
11. **Text inside files is outlined** (his "what is text in files?" → "yes.. do that"). PDF: `formats._pdf_glyphs` walks MuPDF's `get_svg_image(text_as_path=True)` (glyph `<path id="font_…">` defs + `<use transform>`), so lettering uses the PDF's embedded fonts and needs nothing installed; invisible OCR text is not emitted. SVG: `geometry.FontFinder` matches family/weight/style to installed fonts, normalising PDF/CSS name mangling, generic families → Windows fonts, nothing found → Arial with a warning naming the substitution; `outline()` composes the whole font→user→px→mm→transform chain into one pen matrix. DXF: `ezdxf.addons.text2path` for TEXT/ATTRIB and `MTextExplode` into a scratch block of the same document for MTEXT. The old "text was skipped" warnings are gone; the `<text>` rejection test case was removed.
12. **Hidden objects / layer cutting** ("the other one"): `o.hidden` kept in the project file; `visibleObjects()` feeds `allPaths()` and `outsideList()`, so hidden objects leave the job, the exports, the margin check and the readiness count; they draw faded and unclickable, and vanish in cut view. Eye button per object row, `H` key on the selection, and colour chips above the list (shown when two or more `color` values exist; one chip per colour plus "Plain" and "All") that isolate one trace layer. All hidden → "Everything is hidden. Show a layer to cut it." and the preview is disabled. Verified by a scripted browser probe that restored the autosave afterwards.
13. **Truthful connection status and Repair connection** (15:31–15:53, after "then your app is lying"). A flaky cable re-enumerated the cutter three times; each time Windows assigned the new instance a `USB00n` port and the queue stayed on the dead one with work-offline set, so jobs sat at zero pages while the dialog said "Cutter queue found" next to an "OK" device that was the queue's own `SWD\PRINTENUM` node. `bengal/devices.py` now has `assess(printers, present, ports)`: present GCC interfaces, their `USBPRINT` children (child `PortName` + PnP parent = the live link; the USB Monitor registry is stale after Windows reuses a port name, so it is only the fallback), failing USB devices as `faults`. Each queue gets `portLive`; `cutter` says present / ports / moved. `send_raw` refuses (before `OpenPrinter`) when no cutter is present or the queue's port is dead. `repair_queue` (`POST /api/repair {printer}`) cancels the queue's waiting jobs, `Set-Printer -PortName` to the live port, clears work-offline via CIM; never sends; worked unelevated (the queue's DACL grants the owner full control). UI: top bar reads "Cutter on USB002" / "Cutter moved · repair" / "Cutter not on USB"; the connection dialog card carries the status line and a **Repair connection** button; the cut dialog refreshes devices when it opens, disables Send unless the cutter is live, and offers Repair / re-check inline. Verified: 10 new tests (`tests/test_devices.py` + a service test), real `discover()` on this machine (2.7 s), both dialog states rendered in the browser, frozen check PASS.

## Open / unverified

- **Handedness** was never stated in words, but 75 g / 300 mm/s lettering that cuts "perfect" and is not reported mirrored reads upright. The asymmetric pen test `test-jobs/first-pen-test.kuttr` is still the formal confirmation of handedness and measured size.
- Whether inline `FS`/`VS` **persist** in the cutter after a job is unknown and does not matter while every job sends them.
- Length cap is 3000 mm (app limit); the SignCut profile allows 25 000. Raise only if asked.
- Playwright is not installed in `.venv`; `tests/browser_check.py` has not been run since the UI changes. The trace dialog and the import paths were verified by scripted probes against the dev server instead.
- Layer cutting works by hiding; there is still no per-object lock or group. Hidden state is saved, so a reopened project may start with layers hidden (the count badge reads "1 of 3" when so).
- **Repair connection** was exercised by hand in PowerShell three times this afternoon (the same commands the button runs) and by unit tests with recorded Windows shapes; the button itself has not yet been clicked in the 15:53 exe during a real port move. The next time the cable drops, that is the test: the top bar should read "Cutter moved · repair", the dialog card should name both ports, and Repair should leave the queue on the live port with no waiting jobs.
- The faulty cable is still in use. Windows' separate "Link in Compliance Mode" device (hub 3 port 17, since 11:41) is not the cutter and is listed under USB details as a fault.
- Multi-page PDFs import page 1 only (warned). Illustrator files that are not PDF-compatible are refused with the fix named. SVG text uses installed fonts, so a design made with a font this PC lacks comes out in Arial (and says so); `textPath`, `dx`/`dy` runs and vertical text are not handled. ezdxf's first font scan in the frozen exe may take a few seconds on a fresh machine.

## Next

1. The owner's list: "lots more vector support. image trace. etc." Delivered: PDF/AI/DXF/HP-GL, the trace upgrade, text in files, hidden objects + colour chips. Likely next: EPS via Ghostscript if present, curve fitting for traces, per-material pressure/speed defaults, a font picker to re-font imported SVG text.
2. The formal pen test when he has a pen holder in.
3. Remember 75 g / 300 mm/s per material? Values already live in the project file and autosave; a per-material default table is the next step if he asks.

## How to verify after the restart

```
cd D:\_AI_PROJECTS\BN_60_PLOTTER
.venv\Scripts\python.exe -m pytest tests          # 67 passed
.venv\Scripts\python.exe tests\frozen_check.py     # PASS, exe exits
.venv\Scripts\python.exe -c "from bengal.devices import discover; print(discover()['message'])"   # the truth about the cutter right now
```
Dev server for browser checks: `.venv\Scripts\python.exe app.py --serve --port 8766`, then open `http://127.0.0.1:8766` (the service refuses `localhost`). It reads the **same autosave** as the exe (`%LOCALAPPDATA%\PEELRIOT\autosave.json`), so never edit in the browser while the exe is open; probe with `javascript_tool` and restore `state` from a JSON snapshot.

## Rules that bit today

- One icon. No alternative launchers; he asked "did you change that?" when one appeared.
- Rebuild only when the exe is closed; say "rebuilt, open your icon" when it is done.
- Never send a motion job without his explicit go-ahead for that job.
- A status word must be derived from the thing it claims. "Cutter queue found" rested on a queue *name*; the "OK" device was the queue's own software node. The owner: "then your app is lying." Measure the link (present interface → present USBPRINT child → its port) before showing green.
- Memory repo (`~/.claude/projects/C--Users-SCANNING/memory`): `project_peelriot.md` holds the project facts; pushed at 15:55 (`c447c1d`).


## 2026-11-12 01:10 — the name is kuttr

The owner: "branding and name is in. .peelriot is out." with his Figma file (key `5glgRdfsXPqIAJkdmb74q0`): a brand kit and a full app-screen mockup for **kuttr**.

**State.** The app is kuttr 0.2.0. `kuttr.lnk` opens `dist\kuttr\kuttr.exe`, built 01:08; 69 tests pass; `frozen_check` PASS. No hardware job was sent.

**Done.**
- Name: window, title, exe, shortcut, launcher script, log, token header, save format `kuttr`, extension `.kuttr`, data folder `%LOCALAPPDATA%\kuttr`. Still read: `.peelriot`, `.bengal`, formats `peelriot` and `bengal-cut`, autosave in `%LOCALAPPDATA%\PEELRIOT` then `BengalCut` (his last workspace opened from the PEELRIOT folder on first run).
- Artwork exported from Figma to `branding/kuttr/` and used unedited: header icon + wordmark, favicon, `assets/kuttr.ico` (kit's own 16/24/32 px icons, cream primary above that).
- Colour: orange is `#FF5A00`. First pass used the kit's olive neutrals; the owner: "its still got that green tint?" So every non-orange colour in `style.css`, `dark.css` and `app.js` was moved to near-neutral warm grey at the same lightness (mockup title-bar greys). A computed-style probe over every element found nothing green-leaning.
- Removed: `PEELRIOT.lnk`, `PEELRIOT.spec`, `assets/peelriot.ico`, `web/mark.svg`; `Launch PEELRIOT.vbs` became `Launch kuttr.vbs`.

**Not done, on purpose.**
- The mockup's layout (title-bar menus, tool rail, tabs, toolbar, status bar) and its extra controls. The owner: "i'm having features added to it. so. no worries there." Someone else may be editing `web/` at the same time; diff before a large front-end change.
- Fonts. The kit names Inter and IBM Plex Mono; neither is installed or bundled, so the UI still renders in Segoe UI. Bundling means downloading the font files, which needs his yes.
- Square UI edges (kit rule) are not applied; corners are still rounded.
- `dist\PEELRIOT` (the old build, about 345 MB) is still on disk. The Windows queue is still named `PEELRIOT - GCC Bengal BN-60` and works as is.

**Verify.** `.venv\Scripts\python.exe -m pytest tests` (69 passed); `.venv\Scripts\python.exe tests\frozen_check.py` (PASS); open `kuttr.lnk`.

**01:20 addendum.** The owner said yes to the fonts: Inter (variable) and IBM Plex Mono 400/500 are bundled in `web/fonts/` and load in the app (checked with `document.fonts`). Rebuilt 01:19; 69 tests pass; `frozen_check` PASS. Still open: square UI edges, the old PEELRIOT folder under dist.

**01:30 addendum, his ask: "please handle them, that's been a lingering issue from the past. folder messes".** Corners are square everywhere (every px radius set to 0; the three 50% status dots stay round), rebuilt 01:29, 69 tests pass, `frozen_check` PASS. Folder cleanup: deleted the old build outputs (`dist/PEELRIOT`, `dist/Bengal Cut`, `build/PEELRIOT`, `build/Bengal Cut`, about 610 MB), `build-peelriot.log`, `build-result.txt`, `assets/bengal.ico`, the root `__pycache__` and `Launch kuttr.vbs` (one icon rule). Moved the vendor downloads from the root to `research/vendor/` (`scpro2-01490.exe`, the WinPlotCalc zip, `Profile1.xml`, `GCC Bengal BN-60.svg`, `manual-extracted.txt`); `docs/CONNECTION-RESEARCH.md` has a dated note. Rule: the root holds source, docs, the manual and `kuttr.lnk`; downloads go in `research/vendor/`, build output only under `dist/kuttr` and `build/kuttr`.

**01:45 addendum.** His asks: "I think cutter is worthy of a house README", and "so peelriot old shit is gone correct?".
- README rebuilt in the house style with every earlier fact kept: hero (supplied wordmark + real workspace, app fonts), badges, a timelapse and four screenshots recorded from a real run by `tools/capture_readme.py`, an animated flow diagram that traces the real wordmark outline, features/controls/limits in details, FAQ. Render check: no broken images, all anchors resolve.
- Old-name sweep: fixtures are now `test-jobs/*.kuttr`; the PEELRIOT logo studies and naming doc moved to `branding/archive-peelriot/`; the dialog backdrop and the 8-digit colours the first pass missed are neutral. Rebuilt 01:44, 69 tests pass, `frozen_check` PASS.
- Still says PEELRIOT, on purpose or awaiting his word: the readers for old `.peelriot` files and the old autosave folder; the Windows queue `PEELRIOT - GCC Bengal BN-60` (shown in the connection and preview dialogs; renaming it is his call); the data folders `PEELRIOT` and `BengalCut` under LOCALAPPDATA.
- Not a git repo, so no topics; visibility is his call if it becomes one.

**01:52 addendum.** His ask: "put that in figma too?" The README is now a board in his Figma file (key `5glgRdfsXPqIAJkdmb74q0`, frame "kuttr — README", node `44:2`, right of the brand kit): editable text and his own wordmark vector, with the recorded screenshots, a three-frame filmstrip and the flow diagram as images. Figma shows only a GIF's first frame on canvas, hence the filmstrip.

**09:31 addendum (2026-11-12).** The owner looked for the repo on GitHub; there was none. On his "Yes, private":
- `git init`, first commit of 83 files, pushed to the private repo `rustyorb/kuttr` (branch `main`). 20 topics set, none a language or framework.
- Kept out by `.gitignore`: `research/vendor/` (GCC installers, 343 MB), `research/gcc-driver-unpacked/`, `research/*.pdf`, build output, the venv. The bundled `Manual_bengal_en.pdf` is in the repo because the app serves it at `/manual`; it is GCC's document, so take it out before the repo ever goes public.
- The owner's name is out of `CLAUDE.md` and `HANDOFF.md` ("the owner"). Sweep for names, machine paths and keys was clean.
- Verified: visibility PRIVATE, README renders through the GitHub API with all eight local images present.
