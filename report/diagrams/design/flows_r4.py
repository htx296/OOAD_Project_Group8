import sys, math
sys.path.insert(0,'/home/user/report_extract/ch4/F/s')
from astah import Cv, YEL, SS
OUT='/home/user/report_extract/r4/P3/'
LW=0.7
def frame(cv,name,sz=8.5,m=3):
    cv.rect(m,m,cv.w-m,cv.h-m,lw=0.9)
    lab=name
    tabw=cv.tw("stm","Bold",sz)+4+cv.tw(lab,"Regular",sz)+16; th=sz*1.9
    cv.d.polygon([(m*SS,m*SS),((m+tabw)*SS,m*SS),((m+tabw)*SS,(m+th*0.55)*SS),((m+tabw-th*0.45)*SS,(m+th)*SS),(m*SS,(m+th)*SS)],fill="white",outline="black",width=int(0.9*SS))
    cv.text(m+5,m+th/2,"stm","Bold",sz,"lm"); cv.text(m+9+cv.tw("stm","Bold",sz),m+th/2,lab,"Regular",sz,"lm")
def state(cv,cx,cy,w,h,lines,sub=None,r=9,fill=YEL):
    cv.d.rounded_rectangle([(cx-w/2)*SS,(cy-h/2)*SS,(cx+w/2)*SS,(cy+h/2)*SS],radius=r*SS,fill=fill,outline="black",width=int(LW*SS))
    n=len(lines)+(len(sub) if sub else 0); lh=8.6; y=cy-(n-1)*lh/2
    for t in lines:
        cv.text(cx,y,t,"Bold" if t==lines[0] else "Regular",7.2,"mm"); y+=lh
    for t in (sub or []):
        cv.text(cx,y,t,"Regular",6.2,"mm"); y+=lh
def poly(cv,pts,label=None,lp=None,anchor="lm",sz=6.6,head=True,dash=None):
    for a,b in zip(pts,pts[1:]): cv.line(a[0],a[1],b[0],b[1],LW,dash)
    if head: cv.open_arrow(pts[-2][0],pts[-2][1],pts[-1][0],pts[-1][1],5.5,LW)
    if label:
        for i,t in enumerate(label.split("\n")):
            cv.text(lp[0],lp[1]+i*7.8,t,"Regular",sz,anchor)
def init(cv,x,y):
    cv.d.ellipse([(x-5)*SS,(y-5)*SS,(x+5)*SS,(y+5)*SS],fill="black")
def final(cv,x,y):
    cv.d.ellipse([(x-7)*SS,(y-7)*SS,(x+7)*SS,(y+7)*SS],outline="black",width=int(LW*SS),fill="white")
    cv.d.ellipse([(x-4)*SS,(y-4)*SS,(x+4)*SS,(y+4)*SS],fill="black")
def choice(cv,x,y,s=9):
    cv.d.polygon([(x*SS,(y-s)*SS),((x+s)*SS,y*SS),(x*SS,(y+s)*SS),((x-s)*SS,y*SS)],fill="white",outline="black",width=int(LW*SS))

# ---------------- customer ----------------
W,H=625,655
cv=Cv(W,H); frame(cv,"Customer Screen Flow")
A,B,C0=245,455,75; bw,bh=120,40
init(cv,A,45)
state(cv,A,90,bw,bh,["Scan QR"],["V_OrderingWebsite"])
state(cv,B,90,bw,bh,["Invalid QR","error"],["V_OrderingWebsite"])
state(cv,A,175,bw,bh,["Contact entry"],["V_OrderingWebsite"])
state(cv,C0,175,100,bh,["Table in use"],["V_OrderingWebsite"])
state(cv,A,260,bw,bh,["Digital Menu"],["V_MenuPage"])
state(cv,B,260,bw,bh,["Item Detail"],["V_ItemDetailView"])
state(cv,A,345,bw,bh,["Cart"],["V_CartPage"])
state(cv,B,345,bw,bh,["Cancelled"],["V_OrderStatusPage"])
state(cv,A,430,bw,bh+4,["Order Status","[Pending]"],["V_OrderStatusPage"])
state(cv,C0,430,90,bh+4,["Order","Rejected"],["V_OrderStatusPage"])
state(cv,B,430,bw,bh+6,["Payment"],["Cash / E-wallet / Bank card","V_PaymentPage"])
state(cv,B,515,bw,bh,["Awaiting Cash","Confirmation"],["V_OrderStatusPage"])
state(cv,B,600,bw,bh+8,["Order Status","Paid > Preparing >","Ready > Served"])
final(cv,A,600)
poly(cv,[(A,50),(A,70)])
poly(cv,[(A+bw/2,90),(B-bw/2,90)],"scanQR [invalid]",((A+B)/2,85),"mb")
poly(cv,[(B-bw/2,100),(A+bw/2,100)],"rescan",((A+B)/2,106),"mt")
poly(cv,[(A-bw/2,88),(C0,88),(C0,155)],"scanQR [locked\nby another phone]",(C0+4,108))
poly(cv,[(C0+50,185),(150,185),(150,102),(A-bw/2,102)],"[lock released\n/ rescan]",(146,126),"rm")
poly(cv,[(A,110),(A,155)],"scanQR [valid table]\n/ startSession",(A+5,126))
poly(cv,[(A,195),(A,240)],"submit contact /\nskip contact",(A+5,213))
poly(cv,[(A+bw/2,251),(B-bw/2,251)],"select item",((A+B)/2,246),"mb")
poly(cv,[(B-bw/2,269),(A+bw/2,269)],"back / addToCart",((A+B)/2,275),"mt")
poly(cv,[(A,280),(A,325)],"open cart",(A+5,302))
poly(cv,[(A,365),(A,408)],"submitOrder",(A+5,387))
poly(cv,[(A+bw/2,430),(B-bw/2,430)],"[Kitchen confirms]",((A+B)/2,425),"mb")
poly(cv,[(A-bw/2,430),(C0+45,430)],"[Kitchen rejects]",(A-bw/2-4,424),"rb")
poly(cv,[(C0,408),(C0,268),(A-bw/2,268)],"select Back\nto Menu",(C0+4,340))
poly(cv,[(B,410),(B,365)],"[deadline\nexpired]",(B-5,388),"rm")
poly(cv,[(B-bw/2,345),(A+bw/2+14,345),(A+bw/2+14,285),(A+bw/2,285)],"Back to\nMenu",(A+bw/2+18,318))
poly(cv,[(B,453),(B,495)],"select Cash",(B+5,474))
poly(cv,[(B-bw/2,520),(B-bw/2-16,520),(B-bw/2-16,385),(B-bw/2+14,385),(B-bw/2+14,365)],"[deadline expired]",(B-bw/2-20,470),"rm")
poly(cv,[(B,535),(B,576)],"[cashier confirms]",(B+5,556))
poly(cv,[(B+bw/2,440),(B+bw/2+14,440),(B+bw/2+14,600),(B+bw/2,600)],"select E-wallet /\nBank card",(B+bw/2+18,520),"lm")
poly(cv,[(B-bw/2,600),(A+7,600)],"[Served]",((A+B)/2+10,595),"mb")
cv.save(OUT+'fig413.png')

# ---------------- staff ----------------
W,H=468,462
cv=Cv(W,H); frame(cv,"Staff Screen Flow")
LX=200
init(cv,LX,45)
state(cv,LX,85,120,34,["Login"],["V_LoginPage"])
poly(cv,[(LX,50),(LX,68)])
choice(cv,LX,128)
poly(cv,[(LX,102),(LX,119)],"submit credentials",(LX+6,110))
poly(cv,[(LX-9,128),(112,128),(112,85),(LX-60,85)],"[invalid credentials]\nshow error",(108,106),"rm")
cv.text(LX+6,150,"[valid credentials]","Regular",6.6,"lm")
cx0,cy0,cx1,cy1=12,200,440,452
cv.d.rounded_rectangle([cx0*SS,cy0*SS,cx1*SS,cy1*SS],radius=10*SS,fill="white",outline="black",width=int(LW*SS))
cv.text(cx0+8,cy1-9,"Authenticated staff session","Bold",6.8,"lm")
cols=[72,172,277,387]; bw=90; bh=40
ys=[250,320,390]
names=["Kitchen","Cashier","Waiter","Manager"]
bus=170
poly(cv,[(LX,137),(LX,bus)],None,head=False)
cv.line(cols[0],bus,cols[3],bus,LW)
for c,n in zip(cols,names):
    poly(cv,[(c,bus),(c,ys[0]-bh/2)],"select %s"%n,(c+4,bus+14))
def two(c,y1,y2):
    poly(cv,[(c-8,y1+bh/2),(c-8,y2-bh/2)]); poly(cv,[(c+8,y2-bh/2),(c+8,y1+bh/2)])
def one(c,y1,y2): poly(cv,[(c,y1+bh/2),(c,y2-bh/2)])
k,ca,wa,m=cols
state(cv,k,ys[0],bw,bh,["Order Queue"],["V_OrderReviewPage"]); state(cv,k,ys[1],bw,bh,["Preparation"],["V_PreparationPage"])
state(cv,k,ys[2],bw,bh,["Item Availability"],["V_ItemAvailabilityPage"])
two(k,ys[0],ys[1]); two(k,ys[1],ys[2])
state(cv,ca,ys[0],bw,bh,["Cash Verification"],["V_CashierPage"]); state(cv,ca,ys[1],bw,bh,["Orders &","Transactions"],["V_HistoryPage"]); state(cv,ca,ys[2],bw,bh,["Order Detail"],["V_HistoryDetailView"])
two(ca,ys[0],ys[1]); one(ca,ys[1],ys[2])
state(cv,wa,ys[0],bw,bh,["Service Tasks"],["V_ServiceTaskPage"])
state(cv,m,ys[0],bw,bh,["Menu Management"],["V_MenuManagementPage","Items / Categories"]); state(cv,m,ys[1],bw,bh,["Staff Accounts"],["V_StaffAccountPage"]); state(cv,m,ys[2],bw,bh,["Sales Reports"],["V_SalesReportPage"])
two(m,ys[0],ys[1]); two(m,ys[1],ys[2])
poly(cv,[(m-bw/2,ys[2]),(223,ys[2]),(223,ys[0]+6),(ca+bw/2,ys[0]+6)],"[Manager]\nopen Cashier tab",(262,ys[2]-18),"mm")
cv.text(150,cy1-32,"Manager inherits Cashier: Cash Verification and Orders &","Regular",6.2,"mm")
cv.text(150,cy1-24,"Transactions are the same states, reached via the Cashier tab.","Regular",6.2,"mm")
poly(cv,[(cx1,330),(453,330),(453,85),(LX+60,85)],"Logout\n[from any screen]",(449,60),"rm")
cv.save(OUT+'fig414.png')
