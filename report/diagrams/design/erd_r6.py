import sys,re,zipfile,json,math
sys.path.insert(0,'/home/user/report_extract/ch4/F/s'); sys.path.insert(0,'/home/user/report_extract/wp2')
from astah import *
from dx import *
from gfx import wrap
DOCX=sys.argv[1]; OUT=sys.argv[2]
root=etree.fromstring(zipfile.ZipFile(DOCX).read('word/document.xml')); body=list(root[0])
T={}; order=[]
for i,e in enumerate(body):
    m=re.fullmatch(r'(\w+) Table',ptxt(e).strip()) if e.tag==W+'p' else None
    # staff_login_throttles: technical table without relationships, left out of the figure
    if m and m.group(1)!='staff_login_throttles' and body[i+1].tag==W+'tbl':
        rs=rows(body[i+1])
        if cell_text(cells(rs[0])[1])!='Fieldname': continue
        cols=[]
        for tr in rs[1:]:
            c=[cell_text(x) for x in cells(tr)]
            cols.append(dict(name=c[1],type=c[2],null=c[3]=='Yes',con=c[4]))
        T[m.group(1)]=cols; order.append(m.group(1))
assert len(T)==14,len(T)
FS=6.6; LH=8.4; TAGW=21
tmp=Cv(10,10)
class Ent:
    def __init__(s,name):
        s.name=name; s.cols=T[name]; s.rows=[]
        for c in s.cols:
            tag=[]
            if 'Primary Key' in c['con']: tag.append('PK')
            if 'Foreign Key' in c['con']: tag.append('FK')
            if 'Unique' in c['con'] and 'Primary' not in c['con']: tag.append('UQ')
            s.rows.append((','.join(tag),c['name']+' : '+c['type']+(' NULL' if c['null'] else ''),c))
        s.npk=sum(1 for r in s.rows if 'PK' in r[0])
        s.w=max(tmp.tw(r[1],'Regular',FS)+TAGW+8 for r in s.rows); s.w=max(s.w,tmp.tw(name,'Bold',FS+1)+12)
        s.hh=LH+5; s.h=s.hh+len(s.rows)*LH+6; s.x=s.y=0
    def rowy(s,col):
        for i,(t,txt,c) in enumerate(s.rows):
            if c['name']==col:
                return s.y+s.hh+(3 if True else 0)+i*LH+LH/2+(2 if i>=s.npk else 0)
    def draw(s,cv):
        x,y,w=s.x,s.y,s.w
        cv.rect(x,y,x+w,y+s.h,fill=YEL,lw=.7)
        cv.text(x+w/2,y+s.hh/2,s.name,'Bold',FS+1,'mm'); cv.line(x,y+s.hh,x+w,y+s.hh,.7)
        for i,(t,txt,c) in enumerate(s.rows):
            yy=y+s.hh+3+i*LH+LH/2+(2 if i>=s.npk else 0)
            if i==s.npk and s.npk: cv.line(x,y+s.hh+3+i*LH+1,x+w,y+s.hh+3+i*LH+1,.5)
            if t: cv.text(x+3,yy,t,'Bold',FS-1.2,'lm')
            cv.text(x+TAGW+3,yy,txt,'Bold' if 'PK' in t else 'Regular',FS,'lm')
E={n:Ent(n) for n in T}
cols=[['categories','menu_items'],['tables','table_sessions','carts','cart_items','order_items'],['orders','notifications'],['payments','service_events','roles','staff_accounts','staff_sessions']]
GXS=[34,52,42]; GY=27; LEFT=8; RIGHT=30; TOP=30+3
x=LEFT; cx=[]
for ci,c in enumerate(cols):
    w=max(E[k].w for k in c); cx.append((x,w)); y=TOP
    for k in c: E[k].x=x; E[k].w=w; E[k].y=y; y+=E[k].h+GY
    x+=w+(GXS[ci] if ci<3 else 0)
E['menu_items'].y=E['cart_items'].y-10
E['categories'].y=E['menu_items'].y-E['categories'].h-GY
E['orders'].y=TOP+30
E['notifications'].y=E['orders'].y+E['orders'].h+GY
W=x+RIGHT; H=max(e.y+e.h for e in E.values())+14
colof={k:i for i,c in enumerate(cols) for k in c}
cv=Cv(W,H); cv.frame("ERD",9)
for e in E.values(): e.draw(cv)
# crow's foot helpers; P on box edge, u = unit vector pointing away from box
def many(P,u,opt=True):
    n=(-u[1],u[0]); b=(P[0]+u[0]*9,P[1]+u[1]*9)
    for k in (-4.5,0,4.5): cv.line(b[0],b[1],P[0]+n[0]*k,P[1]+n[1]*k,.7)
    cv.line(P[0],P[1],P[0]+u[0]*0.1,P[1]+u[1]*0.1,.7)
    if opt: circle((P[0]+u[0]*13.5,P[1]+u[1]*13.5))
def bar(P,u,d):
    n=(-u[1],u[0]); q=(P[0]+u[0]*d,P[1]+u[1]*d); cv.line(q[0]-n[0]*3.5,q[1]-n[1]*3.5,q[0]+n[0]*3.5,q[1]+n[1]*3.5,.8)
def circle(c,r=2.6):
    cv.d.ellipse([(c[0]-r)*SS,(c[1]-r)*SS,(c[0]+r)*SS,(c[1]+r)*SS],fill="white",outline="black",width=int(.7*SS))
def one(P,u,opt=False):
    bar(P,u,5)
    if opt: circle((P[0]+u[0]*10.5,P[1]+u[1]*10.5))
    else: bar(P,u,8.5)
FK=[]
for n,e in E.items():
    for c in e.cols:
        m=re.search(r'Foreign Key \((\w+)\.(\w+)\)',c['con'])
        if m: FK.append((n,c['name'],m.group(1),m.group(2),c['null'],'Unique' in c['con']))
print(len(FK),'FKs')
side_off={}
def er(child,col,parent,pk,null,uq,xo=0,pside=None,cside=None,loop=14):
    C=E[child]; P=E[parent]; cy=C.rowy(col); py=P.rowy(pk)
    if colof[child]==colof[parent] and cols[colof[child]].index(child)==cols[colof[child]].index(parent)+1 and not pside=='R':
        xv=C.x+C.w*(0.3+xo); pts=[(xv,P.y+P.h),(xv,C.y)]; up=(0,1); uc=(0,-1)
    elif colof[child]==colof[parent]:
        sd=pside or 'R'
        if sd=='R': xs=max(C.x+C.w,P.x+P.w)+loop; px=P.x+P.w; cxp=C.x+C.w; u=(1,0)
        else: xs=min(C.x,P.x)-loop; px=P.x; cxp=C.x; u=(-1,0)
        pts=[(px,py),(xs,py),(xs,cy),(cxp,cy)]; up=uc=u
    else:
        if colof[parent]<colof[child]: px=P.x+P.w; cxp=C.x; up=(1,0); uc=(-1,0)
        else: px=P.x; cxp=C.x+C.w; up=(-1,0); uc=(1,0)
        xm=(px+cxp)/2+xo; pts=[(px,py),(xm,py),(xm,cy),(cxp,cy)]
    for a,b in zip(pts,pts[1:]):
        if abs(a[0]-b[0])+abs(a[1]-b[1])>.01: cv.line(a[0],a[1],b[0],b[1],.7)
    one(pts[0],up,null)
    if uq: one(pts[-1],uc,True)
    else: many(pts[-1],uc,True)
# per-link tuning
cfg={('payments','order_id'):dict(xo=-12),('service_events','order_id'):dict(xo=-2),
 ('orders','assigned_waiter_id'):dict(xo=12),
 ('orders','table_id'):dict(xo=-14),('orders','table_session_id'):dict(xo=-2),
 ('order_items','order_id'):dict(xo=12),
 ('order_items','item_id'):dict(xo=-8),('cart_items','item_id'):dict(xo=6),
 ('payments','confirmed_by_staff_id'):dict(pside='R',loop=12),
 ('service_events','waiter_id'):dict(pside='R',loop=22)}
for child,col,parent,pk,null,uq in FK:
    er(child,col,parent,pk,null,uq,**cfg.get((child,col),{}))
# legend
lx,ly=E['notifications'].x,E['notifications'].y+E['notifications'].h+GY
lw=cx[2][1]
items=["PK = primary key; FK = foreign key; UQ = unique; NULL = nullable (other columns are NOT NULL).",
"orders.request_id UNIQUE prevents duplicate orders (UC04 A3).",
"order_items store item_name_snapshot / unit_price_snapshot so history is kept (UC13 A2).",
"staff_accounts.is_active enables soft deactivation (UC14 A3).",
"orders.payment_deadline is enforced by APScheduler to auto-cancel unpaid orders (UC05 A3).",
"notifications.recipient_id holds a staff_id or a table_session_id (recipient_type); it has no FK.",
"An order has at least one order_items row; the application enforces this, not the schema."]
lines=[]
for t in items: lines+= [('\u2022 '+wrap(cv,t,FS-.5,lw-12)[0],)] if False else [("\u2022 " if j==0 else "   ")+l.strip() for j,l in enumerate(wrap(cv,t,FS-.5,lw-12))]
lh=LH-.3; sym=30
lyh=16+sym+len(lines)*lh+8
cv.rect(lx,ly,lx+lw,ly+lyh,fill="white",lw=.7)
cv.text(lx+5,ly+8,"Legend","Bold",FS+.5,"lm")
# symbols
sy=ly+22
def mini(y,label,fn):
    cv.line(lx+8,y,lx+38,y,.7); fn(); cv.text(lx+46,y,label,"Regular",FS-.5,"lm")
cv.line(lx+8,sy,lx+36,sy,.7); one((lx+8,sy),(1,0),False); many((lx+36,sy),(-1,0),True)
cv.text(lx+46,sy,"one : zero or many","Regular",FS-.5,"lm")
sy+=14
cv.line(lx+8,sy,lx+36,sy,.7); one((lx+8,sy),(1,0),True); one((lx+36,sy),(-1,0),True)
cv.text(lx+46,sy,"optional parent / UNIQUE FK","Regular",FS-.5,"lm")
for i,l in enumerate(lines): cv.text(lx+5,ly+16+sym+i*lh+4,l,"Regular",FS-.5,"lm")
H2=max(H,ly+lyh+10)
assert ly+lyh+8<=H,(ly+lyh,H)
print(cv.save(OUT),'W',round(W),'H',round(H2),'scale %.3f'%min(734/W,490/H2))
