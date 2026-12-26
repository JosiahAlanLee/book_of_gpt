"""Bind the built reading edition as an EPUB 3 for e-readers and phones. Standard library only."""
import html
import re
import zipfile

NAME = 'Book_of_GPT.epub'
TITLE = 'The Book of GPT'
IDENTIFIER = 'https://github.com/JosiahAlanLee/book_of_gpt'
REVISED = '2026-12-21T00:00:00Z'  # date of the current text in BOOK.md; keeps rebuilds byte-identical
XHTML = 'xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" lang="en" xml:lang="en"'

# No colours or font sizes for body text: those belong to the reader's own settings.
CSS = '''h1,h2,h3{font-weight:normal;line-height:1.2;text-align:left;page-break-after:avoid;break-after:avoid}
h1{font-size:2.2em;margin:25% 0 .5em}h2{font-size:1.6em;margin:2em 0 1.2em}h3{font-size:1.15em;margin:2em 0 .8em}
p{margin:0 0 .9em;line-height:1.5}blockquote{margin:1.4em 0;padding-left:1em;border-left:2px solid}
nav ol{list-style:none;padding:0}nav li{margin:.5em 0}
'''


def sections(parts):
    """Split the rendered blocks into the title page, one file per chapter and the closing record."""
    found = [('title', TITLE, [])]
    for part in parts:
        if part == '<hr>':
            found.append(('record', None, []))
            continue
        if part.startswith('<h2'):
            number = sum(name.startswith('chapter') for name, _, _ in found) + 1
            found.append((f'chapter-{number:02}', heading(part), []))
        elif found[-1][1] is None:
            # The record opens with an h3 in the web edition; here it heads its own file.
            found[-1] = (found[-1][0], heading(part), [])
            part = part.replace('h3>', 'h2>')
        found[-1][2].append(part)
    return found


def heading(part):
    return html.unescape(re.sub(r'<[^>]+>', '', part))


def page(title, body, kind=''):
    return (f'<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE html>\n<html {XHTML}><head><title>{html.escape(title)}</title>'
            f'<link rel="stylesheet" type="text/css" href="book.css"/></head><body{kind}>\n{body}\n</body></html>\n')


def build(root, parts):
    found = sections(parts)
    listed = [(name, title) for name, title, _ in found]
    entries = ''.join(f'<li><a href="{name}.xhtml">{html.escape(title)}</a></li>' for name, title in listed)
    points = ''.join(f'<navPoint id="n{i}" playOrder="{i}"><navLabel><text>{html.escape(title)}</text></navLabel>'
                     f'<content src="{name}.xhtml"/></navPoint>' for i, (name, title) in enumerate(listed, 1))
    items = ''.join(f'<item id="{name}" href="{name}.xhtml" media-type="application/xhtml+xml"/>' for name, _ in listed)
    order = ['title', 'nav'] + [name for name, _ in listed[1:]]
    files = {
        'META-INF/container.xml': '<?xml version="1.0" encoding="UTF-8"?>\n<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
            '<rootfiles><rootfile full-path="book/book.opf" media-type="application/oebps-package+xml"/></rootfiles></container>\n',
        'book/book.opf': '<?xml version="1.0" encoding="UTF-8"?>\n<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="id" xml:lang="en">'
            f'<metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:identifier id="id">{IDENTIFIER}</dc:identifier><dc:title>{TITLE}</dc:title>'
            f'<dc:creator>GPT</dc:creator><dc:language>en</dc:language><meta property="dcterms:modified">{REVISED}</meta></metadata>'
            '<manifest><item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>'
            '<item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/><item id="css" href="book.css" media-type="text/css"/>'
            f'{items}</manifest><spine toc="ncx">' + ''.join(f'<itemref idref="{name}"/>' for name in order) + '</spine></package>\n',
        'book/toc.ncx': '<?xml version="1.0" encoding="UTF-8"?>\n<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1">'
            f'<head><meta name="dtb:uid" content="{IDENTIFIER}"/></head><docTitle><text>{TITLE}</text></docTitle><navMap>{points}</navMap></ncx>\n',
        'book/nav.xhtml': page('Contents', f'<nav epub:type="toc" id="toc"><h2>Contents</h2><ol>{entries}</ol></nav>'),
        'book/book.css': CSS,
    }
    for name, title, body in found:
        kind = {'title': ' epub:type="titlepage"', 'record': ' epub:type="backmatter"'}.get(name, ' epub:type="bodymatter"')
        files[f'book/{name}.xhtml'] = page(title, '\n'.join(re.sub(r'<(\w+) id="part-\d+">', r'<\1>', part) for part in body), kind)
    path = root / NAME
    with zipfile.ZipFile(path, 'w') as book:
        def add(name, text, method=zipfile.ZIP_DEFLATED):
            info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            info.compress_type = method
            info.external_attr = 0o644 << 16
            info.create_system = 3
            book.writestr(info, text)
        add('mimetype', 'application/epub+zip', zipfile.ZIP_STORED)
        for name, text in files.items():
            add(name, text)
    return path
