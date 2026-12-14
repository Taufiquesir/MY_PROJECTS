#!/usr/bin/env bash
# Build the PDF documents from the Markdown files.  Needs: pandoc, google-chrome.
# Usage: bash docs/build_pdfs.sh        (run from the project folder)
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"; cd "$ROOT"
OUT=docs/pdf; TMP="$(mktemp -d)"; mkdir -p "$OUT"; trap 'rm -rf "$TMP"' EXIT

cat > "$TMP/style.css" <<'CSS'
@page { size: A4; margin: 16mm 14mm; }
body { font-family: "DejaVu Sans", Arial, sans-serif; font-size: 10.5pt; line-height: 1.45; color: #191919; max-width: none; }
h1 { font-size: 21pt; border-bottom: 2px solid #257de0; padding-bottom: 4px; margin-top: 0; }
h2 { font-size: 15pt; color: #0e3d7e; margin-top: 22px; border-bottom: 1px solid #ddd; padding-bottom: 2px; }
h3 { font-size: 12pt; color: #1757ac; }
code { font-family: "DejaVu Sans Mono", monospace; font-size: 9pt; background: #f2f4f7; padding: 1px 3px; border-radius: 3px; }
pre { background: #f2f4f7; padding: 8px 10px; border-radius: 4px; overflow-wrap: anywhere; white-space: pre-wrap; font-size: 8.6pt; page-break-inside: avoid; }
pre code { background: none; padding: 0; font-size: inherit; }
table { border-collapse: collapse; width: 100%; margin: 8px 0; font-size: 9pt; }
th, td { border: 1px solid #c9ced6; padding: 4px 6px; vertical-align: top; text-align: left; overflow-wrap: anywhere; }
th { background: #e8eef7; }
tr { page-break-inside: avoid; }
img { max-width: 100%; }
blockquote { border-left: 4px solid #257de0; margin: 8px 0; padding: 2px 12px; background: #f6f9fe; }
a { color: #1757ac; text-decoration: none; }
CSS

build() {  # build <input.md> <output.pdf> <title>
  pandoc "$1" -f gfm -t html5 -s --embed-resources \
    --css "$TMP/style.css" -V pagetitle="$3" -o "$TMP/doc.html" --resource-path=".:docs:bench/results"
  # pandoc adds the title block; drop it, the first Markdown heading is the title
  sed -i 's#<header id="title-block-header">.*</header>##' "$TMP/doc.html" || true
  echo "building $2 ... (about 10-30 seconds, please wait and do not press Ctrl+C)"
  # Try the new headless mode first, then the old one. Extra flags avoid crashes on some Linux
  # setups (small /dev/shm, crash reporter). Own temporary profile: no clash with open Chrome.
  for mode in "--headless=new" "--headless"; do
    rm -f "$TMP/out.pdf"
    if timeout 180 google-chrome "$mode" --no-sandbox --disable-gpu --disable-dev-shm-usage \
        --disable-software-rasterizer --disable-breakpad --disable-crash-reporter \
        --no-pdf-header-footer --user-data-dir="$TMP/chrome-profile" \
        --print-to-pdf="$TMP/out.pdf" "file://$TMP/doc.html" >/dev/null 2>&1 \
        && [ -s "$TMP/out.pdf" ]; then
      mv "$TMP/out.pdf" "$2"; echo "built $2 ($(du -h "$2" | cut -f1))"; return 0
    fi
  done
  echo "FAILED to build $2 (the old file, if any, is unchanged)"; return 1
}

# 1. Interview notes: Part 9 (how to explain + Q&A), Part 10 (word list), resume lines
{
  echo "# Interview Notes: Fine-Grained Cloud Access Control using ABE"; echo
  echo "Quick facts: EH-CP-ABE (IEEE TIFS 2022), BLS12-381 pairings, AES-256-GCM, 108 tests. Measured with 10 levels: lock 4.5x faster, open 5.4x faster, lock data 82.6% smaller, new level added in 2.5 ms with no old data changed (13.7x faster than locking again)."; echo
  sed -n '/^## 9\. How to explain/,/^## 11\. Exercises/p' IMPLEMENTATION_NOTES_FOR_BEGINNERS.md | sed '$d'
  echo; echo "## Resume lines (real numbers)"; echo
  sed -n '/^## 6\. Resume lines/,$p' REPORT.md | tail -n +2
} > "$TMP/interview.md"
build "$TMP/interview.md" "$OUT/Interview_Notes.pdf" "Interview Notes"

# 2. Beginner notes
build IMPLEMENTATION_NOTES_FOR_BEGINNERS.md "$OUT/Beginner_Implementation_Notes.pdf" "Implementation Notes for Beginners"

# 3. Full project documentation: README + design + report
{ cat README.md; echo; echo '<div style="page-break-before:always"></div>'; echo
  sed 's/^# /## /' docs/DESIGN.md | sed '1s/^## /# Design Notes: /;1s/Design notes/Design Notes/' ; echo
  echo '<div style="page-break-before:always"></div>'; echo; cat REPORT.md; } > "$TMP/all.md"
build "$TMP/all.md" "$OUT/Project_Documentation.pdf" "Project Documentation"
