"""Figure 3.3 - UC07 Kitchen order review activity diagram.  Usage: python fig33_kitchen_review.py [out.png]"""
import os, sys
HERE=os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0,os.path.join(HERE,'..','design'))
from astah import Cv, SS, YEL

K=3200/1540/4                      # drawing units -> pt (the PNG is 3200 px wide)
W,H=1540,2750
cv=Cv(W*K,H*K)
LW=1.1*K

def line(*p): 
    for a,b in zip(p,p[1:]): cv.line(a[0]*K,a[1]*K,b[0]*K,b[1]*K,LW)
def flow(*p):
    line(*p); a,b=p[-2],p[-1]
    cv.open_arrow(a[0]*K,a[1]*K,b[0]*K,b[1]*K,14*K,LW)
def text(x,y,t,size=20.5,style="Regular",anchor="mm"):
    for i,s in enumerate(t.split("\n")):
        cv.text(x*K,(y+(i-t.count("\n")/2)*26)*K,s,style,size*K,anchor)
def action(cx,y,t):
    h=75 if "\n" in t else 54
    cv.d.rounded_rectangle([v*K*SS for v in (cx-149,y,cx+149,y+h)],radius=13*K*SS,fill=YEL,outline="black",width=int(LW*SS))
    text(cx,y+h/2,t)
def diamond(cx,cy):
    cv.d.polygon([(x*K*SS,y*K*SS) for x,y in ((cx,cy-24.5),(cx+24.5,cy),(cx,cy+24.5),(cx-24.5,cy))],fill=YEL,outline="black",width=int(LW*SS))
def dot(cx,cy,r,fill):
    cv.d.ellipse([v*K*SS for v in (cx-r,cy-r,cx+r,cy+r)],fill=fill,outline="black",width=int(LW*SS))
def activity_final(cx,cy):
    dot(cx,cy,20,"white"); dot(cx,cy,13,"black")
def flow_final(cx,cy):
    dot(cx,cy,18,"white"); d=12.7
    line((cx-d,cy-d),(cx+d,cy+d)); line((cx-d,cy+d),(cx+d,cy-d))

# frame
line((4,4),(1536,4),(1536,H-5),(4,H-5),(4,4))
line((4,54),(296,54),(318,32),(318,4))
text(21,29,"act",21,"Bold","lm")
text(21+cv.tw("act ","Bold",21*K)/K,29,"Kitchen Order Review",21,anchor="lm")
text(770,116,"<<precondition>> Kitchen staff is logged in; the selected order is Pending. Confirm also requires an active table visit.",19)
text(770,154,"<<postcondition>> Order is Awaiting Payment or Rejected with a reason (Customer notified), or stays Pending.",19)

# swimlanes
BOTTOM=H-62
for x in (97,546,995,1444): line((x,241),(x,BOTTOM))
for y in (241,289,BOTTOM): line((97,y),(1444,y))
for x,t in ((321,"Kitchen"),(770,"System"),(1219,"Customer")): text(x,265,t,21,"Bold")

Kx,Sx,Cx=321,770,1219
dot(Kx,327,16,"black"); flow((Kx,343),(Kx,373))
action(Kx,373,"Select Pending order"); flow((470,400),(Sx,400),(Sx,459))
action(Sx,459,"Display items, table\nand notes"); flow((621,496),(Kx,496),(Kx,569))
action(Kx,569,"Review ability to\nfulfill order"); flow((Kx,644),(Kx,678))
diamond(Kx,703); text(227,681,"[confirm]",18.5)
flow((296,703),(117,703),(117,1713),(172,1713))
flow((Kx,727),(Kx,765)); text(360,741,"[reject]",18.5)
diamond(Kx,790); flow((Kx,814),(Kx,839))
action(Kx,839,"Select Reject;\nenter reason"); flow((470,876),(Sx,876),(Sx,936))
action(Sx,936,"Validate reason"); flow((Sx,990),(Sx,1024))
diamond(Sx,1049); text(671,1030,"[empty reason]",18.5)
flow((746,1049),(147,1049),(147,790),(296,790))
flow((Sx,1073),(Sx,1118)); text(851,1097,"[reason supplied]",18.5)
action(Sx,1118,"Recheck order is\nstill Pending"); flow((Sx,1193),(Sx,1217))
diamond(Sx,1242); text(665,1220,"[status changed]",18.5)
flow((746,1242),(588,1242),(588,1434),(621,1434))
flow((Sx,1266),(Sx,1301)); text(835,1280,"[still Pending]",18.5)
action(Sx,1301,"Save Rejected\nand reason"); flow((919,1338),(Cx,1338),(Cx,1398))
action(Cx,1398,"View rejection reason"); flow((Cx,1451),(Cx,1486)); activity_final(Cx,1506)
action(Sx,1397,"Show updated\norder state"); flow((Sx,1472),(Sx,1530),(470,1530))
action(Kx,1493,"View updated\norder state"); flow((Kx,1568),(Kx,1594)); flow_final(Kx,1612)

# confirm path
action(Kx,1687,"Select Confirm"); flow((470,1713),(Sx,1713),(Sx,1782))
action(Sx,1782,"Recheck order is\nstill Pending"); flow((Sx,1857),(Sx,1882))
diamond(Sx,1906); text(665,1885,"[status changed]",18.5)
flow((746,1906),(576,1906),(576,2462),(621,2462))
flow((Sx,1930),(Sx,1965)); text(835,1944,"[still Pending]",18.5)
action(Sx,1965,"Check the table visit\nis still active"); flow((Sx,2040),(Sx,2064))
diamond(Sx,2088); text(676,2067,"[visit ended]",18.5)
flow((746,2088),(600,2088),(600,2287),(621,2287))
flow((Sx,2112),(Sx,2147)); text(839,2126,"[visit active]",18.5)
action(Sx,2147,"Set Awaiting Payment;\nstart payment deadline"); flow((919,2184),(Cx,2184),(Cx,2233))
action(Cx,2233,"View total and\npayment request"); flow((Cx,2308),(Cx,2332)); activity_final(Cx,2352)
action(Sx,2249,"Refuse Confirm; order\nstays Pending"); flow((Sx,2324),(Sx,2357),(470,2357))
action(Kx,2320,"View refusal: order\ncan only be rejected"); flow((Kx,2395),(Kx,2421)); flow_final(Kx,2439)
action(Sx,2425,"Show updated\norder state"); flow((Sx,2500),(Sx,2557),(470,2557))
action(Kx,2520,"View updated\norder state"); flow((Kx,2595),(Kx,2621)); flow_final(Kx,2639)

cv.save(sys.argv[1] if len(sys.argv)>1 else os.path.join(HERE,'fig33_kitchen_review.png'))
