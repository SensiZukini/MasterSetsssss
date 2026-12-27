# Folio 0.9.1 • Import recovery

Tested on Linux with generated packs. The original Windows screenshot did not identify the affected file. No access to the local Downloads folder was available. Multi-file diagnostics, ZIP and web responses, empty and truncated files, wrong signatures, AppleDouble metadata, draft recovery, an altered exclusion list and the absence of a readable catalog were covered. A Chromium click-through exercised the recovery button and loaded 1,554 checked demo pictures with two rejected files. Windows runtime testing remains outstanding.

# Folio 0.9 • Additional tests

**None of the 18 real .papack attachments could be imported in this environment.** Each transfer was rejected above 32 MiB. Windows execution is untested. The results below are from Linux.

- Found the official artwork paths for all 1,025 species numbers in the fixture. Downloaded each picture from the PokéAPI sprites project, checked its Git blob identity and decoded the cached image. 1,025 passed, 0 failed. No images are distributed.
- On 2026-12-27 the English source returned Delta Reign (me6, released 2026-11-06) as its latest dated release. The standalone starter loaded 141 draft cards and decoded all 141 card reference pictures. They are not exact-printing claims. These results describe this feed, not every set worldwide.
- Generated a local Pokémon ZIP with 87 packages, 435 PDFs and 435 pages and an illustrator ZIP with 91 packages, 455 PDFs and 456 pages. Checked ZIP integrity and opened every PDF using PyMuPDF. These archives were not uploaded.
- Fresh-profile Chromium click test using the packaged source with Linux Python exercised the starter, live English update, local generated pack, portrait tiles, Charizard, Easy cutouts, export and batch estimate. An initial test exposed a disabled cameo default. The corrected run showed 15 own printings followed by 9 documented cameo entries. Default cutout measurements were 63 × 88 mm. The separate 18-case SQL and PDF regression tests passed with cameos disabled for own-card comparisons.
- Online data is supplementary. Exact card identity across unrelated sources is not guaranteed. Normalized set names and unique normalized artist names can miss aliases. Ambiguous credits are kept separate. Online Japanese release ingestion, missing exact-variant image discovery and independent testing of the supplied packs remain outstanding. Use packs for the catalog's Japanese and printing-level data.

## Earlier Folio 0.8 evaluation

**Real-pack validation has NOT been done.** Only the handoff ZIP was available. The 0.8 trials used generated data. The 0.9 trials below also used a public set feed. No test was run on the owner's PC. There is no evidence yet for a real pack count, snapshot, AVIF quality, export size or runtime.

## Evidence on Linux x86-64

- Generated a marked demo with the handoff metadata, synthetic scenes and real hashes. 761 cards, 1,822 variant rows, 5 sets, 1,025 species, 129 artists. 1,554 required pictures found and SHA-256 checked, including 120 AVIF. Default rules selected 1,772 printings. All 1,554 images decoded in the inspection. See PACK_INSPECTION.md.
- test_folio.py passed. It exercises v1, v2, v3, arbitrary part order, missing first part, same path and different bytes, old-file reuse, missing old files, fixture refusal, unsupported schema, traversal, malformed size and checksum, every role switch, World Championships, forms, missing variants, NULLs, artwork identity, exact/stand-in policy, multiple links, draft reasons, diffs and empty seats. Generated v2/v3 manifests are minimal simulations. The handoff's own CI writer also produced whole and split packs used in import trials.
- update_test.py passed. A staged catalog copy renamed a variant and changed a card name. The update-only first part reused all images, identified the affected group, held previous slots, left an empty seat and appended the new key. An invalid subsequent import preserved the active snapshot.
- validate.py used independent SQL membership queries and PyMuPDF geometry, text and font inspection. Both papers yielded these counts. All 18 manifests matched SQL ID sets and checklist text contained every expected key. The checks do not prove order or rule correctness for every optional setting.

| Generated case | Entries | A4 pages | Letter pages |
|---|---:|---:|---:|
| Charizard |15|6|6|
| Tangrowth |2|5|5|
| Ken Sugimori, including Trainers |268|58|60|
| Japanese base expansion |198|42|44|
| Pikachu combined |20|7|7|
| Charizard distinct artwork |5|5|5|
| Bulbasaur line |40|11|11|
| Charizard cameos |9|5|5|
| Synthetic connecting group |13|6|6|

- The measured page boxes and 63 × 88 mm default sheet outlines met the 0.15 mm tolerance. All tested pages had text and embedded fonts. Text blocks and drawn paths were within the page. Poppler confirmed embedded subset text. Visual reviews included Japanese names, stamps, a missing-picture fallback, reverse holo, first edition, labelled references and calibration. No real promo-set page was available. Long text can be ellipsized. Physical calibration is outstanding.
- trace_test.py matched 60 distinct demo printing IDs, printed name, number, variant name, source checksums and embedded JPEG bytes to independently re-encoded pack images. Included English, Japanese, AVIF, JPEG and stand-ins. This is a sample of legible non-truncated labels.
- UI test used automated Chromium clicks on unpacked code run with Linux Python. Imported a fresh test folder, generated the local report, searched for Charizard, viewed an actual PDF page, planned and ran export, visited coverage, settings, updates, import and batch pages. Fixed a search handler collision and a report column-count error found during the first attempts. No Windows launcher, native Windows picker or Windows AVIF decoder was exercised. Linux used Pillow 13 and pypdf 6.21.4. The Windows archive uses the pinned requirements.

## Batch tests

Generated demo only. Single-worker A4 jobs with default inclusion, both languages, printing scope, all matching Pokémon and artists. 372 packages and 2,134 planned pages per run. Time is summed per-package work, excluding planning, queue checkpointing, process restart and between-job cleanup. Peak RSS includes interpreter and in-memory catalog. Output sizes include manifests and CSV. The initial three-package estimate is intentionally reported alongside actual size.

| Mode | Jobs done | Estimate | Actual bytes | Job seconds | Peak RSS KiB |
|---|---:|---:|---:|---:|---:|
| Text |372|31.97 MB|29,923,529|14.30|68,448|
| Colour |372|194.33 MB|127,117,145|44.15|366,160|

The text test cancelled 367 outstanding jobs after five finished, retried them, then exited abruptly using os._exit and restarted against the same database. The runs verified stored fingerprints and file hashes. This is process-level interruption testing. Power loss, drive removal mid-write, concurrent launches on Windows, system sleep and actual disk exhaustion were not simulated. The pre-optimization colour run used about 1.24 GiB peak RSS. Reducing the cache and collecting unused objects between packages materially reduced the peak.

## Outstanding work and limitations

- Real-pack import, independent SQL reconciliation, real-card tracing, visual review, both full real batches and Windows deployment remain untested. A defensible real estimate requires a real sample. Use Generate All with your settings for a local estimate. The demo's three-item sample was not representative.
- Local browser UI with a Windows launcher. No signed installer or Windows trial. No sleep inhibition. The list uses bounded pages. Large catalogs and the verification index reside in memory, and PDFs are buffered in volumes of up to 60 pages. Preview and large filter operations can delay UI requests. The processing queue persists jobs but import resume requires reselecting the same folder. Verification checkpoints trust unchanged paths, file sizes and timestamps. Updates with missing payloads can activate as drafts. Corrupt checksums abort. Reconnect a moved drive using Import.
- Coverage checks are partial. Unknown variant codes and selected contradictions are flagged, with no review-clearance workflow. No exhaustive validation of all optional fields, malicious inputs, legacy art tables or third-party licenses. The production PDF check verifies structure, bounds of the page box and content streams. The more extensive independent measurements above are external tests. A verified label refers only to those app checks.
- Forms are heuristic and use English names where available. No combined cameo appendix, no legacy sidecar browser, no inferred connections, and only sure computed themes. No automatic rename mapping or confirmation UI. Possible card renames are suggestions in Changes.json. Affected reasons are broad changed sections for previous exports. Change reports do not cover all optional tables. Settings/position history retains the current assignments and earlier exported manifests, with manual JSON backups. New entries append, with no reserved-gap editor.
- Checklists retain binder order, repeat set names and set totals and may interleave sets. No separate grouped checklist sections, separate printed picture-gap appendix or printed full artwork alternates. See manifest.json for the ID lists and image coverage. Plain text and addition-only sheets share the package inventory. The app counts available pictures even when printing with no images. Long labels may be shortened. Missing glyphs can block an export. The cover does not show every advanced setting. Sample PDFs contain generated drawings only.
