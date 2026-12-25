"""Buchkarten: python3 src/buch.py <kapitel.json>  (aus stex3/) hängt neue Karten an den Buchblock in index.html an.
Format: [[part,topic,q,a,src],...]; vorhandene Fragen werden aktualisiert."""
import json,hashlib,re,sys
h=open('index.html').read()
m=re.search(r'(/\* Buch: Fit für das Dritte Staatsexamen \*/\nB\.push\(\.\.\.)(\[\[.*\]\])(\.map\()',h)
rows=json.loads(m[2]); ix={r[0]:i for i,r in enumerate(rows)}; n=0
for p,t,q,a,s in json.load(open(sys.argv[1])):
    r=["f-"+hashlib.sha1(q.encode()).hexdigest()[:8],p,t,q,a,s]
    if r[0] in ix: rows[ix[r[0]]]=r
    else: rows.append(r); n+=1
assert len({r[0] for r in rows})==len(rows)
h=h[:m.start(2)]+json.dumps(rows,ensure_ascii=False)+h[m.end(2):]
open('index.html','w').write(h); print(n,'neu,',len(rows),'Buchkarten')
