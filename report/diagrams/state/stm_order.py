import sys
sys.path.insert(0,'/home/user/report_extract/ui44b'); sys.path.insert(0,'/home/user/report_extract/ch4/F/s')
import importlib.util
src=open('/home/user/report_extract/ui44b/flows.py').read()
# reuse helper functions only (everything before the first diagram)
head=src[:src.index('# ---------------- customer')]
ns={}; exec(head,ns)
Cv=ns['Cv']; frame=ns['frame']; state=ns['state']; poly=ns['poly']; init=ns['init']; final=ns['final']
W,H=600,330
cv=Cv(W,H); frame(cv,"Order")
A,B,C=105,305,505; bw,bh=84,34
y1,y2,y3=80,170,295
init(cv,28,y1)
state(cv,A,y1,bw,bh,["Pending"])
state(cv,B,y1,bw,bh,["Awaiting","Payment"])
state(cv,C,y1,bw,bh,["Paid"])
state(cv,A,y2,bw,bh,["Rejected"])
state(cv,B,y2,bw,bh,["Cancelled"])
state(cv,C,y2,bw,bh,["Preparing"])
state(cv,C,y3,bw,bh,["Ready"])
state(cv,B,y3,bw,bh,["Served"])
final(cv,A,y3); final(cv,A,228); final(cv,B,228)
poly(cv,[(33,y1),(A-bw/2,y1)])
poly(cv,[(A+bw/2,y1),(B-bw/2,y1)],"confirmOrder [still Pending]\n/ startPaymentDeadline",((A+B)/2,y1-18),"mm")
poly(cv,[(A,y1+bh/2),(A,y2-bh/2)],"rejectOrder\n[reason provided]",(A+4,(y1+y2)/2),"lm")
poly(cv,[(B+bw/2,y1-9),(C-bw/2,y1-9)],"pay [non-cash and before deadline]",((B+C)/2,y1-18),"mm")
poly(cv,[(C-bw/2,y1+9),(B+bw/2,y1+9)],None) if False else None
poly(cv,[(B+bw/2,y1+9),(C-bw/2,y1+9)],"confirmCashPayment\n[pending Cash payment\nand before deadline]",((B+C)/2+16,y1+22),"mm")
poly(cv,[(B,y1+bh/2),(B,y2-bh/2)],"expireUnpaidOrders\n[deadline elapsed]\n/ markCancelled",(B+4,(y1+y2)/2-8),"lm")
poly(cv,[(C,y1+bh/2),(C,y2-bh/2)],"startPreparing",(C+4,(y1+y2)/2),"lm")
poly(cv,[(C,y2+bh/2),(C,y3-bh/2)],"markReady",(C+4,(y2+y3)/2),"lm")
poly(cv,[(C-bw/2,y3),(B+bw/2,y3)],"confirmServed\n[by assigned Waiter]",((B+C)/2,y3-24),"mm")
poly(cv,[(B-bw/2,y3),(A+7,y3)])
poly(cv,[(A,y2+bh/2),(A,228-7)])
poly(cv,[(B,y2+bh/2),(B,228-7)])
print(cv.save('/home/user/report_extract/r5/stm_order.png'))
