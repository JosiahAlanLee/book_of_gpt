# Preserved draft snapshots

These files let `python3 build.py` generate `compare.html` without network
access. They are reading snapshots, not alternate current manuscripts.

| File | Source commit | Original |
|---|---|---|
| `first.md` | `5c33b387eefdb813c8ce163ede61dd0fa6166f70` | [First draft](https://github.com/JosiahAlanLee/book_of_gpt/blob/5c33b387eefdb813c8ce163ede61dd0fa6166f70/BOOK.md) |
| `second.md` | `ba5194d0160488fd186c99d22c6bbb513703050f` | [Second draft](https://github.com/JosiahAlanLee/book_of_gpt/blob/ba5194d0160488fd186c99d22c6bbb513703050f/BOOK.md) |

The current side of each comparison is always the root `BOOK.md`.

## Comparison method

`compare.py` splits each Markdown document into blank-line blocks and retains
source line spans. It uses Python's `difflib.SequenceMatcher` with automatic
junk detection disabled. Equal blocks are unchanged; insertions and deletions
are added and removed passages. Within a replaced run, passages are paired by
their wording and marked changed: the alignment keeps both drafts in reading
order and has the greatest total word similarity. Passages that share less than
40% of their words, or a heading and a paragraph, are never paired; they are
shown as a removal and an addition.

`reviews/evidence.csv` refers to line ranges in the second draft. A review is
attached to every second-draft block overlapped by its cited range. The review
status and assessment remain editorial labels, not independent verification.
The reader can show or hide unchanged passages and print the selected
comparison. All data and code are embedded in `compare.html`; reading it needs
no network, although the optional passage and source links do.

## Validation

```sh
python3 -m unittest discover -s tests -p 'test_compare.py' -v
python3 build.py
```

The tests cover draft structure, source line spans, HTML escaping, evidence
attachment, all four comparison outcomes, and generation of a self-contained
offline page.
