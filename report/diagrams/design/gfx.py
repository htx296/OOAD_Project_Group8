# WP2 Astah-style helpers: wrapped class boxes, routed associations, crow's-foot ER
import sys,math,json
sys.path.insert(0,'/home/user/report_extract/ch4/F/s')
import astah
from astah import Cv,YEL,SS
from PIL import ImageFont
class Style: FS=7.0; LH=8.0; PAD=2.6
def wrap(cv,t,size,maxw,indent=7):
    if cv.tw(t,"Regular",size)<=maxw: return [t]
    out=[]; cur=''; ind=''
    for w in t.split(' '):
        tt=(cur+' '+w) if cur else w
        if cv.tw(ind+tt,"Regular",size)<=maxw or not cur: cur=tt
        else: out.append(ind+cur); cur=w; ind=' '*3
    out.append(ind+cur); return out
class ClassBox:
    def __init__(s,cv,name,stereo,attrs,ms,maxw):
        S=Style; s.name,s.stereo=name,stereo
        s.attrs=[l for a in attrs for l in wrap(cv,a,S.FS,maxw-2*S.PAD)]
        s.ms=[l for m in ms for l in wrap(cv,m,S.FS,maxw-2*S.PAD)]
        wmax=max([cv.tw(l,"Regular",S.FS) for l in s.attrs+s.ms]+[cv.tw(name,"Bold",S.FS+.5)])+2*S.PAD
        s.w=wmax; s.hdr=2*S.LH+S.PAD*.6+S.PAD*.4
        s.ah=max(len(s.attrs),1)*S.LH+S.PAD; s.mh=max(len(s.ms),1)*S.LH+S.PAD
        s.h=s.hdr+s.ah+s.mh; s.x=s.y=0
    def draw(s,cv,x=None,y=None,w=None):
        S=Style; x=s.x if x is None else x; y=s.y if y is None else y; w=s.w if w is None else w
        cv.rect(x,y,x+w,y+s.h,fill=YEL,lw=.6)
        cv.text(x+w/2,y+S.PAD*.5+S.LH*.5,"\u00ab%s\u00bb"%s.stereo,"Regular",S.FS,"mm")
        cv.text(x+w/2,y+S.PAD*.5+S.LH*1.5,s.name,"Bold",S.FS+.5,"mm")
        y1=y+s.hdr; cv.line(x,y1,x+w,y1)
        for i,a in enumerate(s.attrs): cv.text(x+S.PAD,y1+S.PAD*.5+i*S.LH+S.LH/2,a,"Regular",S.FS,"lm")
        y2=y1+s.ah; cv.line(x,y2,x+w,y2)
        for i,a in enumerate(s.ms): cv.text(x+S.PAD,y2+S.PAD*.5+i*S.LH+S.LH/2,a,"Regular",S.FS,"lm")
def class_strings(c):
    attrs=["- %s : %s"%(a['name'],a['type']) for a in c['attrs']]
    ms=[]
    for m in c['methods']:
        o=m['out'].split('/')[0].strip()
        ms.append(("-" if m['acc']=='private' else "+")+" "+m['sig']+("" if o.lower() in("void","none","") else " : "+o))
    return attrs,ms
# ---- routing
def anchor(b,side,f):
    if side=='L': return (b.x,b.y+f*b.h),(1,0)
    if side=='R': return (b.x+b.w,b.y+f*b.h),(-1,0)
    if side=='T': return (b.x+f*b.w,b.y),(0,1)
    return (b.x+f*b.w,b.y+b.h),(0,-1)
def fill_poly(cv,pts,fill="black"):
    cv.d.polygon([(x*SS,y*SS) for x,y in pts],fill=fill,outline="black")
def diamond(cv,P,u,L=9,Wd=3.2):
    n=(-u[1],u[0])
    pts=[P,(P[0]-u[0]*L/2+n[0]*Wd,P[1]-u[1]*L/2+n[1]*Wd),(P[0]-u[0]*L,P[1]-u[1]*L),(P[0]-u[0]*L/2-n[0]*Wd,P[1]-u[1]*L/2-n[1]*Wd)]
    fill_poly(cv,pts)
def mult(cv,P,u,text,shift=0,size=None):
    size=size or Style.FS-0.5
    ux,uy=u
    if ux==1: cv.text(P[0]-3-shift,P[1]-1.5,text,"Regular",size,"rb")
    elif ux==-1: cv.text(P[0]+3+shift,P[1]-1.5,text,"Regular",size,"lb")
    elif uy==1: cv.text(P[0]+3,P[1]-2-shift,text,"Regular",size,"lb")
    else: cv.text(P[0]+3,P[1]+2+shift,text,"Regular",size,"lt")
def polyline(cv,pts,dash=None,lw=.7):
    for a,b in zip(pts,pts[1:]):
        if abs(a[0]-b[0])+abs(a[1]-b[1])>0.01: cv.line(a[0],a[1],b[0],b[1],lw,dash)
def link(cv,A,sa,fa,B,sb,fb,ma='',mb='',kind='assoc',whole=None,xo=0,yo=0,via=None,role=None,rolepos=None,dir_a=None,dir_b=None):
    pa,ua=anchor(A,sa,fa); pb,ub=anchor(B,sb,fb)
    if via is not None: pts=[pa]+via+[pb]
    elif sa in 'LR' and sb in 'LR':
        xm=(pa[0]+pb[0])/2+xo
        pts=[pa,(xm,pa[1]),(xm,pb[1]),pb] if abs(pa[1]-pb[1])>.01 else [pa,pb]
    elif False: pass
    elif sa in 'TB' and sb in 'TB':
        ym=(pa[1]+pb[1])/2+yo
        pts=[pa,(pa[0],ym),(pb[0],ym),pb] if abs(pa[0]-pb[0])>.01 else [pa,pb]
    else: raise ValueError
    dash=(4,3) if kind=='use' else None
    polyline(cv,pts,dash)
    sa_sh=sb_sh=0
    if whole=='a': diamond(cv,pa,ua); sa_sh=11
    if whole=='b': diamond(cv,pb,ub); sb_sh=11
    if kind=='use': 
        a=pts[-2]; b=pts[-1]; cv.open_arrow(a[0],a[1],b[0],b[1],6,.7)
    if ma: mult(cv,pa,ua,ma,sa_sh)
    if mb: mult(cv,pb,ub,mb,sb_sh)
    if role:
        x,y=rolepos if rolepos else ((pts[1][0]+pts[2][0])/2,(pts[1][1]+pts[2][1])/2)
        cv.text(x+2,y,role,"Regular",Style.FS-.5,"lm")
    return pts
