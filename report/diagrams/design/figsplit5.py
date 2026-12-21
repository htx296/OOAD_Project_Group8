import sys,json
sys.path.insert(0,'/home/user/report_extract/ch4/F/s')
from gfx import *
D=json.load(open('/home/user/report_extract/r5/C01/cls5.json'))
def build(names,stereo,title,out,ncols=4,maxw=168,FS=7.0,fixedW=734):
    Style.FS=FS; Style.LH=FS+1.0
    tmp=Cv(10,10)
    B={k:ClassBox(tmp,k,stereo,*class_strings(D[k]),maxw) for k in names}
    gap=8; m=6; TOP=3+9*1.9+3+8
    cw=max(b.w for b in B.values())
    W=2*m+6+ncols*cw+(ncols-1)*gap
    cols=[[] for _ in range(ncols)]; ch=[0]*ncols
    for k in sorted(names,key=lambda k:-B[k].h):
        i=ch.index(min(ch)); cols[i].append(k); ch[i]+=B[k].h+gap
    cols=[sorted(c,key=names.index) for c in cols]
    colH=max(ch)-gap; H=TOP+colH+m+6
    cv=Cv(W,H); cv.frame(title,9)
    for i,col in enumerate(cols):
        y=TOP; extra=colH-(sum(B[k].h for k in col)+gap*(len(col)-1))
        for j,k in enumerate(col):
            b=B[k]; h=b.h+(extra if j==len(col)-1 else 0)
            x=m+3+i*(cw+gap)
            old=b.h; b.h=h
            b.draw(cv,x,y,cw); b.h=old; y+=h+gap
    sz=cv.save(out); sc=min(1,734/W,490/H)
    print(out,sz,'W,H',round(W),round(H),'scale %.3f'%sc,'printed pt %.2f'%(FS*sc))
    return W,H
if __name__=='__main__':
    out='/home/user/report_extract/r5/C01/out/'
    Va=['V_LoginPage','V_Dashboard','V_OrderingWebsite','V_MenuPage','V_ItemDetailView','V_CartPage','V_OrderStatusPage','V_PaymentPage']
    Vb=[k for k in D if k.startswith('V_') and k not in Va]
    Ca=['C_SessionController','C_MenuController','C_CartController','C_OrderController','C_ReviewController','C_PaymentController','C_TrackingController']
    Cb=[k for k in D if k.startswith('C_') and k not in Ca]
    print(Vb,Cb)
    build(Va,'boundary','View – customer-facing and authentication classes',out+'fig43a.png')
    build(Vb,'boundary','View – staff classes',out+'fig43b.png')
    build(Ca,'control','Controller – ordering, review and payment controllers',out+'fig44a.png')
    build(Cb,'control','Controller – staff and administration controllers',out+'fig44b.png')
