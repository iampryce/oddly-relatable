# Hand-drawn style tools in the master's look: black outline, flat fills. Drawn at 4x and scaled down.
import math
from PIL import Image,ImageDraw
INK=(18,18,22,255); SS=4
def tape(case_w=64,case_h=48,blade=200,ext=1.0):
    """Tape measure: yellow case with window, thumb lock, belt clip; a ticked steel blade running right with an end hook. Case centre at (pad, pad)."""
    pad=int((case_h+10)*SS); L=int((blade*ext)*SS); W=pad+int(case_w*SS/2)+L+16*SS; H=2*pad
    im=Image.new('RGBA',(W,H),(0,0,0,0)); d=ImageDraw.Draw(im); cx,cy=pad,pad; w=int(3*SS)
    bl=int(blade*ext*SS)
    if bl>12*SS:   # blade first, so the case sits on top of it
        x0=cx+int(case_w*SS*0.30); y0=cy+int(case_h*SS*0.18); bh=int(10*SS)
        d.rectangle([x0,y0,x0+bl,y0+bh],fill=(226,228,232,255),outline=INK,width=int(2.5*SS))
        for i in range(1,int(bl/(7*SS))):
            x=x0+i*7*SS; big=(i%5==0); d.line([(x,y0),(x,y0+(bh*0.65 if big else bh*0.38))],fill=INK,width=int(1.6*SS))
        d.rectangle([x0+bl,y0-int(5*SS),x0+bl+int(5*SS),y0+bh+int(3*SS)],fill=(60,60,66,255),outline=INK,width=int(2*SS))   # end hook
    # case: rounded body, darker lower half, window, lock button, clip
    d.rounded_rectangle([cx-case_w*SS//2,cy-case_h*SS//2,cx+case_w*SS//2,cy+case_h*SS//2],radius=int(11*SS),fill=(245,200,40,255),outline=INK,width=w)
    d.rounded_rectangle([cx-case_w*SS//2+w,cy+int(case_h*SS*0.12),cx+case_w*SS//2-w,cy+case_h*SS//2-w],radius=int(9*SS),fill=(60,60,66,255))
    r=int(11*SS); d.ellipse([cx-r-int(6*SS),cy-r-int(7*SS),cx+r-int(6*SS),cy+r-int(7*SS)],fill=(235,240,245,255),outline=INK,width=int(2.5*SS))
    d.rounded_rectangle([cx+int(8*SS),cy-case_h*SS//2-int(6*SS),cx+int(22*SS),cy-case_h*SS//2+int(3*SS)],radius=int(3*SS),fill=(220,40,40,255),outline=INK,width=int(2*SS))
    return im.resize((W//SS,H//SS),Image.LANCZOS),(pad//SS,pad//SS)
def level(L=230,H_=30,bubble=0.0):
    """Spirit level: orange body, end caps, two handle cut-outs, centre vial with green fluid and a yellow bubble."""
    Wd=int(L*SS); Hd=int(H_*SS)+8*SS; im=Image.new('RGBA',(Wd,Hd),(0,0,0,0)); d=ImageDraw.Draw(im); w=int(3*SS); y0=4*SS; y1=Hd-4*SS
    d.rounded_rectangle([2*SS,y0,Wd-2*SS,y1],radius=int(5*SS),fill=(245,150,35,255),outline=INK,width=w)
    d.rectangle([2*SS,y0,2*SS+int(14*SS),y1],fill=(60,60,66,255),outline=INK,width=w); d.rectangle([Wd-2*SS-int(14*SS),y0,Wd-2*SS,y1],fill=(60,60,66,255),outline=INK,width=w)
    for fx in (0.27,0.73):   # handle holes
        cx=int(Wd*fx); d.rounded_rectangle([cx-int(14*SS),y0+int(6*SS),cx+int(14*SS),y1-int(6*SS)],radius=int(5*SS),fill=(255,255,255,255),outline=INK,width=int(2.5*SS))
    vx0,vx1=int(Wd*0.5)-int(28*SS),int(Wd*0.5)+int(28*SS)
    d.rounded_rectangle([vx0,y0+int(5*SS),vx1,y1-int(5*SS)],radius=int(7*SS),fill=(150,235,150,255),outline=INK,width=int(2.5*SS))
    bx=int(Wd*0.5+bubble*20*SS); br=int(7*SS); cy=(y0+y1)//2; d.ellipse([bx-br,cy-br,bx+br,cy+br],fill=(255,245,160,255),outline=INK,width=int(2*SS))
    for tx in (int(Wd*0.5)-int(11*SS),int(Wd*0.5)+int(11*SS)): d.line([(tx,y0+int(5*SS)),(tx,y1-int(5*SS))],fill=INK,width=int(1.8*SS))
    return im.resize((Wd//SS,Hd//SS),Image.LANCZOS)
if __name__=='__main__':
    sheet=Image.new('RGB',(760,300),'white')
    t,_=tape(blade=220,ext=1.0); sheet.paste(t,(10,10),t)
    t2,_=tape(blade=220,ext=0.35); sheet.paste(t2,(10,150),t2)
    l=level(); sheet.paste(l,(450,40),l); l2=level(bubble=0.6).rotate(8,expand=True,resample=Image.BICUBIC); sheet.paste(l2,(450,150),l2)
    sheet.save('tools_art.png')

def bag(open_amt=0.0,tape_in=True,w=150,h=104):
    """Tool bag: canvas body, two handles, front strap and buckle. open_amt 0..1 opens the top; the tape pokes out while still inside."""
    S4=4; Wd=int((w+30)*S4); Hd=int((h+60)*S4); im=Image.new('RGBA',(Wd,Hd),(0,0,0,0)); d=ImageDraw.Draw(im); lw=int(3*S4)
    x0=int(15*S4); x1=x0+int(w*S4); yb=Hd-int(6*S4); yt=yb-int(h*S4); canvas=(86,112,128,255); dark=(52,70,84,255)
    d.arc([x0+int(24*S4),yt-int(46*S4),x1-int(24*S4),yt+int(30*S4)],200,340,fill=INK,width=int(8*S4)); d.arc([x0+int(24*S4),yt-int(46*S4),x1-int(24*S4),yt+int(30*S4)],200,340,fill=(150,100,60,255),width=int(4*S4))
    if open_amt>0:   # open mouth: dark inside, two flaps folded back
        o=open_amt; d.ellipse([x0+int(8*S4),yt-int(12*S4*o),x1-int(8*S4),yt+int(18*S4)],fill=(25,25,30,255),outline=INK,width=lw)
        if tape_in: d.rounded_rectangle([x0+int(48*S4),yt-int(22*S4*o),x0+int(84*S4),yt+int(4*S4)],radius=int(7*S4),fill=(245,200,40,255),outline=INK,width=int(2.5*S4))
    d.polygon([(x0,yt+int(6*S4)),(x1,yt+int(6*S4)),(x1-int(8*S4),yb),(x0+int(8*S4),yb)],fill=canvas,outline=INK)
    d.line([(x0,yt+int(6*S4)),(x0+int(8*S4),yb),(x1-int(8*S4),yb),(x1,yt+int(6*S4))],fill=INK,width=lw)
    d.line([(x0,yt+int(6*S4)),(x1,yt+int(6*S4))],fill=INK,width=lw)
    d.rectangle([x0+int(w*S4*0.46),yt+int(6*S4),x0+int(w*S4*0.54),yb-int(3*S4)],fill=dark,outline=INK,width=int(2.5*S4))   # strap
    d.rounded_rectangle([x0+int(w*S4*0.42),yt+int(34*S4),x0+int(w*S4*0.58),yt+int(56*S4)],radius=int(4*S4),fill=(235,200,60,255),outline=INK,width=int(2.5*S4))   # buckle
    if open_amt>0: d.arc([x0+int(8*S4),yt-int(12*S4*open_amt),x1-int(8*S4),yt+int(18*S4)],180,360,fill=INK,width=lw)
    return im.resize((Wd//S4,Hd//S4),Image.LANCZOS)


def drill(L=96, H_=54):
    """Cordless drill pointing right: yellow body with a black grip and battery, chuck and bit. Drawn at 4x."""
    Wd, Hd = int(L * SS), int(H_ * SS); im = Image.new('RGBA', (Wd, Hd), (0, 0, 0, 0)); d = ImageDraw.Draw(im); w = int(2.6 * SS)
    d.rounded_rectangle([int(Wd*0.06), int(Hd*0.08), int(Wd*0.62), int(Hd*0.44)], radius=int(7*SS), fill=(245, 200, 40, 255), outline=INK, width=w)   # motor
    d.polygon([(int(Wd*0.30), int(Hd*0.40)), (int(Wd*0.48), int(Hd*0.40)), (int(Wd*0.44), int(Hd*0.86)), (int(Wd*0.26), int(Hd*0.86))], fill=(48, 48, 54, 255), outline=INK)     # grip
    d.rounded_rectangle([int(Wd*0.16), int(Hd*0.84), int(Wd*0.52), int(Hd*0.98)], radius=int(3*SS), fill=(70, 70, 78, 255), outline=INK, width=int(2*SS))               # battery
    d.rectangle([int(Wd*0.62), int(Hd*0.16), int(Wd*0.80), int(Hd*0.36)], fill=(90, 90, 98, 255), outline=INK, width=int(2.2*SS))                                      # chuck
    d.rectangle([int(Wd*0.80), int(Hd*0.23), int(Wd*0.98), int(Hd*0.29)], fill=(205, 208, 214, 255), outline=INK, width=int(1.6*SS))                                    # bit
    return im.resize((Wd // SS, Hd // SS), Image.LANCZOS)

def board(L=260, H_=34, shade=0):
    """A long wooden board seen from the side: flat fill, grain lines, dark ends."""
    Wd, Hd = int(L * SS), int(H_ * SS); im = Image.new('RGBA', (Wd, Hd), (0, 0, 0, 0)); d = ImageDraw.Draw(im); w = int(3 * SS)
    d.rounded_rectangle([int(2*SS), int(2*SS), Wd - int(2*SS), Hd - int(2*SS)], radius=int(4*SS), fill=(222 - shade, 170 - shade, 104 - shade // 2, 255), outline=INK, width=w)
    for fy, x0, x1 in ((0.38, 0.06, 0.62), (0.62, 0.30, 0.94), (0.5, 0.70, 0.88)):
        d.line([(int(Wd*x0), int(Hd*fy)), (int(Wd*x1), int(Hd*fy))], fill=(186, 134, 78, 255), width=int(1.8*SS))
    d.ellipse([int(Wd*0.82), int(Hd*0.30), int(Wd*0.88), int(Hd*0.70)], outline=(186, 134, 78, 255), width=int(1.8*SS))
    return im.resize((Wd // SS, Hd // SS), Image.LANCZOS)
