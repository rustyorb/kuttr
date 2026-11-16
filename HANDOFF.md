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

## 2026-11-13 — kuttr 0.3.0, the feature wave

The owner: "now i want to blow kuttr out with feature mania." Built without a question round; the slate was my call.

**State.** Source is 0.3.0. 79 tests pass. Every new tool was run by script in the sandboxed dev server (`kuttr-sandbox`, port 8768, data in `build\devdata`; his autosave was not touched). No hardware job was sent. Nothing is committed. See the end of this section for the build and frozen-check result.

**Added.**
- `bengal/ops.py` (pure): subtract / intersect / exclude, offset (outline, inset, line to stroke), break apart, simplify, hatch, bend. Endpoints `/api/boolean`, `/api/offset`, `/api/split`, `/api/simplify`, `/api/hatch`; `/api/text` takes `bend`.
- Arrange: align ×6 and distribute ×2 (to the selection, or to the margin for one object), group / ungroup, lock, solo, show all, duplicate, copy / paste, send back / bring forward, rename, snapping with guide lines, Pack toward the origin corner.
- Create: shape library with parameters (line, rectangle + radius, ellipse, polygon, star, heart, arrow, ring), lettering that reopens on double-click and bends along an arc with a live preview, paste a picture or SVG from the clipboard, several files per drop.
- Production: weeding lines (`state.weedLines`, only through clear bands), registration marks for colour layers (the "Marks" chip), "Remember for this material" (`settings.json`), vinyl-length and time estimate in the readiness line and the cut dialog, job history (`history.jsonl`, History button), a shortcuts dialog.
- Ctrl+D is now Duplicate; Copies stays on its button. The Weld button moved from the bar under the sheet to SHAPE TOOLS in the right panel.

**Not verified.**
- No screenshot: the app window was hidden and the pane would not draw. Layout was measured by script instead (nothing clipped at 1280 × 720; the right panel scrolls, 1124 px of content in a 414 px pane at that height).
- Clipboard paste, the double-click handlers and a real pointer drag with snapping were not exercised by hand; `moveDrag` was called directly.
- `tests/browser_check.py` and `tools/capture_readme.py` were updated for the new shape dialog but not run (Playwright is not in `.venv`). The README screenshots and timelapse predate this wave.
- Weeding lines and registration marks have not been cut on vinyl.

**Next candidates.** Pressure test strip (needs per-path `FS`, a send-path change, so his call), tiling for jobs longer than the sheet, QR codes, node editing, a pen tool, cut-order travel optimisation, the Figma mockup's layout.

**Build.** `dist\kuttr\kuttr.exe` rebuilt 2026-11-13 12:19 from this source; `tests/frozen_check.py` PASS against it, now also covering offset, hatch, break apart, bent text, weeding lines, settings and history.


## 2026-11-13 afternoon: kuttr 0.4.0, "do all the waves"

The owner pasted another agent's list of 20 features and said: "start on and do all the waves.. fuck it." and "one other thing i would just like.. for me.. to add. is a big ole library of legit svgs, eps', dxf's pulled in from the internet.. not you sitting around for hours mathing it."

**State.** Source is 0.4.0. 94 tests pass. Every new tool was run by script in the sandboxed dev server and the workspace and library dialog were seen in screenshots (`build/kuttr-0.4-workspace.jpg`, `build/kuttr-0.4-library.jpg`). No hardware job was sent. Nothing is committed. Build and frozen-check result: see the last line of this section.

**Built, by the list's numbers.**
- 1: in-app HP-GL viewer, output scale correction. 3: preflight, travel in the animation and the summary. 12: stored jobs, open / save .plt / send again from a path. 14: four cut orders.
- 10: panels. 11: a box per object. 15: overcut, passes, perforation, bridges (also 16), preflight warnings for small pieces and sharp corners.
- 4, 5, 13: per-object pressure and speed, the test matrix with "click the best", the 100 mm size check, the detail test, presets that also hold passes and overcut, four more materials with starting points for the matrix.
- 9: raster true-shape nesting, remnants. 17: names from a list or CSV, QR codes. 19: vinyl, cost and blade metres in History. 20: watch folder, `--convert`.
- 2: the Console dialog. 6: SVG colour layers, EPS through Ghostscript when present. 7: point editing, close paths. 8: point count in the trace dialog. 18: sheet-sized print SVG.
- The library: 18,533 SVGs in seven packs (game-icons CC BY 3.0, Material Design Icons Apache-2.0, Font Awesome Free solid CC BY 4.0, Bootstrap MIT, Phosphor fill MIT, Tabler filled MIT, Maki CC0), 9.6 MB, each zip holding the publisher's licence.

**My calls, to confirm or reverse.**
- New jobs use the "nearest piece next" order instead of smallest-first. Holes still cut before their surrounds. The cut dialog has the selector.
- The starting pressures for the new materials (removable 70, HTV 85, reflective 140, laminate 130, cardstock 200, stencil 180 g) are general practice, not measured on this cutter. They only prefill the test matrix and a hint; nothing applies them to a job.
- Library is SVG only. I did not find EPS or DXF collections with licences as clear as these.
- segno 1.6.6 was installed into `.venv` for QR codes and pinned in `requirements.txt`.

**Not built, on purpose.** Serial / parallel output; software blade-offset compensation; a Bezier editor (paths are flattened at import; point editing works on the points); non-destructive weld; centerline tracing; barcodes; true optical print-and-cut; a queue with reordering; a plugin API; any console button that needs a machine command.

**Not verified.**
- Nothing new has been cut: per-path FS/VS switching mid-job, passes, overcut, the size correction, panels, bridges and weeding boxes are tested as HP-GL text only. The first test matrix on scrap is the real check that this firmware takes `FS` between paths.
- EPS import has never run: Ghostscript is not installed here.
- Real pointer use (dragging points, double-click to add or remove) was driven through the functions, not the mouse.
- `tests/browser_check.py` and `tools/capture_readme.py` were not run. README media predates 0.3.0.
- The right panel is long: about 1440 px of controls in a 560 px pane at 1440 × 900.

**Build.** dist/kuttr/kuttr.exe rebuilt 2026-11-13 13:50 from this source with the seven library packs inside; tests/frozen_check.py PASS against it, now also covering the library index and a library file, QR, nesting, and a job with travel order, two passes, overcut, duplicate removal and preflight.

**Orange edges (same day, after his screenshot).** His words: "I THOUGHT ALL the boxes, like inputs or clickables, had that orange outline?" In every committed version the orange edge appeared only on hover, focus and selection; at rest inputs were grey. Now every input and every boxed control has it at rest (`--edge`, 65 percent orange; full on hover and focus), appended to `web/dark.css`. Borderless controls (toolbar icons, the bar under the sheet, the three links under Preview) are unchanged. Seen in `build/kuttr-orange-edges.jpg`. The exe was open at the time, so dist is NOT rebuilt with this yet.

**My artwork (same day).** His words: "if there is no way to add new elements to the library cook that in as well. i have some stuff local somewhere i'd like to add." There was no way; now the Library has a "My artwork" pack kept in the kuttr data folder under `library`: Add files, Add a folder (with its subfolders), drop files on the open window, Save the selection, Open my folder, and an x on each of his tiles. SVGs are kept as they are after passing the importer; PDF, AI, EPS, DXF and PLT are stored as the cut paths they import to. Pictures are refused with the way round it (trace, then save the selection). 95 tests; run by script in the sandbox and seen in `build/kuttr-my-artwork.jpg`. Not exercised: the real file and folder pickers (the script called the same function the pickers call). dist is NOT rebuilt with this or the orange edges: kuttr.exe was open.

**Rebuilt 2026-11-13 (afternoon, second build).** dist/kuttr/kuttr.exe now carries the orange edges and My artwork; tests/frozen_check.py PASS against it.

**Test pieces no longer land on artwork (same day).** His words: "when you do the calibration and it add it to the sheets its right over the kuttr graphic ... not sure if there is a fix." The matrix, the 100 mm square, the detail test and the Console test cut now go through `placeClear` (the nester, with everything visible as `blocked`, so the piece keeps its layout and lands in the nearest free spot to the origin corner) and `aloneOnSheet` (everything else is hidden from the cut while testing). Picking the best matrix square removes the matrix and un-hides what it hid (`state.calibration.hid`). With no room, the piece still goes to the corner and the artwork is still hidden. Run by script in the sandbox with lettering parked in the corner of a 200 x 300 sheet: no overlap, artwork hidden, artwork back after the pick.

**First real job from 0.4.0, and the dialog that would not close (same day, 15:48).** The owner cut the calibration matrix (62 to 102 g, 350 mm/s, 26 paths; it is in his real history.jsonl and jobs folder). Then: "the print window is still up. and i have no way of closing it." The cut dialog had grown taller than the window, its x had scrolled off the top, and after sending no button closed it (Esc did). Fixed: every dialog's title and x are pinned (`.dialog-head` sticky, `top:-30px` because the offset is measured from the content box); the cut dialog has a Close button that becomes a primary Done after sending. Also: the time estimate now says "at least", since it ignores acceleration, and the "which one weeded best" grid is laid out the same way round as the sheet (it listed 62 first while the sheet shows 102 on the left). Whether the squares cut progressively deeper, i.e. whether the firmware takes FS between paths, is still to be reported by him. dist is NOT rebuilt with this or the test-placement fix: kuttr.exe was open.

## Where it stopped, 2026-11-13 end of day (the owner left for the week)

**State.** Source and `dist/kuttr/kuttr.exe` agree (last build this afternoon, frozen check PASS). 95 tests. Everything is pushed to `rustyorb/kuttr` on main. The cutter works; the power-on cycling earlier was a pinch roller off its mark, fixed by hand.

**The one open question, and it matters: does this firmware obey `FS` at all?** See the last entry in `docs/CONNECTION-RESEARCH.md`. The 62 to 102 g matrix weeded alike and scored the backing alike. Do not describe pressure as "confirmed" until two different values have produced two different cuts. Next step is his, on scrap:
1. Calibrate, From 20, To 140, Steps 7, cut. If the 20 g square does not cut through, per-square pressure works and nothing needs changing.
2. If all alike: Blade pressure 20, Console, Add a test cut, cut that alone. Does not cut through: `FS` works at job start only, so send the matrix as one job per pressure with the operator starting each (not built). Cuts through as normal: inline `FS` does nothing, the pressure field and the whole calibration matrix are decoration, and the app must say so; the vendor's stored-setting dot commands are recorded but not implemented or confirmed.
Build nothing for this before the result: each case needs a different change.

**Also open.**
- He has no Desktop or Start-menu icon; the only shortcut is `kuttr.lnk` in the project folder. Offered once, unanswered.
- README screenshots and timelapse still show 0.2.0.
- `tests/browser_check.py` and `tools/capture_readme.py` not run since 0.2.0 (no Playwright in `.venv`).
- EPS import untested (no Ghostscript here). Real file and folder pickers for My artwork not clicked by hand.
- The right panel is long; nobody has complained yet.

**A trap for the next session on this PC.** Anything run from the assistant's shell that writes under `%LOCALAPPDATA%` lands in a shadow copy, and a shadowed file hides the real one. `kuttr.log` there is the shell's own (frozen checks), not the app's. Files only the real app wrote (`history.jsonl`, `jobs/`, `autosave.json`) do show through. Use Get-Printer / Get-PrintJob / Get-PnpDevice, or those real-only files, as evidence of what his app did.

## 2026-11-16 — Sharpie mode

The owner: "IMPLEMENT A SHARPIE INSTEAD OF CUTTER ADDON". Built without a question round on top of the existing `pen` material.

**State.** 106 tests pass. `dist/kuttr/kuttr.exe` rebuilt from this source; `tests/frozen_check.py` PASS. Run by script in the sandbox (`kuttr-sandbox`); his autosave untouched. No hardware job sent.

**Added.** Material "Draw with Sharpie / pen" shows Tip width (mm), Ink (Outline only / Fill solid / Fill + crisp edge) and an on-screen ink colour. `bengal/pen.py` fills each object with overlapping back-and-forth strokes kept half a tip inside the edge and chains them pen-down (a 60 mm square ring: 2 pen lifts, not 38). Cut lines view shows ink on paper at tip width; the cut dialog previews the real strokes and says to set Offset 0.000 on the panel. Proof image: `build/kuttr-sharpie-modes.png`.

**Not verified.** Nothing drawn on paper yet. Tip widths (Fine about 1.0, Ultra Fine about 0.5 mm) are nominal; he should measure a drawn line. Whether `FS` does anything is still the open question from 11-13, so the light-pressure advice depends on it. Holding a Sharpie in the BN-60 carriage needs an adapter; none is designed here.

**Next candidates.** Single-stroke (Hershey) fonts so lettering draws as one line instead of an outline; a pen-holder offset if his adapter puts the tip off the blade axis; multi-colour pen jobs that pause for a pen change per colour layer.

## 2026-11-16 (later) — single-line fonts

The owner picked "Yes, single-line fonts" after the Sharpie mode.

**State.** 115 tests pass. `dist/kuttr/kuttr.exe` rebuilt from this source with the font files inside; `tests/frozen_check.py` PASS, now also covering the eleven single-line faces, a line of single-line text and a filled pen job. Run by script in the sandbox. No hardware job sent.

**Added.** Eleven Hershey stroke faces (Sans, Sans bold, Times, Times italic, Times bold, Script, Script bold, Cursive, three Gothics) at the top of the Typeface list under "Single line". On the pen material new lettering starts in Single line · Sans. Letters are open paths, so "Fill solid" leaves them as drawn lines while outline artwork beside them is filled. Height, letter spacing, new lines and Bend work as for outline fonts. Sample sheet: `build/kuttr-single-line-fonts.png`.

**My calls.** Fonts fetched from `kamalmostafa/hershey-fonts` with `gh` (SearXNG was down: network error), committed with their licence since they total about 70 KB. Roman simplex / duplex left out as near-copies of Sans. "duplex" faces are named "bold": two close parallel strokes that a Sharpie merges into one heavy line.

**Limits.** Plain English letters, digits and punctuation only (ASCII 32 to 126); accented letters are refused by name. No kerning beyond each glyph's own left and right edge. A "bold" face at small sizes with a wide tip will blob; at large sizes with a fine tip the two strokes show as separate lines.

**Not verified.** Nothing drawn on paper. The dialog was driven by script, not by hand.

**Same day, 13:20: "HOW DO I CHANGE TO SHARPIE MODE??" then a screenshot and "MATERIALS?"** His right panel was scrolled past THE MATERIAL, so the dropdown was out of sight. Fix: the material label over the sheet (top left of the canvas) is now boxed in orange with a chevron and opens the material list where it stands; picking there also scrolls the right panel back to the top so the Sharpie controls show. Switching to the pen while a vinyl pressure above 60 g is still set now says so. The ink colour swatch is a small square, not a full-width bar. Checked in the sandbox by script and screenshot. dist is NOT rebuilt with this: kuttr.exe was open (PID 14952, started 13:09).

**Rebuilt 2026-11-16 13:36.** He closed kuttr on request. dist/kuttr/kuttr.exe now carries the material picker over the sheet, the pen pressure warning and the small ink swatch; tests/frozen_check.py PASS against it. Source and dist agree.
