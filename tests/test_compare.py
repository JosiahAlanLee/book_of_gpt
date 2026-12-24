import json
from pathlib import Path
import shutil
import tempfile
import unittest

import compare


ROOT = Path(__file__).resolve().parents[1]


class CompareTests(unittest.TestCase):
    def test_draft_structure_and_source_lines_are_parsed(self):
        for _, relative, _ in compare.DRAFTS:
            with self.subTest(draft=relative):
                blocks = compare.parse_blocks((ROOT / relative).read_text(encoding='utf-8'))
                self.assertGreater(sum(block.rendered.startswith('<h2>') for block in blocks), 0)
                self.assertTrue(all(block.start_line <= block.end_line for block in blocks))
        for relative in ('drafts/second.md', 'BOOK.md'):
            blocks = compare.parse_blocks((ROOT / relative).read_text(encoding='utf-8'))
            self.assertEqual(sum(block.rendered.startswith('<h2>') for block in blocks), 15)

    def test_inline_markdown_escapes_html(self):
        rendered = compare.inline_markdown('<script>alert(1)</script> **safe**')
        self.assertNotIn('<script>', rendered)
        self.assertIn('&lt;script&gt;', rendered)
        self.assertIn('<strong>safe</strong>', rendered)

    def test_existing_evidence_attaches_to_overlapping_second_draft_blocks(self):
        blocks = compare.parse_blocks((ROOT / 'drafts/second.md').read_text(encoding='utf-8'))
        attached = compare.attach_evidence(blocks, ROOT / 'reviews/evidence.csv')
        self.assertGreater(attached, 0)
        reviews = [review for block in blocks for review in block.reviews]
        self.assertTrue(all(review['status'] and review['passage'].startswith('https://') for review in reviews))

    def test_real_comparisons_and_synthetic_change_types(self):
        second = compare.parse_blocks((ROOT / 'drafts/second.md').read_text(encoding='utf-8'))
        current = compare.parse_blocks((ROOT / 'BOOK.md').read_text(encoding='utf-8'))
        rows = compare.compare_blocks(second, current)
        self.assertTrue({'changed', 'added'} <= {row['type'] for row in rows})
        for row in rows:
            self.assertTrue(row['before'] is not None or row['after'] is not None)

        before = compare.parse_blocks('Same.\n\nRemoved.\n\nMiddle.\n\nChanged before.\n')
        after = compare.parse_blocks('Same.\n\nMiddle.\n\nChanged after.\n\nAdded.\n')
        kinds = {row['type'] for row in compare.compare_blocks(before, after)}
        self.assertEqual(kinds, {'same', 'removed', 'changed', 'added'})

    def test_rewritten_passages_pair_by_wording_not_position(self):
        before = compare.parse_blocks(
            'The door was painted green in the spring.\n\nA witness signs the ledger twice.\n\nNobody kept the receipt.\n')
        after = compare.parse_blocks(
            'An entirely new opening about rain.\n\nThe door was painted blue in the spring.\n\n'
            'Another insertion, on music.\n\nA witness signs the ledger once.\n')
        rows = compare.compare_blocks(before, after)
        changed = [(row['before']['text'], row['after']['text']) for row in rows if row['type'] == 'changed']
        self.assertEqual(changed, [
            ('The door was painted green in the spring.', 'The door was painted blue in the spring.'),
            ('A witness signs the ledger twice.', 'A witness signs the ledger once.')])
        self.assertEqual([row['before']['text'] for row in rows if row['type'] == 'removed'],
                         ['Nobody kept the receipt.'])

    def test_every_passage_appears_once_in_reading_order(self):
        drafts = {key: compare.parse_blocks((ROOT / relative).read_text(encoding='utf-8'))
                  for key, relative, _ in compare.DRAFTS}
        for old, new in (('first', 'second'), ('second', 'current'), ('first', 'current')):
            rows = compare.compare_blocks(drafts[old], drafts[new])
            for side, blocks in (('before', drafts[old]), ('after', drafts[new])):
                with self.subTest(old=old, new=new, side=side):
                    self.assertEqual([row[side]['startLine'] for row in rows if row[side]],
                                     [block.start_line for block in blocks])

    def test_build_writes_self_contained_offline_page(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'drafts').mkdir()
            (root / 'reviews').mkdir()
            for relative in ('BOOK.md', 'drafts/first.md', 'drafts/second.md', 'reviews/evidence.csv'):
                shutil.copyfile(ROOT / relative, root / relative)
            target = compare.build(root)
            page = target.read_text(encoding='utf-8')
            self.assertIn('id="comparison-data"', page)
            self.assertNotIn('<script src=', page)
            payload = page.split('<script id="comparison-data" type="application/json">', 1)[1].split('</script>', 1)[0]
            data = json.loads(payload)
            self.assertEqual(set(data['comparisons']), {'first-second', 'second-current', 'first-current'})
            self.assertGreater(data['evidenceLinks'], 0)


if __name__ == '__main__':
    unittest.main()
