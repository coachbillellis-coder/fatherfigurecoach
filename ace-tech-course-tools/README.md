# ACE Tech course tools

Turns a lesson of an ACE Tech Developer Academy textbook (PDF) into the HTML used by the HighLevel courses, with
tables, code listings, callout boxes, practice questions and figures. Built for Course 2 (Volume II) and
Course 3 (Volume III); it relies on the books' fixed layout (Georgia body text, Arial headings, Consolas code,
504 x 720 pt pages).

## Needs
`pdftohtml`, `pdftotext` and `pdfimages` (poppler-utils), Python 3 with Pillow, and `curl`.

## Workflow
1. **Find each lesson's pages** and save them as `ranges.json`, e.g. `{"28": [14, 34], "29": [35, 52]}`.
   The Answers section is dropped automatically; everything from "Lesson Opener" to just before it is kept.
2. **Upload the figures** to the media library, once per book:
   `BOOK_PDF=vol3.pdf HL_LOCATION_ID=<id> python3 upload_figures.py ranges.json figs.json`
3. **Convert**: `BOOK_PDF=vol3.pdf python3 convert_all.py ranges.json figs.json out/`
   Read the per-lesson report, then preview a few pages in a browser before pushing.
4. **Create the course** in HighLevel (course, one category per book module, one lesson per week, all as drafts)
   using `POST /courses/products`, `/courses/products/{id}/categories` and `/courses/products/{id}/lessons`.
   Save the ids as `lessons.json` (`{"product": "...", "lessons": {"28": "<lesson id>"}}`).
5. **Push the lesson pages**: `HL_LOCATION_ID=<id> python3 push_lessons.py lessons.json out/`

## Keep the same work folder
`figs.json` records each figure by the path pdftohtml wrote it to, so use the same `BOOK_WORK` folder (default
`/tmp/ace-book-work`) for `upload_figures.py` and `convert_all.py`. A different folder makes figures come out missing.

## HighLevel API notes
- The `Version` header must be `v3` for the `/courses/...` endpoints (a date version returns 404).
- Authentication is a Private Integration token with the `courses.write` and media scopes, in `HL_TOKEN`.
  Never commit a token; delete or rotate the integration when you are done.
- Videos cannot be attached through the API. Upload each lesson's video in the course editor by hand.

## Known limits
- Table rows that run across a page break can come out as a separate one-row table, and the wrapped last
  line of a cell can land in the paragraph below it. Check table-heavy lessons.
- The "Video Companion" text is generic and is not from the books.
- A character-position grid illustration (Volume II, Lesson 15) is dropped because its figure shows the same thing.
