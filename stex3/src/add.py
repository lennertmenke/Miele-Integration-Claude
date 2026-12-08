import json,sys,hashlib
# usage: python3 add.py <src label> < cards (JSON list of [part,topic,q,a,norm])
src=sys.argv[1];cards=json.load(sys.stdin)
with open('pbu.jsonl','a') as f:
  for p,t,q,a,n in cards:
    h=hashlib.sha1(q.encode()).hexdigest()[:8]
    f.write(json.dumps({"id":"p-"+h,"part":p,"topic":t,"q":q,"a":a,"src":(n+" · " if n else "")+src},ensure_ascii=False)+"\n")
print(sum(1 for _ in open('pbu.jsonl')))
