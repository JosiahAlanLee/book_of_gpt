"""Build an offline, paragraph-level comparison of the three book drafts."""
from __future__ import annotations

import csv
from dataclasses import dataclass, field
from difflib import SequenceMatcher
import html
import json
from pathlib import Path
import re
from typing import Any


DRAFTS = (
    ('first', 'drafts/first.md', 'First draft'),
    ('second', 'drafts/second.md', 'Second draft'),
    ('current', 'BOOK.md', 'Current edition'),
)

# Two passages count as versions of each other above this share of common words.
PAIR_THRESHOLD = 0.4


@dataclass
class Block:
    text: str
    rendered: str
    chapter: str
    start_line: int
    end_line: int
    reviews: list[dict[str, str]] = field(default_factory=list)

    def data(self) -> dict[str, Any]:
        return {
            'text': self.text,
            'html': self.rendered,
            'chapter': self.chapter,
            'startLine': self.start_line,
            'endLine': self.end_line,
            'reviews': self.reviews,
        }


def inline_markdown(text: str) -> str:
    rendered = html.escape(text, quote=False)
    rendered = re.sub(r'\[(.*?)\]\((https://[^)]+)\)', r'<a href="\2">\1</a>', rendered)
    rendered = re.sub(r'\*\*(.*?)\*\*', r'<strong>\1</strong>', rendered)
    rendered = re.sub(r'(?<!\*)\*([^*]+)\*(?!\*)', r'<em>\1</em>', rendered)
    return rendered


def parse_blocks(text: str) -> list[Block]:
    """Parse blank-line Markdown blocks and retain their source line spans."""
    lines = text.splitlines()
    blocks: list[Block] = []
    chapter = 'Front matter'
    index = 0
    while index < len(lines):
        if not lines[index].strip():
            index += 1
            continue
        start = index
        while index < len(lines) and lines[index].strip():
            index += 1
        raw = '\n'.join(lines[start:index]).strip()
        if raw == '---':
            continue
        candidate = raw
        tag = 'p'
        for prefix, name in (('# ', 'h1'), ('## ', 'h2'), ('### ', 'h3'), ('> ', 'blockquote')):
            if candidate.startswith(prefix):
                tag = name
                candidate = candidate[len(prefix):]
                break
        if tag == 'h2':
            chapter = re.sub(r'[*_]`', '', candidate).strip()
        blocks.append(Block(
            text=candidate,
            rendered=f'<{tag}>{inline_markdown(candidate)}</{tag}>',
            chapter=chapter,
            start_line=start + 1,
            end_line=index,
        ))
    return blocks


def normalized(block: Block) -> str:
    return re.sub(r'\s+', ' ', block.text).strip()


def attach_evidence(blocks: list[Block], csv_path: Path) -> int:
    """Attach evidence rows to every second-draft block their lines overlap."""
    attached = 0
    with csv_path.open(newline='', encoding='utf-8') as stream:
        for row in csv.DictReader(stream):
            match = re.search(r'#L(\d+)(?:-L(\d+))?$', row['Draft passage'])
            if not match:
                continue
            first = int(match.group(1))
            last = int(match.group(2) or match.group(1))
            review = {
                'id': row['ID'],
                'status': row['Status'],
                'assessment': row['Assessment'],
                'passage': row['Draft passage'],
                'source': row['Source in original'],
                'excerpt': row['Excerpt start'],
            }
            for block in blocks:
                if block.start_line <= last and first <= block.end_line:
                    block.reviews.append(review)
                    attached += 1
    return attached


def similarity(before: Block, after: Block) -> float:
    """How alike two passages are, from 0 to 1. A heading only matches a heading."""
    if (before.rendered[:2] == '<h') != (after.rendered[:2] == '<h'):
        return 0.0
    matcher = SequenceMatcher(None, normalized(before).split(), normalized(after).split(), autojunk=False)
    if matcher.real_quick_ratio() < PAIR_THRESHOLD or matcher.quick_ratio() < PAIR_THRESHOLD:
        return 0.0
    return matcher.ratio()


def pair_rewritten(old: list[Block], new: list[Block]) -> list[tuple[Block | None, Block | None]]:
    """Pair rewritten passages by their wording, keeping both drafts in reading order.

    The alignment with the greatest total similarity wins. Passages that share too
    little wording to be versions of each other stay unpaired.
    """
    gain = [[max(0.0, similarity(a, b) - PAIR_THRESHOLD) for b in new] for a in old]
    best = [[0.0] * (len(new) + 1) for _ in range(len(old) + 1)]
    for i in reversed(range(len(old))):
        for j in reversed(range(len(new))):
            best[i][j] = max(best[i + 1][j], best[i][j + 1], best[i + 1][j + 1] + gain[i][j])
    pairs: list[tuple[Block | None, Block | None]] = []
    i = j = 0
    while i < len(old) or j < len(new):
        if i < len(old) and j < len(new) and gain[i][j] and best[i][j] == best[i + 1][j + 1] + gain[i][j]:
            pairs.append((old[i], new[j]))
            i, j = i + 1, j + 1
        elif i < len(old) and (j == len(new) or best[i][j] == best[i + 1][j]):
            pairs.append((old[i], None))
            i += 1
        else:
            pairs.append((None, new[j]))
            j += 1
    return pairs


def compare_blocks(before: list[Block], after: list[Block]) -> list[dict[str, Any]]:
    """Align identical blocks first, then pair the rewritten ones between them."""
    matcher = SequenceMatcher(None, [normalized(block) for block in before],
                              [normalized(block) for block in after], autojunk=False)
    rows: list[dict[str, Any]] = []
    for operation, i1, i2, j1, j2 in matcher.get_opcodes():
        if operation == 'equal':
            for before_block, after_block in zip(before[i1:i2], after[j1:j2]):
                rows.append({'type': 'same', 'before': before_block.data(), 'after': after_block.data()})
            continue
        if operation == 'delete':
            rows.extend({'type': 'removed', 'before': block.data(), 'after': None}
                        for block in before[i1:i2])
            continue
        if operation == 'insert':
            rows.extend({'type': 'added', 'before': None, 'after': block.data()}
                        for block in after[j1:j2])
            continue
        for before_block, after_block in pair_rewritten(before[i1:i2], after[j1:j2]):
            kind = 'changed' if before_block and after_block else 'removed' if before_block else 'added'
            rows.append({
                'type': kind,
                'before': before_block.data() if before_block else None,
                'after': after_block.data() if after_block else None,
            })
    return rows


def build_data(root: Path) -> dict[str, Any]:
    drafts: dict[str, list[Block]] = {}
    labels: dict[str, str] = {}
    for key, relative, label in DRAFTS:
        drafts[key] = parse_blocks((root / relative).read_text(encoding='utf-8'))
        labels[key] = label
    evidence_links = attach_evidence(drafts['second'], root / 'reviews/evidence.csv')
    comparisons = {
        'first-second': compare_blocks(drafts['first'], drafts['second']),
        'second-current': compare_blocks(drafts['second'], drafts['current']),
        'first-current': compare_blocks(drafts['first'], drafts['current']),
    }
    return {
        'labels': labels,
        'evidenceLinks': evidence_links,
        'counts': {key: len(value) for key, value in drafts.items()},
        'comparisons': comparisons,
    }


PAGE = r'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>The Book of GPT · Draft comparison</title>
<style>
:root{--paper:#f8f4e9;--ink:#232723;--muted:#68706a;--rust:#90361e;--line:#c9c2b2;--added:#e2f1e5;--removed:#f7e4df;--changed:#fff0c9}
@media(prefers-color-scheme:dark){:root{--paper:#171e1e;--ink:#e8e1d2;--muted:#b0b8b1;--rust:#f5a07d;--line:#4c5751;--added:#203b2a;--removed:#442a27;--changed:#44401f}}
*{box-sizing:border-box}body{margin:0;padding:2rem clamp(1rem,4vw,4rem);background:var(--paper);color:var(--ink);font:16px/1.55 system-ui,sans-serif}
header{max-width:1500px;margin:auto}h1{font:400 clamp(2rem,5vw,4rem)/1.1 Georgia,serif;margin:0 0 .5rem}a{color:var(--rust)}
.controls{position:sticky;top:0;z-index:2;display:flex;flex-wrap:wrap;gap:1rem;align-items:center;padding:1rem 0;background:var(--paper);border-bottom:1px solid var(--line)}
select{font:inherit;padding:.45rem;background:var(--paper);color:var(--ink);border:1px solid var(--line)}#summary{color:var(--muted)}
#rows{max-width:1500px;margin:1rem auto}.row{display:grid;grid-template-columns:1fr 1fr;gap:1px;margin:0 0 1rem;background:var(--line);border:1px solid var(--line)}
.side{min-width:0;padding:1rem;background:var(--paper);overflow-wrap:anywhere}.side:empty::after{content:'No corresponding passage';color:var(--muted);font-style:italic}
.row.added .side.after{background:var(--added)}.row.removed .side.before{background:var(--removed)}.row.changed .side{background:var(--changed)}
.chapter{grid-column:1/-1;padding:.35rem .7rem;background:var(--paper);color:var(--muted);font-size:.8rem;text-transform:uppercase;letter-spacing:.06em}
.side h1,.side h2,.side h3{font-family:Georgia,serif;line-height:1.2}.side h1{font-size:1.5rem}.side h2{font-size:1.3rem}.side p{margin:.4rem 0}
.reviews{grid-column:1/-1;padding:.7rem 1rem;background:var(--paper);font-size:.88rem}.review{border-left:3px solid var(--rust);padding:.35rem .7rem;margin:.45rem 0}.review strong{margin-right:.5rem}.excerpt{color:var(--muted)}
.kind{display:inline-block;min-width:5.5rem;color:var(--muted);font-size:.75rem;text-transform:uppercase}.empty{color:var(--muted)}
@media(max-width:760px){.row{grid-template-columns:1fr}.side.before::before,.side.after::before{display:block;color:var(--muted);font-size:.75rem;text-transform:uppercase}.side.before::before{content:'Earlier'}.side.after::before{content:'Later'}}
@media print{.controls{display:none}.row{break-inside:avoid}.side{font-size:10pt}}
</style></head><body>
<header><h1>The Book of GPT</h1><p>Paragraph-level comparison of the preserved drafts. Review labels describe the editorial record; they are not independent verification.</p>
<p><a href="index.html">Read the current edition</a> · <a href="reviews/evidence.csv">Evidence index</a> · <a href="reviews/README.md">Reading record</a></p></header>
<div class="controls"><label>Comparison <select id="pair"><option value="first-second">First → second</option><option value="second-current" selected>Second → current</option><option value="first-current">First → current</option></select></label>
<label><input id="unchanged" type="checkbox"> Show unchanged passages</label><span id="summary"></span></div>
<main id="rows"></main>
<script id="comparison-data" type="application/json">__DATA__</script>
<script>
const data=JSON.parse(document.getElementById('comparison-data').textContent);
const pair=document.getElementById('pair'),unchanged=document.getElementById('unchanged'),rows=document.getElementById('rows'),summary=document.getElementById('summary');
const escapeHtml=value=>String(value??'').replace(/[&<>"']/g,char=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[char]));
const safeUrl=value=>/^https:\/\//.test(value??'')?escapeHtml(value):'#';
function reviews(block){if(!block?.reviews?.length)return '';return '<aside class="reviews">'+block.reviews.map(review=>'<div class="review"><strong>Review '+escapeHtml(review.id)+' · '+escapeHtml(review.status)+'</strong>'+escapeHtml(review.assessment)+' <a href="'+safeUrl(review.passage)+'">passage</a>'+(review.source?' · <a href="'+safeUrl(review.source)+'">source</a>':'')+(review.excerpt?'<div class="excerpt">'+escapeHtml(review.excerpt)+'</div>':'')+'</div>').join('')+'</aside>';}
function side(block,kind){if(!block)return '<section class="side '+kind+'"></section>';return '<section class="side '+kind+'"><div class="chapter">'+escapeHtml(block.chapter)+' · lines '+block.startLine+'–'+block.endLine+'</div>'+block.html+reviews(block)+'</section>';}
function render(){const selected=data.comparisons[pair.value],counts={};rows.textContent='';for(const row of selected){counts[row.type]=(counts[row.type]||0)+1;if(row.type==='same'&&!unchanged.checked)continue;const article=document.createElement('article');article.className='row '+row.type;article.innerHTML='<div class="chapter"><span class="kind">'+row.type+'</span>'+escapeHtml((row.after||row.before).chapter)+'</div>'+side(row.before,'before')+side(row.after,'after');rows.appendChild(article);}summary.textContent=Object.entries(counts).map(([key,value])=>value+' '+key).join(' · ')+' · '+data.evidenceLinks+' evidence links';}
pair.addEventListener('change',render);unchanged.addEventListener('change',render);render();
</script></body></html>'''


def build(root: Path) -> Path:
    data = build_data(root)
    payload = json.dumps(data, ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/')
    target = root / 'compare.html'
    target.write_text(PAGE.replace('__DATA__', payload), encoding='utf-8')
    return target


if __name__ == '__main__':
    output = build(Path(__file__).resolve().parent)
    print(output.name, output.stat().st_size, 'bytes')
