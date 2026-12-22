import sys,json
sys.path.insert(0,'/home/user/report_extract/ch4/F/s')
from astah import *
from collections import defaultdict
edges=[tuple(e) for e in json.load(open('/home/user/report_extract/wp2/edges.json')) if not (e[0].startswith('V_') and e[1].startswith('V_'))]
edges=[e for e in edges if e not in (('C_AssignmentService','M_Order'),('C_ServiceController','M_StaffAccount'))]
edges+=[('V_LoginPage','C_AuthController'),('C_AuthController','M_StaffAccount'),('C_AuthController','M_Session'),('C_StaffController','M_Session'),('C_HistoryController','M_TableSession'),('C_ReviewController','M_KitchenQueue')]
edges=[e for e in edges if e not in (('C_OrderController','M_KitchenQueue'),('C_PaymentController','M_TableSession'),('C_ServiceController','M_TableSession'))]
vin=defaultdict(list); mout=defaultdict(list); cout=defaultdict(list)
for a,b in edges:
    if a[0]=='V' and b[0]=='C': vin[b].append(a)
    elif a[0]=='C' and b[0]=='M': mout[a].append(b)
    elif a[0]=='C' and b[0]=='V': cout[a].append(b)
order=['C_AuthController','C_SessionController','C_MenuController','C_CartController','C_OrderController','C_TrackingController','C_PaymentController','C_ReviewController','C_PreparationController','C_AssignmentService','C_ServiceController','C_StaffController','C_HistoryController','C_ReportController']
FS=8.2; CH=13; GAP=2; PADR=2.5
W=468
vx=14; vw=106; cx=vx+vw+26; cw=116; mx=cx+cw+24; mw=W-14-mx-0; chw=(mw-3*4)//2
# row heights
rows=[]
POLL=('V_ServiceTaskPage','V_OrderStatusPage','V_OrderReviewPage','V_PreparationPage')
SUB=('C_AuthController','C_StaffController')
for c in order:
    nv=len(vin[c])+len(cout[c]); nm=(len(mout[c])+1)//2
    hv=nv*CH+(nv-1)*GAP; hm=nm*CH+(nm-1)*GAP+6
    rows.append(max(hv,hm,CH)+2*PADR+(14 if nv==1 and (vin[c]+cout[c])[0] in POLL else 0))
    if c in SUB: rows[-1]=max(rows[-1],48,hm+18+2*PADR)
TOP=3+9*1.9+6
HDR=24
extra=CH+2*PADR
H=TOP+HDR+sum(rows)+extra+30
cv=Cv(W,H); cv.frame("Class dependency overview",9)
y0=TOP+HDR; y1=y0+sum(rows)+extra
for x,w,t in ((vx-6,vw+12,"\u00abboundary\u00bb View"),(cx-6,cw+12,"\u00abcontrol\u00bb Controller"),(mx-6,mw+8,"Model (\u00abentity\u00bb / \u00abservice\u00bb)")):
    cv.rect(x,TOP,x+w,y1,fill=None,lw=0.8)
    cv.rect(x,TOP,x+w,TOP+HDR-6,fill=YEL,lw=0.8)
    cv.text(x+w/2,TOP+(HDR-6)/2,t,"Bold",9,"mm")
def chip(x,cy,w,name):
    cv.rect(x,cy-CH/2,x+w,cy+CH/2,fill=YEL,lw=.6); cv.text(x+w/2,cy,name,"Regular",FS,"mm")
def arrow(xa,ya,xb,yb): cv.line(xa,ya,xb,yb,.7); cv.open_arrow(xa,ya,xb,yb,5.5,.7)
y=y0
for c,rh in zip(order,rows):
    if y>y0: cv.d.line([(vx-6)*SS,y*SS,(mx+mw+2)*SS,y*SS],fill=(190,190,190),width=SS//2)  # faint row separator
    cy=y+rh/2-(9 if c in SUB else 0)
    chip(cx,cy,cw,c)
    vs=[(v,'in') for v in vin[c]]+[(v,'out') for v in cout[c]]
    n=len(vs); hv=n*CH+(n-1)*GAP; vy0=cy-hv/2+CH/2
    ys=[vy0+i*(CH+GAP) for i in range(n)]
    busx=vx+vw+16
    for (v,d),yy in zip(vs,ys):
        chip(vx,yy,vw,v)
        if d=='in':
            if n==1:
                arrow(vx+vw,yy,cx,cy)
                if v in POLL: cv.text(vx+vw/2,yy+CH/2+5,'polls every 5 s','Regular',6.8,'mm')
            else: cv.line(vx+vw,yy,busx,yy,.7)
        else:
            if n==1: arrow(cx,cy,vx+vw,yy)
            else:
                cv.line(vx+vw,yy,busx,yy,.7)
    ins=[yy for (v,d),yy in zip(vs,ys) if d=='in']
    if n>1:
        allys=ys+[cy]; cv.line(busx,min(allys),busx,max(allys),.7)
        cv.line(busx,cy,cx,cy,.7); cv.open_arrow(busx,cy,cx,cy,5.5,.7)
        if cout[c]:  # arrow from controller back to view: bus is shared; draw direct dashed-free line
            pass
    # models
    ms=mout[c]; nm=(len(ms)+1)//2; gh=nm*CH+(nm-1)*GAP+6
    gx=mx; cv.rect(gx,cy-gh/2,gx+mw,cy+gh/2,fill=None,lw=.6)
    for i,m in enumerate(ms):
        r,k=divmod(i,2); chip(gx+4+k*(chw+4),cy-gh/2+3+CH/2+r*(CH+GAP),chw,m)
    arrow(cx+cw,cy,gx,cy)
    if c in SUB:
        sy=cy+CH+8; chip(cx,sy,cw,'C_AssignmentService'); arrow(cx+cw/2,cy+CH/2,cx+cw/2,sy-CH/2)
    if c=='C_PreparationController':
        py=y+rh
        cv.line(cx+cw/2,cy+CH/2,cx+cw/2,py+rows[order.index('C_AssignmentService')]/2-CH/2,.7); cv.open_arrow(cx+cw/2,cy+CH/2,cx+cw/2,py+rows[order.index('C_AssignmentService')]/2-CH/2,5.5,.7)
    y+=rh
# V_Dashboard
cy=y+extra/2
cv.d.line([(vx-6)*SS,y*SS,(mx+mw+2)*SS,y*SS],fill=(190,190,190),width=SS//2)
chip(vx,cy,vw,'V_Dashboard')
cv.text(cx-6+4,cy,"no controller dependency","Regular",FS,"lm")
ly=H-15
arrow(14,ly,44,ly)
cv.text(50,ly,"one-way association (navigation), derived from the Chapter 3 sequence messages","Regular",FS,"lm")
print(cv.save('/home/user/report_extract/r6/P3/fig41b.png'),W,H)
