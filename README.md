<p align="center"><img src="docs/readme/hero.webp" alt="kuttr: vinyl and vector studio for the GCC Bengal BN-60. The wordmark beside the real workspace." width="100%"></p>

<p align="center"><em>Precision tools. Maker attitude.</em></p>

<p align="center">
A local Windows desktop workshop for the <strong>GCC Bengal BN-60</strong> vinyl cutter.<br>
Import, trace, lay out, preview, cut. No account, no subscription, no dongle, no cloud.<br>
Version 0.4.0. Commissioned on real vinyl.
</p>

<p align="center">
<img src="https://img.shields.io/badge/version-0.4.0-ff5a00?style=for-the-badge&labelColor=111111" alt="version 0.4.0">
<img src="https://img.shields.io/badge/cutter-GCC%20Bengal%20BN--60-f2ede2?style=for-the-badge&labelColor=111111" alt="cutter: GCC Bengal BN-60">
<img src="https://img.shields.io/badge/output-HP--GL%20over%20RAW-9b9b93?style=for-the-badge&labelColor=111111" alt="output: HP-GL over a RAW queue">
<img src="https://img.shields.io/badge/runs-local%20only-ff5a00?style=for-the-badge&labelColor=111111" alt="runs local only">
<img src="https://img.shields.io/badge/tests-69%20passing-f2ede2?style=for-the-badge&labelColor=111111" alt="69 tests passing">
</p>

<p align="center">
<a href="#open-the-app">Open it</a> ·
<a href="#watch-a-job-come-together">Watch</a> ·
<a href="#how-it-works">How it works</a> ·
<a href="#a-look-around">Tour</a> ·
<a href="#first-connection">First connection</a> ·
<a href="#what-it-does">Features</a> ·
<a href="#questions">Questions</a> ·
<a href="#for-tinkerers">Tinkerers</a>
</p>

<p align="center"><img src="docs/readme/divider.svg" alt="" width="100%"></p>

## Open the app

Double-click **kuttr.lnk** in this folder. The application lives in `dist\kuttr\kuttr.exe`; keep its `_internal` folder beside it. No Python installation, account, subscription, license dongle, or network connection is needed to use the packaged editor. The desktop window requires Microsoft's Edge WebView2 runtime (present on this computer).

<p align="center"><img src="docs/readme/divider.svg" alt="" width="100%"></p>

## Watch a job come together

<p align="center"><img src="docs/readme/timelapse.gif" alt="A real session: an SVG wordmark is imported and sized, lettering is added, a star is repeated, and the cut preview opens." width="100%"></p>

<p align="center"><sub>A real run of the app, recorded by <code>tools/capture_readme.py</code>: a vector file through the real file input, lettering outlined from an installed font, a repeated shape, then the cut preview. Nothing staged, and nothing sent to the cutter.</sub></p>

<p align="center"><img src="docs/readme/divider.svg" alt="" width="100%"></p>

## How it works

<p align="center"><img src="docs/readme/flow.svg" alt="Import, one geometry in millimetres, prepare an HP-GL job, send it by id to the RAW queue, cut on the BN-60." width="100%"></p>

Every importer ends in the same thing: polylines in millimetres. The editor moves and scales those, the generator turns them into HP-GL at 40 units per millimetre from the machine's lower-right origin, and one function writes the stored bytes to the GCC queue, once.

This is the whole job for a 20 mm square at 75 g and 300 mm/s, straight from the generator:

```
PA;
PU;
FS75;
VS300;
PU3600,3600;
PD3600,2800,2800,2800,2800,3600,3600,3600;
PU;
PU0,0;
```

<p align="center"><img src="docs/readme/divider.svg" alt="" width="100%"></p>

## A look around

<table>
<tr>
<td width="50%"><img src="docs/readme/workspace.png" alt="The workspace: object list, measured sheet with rulers and the machine origin, selection fields and the readiness panel."><br><sub><b>The sheet.</b> Actual size in millimetres, the machine origin marked lower-right, and a readiness line that says whether the job fits.</sub></td>
<td width="50%"><img src="docs/readme/cut-preview.png" alt="Cut preview dialog with the outlines, artwork size, path count, path length and the destination queue."><br><sub><b>Preview before the blade.</b> Outlines, size, path length and where it is going. Send stays locked until you tick that the material is loaded.</sub></td>
</tr>
<tr>
<td width="50%"><img src="docs/readme/trace.png" alt="Trace dialog: the source image beside its silhouette, with threshold, smoothing, softening and speck controls."><br><sub><b>From image to vinyl.</b> Automatic threshold, edge softening, speck removal, and up to six colour layers.</sub></td>
<td width="50%"><img src="docs/readme/connection.png" alt="Connection dialog showing the GCC queue and that a cutter is connected on its USB port."><br><sub><b>An honest connection.</b> It says connected only when a live cutter sits behind the queue's port. The queue here still carries the app's earlier name.</sub></td>
</tr>
</table>

<p align="center"><sub>Screenshots are from the same recorded run, at 1.5x, on the machine the cutter is plugged into.</sub></p>

<p align="center"><img src="docs/readme/divider.svg" alt="" width="100%"></p>

## First connection

1. Connect the Bengal to this computer by USB and switch it on. Click **Connect cutter → Refresh USB**. Scanning sends no cutter commands.
2. The top-bar button reads **Cutter on USB00n** only while a live cutter sits behind the queue's port. If the dialog says the cutter **moved** to another port (it happens whenever the cable goes into a different socket or hub, and every time a flaky connector reconnects), click **Repair connection**: jobs waiting on the dead port are cancelled, the queue is moved to the live port and taken back online. If it says **no cutter on USB**, Windows sees nothing at all, so the cable, the socket or the power switch is the problem. A queue being listed never proves the cutter is responding, but a port with nothing behind it is now called out instead of swallowing the job.
3. The supplied SignCut profile identifies a legacy direct USB interface (`VID_0F0B`, `PID_000A`) that may not expose a printer queue. GCC also documents a **Common USB mode** for the Bengal. See [connection research](docs/CONNECTION-RESEARCH.md) before changing the mode or installing a driver. Do not install random replacement USB drivers.
4. Load scrap material, set the origin, return the cutter online, and enter the usable space between the rollers. The app does not yet query the measured media dimensions.
5. In **First cut guide**, add the 40 × 20 mm pen-test shape. Use a pen, or remove the blade holder for a movement check. The shape appears near the origin. Preview before sending. Check the physical size, orientation, and direction of feed; the app has an axis switch in connection settings.
6. Use the machine's CUT TEST to verify the saved blade pressure/offset on a scrap. The app preserves the blade offset. Blade pressure and speed can be entered under **The Material**, or left empty to keep the cutter's saved values. Once the pen and blade tests work, send a small vinyl job.

**Commissioned on real material, 2026-11-09.** Placement (lower-right origin), feed direction, inline blade pressure (`FS`) and speed (`VS`) were all observed on the BN-60 cutting adhesive vinyl; the owner's working values on that vinyl are 75 g and 300 mm/s. The 40 × 20 mm asymmetric pen test is still the formal check of handedness and measured dimensions; nothing in use so far has suggested a mirror or scale error.

<p align="center"><img src="docs/readme/divider.svg" alt="" width="100%"></p>

## What it does

<details open>
<summary><b>Everything that works today</b></summary>

- Dark desktop interface with a measured cutting mat and actual-size artwork.
- Import SVG paths and shapes, including transforms, curves, and physical units.
- Import PDF and PDF-compatible Illustrator (.ai) files at physical scale (first page; lettering is outlined from the fonts inside the file, placed images are reported and skipped), DXF files (model space, blocks exploded, drawing units honoured, hidden layers skipped) and HP-GL `.plt` files (PU/PD/PA/PR moves, arcs and circles).
- Trace PNG/JPG/WebP artwork: automatic or manual threshold, dark / light / opaque source (PNG transparency is detected), edge softening, speck removal, and 2–6 color layers that arrive as separate aligned objects with the background left uncut.
- Outline lettering using installed Windows fonts. Size, position, rotate, flip, and duplicate artwork.
- Text inside imported files becomes cut outlines: PDF lettering from the PDF's own fonts, SVG and DXF text from the closest installed font, with every substitution named.
- Lettering stays editable: double-click it to change the words, the typeface or the spacing, and bend it along an arc (arch or smile, up to a full circle) with a live preview.
- A shape library with real dimensions: line, rectangle with a corner radius, ellipse, polygon, star, heart, arrow and ring. A line is a single open cut: Width is its length, the rotate handle sets its angle.
- Shape tools: weld, subtract, intersect and exclude; offset to draw a sticker outline, a shadow layer or an inset (a line grows into a stroke); break apart into separate pieces (letters keep their counters) and combine; simplify to drop needless points; hatch fill for pen drawings.
- Arrange: align and distribute, group, lock, solo, duplicate, copy and paste, edges and centers that snap with guide lines, and **Pack**, which pushes everything against the origin corner to save vinyl.
- Paste a picture or SVG straight from the clipboard, and drop several files at once.
- Repeat selections in rows and columns.
- Mirror heat-transfer jobs, add a weeding border with optional weeding lines (placed only in bands no artwork touches), and check cut paths in an animated preview.
- Registration marks for layered vinyl: three small squares that cut with every color layer so the layers line up when stacked.
- Pressure and speed remembered per material, a vinyl-length and cutting-time estimate before every job, and a history of what was sent.
- **Artwork library**: 18,533 ready-made silhouettes from seven openly licensed packs (Game-icons.net, Material Design Icons, Font Awesome Free, Bootstrap Icons, Phosphor, Tabler, Maki), searchable by word, added at 60 mm. Each pack keeps its publisher's licence inside it; `python -I tools/fetch_library.py` downloads them again from the publishers. **My artwork** is your own shelf in the same window: add files (SVG, PDF, AI, EPS, DXF, PLT), add a whole folder, drop files on the window, or save whatever is selected on the sheet.
- **Preflight** before every cut: duplicate paths removed, self-crossing shapes, pieces under 1 mm, needlessly dense outlines and very sharp corners are named in plain words. The preview shows cut and travel distance, and the exact HP-GL that will be sent can be read in the dialog.
- **Cut order** you choose: nearest piece next (default), steady strips up the vinyl, smallest first, or the order of the list. Every order cuts a contour before the one that contains it.
- **Passes** (1–5) and **overcut** (0–3 mm) per job; an object can carry its **own pressure and speed**.
- **Calibrate**: a test matrix of small shapes each cut at its own pressure and speed (click the one that weeded best and it becomes the material's setting), a 100 mm size check that corrects every later job, and a fine-detail test.
- **Nest** by real outlines on a 1 mm raster, with quarter turns, so pieces tuck into each other; **remnants** remember the used part of a sheet and later jobs nest around it.
- **Panels** for artwork wider or longer than the cutter, equal in size, with an overlap, cut one at a time.
- Perforation, stencil bridges, closing open lines, and point editing (move, add, remove) on objects up to 600 points.
- A weeding box around each object or group instead of one around everything; a box that would cut through artwork is refused.
- **QR codes**, and **names and numbers** from a pasted list or CSV, one object per row.
- SVG fills arrive as color layers. EPS opens when Ghostscript is installed.
- **Job history that keeps the job**: open the design as it was sent, save its `.plt`, or send it again from any path onward after a stoppage, with a fresh confirmation. Vinyl used, cost at your price per metre, and metres cut on the current blade.
- **Console**: the manual's procedure for every button on the cutter's own panel, plus what software can do (trace the sheet edge blade-up, add a test cut, repeat the last job, repair the connection).
- A watch folder that drops new artwork onto the sheet, and `kuttr.exe --convert art.svg --output art.plt` for cut files and a preflight report without the window.
- Undo/redo, local autosave, editable `.kuttr` project files (older `.peelriot` and `.bengal` projects still open), SVG export, and HP-GL `.plt` export.
- Detect the GCC/Bengal printer queue and say honestly whether the cutter is behind its USB port right now: connected, moved to another port (one-click **Repair connection**), or not on USB at all. Submit an explicitly reviewed job as RAW HP-GL to the selected GCC queue; when nothing is behind the port the job is refused, not queued.
- Blade-up boundary jobs and a 40 × 20 mm asymmetric pen-test shape.
- Optional blade pressure (10–400 g, sent as `FS`) and cutting speed (10–420 mm/s, sent as `VS`) with cut jobs. Empty keeps the cutter's saved settings. Blade offset is never changed.

</details>

<details>
<summary><b>Controls and shortcuts</b></summary>

- Drag artwork to move it. Shift-click selects more than one object. Drag a corner handle to scale (proportional while the lock is on; Shift flips that). Drag the handle above the selection to rotate to any angle; Shift snaps to 15° steps.
- Artwork outside the dashed margin stays visible and is named, with its direction, in the readiness panel and the object list. Changing the sheet size or swapping it warns when something falls outside.
- Dimensions are in millimetres. Width/height stay proportional unless the lock is toggled.
- X/Y positions in the editor are measured from the upper-left of the sheet. The machine origin is the **lower-right** corner of the sheet as you face the cutter (observed on the BN-60, 2026-11-09): set ORIGIN at the lower-right of the area you entered. The generator converts the coordinates for the cutter.
- Scroll on the sheet to zoom at the cursor; drag an empty part of the sheet to pan. The toolbar buttons and the + / − / 0 keys zoom in, zoom out and fit.
- Ctrl+Z: undo; Ctrl+Y or Ctrl+Shift+Z: redo; Ctrl+A: select all; Ctrl+D: duplicate; Ctrl+C / Ctrl+V: copy, paste; Ctrl+G: group (with Shift, ungroup); Delete: remove selection; H: hide or show the selection (Shift+H shows everything); S: solo; L: lock; [ and ]: send back, bring forward; F2: rename; arrows: move 1 mm; Shift+arrows: 10 mm. Hold Alt while dragging to turn snapping off. **All shortcuts** under the sheet lists them in the app.
- The eye on each object row hides it from the cut (it stays on the sheet, faded). Hidden objects are left out of the job, the exports and the margin check. With two or more colours on the sheet, chips above the list cut one colour at a time.
- HTV selection enables mirroring. The canvas and the final job both show the mirrored result.
- Width is the edge along the front of the machine, inside the pinch rollers. Length is how far the vinyl travels. **⇄ Swap** exchanges them when the material was entered the other way round.
- Blade offset uses the machine's existing setting. Blade pressure and speed are optional: empty keeps the cutter's values, a number is sent with the job as `FS` (grams) or `VS` (mm/s). **Remember for this material** saves the pair; choosing that material later sets them again.

</details>

<details>
<summary><b>Practical limits</b></summary>

- The cutter cuts one color at a time. A multi-color trace gives one object per color; the colour chips above the object list show one colour and hide the rest, so each layer is cut on its own vinyl without deleting anything. No print-and-cut optical registration, EPS importer, or node editor.
- Text in SVG and DXF files is outlined with the nearest installed font, so a font missing from this PC changes the look (the import says which font stood in). PDF text uses the fonts embedded in the PDF and needs nothing installed. Images, masks, clipping paths, filters, scripts, and external references inside SVG are rejected rather than silently producing incorrect cuts. Illustrator files must be saved PDF-compatible.
- SVG strokes are cut along their centerlines. Expand strokes into outlines first when thickness is part of the design.
- Lettering is converted to outlines when added. It is not yet editable as text afterward. Basic glyph placement and legacy kerning are supported; complex script shaping is not implemented.
- Overlapping artwork still has overlapping cut lines until you Weld it. A trace is a silhouette, not an automatic recreation of a photograph.
- Maximum usable width: 600 mm. This first build limits length to 3,000 mm and output to 450,000 bytes below the manual's 500 KB buffer. These conservative application limits can be revisited after hardware testing.
- Curve outlines are flattened at import; resizing also scales the approximation. The device resolution is 0.025 mm, which is not a claim of measured mechanical accuracy.
- A successful submission means Windows accepted the job. The app does not claim to know blade progress or cut completion. Use **PAUSE on the cutter** to halt motion. Check/clear the Windows queue before reconnecting after a failed transfer; data already buffered in the cutter may still execute. **Repair connection** clears waiting jobs for you when the cutter's port has moved.
- Direct legacy GCC USB transport and software control of blade offset still require hardware/driver verification. The ordinary Windows RAW printer-queue route is implemented.

</details>

<p align="center"><img src="docs/readme/divider.svg" alt="" width="100%"></p>

## Questions

<details>
<summary><b>Does it need the internet, an account or a licence?</b></summary>

No. The service binds to `127.0.0.1` only, with a per-launch token. Projects, autosave and logs stay on this computer.

</details>

<details>
<summary><b>Will it change my blade offset or other saved cutter settings?</b></summary>

No. Only motion (`PA`, `PU`, `PD`) is sent, plus `FS` and `VS` when you type a pressure or a speed. Leave those empty and the cutter's saved values are used.

</details>

<details>
<summary><b>Can a job fire later by itself?</b></summary>

No. When nothing is behind the queue's port the job is refused, not queued. A failed transfer is never retried silently; you prepare the job again.

</details>

<details>
<summary><b>Can it send to the wrong printer?</b></summary>

No. There is no default-printer fallback. The queue must be a GCC or Bengal queue, checked again at the moment of sending.

</details>

<details>
<summary><b>I have old <code>.peelriot</code> or <code>.bengal</code> projects. Do they open?</b></summary>

Yes. They open as they are and save as `.kuttr`.

</details>

<details>
<summary><b>How do I stop a cut?</b></summary>

Press **PAUSE on the cutter**. The app does not claim to know blade progress.

</details>

<p align="center"><img src="docs/readme/divider.svg" alt="" width="100%"></p>

## For tinkerers

Projects stay on this computer. Autosave/logs are under `%LOCALAPPDATA%\kuttr`. Save a `.kuttr` project for each design you want to keep; New replaces the autosave. The service binds only to `127.0.0.1` and uses a per-launch request token. No cloud service is used by the app. If the new workspace has no autosave, kuttr reads the earlier `%LOCALAPPDATA%\PEELRIOT\autosave.json`, then `%LOCALAPPDATA%\BengalCut\autosave.json`; subsequent saves go into the new workspace without overwriting the old file.

For development: install `requirements.txt` into `.venv`, then run `.venv\Scripts\python.exe app.py`. `--serve --port 8766` runs the browser development endpoint. `Build Windows App.ps1` creates the standalone folder and project shortcut; it also needs PyInstaller and its hooks. Tests require pytest; the browser workflow check uses Playwright and a local development server. Test scripts never intentionally submit to hardware.

Validation at this build: 69 automated geometry, format, trace, device, preflight, and service tests pass; the browser workflow covers imports, lettering, transforms, copies, undo, mirroring, cut review, disconnected sending, bounds rejection, project round-trip, and compact layout. Native WebView2 desktop launch was observed.

Architecture, the send-path rules and the hardware log are in [CLAUDE.md](CLAUDE.md) and [docs/CONNECTION-RESEARCH.md](docs/CONNECTION-RESEARCH.md). The README media is reproducible: `python tools/capture_readme.py` records the run (it needs Playwright, and uses a throwaway data folder), then `.venv\Scripts\python.exe tools/make_readme_art.py` composes the hero.

<p align="center"><img src="docs/readme/divider.svg" alt="" width="100%"></p>

## Identity and credits

The application is **kuttr** (PEELRIOT until 2026-11-12). The header and the launcher icon use the artwork from the kuttr brand kit, kept in `branding/kuttr/`. The Windows printer queue keeps its earlier name, `PEELRIOT - GCC Bengal BN-60`.

- **Wordmark and app icon:** the kuttr brand kit, used as supplied. Neutrals lead, orange is a signal.
- **Type:** [Inter](https://github.com/rsms/inter) and [IBM Plex Mono](https://github.com/IBM/plex), both under the SIL Open Font License, bundled in `web/fonts/`.
- **Hero:** the supplied wordmark and a real screenshot, set in the app's own fonts.

<p align="center"><sub>Made to cut.</sub></p>
