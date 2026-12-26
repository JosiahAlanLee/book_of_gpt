import re,html,pathlib
p=pathlib.Path
blocks=p('BOOK.md').read_text().strip().split('\n\n')
parts=[]
toc=[]
for b in blocks:
 b=b.strip()
 if b=='---':
  parts.append('<hr>')
  continue
 tag='p'
 for prefix,name in [('# ','h1'),('## ','h2'),('### ','h3'),('> ','blockquote')]:
  if b.startswith(prefix):
   tag=name
   b=b[len(prefix):]
   break
 b=html.escape(b,quote=False)
 b=re.sub(r'\[(.*?)\]\((https://[^)]+)\)',r'<a href="\2">\1</a>',b)
 b=re.sub(r'\*\*(.*?)\*\*',r'<strong>\1</strong>',b)
 b=re.sub(r'\*(.*?)\*',r'<em>\1</em>',b)
 ident=''
 if tag=='h2':
  num=len(toc)+1
  ident=f' id="part-{num}"'
  toc.append(f'<a href="#part-{num}">{b}</a>')
 parts.append(f'<{tag}{ident}>{b}</{tag}>')
assert len(toc)==15 and len([i for i in parts if i.startswith('<hr>')])==1
assert all(t.startswith(f'<a href="#part-{n}">{n}. ') for n,t in enumerate(toc,1))
import epub
book=epub.build(p('.'),parts)
print(book.name,book.stat().st_size,'bytes')

parts.insert(2,'<details><summary>Contents</summary><nav>'+''.join(toc)+'</nav></details>')
s='''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>The Book of GPT</title>
<style>
:root{--paper:#f8f4e9;--ink:#232723;--rust:#90361e}
@media(prefers-color-scheme:dark){:root{--paper:#171e1e;--ink:#e8e1d2;--rust:#f5a07d}}
body{max-width:33em;margin:0 auto;padding:7vh 6vw 12vh;color:var(--ink);background:var(--paper);font:clamp(1.15rem,2.3vw,1.38rem)/1.58 Georgia,serif}
h1,h2,h3{font-weight:400;line-height:1.13;text-wrap:balance}
h1{font-size:clamp(2.4rem,6vw,4.4rem);letter-spacing:-.05em;margin:0}
h2{font-size:1.76em;margin-top:3em;border-top:1px solid;padding-top:.75em;scroll-margin-top:1em}
a,h3,summary,blockquote{color:var(--rust)}
details{font: .8em/1.8 system-ui;margin:2em 0}
summary{cursor:pointer}nav a{display:block}blockquote{margin:1.5em 0;padding-left:1em;border-left:2px solid}
hr{margin:5em 0 2em}hr~p{font-size:.82em}
@media print{body{font-size:12pt;padding:0;background:white;color:black}h2{break-before:page;margin:0}details{display:none}h3{break-after:avoid}}
</style><body><main>'''+'\n'.join(parts)+'</main></body></html>'
assert s.count('href="https://')==len(re.findall(r'\]\(https://',p('BOOK.md').read_text()))
assert '](https://' not in s
p('index.html').write_text(s)
print(len(toc),'chapters',len(s),'characters')

import compare
comparison=compare.build(p('.'))
print(comparison.name,comparison.stat().st_size,'bytes')
