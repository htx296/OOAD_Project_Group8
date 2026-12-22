from PIL import Image, ImageDraw, ImageFont
import math
import os
FD="/usr/share/fonts/truetype/liberation/LiberationSans-"
if not os.path.exists(FD+"Regular.ttf"):   # Windows: Arial has the same metrics as Liberation Sans
    FD=None
YEL=(255,255,200)
SS=8      # supersample
PX=4      # output px per pt
class Cv:
    def __init__(s,wpt,hpt):
        s.w,s.h=wpt,hpt
        s.img=Image.new("RGB",(int(wpt*SS*PX/ PX*PX/ PX*1),int(hpt*SS)),"white") if False else Image.new("RGB",(int(wpt*SS),int(hpt*SS)),"white")
        s.d=ImageDraw.Draw(s.img); s.fc={}
    def f(s,style,size):
        k=(style,size)
        if k not in s.fc:
            path=FD+style+".ttf" if FD else {"Regular":"arial.ttf","Bold":"arialbd.ttf","Italic":"ariali.ttf","BoldItalic":"arialbi.ttf"}[style]
            s.fc[k]=ImageFont.truetype(path,int(round(size*SS)))
        return s.fc[k]
    def tw(s,t,style,size): return s.f(style,size).getlength(t)/SS
    def P(s,*a): return [v*SS for v in a]
    def rect(s,x0,y0,x1,y1,fill=None,lw=0.6):
        s.d.rectangle(s.P(x0,y0,x1,y1),fill=fill,outline="black",width=max(1,int(lw*SS)))
    def line(s,x0,y0,x1,y1,lw=0.6,dash=None):
        if not dash:
            s.d.line(s.P(x0,y0,x1,y1),fill="black",width=max(1,int(lw*SS))); return
        L=math.hypot(x1-x0,y1-y0); ux,uy=(x1-x0)/L,(y1-y0)/L; t=0
        while t<L:
            e=min(t+dash[0],L)
            s.d.line(s.P(x0+ux*t,y0+uy*t,x0+ux*e,y0+uy*e),fill="black",width=max(1,int(lw*SS)))
            t+=dash[0]+dash[1]
    def text(s,x,y,t,style="Regular",size=7,anchor="la"):
        s.d.text((x*SS,y*SS),t,font=s.f(style,size),fill="black",anchor=anchor)
    def open_arrow(s,x0,y0,x1,y1,size=7,lw=0.6):   # arrow head at (x1,y1)
        a=math.atan2(y1-y0,x1-x0)
        for da in (0.4,-0.4):
            s.line(x1,y1,x1-size*math.cos(a+da),y1-size*math.sin(a+da),lw)
    def frame(s,name,size=9,m=3):
        s.rect(m,m,s.w-m,s.h-m,lw=0.9)
        tw=s.tw("pkg","Bold",size)+3+s.tw(name,"Regular",size)
        tabw=tw+8+size*0.9+4; th=size*1.9
        s.d.polygon([(m*SS,m*SS),((m+tabw)*SS,m*SS),((m+tabw)*SS,(m+th*0.55)*SS),((m+tabw-th*0.45)*SS,(m+th)*SS),(m*SS,(m+th)*SS)],fill="white",outline="black",width=int(0.9*SS))
        s.text(m+5,m+th/2,"pkg","Bold",size,"lm")
        s.text(m+5+s.tw("pkg","Bold",size)+3,m+th/2,name,"Regular",size,"lm")
        return m+th
    def folder(s,x,y,w,h,name,tabsize=8,fill=YEL,lw=0.8,namein=False):
        th=tabsize*1.9; tw=s.tw(name,"Bold",tabsize)+12
        if namein: tw=min(w*0.4,40)
        s.rect(x,y+th,x+w,y+h,fill=fill,lw=lw)
        s.rect(x,y,x+tw,y+th,fill=fill,lw=lw)
        if not namein: s.text(x+tw/2,y+th/2,name,"Bold",tabsize,"mm")
        return th
    def save(s,path):
        im=s.img.resize((int(s.w*PX),int(s.h*PX)),Image.LANCZOS); im.save(path,dpi=(72*PX,72*PX)); return im.size

# class box
FS=7.0; LH=7.9; PAD=2.6
def class_lines(c,stereo):
    attrs=["- %s : %s"%(a['name'],a['type']) for a in c['attrs']]
    ms=[]
    for m in c['methods']:
        o=m['out'].split('/')[0].strip(); sig=m['sig']
        ms.append(("-" if m['acc']=='private' else "+")+" "+sig+("" if o.lower() in("void","none","") else " : "+o))
    return attrs,ms
def class_h(attrs,ms):
    hdr=2*LH+PAD
    return hdr+ (max(len(attrs),1)*LH+PAD)+(max(len(ms),1)*LH+PAD)
def draw_class(cv,x,y,w,h,name,stereo,attrs,ms):
    cv.rect(x,y,x+w,y+h,fill=YEL,lw=0.6)
    hdr=2*LH+PAD*0.6
    cv.text(x+w/2,y+PAD*0.5+LH*0.5,"\u00ab%s\u00bb"%stereo,"Regular",FS,"mm")
    cv.text(x+w/2,y+PAD*0.5+LH*1.5,name,"Bold",FS+0.5,"mm")
    y1=y+hdr+PAD*0.4; cv.line(x,y1,x+w,y1)
    ah=max(len(attrs),1)*LH+PAD
    for i,a in enumerate(attrs): cv.text(x+PAD,y1+PAD*0.5+i*LH+LH/2,a,"Regular",FS,"lm")
    y2=y1+ah; cv.line(x,y2,x+w,y2)
    for i,a in enumerate(ms): cv.text(x+PAD,y2+PAD*0.5+i*LH+LH/2,a,"Regular",FS,"lm")
def hdr_h(): return 2*LH+PAD*0.6+PAD*0.4
def class_height(attrs,ms):
    return hdr_h()+max(len(attrs),1)*LH+PAD+max(len(ms),1)*LH+PAD
