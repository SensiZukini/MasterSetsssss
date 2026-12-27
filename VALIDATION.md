## Folio 1.2

Compared community cameo records with TCGdex revision eb3a58d4 and checked selected alternate illustrations locally. Not every cameo was visually inspected. The source remains incomplete. Corrections are overlays on the local catalog.

Tested the selector, search, larger card display, bulk unchecking, individual rechecking, persistence, backup restore, saved positions and two-subject batch ZIP. Real bilingual A4 and Letter samples had separate English, Japanese and cameo pages in sheets, checklists and shopping lists. The date order and lack of duplicate printing IDs were checked separately. Generated tests exercised single and combined languages, opt-out and corrected links.

## Folio 1.1.2 export controls

Isolated tests verified that clearing history persists across reads and preserves pending and running jobs, binder positions, package history and files. Browser tests exercised cancellation and confirmation of the clear action. The latest folder lookup handles moved or removed packages and prioritizes saved sheets.

## Folio 1.1.1 margin labels

Moved catalog status outside the inserts. Checked 18 generated cases for trim size, watermark presence and absence of personal-use and draft labels inside the cuts. Also inspected real Venusaur sheets rendered with Poppler.

## Folio 1.1 sheet design

Checked 18 generated A4 and Letter cases with per-insert watermark, placeholder and outline counts. On real Japanese illustrator data, both papers produced 17 pages for 145 entries each. Verified 63 × 88 mm trim rectangles, watermark counts and text bounds. Rendered an A4 sheet with Poppler for visual review. No physical printing was tested with this revision.

# Folio 1.0 validation

Windows x64 testing used isolated local profiles. File identities, private exports and screenshots stay outside this repository.

- Real split packs and a newer update catalog were matched across generations. Required payloads were streamed through SHA-256. The image pass decoded AVIF pictures, portraits and marks. Windows tests exercised the launcher, browser preview, Japanese search, colour cutouts and release checks.
- The full text queue ran with both subject types. Cancellation, retry, abrupt exit and restart were exercised. The archive passed ZIP integrity checks and every PDF opened. Batch measurements preceded final footer and CSV adjustments.
- Real colour cases include species, an illustrator with Trainer credits, a Japanese set, artwork scope, an evolution family, cameos and connecting pieces. PyMuPDF measured geometry, fonts, content and bounds. Independent SQL and checklist IDs were compared. A separate trace matched source bytes and embedded JPEGs for 60 printings.
- Generated tests cover formats 1–3, invalid input, recovery, old-file reuse, roles, unknown values, nulls, multiple links, artwork grouping, positions, cameo boundaries and bilingual draft IDs. A modified local catalog copy exercised diffs, ownership, corrections, restore and preserved slots.
- The full colour batch was not run. No physical print, full disk, power failure or drive removal during writes was tested. No automatic remapping of renamed IDs or reserved-gap editor. Checklist order follows binder positions within sections. By set.csv provides the grouped view.
