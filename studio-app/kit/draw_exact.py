import os
BGC=tuple(int(v) for v in os.environ.get("BGC","255,255,255").split(","))
# Draws the character EXACTLY at the Blender joints (the rig itself carries the master's proportions, see engine.PRO). No retargeting.
import json,sys,os,math,numpy as np
from PIL import Image,ImageDraw
from draw_master import Char,unit,W,H,K,INK
import face2
PLAN=None
VARIANT={}
ROUND=os.environ.get('STYLE')=='round'; SKINC=tuple(int(v) for v in os.environ.get('SKIN','244,200,160').split(',')); SHOE=tuple(int(v) for v in os.environ.get('SHOE','60,52,84').split(','))
TORSO=1.0
def emotion_at(t):
    e='calm'
    for st in PLAN or []:
        if st['t0']<=t<st['t0']+st['dur']+0.3: e=st.get('emotion') or 'calm'
    return e if e in face2.EMO else 'calm'
def blinking(t): return ((t+0.9)%3.4)<0.17 or ((t+2.2)%5.1)<0.17
def face_head(yaw,t):
    a=abs(yaw); v='front' if a<12 else ('three_left' if a<40 else 'side_left'); em,bl=emotion_at(t),blinking(t)
    if a>=12 and a<40 and yaw>0: v='three_right'
    h=face2.head(v,em,bl,variant={k:v for k,v in VARIANT.items() if k!='shirt'})
    return h.transpose(Image.FLIP_LEFT_RIGHT) if (v=='side_left' and yaw>0) else h
def render(c,p,S):
    yaw=p['yaw']; wf=0.35+0.65*math.cos(math.radians(min(abs(yaw),90)))
    img=Image.new('RGB',(W*K,H*K),BGC); d=ImageDraw.Draw(img); Q=lambda v:(float(v[0])*K,float(v[1])*K)
    lw=(7 if not ROUND else 19)*S**0.5; ol_w=5*S**0.5
    def line(a,b,w=lw):
        d.line([Q(a),Q(b)],fill=INK,width=int(w*K))
        for q in (a,b): x,y=Q(q);r=w*K/2;d.ellipse([x-r,y-r,x+r,y+r],fill=INK)
    def poly(pts,w=lw,col=None):
        d.line([Q(q) for q in pts],fill=INK,width=int(w*K),joint='curve')
        for q in (pts[0],pts[-1]): x,y=Q(q);r=w*K/2;d.ellipse([x-r,y-r,x+r,y+r],fill=INK)
        if ROUND and w>10*S**0.5:
            w2=w-2*ol_w; c=col or SKINC; d.line([Q(q) for q in pts],fill=c,width=int(w2*K),joint='curve')
            for q in pts: x,y=Q(q);r=w2*K/2;d.ellipse([x-r,y-r,x+r,y+r],fill=c)
    P0=np.array(p['root'],float); N0=np.array(p['neck'],float); U0=unit(P0,N0); PT=np.array([-U0[1],U0[0]])   # torso-relative 'screen right'
    TW=(84 if wf>0.9 else 44*wf+36)*S*TORSO; TT=0.5*TW
    face=1 if yaw>12 else (-1 if yaw<-12 else 0)
    for sd in 'LR':
        sx=-1 if sd=='L' else 1
        top=P0+PT*sx*(TW/2-7*S)+U0*10      # leg roots sit at the bottom corners of the torso, whatever the pose
        poly([top,p['kn'+sd],p['feet'+sd]])
        if ROUND:
            cx,cy=Q(p['feet'+sd]); rx,ry=24*S*K,13*S*K; ox=face*10*K; d.ellipse([cx-rx+ox,cy-ry*0.6,cx+rx+ox,cy+ry*1.4],fill=INK); d.ellipse([cx-rx+4*K+ox,cy-ry*0.6+4*K,cx+rx-4*K+ox,cy+ry*1.4-4*K],fill=SHOE); continue
        sp=c.shoe[sd]; sp=sp.resize((int(sp.width*S*K),int(sp.height*S*K)),Image.LANCZOS)
        cx,cy=Q(p['feet'+sd]); img.paste(sp,(int(cx-sp.width/2+face*8*K),int(cy-sp.height*0.35)),sp)
    P=np.array(p['root'],float); N=np.array(p['neck'],float); u=unit(P,N); L=np.hypot(*(N-P))
    tw=(84 if wf>0.9 else 44*wf+36)*S*TORSO; tt=0.5*tw   # the master's torso is a triangle: narrow at the neck, wide at the hips, round bottom
    Wd,Ht=int(tw*K),int(L*K); t=Image.new('RGBA',(Wd,Ht),(0,0,0,0)); td=ImageDraw.Draw(t); ol=int(4.5*K); rb=Wd*0.12
    def shape(inset,col):
        x0,x1=inset,Wd-inset; tx0,tx1=(Wd-tt*K)/2+inset*0.4,(Wd+tt*K)/2-inset*0.4
        if ROUND: td.rounded_rectangle([x0,inset,x1,Ht-inset],radius=int(min(Wd,Ht)*0.46),fill=col)
        else: td.polygon([(tx0,inset),(tx1,inset),(x1,Ht-rb),(x0,Ht-rb)],fill=col); td.ellipse([x0,Ht-2*rb+inset*0.2,x1,Ht-inset],fill=col)
    shape(0,INK+(255,)); shape(ol,tuple((VARIANT or {}).get('shirt',(214,216,230)))+(255,))
    t=t.rotate(-math.degrees(math.atan2(u[0],-u[1])),expand=True,resample=Image.BICUBIC); x,y=Q((P+N)/2); img.paste(t,(int(x-t.width/2),int(y-t.height/2)),t)
    d=ImageDraw.Draw(img)
    front=Image.new('RGBA',(W*K,H*K),(0,0,0,0))   # hands on their own layer: the overlay puts it ABOVE held props so things look gripped
    for sd in 'LR':
        sx=-1 if sd=='L' else 1
        topA=N0+PT*sx*(TT/2-3*S)-U0*4     # arm roots sit at the top corners of the torso
        poly([topA,p['el'+sd],p['wr'+sd]])
        hs=c.hand[sd]
        if ROUND:
            hs=Image.new('RGBA',(34,34),(0,0,0,0)); hd_=ImageDraw.Draw(hs); hd_.ellipse([1,1,33,33],fill=INK+(255,)); hd_.ellipse([5,5,29,29],fill=SKINC+(255,))
        hs=hs.resize((int(hs.width*S*K),int(hs.height*S*K)),Image.LANCZOS)
        cv=Image.new('RGBA',(hs.height*2+4,hs.height*2+4),(0,0,0,0)); cv.paste(hs,(cv.width//2-hs.width//2,cv.height//2),hs)
        fa=unit(p['el'+sd],p['wr'+sd]); cv=cv.rotate(math.degrees(math.atan2(fa[0],fa[1])),resample=Image.BICUBIC)
        x,y=Q(p['wr'+sd]); img.paste(cv,(int(x-cv.width/2),int(y-cv.height/2)),cv); front.paste(cv,(int(x-cv.width/2),int(y-cv.height/2)),cv)
    HS=float(os.environ.get('HS','1.0')); hd=face_head(yaw,p['t']); hd=hd.resize((int(hd.width*S*K*HS),int(hd.height*S*K*HS)),Image.LANCZOS)
    tilt=math.degrees(math.atan2(u[0],-u[1]))*0.6
    hh=hd.height/K; th=math.radians(tilt); Hc=np.array(p['head'],float)+np.array([-math.sin(th),math.cos(th)])*hh*0.30   # inside the lower head, so the head covers the join
    poly([N0-U0*2,Hc],lw*1.0)   # neck: always a line from the top of the torso to the head, so the head can never float off
    tilt=math.degrees(math.atan2(u[0],-u[1]))*0.6; hd=hd.rotate(-tilt,expand=True,resample=Image.BICUBIC)
    x,y=Q(p['head']); img.paste(hd,(int(x-hd.width/2),int(y-hd.height*0.54)),hd)
    return img.resize((W,H),Image.LANCZOS),front.resize((W,H),Image.LANCZOS)
if __name__=='__main__':
    import os; VARIANT=json.loads(os.environ.get('VARIANT','{}')); TORSO=float(os.environ.get('TORSO','1.0'))
    trk=json.load(open(sys.argv[1])); PLAN=json.load(open(sys.argv[8]))['plan'] if len(sys.argv)>8 else None; c=Char(sys.argv[2],sys.argv[3]); out=sys.argv[4]; a,b=int(sys.argv[5]),int(sys.argv[6]); S=float(sys.argv[7]) if len(sys.argv)>7 else 1.25
    K_=float(os.environ.get('SCALE','1.0')); CX,CY=[float(v) for v in os.environ.get('CENTER','280,760').split(',')]
    if K_!=1.0:   # fit the whole walk and wall in the panel: scale every joint about a ground point, and the sprites with it
        keys=('head','neck','root','shL','shR','elL','elR','wrL','wrR','hpL','hpR','knL','knR','feetL','feetR')
        for p in trk:
            for k in keys: p[k]=[CX+K_*(p[k][0]-CX),CY+K_*(p[k][1]-CY)]
        S*=K_
    os.makedirs(out,exist_ok=True); json.dump(trk,open(out+'/track_draw.json','w'))
    os.makedirs(out+'/front',exist_ok=True)
    for i in range(a,b):
        im,fr=render(c,trk[i],S); im.save(f'{out}/{i:04d}.png'); fr.save(f'{out}/front/{i:04d}.png')
    print('drew',a,b)
