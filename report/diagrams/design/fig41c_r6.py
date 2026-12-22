import sys
sys.path.insert(0,'/home/user/report_extract/ch4/F/s')
from astah import *
W=468; H=246
cv=Cv(W,H)
# frame with "dd" keyword
m=3; size=9; name="Deployment diagram"
cv.rect(m,m,W-m,H-m,lw=0.9)
tw=cv.tw("dd","Bold",size)+3+cv.tw(name,"Regular",size); tabw=tw+8+size*0.9+4; th=size*1.9
cv.d.polygon([(m*SS,m*SS),((m+tabw)*SS,m*SS),((m+tabw)*SS,(m+th*0.55)*SS),((m+tabw-th*0.45)*SS,(m+th)*SS),(m*SS,(m+th)*SS)],fill="white",outline="black",width=int(0.9*SS))
cv.text(m+5,m+th/2,"dd","Bold",size,"lm"); cv.text(m+5+cv.tw("dd","Bold",size)+3,m+th/2,name,"Regular",size,"lm")
D=6  # 3D depth
def node(x,y,w,h,stereo,title,fill=YEL):
    # back/top/right faces
    cv.d.polygon([(x*SS,y*SS),((x+D)*SS,(y-D)*SS),((x+w+D)*SS,(y-D)*SS),((x+w)*SS,y*SS)],fill=fill,outline="black",width=int(.7*SS))
    cv.d.polygon([((x+w)*SS,y*SS),((x+w+D)*SS,(y-D)*SS),((x+w+D)*SS,(y+h-D)*SS),((x+w)*SS,(y+h)*SS)],fill=fill,outline="black",width=int(.7*SS))
    cv.rect(x,y,x+w,y+h,fill=fill,lw=.8)
    cv.text(x+w/2,y+8,"\u00ab%s\u00bb"%stereo,"Regular",7,"mm")
    cv.text(x+w/2,y+17,title,"Bold",8,"mm")
    cv.line(x,y+24,x+w,y+24,.6)
def comp(x,y,w,h,stereo,lines,bold=None):
    cv.rect(x,y,x+w,y+h,fill="white",lw=.6)
    # component icon
    ix=x+w-13; cv.rect(ix,y+4,ix+8,y+12,fill="white",lw=.5); cv.rect(ix-2,y+6,ix+1,y+8,fill="white",lw=.5); cv.rect(ix-2,y+9,ix+1,y+11,fill="white",lw=.5)
    cv.text(x+w/2-6,y+8,"\u00ab%s\u00bb"%stereo,"Regular",6.0,"mm")
    cv.text(x+w/2-4,y+17,bold,"Bold",7.5,"mm")
    for i,l in enumerate(lines): cv.text(x+w/2,y+27+i*8.5,l,"Regular",6.8,"mm")
def arrow(pts,label=None,lpos=None,dash=None,size=7):
    for a,b in zip(pts,pts[1:]): cv.line(a[0],a[1],b[0],b[1],.8,dash)
    cv.open_arrow(pts[-2][0],pts[-2][1],pts[-1][0],pts[-1][1],size,.8)
    if label:
        for i,l in enumerate(label.split('\n')): cv.text(lpos[0],lpos[1]+i*8,l,"Regular",6.8,"mm")
# client devices
cx,cw=14,108
node(cx,50,cw,70,"device","Customer phone")
comp(cx+8,80,cw-16,32,"execution environment",["(mobile-first pages)"],"Web browser")
node(cx,150,cw,76,"device","Staff device")
comp(cx+6,180,cw-12,40,"execution environment",["Cashier, Kitchen,","Waiter, Manager"],"Web browser")
# VPS
vx,vw=190,160
node(vx,40,vw,190,"device","VPS (Linux server)")
comp(vx+10,70,vw-20,40,"execution environment",["TLS termination, reverse proxy"],"Nginx")
comp(vx+10,118,vw-20,48,"execution environment",["MVC application (View, Controller,","Model packages), HTMX fragments"],"Gunicorn + Django app")
comp(vx+10,174,vw-20,50,"execution environment",["payment-deadline expiry, idle table-","session release, waiter-task retry,","7-day contact-data purge"],"APScheduler process")
# DB
dx,dw=396,62
node(dx,95,dw,90,"device","MySQL server")
cv.text(dx+dw/2,95+24+14,"\u00abdatabase\u00bb","Regular",6.5,"mm"); cv.text(dx+dw/2,95+24+26,"15 tables","Regular",7,"mm"); cv.text(dx+dw/2,95+24+36,"(Section 4.3)","Regular",6.5,"mm")
# links
ny=90
arrow([(cx+cw-8,96),(cx+cw+20,96),(cx+cw+20,ny),(vx+10,ny)],"HTTPS\n5 s polling\n(status pages,\nstaff lists)",(cx+cw+36,52))
arrow([(cx+cw-8,196),(cx+cw+20,196),(cx+cw+20,ny),(vx+10,ny)])
cv.d.ellipse([(cx+cw+20-2)*SS,(ny-2)*SS,(cx+cw+20+2)*SS,(ny+2)*SS],fill="black")
arrow([(vx+vw/2,110),(vx+vw/2,118)],None,None)
cv.text(vx+vw/2+6,114,"HTTP","Regular",6,"lm")
arrow([(vx+vw-10,142),(vx+vw+10,142),(vx+vw+10,150),(dx,150)],None,None)
arrow([(vx+vw-10,199),(vx+vw+30,199),(vx+vw+30,172),(dx,172)])
cv.text((vx+vw+dx)/2+1,160,'MySQL','Regular',6.3,'mm'); cv.text((vx+vw+dx)/2+1,167,'protocol','Regular',6.3,'mm')
print(cv.save('/home/user/report_extract/r6/P3/fig41c.png'),W,H)
