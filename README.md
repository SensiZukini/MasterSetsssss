# Folio • 1.2 • Windows x64

Folio makes personal-use binder inserts from local packs. It runs independently of Pocket Archive. Extract the ZIP and double-click **Start Folio.cmd**. Use **Quit Folio** when done.

[**Download Folio 1.2 for Windows x64**](https://github.com/SensiZukini/MasterSetsssss/raw/refs/heads/main/Folio-1.2-Windows-x64.zip)


## If verification stops

Quit earlier copies with **Quit Folio**, then extract this build to a new directory. Verify your existing folder with Test mode off. Folio 1.2 lists the relative filenames and reasons when a file cannot be read. Confirmed AppleDouble metadata is ignored. If a catalog is readable, **Use readable packs as draft** lets you review the other packs. This may select an older catalog. Recheck the folder normally once the issues are resolved. The scanner should never need you to delete or rename original files.

## New in 1.2

- Select **Both** and check **Separate English and Japanese**. English cards come first, then Japanese cards. Each section starts a new page and follows release dates. Cameos form a separate final section, English first then Japanese. Uncheck the option to return to your selected sort. Artwork scope still chooses one representative per painting across languages. Keep positions preserves saved numbers even when pages display in another order.
- In Library, open a Pokémon or a Cameos collection and click **Choose cameos**. Search, enlarge a reference, check or uncheck individual cards, then **Save choices**. Check shown and Uncheck shown apply to the search results. Reset to corrected list restores the defaults when saved. A choice covers every printing of that card for this Pokémon and follows you into batch exports and backups. Use the separate Append checkbox to hide the entire appendix.
- The source sometimes attributes alternate art to the base card. Local painting-specific corrections cover Pokémon Communication, Choice Band, Beast Ring, Lillie, Tate & Liza and Professor Elm’s Lecture. Original mismatches remain available unchecked. A Pokémon's own cards are excluded from its cameo list. Artwork assignments are still drafts. Re-export to refresh older PDFs.

## New in 1.1.2

On Exports, **Open folder** takes you to the newest available sheets. Each finished job has its own folder button. **All exports** opens the parent directory containing packages and ZIPs. **Clear history** removes finished, failed and cancelled jobs and their retry buttons. It preserves active work, saved PDFs, ZIPs, package tracking and binder positions.

## New in 1.1.1

Sheets use large, proportionally fitted scans. A translucent label overlays the bottom of each reference. The right trim carries a faint Pocket Archive watermark, and the left trim is clear. Draft or catalog status appears once in the sheet margin, outside the cut lines. The checkbox shows ownership, and P2 / 3 means binder page 2, pocket 3. Easy cutouts keeps shared straight cuts. With a nonzero gap, outlines use fine dashed guides. Export again to apply the new design to an older collection.

## New in 1.0

- **Check English & Japanese releases** in Updates lists dated CardCorpus sets. Select missed releases to add draft metadata. Pack records take priority when stable IDs match. Review name and count conflicts before regenerating. The separate English picture feed uses different IDs and has no automatic ownership mapping.
- **Easy cutouts** immediately queues colour sheets and calibration. Export offers the full settings. The printing gallery labels references. By set.csv accompanies checklists and groups positions, alternate printings and picture gaps by set.
- Collections with unknown codes or contradictory references offer an acknowledgement tied to the same catalog and findings. Other draft reasons remain independent.
- A compatible handoff artwork.sqlite in the local profile enables sure tags after checking its crop IDs. Otherwise legacy tags without a sure flag are identified. All computed themes are drafts.

## Quick start

Use the **Windows x64 portable ZIP** distributed with this build. The developer source alone does not include Python. Extract the archive before opening Start Folio.cmd.

- **Start with the Pokédex** opens a 1,025-species directory even without packs. Its reference metadata comes from the supplied fixture. This is a directory, not a card inventory. Empty species stay visible. Only subjects with matching cards generate PDFs.
- **Check & fill portraits** checks local artwork and fetches missing species pictures from the PokéAPI sprites project on GitHub. Portraits appear on tiles and colour covers. They never substitute for a card scan. The download can take several minutes. Retry to fill any gaps.
- **Updates → Latest English with reference pictures** checks PokemonTCG/pokemon-tcg-data on GitHub and gets images from images.scrydex.com. It adds a separately identified draft to the working lists using explicit national Pokédex links and artist credits. It does not infer finishes, cameos or artwork identities. Running it again refreshes that release. Use the CardCorpus check for intervening releases. An English set with a matching normalized name in the pack takes precedence. Hide online additions to return to just the pack. For Japanese sets and full variant data use **Recheck pack folder** after adding files.
- **Cameos** appear by default at the end of newly sorted Pokémon lists with source labels. Use the checkbox under PDF contents to omit them. Saved pocket numbers are retained when keeping positions. Cameos depend on the supplied catalog. The online feed does not provide this coverage.
- **Easy cutouts** sets the gap to zero and uses shared edges for straight cuts at 63 × 88 mm. It selects sheets and calibration. Check your printer margins.
- **Generate All** offers separate Pokémon, illustrator or combined runs. Review the estimate, click Start export, then **Save PDF ZIP** in Exports for a local archive of the most recent batch. ZIP creation requires space for a second copy. Export folders retain their CSV files and manifests.
- Internet use is limited to requested updates and portrait downloads. Requests include public indexes, selected sets, species IDs and reference picture IDs. It never uploads packs, pictures, preferences or ownership. Cached data works offline.

## Using packs

1. Extract the entire ZIP to a local folder on a 64-bit Intel or AMD Windows PC. Double-click **Start Folio.cmd**. A command window may flash. Folio opens in your browser. Python and the print libraries are included. The launcher is unsigned.
2. Choose **Browse** or paste the folder path. Select a parent folder containing all old and new packs and click **Verify folder**. Leave Test mode off for real files. Nothing is written inside the packs. Keep drives connected. Use Import again to relocate or recheck a folder.
3. **Updates → Create inspection report** writes PACK_INSPECTION.md. Click **Open local folder** to find it. Review before sharing. It includes filenames, catalog metadata and counts. It omits pictures, ownership and folder paths. Share only the small report for remote troubleshooting. Keep the packs private.
4. Search Library, open a collection and choose the paper. Use the arrows to preview. **Export…** calculates a sample estimate. **Start export** writes to your local Exports folder. Print the matching calibration PDF single-sided at **100% / Actual size**, with Fit turned off. Measure the 100 mm ruler, the 50 mm square and both sides of the 63 × 88 mm outline.
5. Use **Quit Folio** when done. Closing the tab alone leaves the local process running. Reopen with the launcher. After interruption restart and verify the same folder to resume checks. Interrupted exports restart at package boundaries.

## Working locally

- Everything is under Card Folio in your home folder, including library.sqlite, catalog copies, exports, backup, ownership CSV and logs. Avoid a cloud-synced folder. The browser interface uses a temporary loopback port. No cloud service, account or telemetry is required.
- Back up in Settings before changing packs. Copy Backup.json somewhere safe. Restore reads that filename from the local folder and replaces personal settings. Only use your own trusted backup. Copies of packs and PDFs are separate. Ownership import reads Ownership.csv from the same folder. Use 1 for owned and 0 for wanted. Preserve both ID columns.
- Saving a subject as custom freezes its current printings. For a live filter, begin at Custom → All cards. Pick or exclude exceptions and save. Forms are conservative English-name guesses. Edit them from a card row. Filters involving forms, edits, computed scenes or cameos produce drafts.
- Use the original pocket count when keeping positions. Select **Only new sheet inserts** before exporting the update. Exporting saves the new positions. Photos fit inside the insert with their original proportions and all four edges. Resolution in the manifest refers to the embedded picture at its printed size. Letter at 2 mm gaps has only 5.7 mm top/bottom clearance. Increase the margin to print fewer cards if required.
- Folio requests that Windows stay awake during exports. The first three packages estimate size. Allow additional free space. Skip logic compares the stored fingerprint and checksums the output. Review Updates and Changes.json before starting a new run. Missing files allow draft exports.

## Developers

Python 3.12 and requirements.txt run the source with python app.py. Tk supplies the Linux folder dialog. Set FOLIO_HOME to isolate test data. Rebuild with python package.py python-3.12.10-embed-amd64.zip wheels Folio.zip after downloading the official Python archive and Windows AMD64 wheels for Python 3.12 from requirements.txt including dependencies. Print.ttf is a static weight 450 instance of Noto Sans JP under OFL.txt.

For generated tests run the handoff's scripts/make_demo_pack.py --out /tmp/demo then python demo.py /tmp/demo /tmp/testpacks/demo.papack after creating the output directory. Set FOLIO_DEMO to that file. Run test_folio.py, test_updates.py, test_recovery.py, update_test.py and validate.py (PyMuPDF for test measurement and psutil for memory statistics). For a fresh FOLIO_HOME run bulk_test.py /tmp/testpacks Text --crash then repeat without --crash. Repeat in another directory with Colour and run trace_test.py against that directory. ui_test.py uses Playwright on Linux with FOLIO_URL_FILE pointing to the URL file written by app.py --test.

The handoff is only needed to regenerate synthetic test data. LICENSES.md reproduces Pocket Archive's original provenance notes. References there to pricing, ML models and the phone app concern that earlier project. Folio ships none of these. See PocketArchive-LICENSE for the MIT notice. Card data from CardCorpus (cardcorpus.com), CC BY 4.0. TCGdex (MIT) and PokéAPI (BSD-3). No rights to card artwork are granted.
