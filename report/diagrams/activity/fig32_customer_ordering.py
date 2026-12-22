import sys,re
sys.path.insert(0,'.')
from uml import *
src=open('/home/user/report_extract/fix_round/SW/diagrams.py').read()
a=src.index('def fig32():'); b=src.index('\ndef ',a+10)
body=src[a:b]
if '--old' not in sys.argv:
    def rep(x,y):
        global body
        assert body.count(x)==1,x; body=body.replace(x,y)
    rep('["Customer", "System", "Kitchen"], 2040)','["Customer", "System", "Kitchen"], 2290)')
    S=270
    # shift every node from the session action downwards
    body=re.sub(r'(d\.(?:action|diamond|bar|final)\((?:C|Sx|K), )(\d+)',lambda m:m.group(1)+str(int(m.group(2))+(S if int(m.group(2))>=695 else 0)),body)
    rep('d.edge(d1.r, (xr, d1.cy), (xr, cs.cy), cs.r)',
        'd.edge(d1.r, (xr, d1.cy), (xr, d1b.cy), d1b.r)\n    d.edge(d1b.b, tiu.t)\n    d.edge(tiu.b, f2.t)\n    d.edge(d1b.l, (Sx - 180, d1b.cy), (Sx - 180, cs.cy - cs.h / 2 - 24), (Sx, cs.cy - cs.h / 2 - 24), cs.t)\n    d.text(Sx + 12, d1b.cy + 48, "[locked by another phone]", "l")\n    d.text(Sx - 40, d1b.cy - 20, "[free or same phone]", "r")')
    rep('d.edge(cs.l, (C, cs.cy), ent.t)','d.edge((Sx - cs.w / 2, cs.cy), (C, cs.cy), ent.t)') if False else None
    rep('    cs = d.action','    d1b = d.diamond(Sx, 680)\n    tiu = d.action(Sx, 780, "Show Table in use")\n    f2 = d.final(Sx, 865)\n    cs = d.action')
    rep('d2.cy - 20','d2.cy - 20') 
    rep('d.text(Sx - 14, 1428,','d.text(Sx - 14, %d,'%(1428+S))
exec(body)
fig32().save('fig32_old.png' if '--old' in sys.argv else 'fig32.png')
