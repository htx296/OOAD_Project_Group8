import sys,json
sys.path.insert(0,'/home/user/report_extract/ch4/F/s')
from gfx import *
D=json.load(open('/home/user/report_extract/r6/P3/cls6.json'))
OUT=sys.argv[1] if len(sys.argv)>1 else '/home/user/report_extract/r6/P3/fig42.png'
MAXW=float(sys.argv[2]) if len(sys.argv)>2 else 140
Style.FS=float(sys.argv[3]) if len(sys.argv)>3 else 6.6; Style.LH=Style.FS+1.0
tmp=Cv(10,10)
B={k:ClassBox(tmp,k,'service' if k in ('M_KitchenQueue','M_SalesReport') else 'entity',*class_strings(D[k]),MAXW) for k in D if k.startswith('M_')}
class EnumBox(ClassBox):
    def __init__(s,cv,name,lits):
        ClassBox.__init__(s,cv,name,'enumeration',lits,[],200); s.mh=0; s.h=s.hdr+s.ah
    def draw(s,cv,x=None,y=None,w=None):
        S=Style; x=s.x if x is None else x; y=s.y if y is None else y; w=s.w if w is None else w
        cv.rect(x,y,x+w,y+s.h,fill=YEL,lw=.6)
        cv.text(x+w/2,y+S.PAD*.5+S.LH*.5,"\u00ab%s\u00bb"%s.stereo,"Regular",S.FS,"mm")
        cv.text(x+w/2,y+S.PAD*.5+S.LH*1.5,s.name,"Bold",S.FS+.5,"mm")
        y1=y+s.hdr; cv.line(x,y1,x+w,y1)
        for i,a in enumerate(s.attrs): cv.text(x+S.PAD,y1+S.PAD*.5+i*S.LH+S.LH/2,a,"Regular",S.FS,"lm")
B['OrderStatus']=EnumBox(tmp,'OrderStatus',['Pending','AwaitingPayment','Paid','Preparing','Ready','Served','Rejected','Cancelled'])
B['PaymentStatus']=EnumBox(tmp,'PaymentStatus',['Pending','Success','Cancelled'])
cols=[['M_Table','M_Cart','M_CartItem','M_Category'],['M_TableSession','M_MenuItem','M_OrderItem'],['M_Order','M_KitchenQueue','M_SalesReport'],['M_ServiceEvent','M_Payment','M_Notification'],['M_Role','M_StaffAccount','M_Session','OrderStatus','PaymentStatus']]
GXS=[40,40,58,60]; GY=28; LEFT=16; RIGHT=36; TOP=30+22
x=LEFT; colx=[]
for ci,c in enumerate(cols):
    w=max(B[k].w for k in c); colx.append((x,w))
    y=TOP
    for k in c:
        B[k].x=x; B[k].w=w; B[k].y=y; y+=B[k].h+GY
    x+=w+(GXS[ci] if ci<4 else 0)
W=x+RIGHT
H=max(B[c[-1]].y+B[c[-1]].h for c in cols)+14
# manual y tuning
ov=json.loads(sys.argv[4]) if len(sys.argv)>4 else {}
cv=Cv(W,H); cv.frame("Model",9)
for k,b in B.items(): b.draw(cv)
T=lambda k:B[k]
def L(*a,**k): return link(cv,*a,**k)
# associations
L(T('M_Role'),'B',.5,T('M_StaffAccount'),'T',.5,'1','0..*')
L(T('M_StaffAccount'),'B',.5,T('M_Session'),'T',.5,'1','0..*')
L(T('M_Table'),'R',.5,T('M_TableSession'),'L',.25,'1','0..*')
L(T('M_TableSession'),'L',.7,T('M_Cart'),'R',.5,'1','0..1')
L(T('M_Cart'),'B',.5,T('M_CartItem'),'T',.5,'1','0..*',whole='a')
L(T('M_CartItem'),'R',.5,T('M_MenuItem'),'L',.7,'0..*','1')
L(T('M_Category'),'R',.5,T('M_MenuItem'),'L',.9,'1','0..*',xo=0)
L(T('M_MenuItem'),'B',.5,T('M_OrderItem'),'T',.5,'1','0..*')
L(T('M_TableSession'),'R',.5,T('M_Order'),'L',.12,'1','0..*')
L(T('M_OrderItem'),'R',.5,T('M_Order'),'L',.5,'1..*','1',whole='b',xo=8)
L(T('M_Order'),'R',.15,T('M_ServiceEvent'),'L',.4,'1','0..1',xo=-19)
L(T('M_Order'),'R',.4,T('M_Payment'),'L',.3,'1','0..1',xo=-7)
L(T('M_Order'),'R',.7,T('M_Notification'),'L',.4,'1','0..*',xo=-2)
# staff associations
sa=T('M_StaffAccount')
L(T('M_ServiceEvent'),'R',.5,sa,'L',.15,'0..*','0..1',role='waiter',xo=-14)
L(T('M_Payment'),'R',.5,sa,'L',.45,'0..*','0..1',role='confirmedBy',xo=-14)
# use dependencies
L(T('M_Order'),'B',.5,T('M_KitchenQueue'),'T',.5,'','',kind='use',yo=0) if False else None
L(T('M_KitchenQueue'),'T',.5,T('M_Order'),'B',.5,'','',kind='use',role='\u00abuse\u00bb',rolepos=(T('M_KitchenQueue').x+T('M_KitchenQueue').w/2+1,T('M_KitchenQueue').y-12))
L(T('M_SalesReport'),'R',.5,T('M_Payment'),'L',.9,'','',kind='use',xo=9)
t,o,sr=T('M_Table'),T('M_Order'),T('M_SalesReport')
L(t,'T',.5,o,'T',.5,'1','0..*',via=[(t.x+t.w/2,TOP-15),(o.x+o.w/2,TOP-15)])
xv=o.x-10
L(sr,'L',.15,o,'L',.94,'','',kind='use',via=[(xv,sr.y+.15*sr.h),(xv,o.y+.94*o.h)])
cv.text(xv+3,sr.y-13,'\u00abuse\u00bb','Regular',Style.FS-.5,'lm')
print(cv.save(OUT),'W',W,'H',round(H),'scale',min(734/W,490/H))
for k,b in B.items(): print(k,round(b.x),round(b.y),round(b.w),round(b.h))
