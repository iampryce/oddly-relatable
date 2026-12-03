# Retarget: the Blender skeleton supplies ANGLES; the master image supplies SHAPES + PROPORTIONS (hands/shoes cut from the master, same limb lengths, same torso, same head views).
import json,sys,os,math,cv2,numpy as np
from PIL import Image,ImageDraw
import os as _os
W,H,K=int(_os.environ.get("PW",720)),int(_os.environ.get("PH",960)),2
INK=(20,20,24)
def cut(master,box,pad=2):
    g=cv2.cvtColor(master,cv2.COLOR_BGR2GRAY); x,y,w,h=box
    ink=(g<90).astype(np.uint8); op=cv2.morphologyEx(ink,cv2.MORPH_OPEN,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(15,15)))
    m=np.zeros_like(op); m[y:y+h,x:x+w]=op[y:y+h,x:x+w]; m=cv2.dilate(m,np.ones((5,5),np.uint8))
    a=(np.clip((205-g)/115.0,0,1)*m*255).astype(np.uint8); a=cv2.GaussianBlur(cv2.morphologyEx((a>100).astype(np.uint8)*255,cv2.MORPH_CLOSE,np.ones((5,5),np.uint8)),(5,5),0)[y-pad:y+h+pad,x-pad:x+w+pad]
    rgba=np.dstack([np.full(a.shape+(3,),INK,np.uint8),a]); return Image.fromarray(rgba,'RGBA')
def load_head(path):
    im=cv2.imread(path)[:-24]; near=(im.min(2)>228).astype(np.uint8)
    lab=cv2.connectedComponents(near,connectivity=4)[1]
    outside=np.isin(lab,np.unique(np.r_[lab[0],lab[-1],lab[:,0],lab[:,-1]]))&(near>0)
    a=cv2.GaussianBlur(np.where(outside,0,255).astype(np.uint8),(3,3),0)
    return Image.fromarray(np.dstack([im[:,:,::-1],a]),'RGBA')
class Char:
    """Character pack built from ONE master image + a head-view sheet. Nothing here is specific to this character except the numbers measured from its master."""
    def __init__(s,master_png,heads_dir,m=None):
        M=cv2.imread(master_png)
        s.m=m or dict(torso=132,uarm=68,farm=68,thigh=80,shin=80,head_up=107,hip_half=20,sh_half=9,hand_len=34)  # measured on the master (px at its native size)
        s.hand=dict(L=cut(M,(304,702,34,49)),R=cut(M,(405,692,29,48)))
        s.shoe=dict(L=cut(M,(331,863,45,19)),R=cut(M,(393,853,39,18)))
        s.heads={n:load_head(f'{heads_dir}/{n}.png') for n in ('front','three_left','side_left','three_right','down')}
    def head(s,yaw,pitch=0):
        a=abs(yaw);r=yaw>0
        if a<12: return s.heads['front']
        if a<40: return s.heads['three_right'] if r else s.heads['three_left']
        h=s.heads['side_left']; return h.transpose(Image.FLIP_LEFT_RIGHT) if r else h
def unit(a,b):
    d=np.array(b,float)-np.array(a,float); n=np.hypot(*d); return d/n if n>1e-6 else np.array([0,1.0])
def render(c,p,S,ground_dy=None):
    m=c.m; yaw=p['yaw']; wf=0.35+0.65*math.cos(math.radians(min(abs(yaw),90)))
    P=np.array(p['root'],float); u=unit(p['root'],p['neck']); perp=np.array([-u[1],u[0]])*-1  # screen-right of the torso axis
    if perp[0]<0: perp=-perp
    neck=P+u*m['torso']*S
    pts={}
    for sd,sx in (('L',-1),('R',1)):
        sh=neck+perp*sx*(m['sh_half']+4)*S*wf
        def ab(v,deg):  # arms hang slightly out from the body, as in the master (front view only)
            a=math.radians(deg*sx*wf); c_,s_=math.cos(a),math.sin(a); return np.array([v[0]*c_-v[1]*s_,v[0]*s_+v[1]*c_])
        el=sh+ab(unit(p['sh'+sd],p['el'+sd]),-9)*m['uarm']*S; wr=el+ab(unit(p['el'+sd],p['wr'+sd]),-9)*m['farm']*S
        hp=P+perp*sx*m['hip_half']*S*wf
        kn=hp+unit(p['hp'+sd],p['kn'+sd])*m['thigh']*S; an=kn+unit(p['kn'+sd],p['feet'+sd])*m['shin']*S
        pts[sd]=dict(sh=sh,el=el,wr=wr,hp=hp,kn=kn,an=an)
    dy=(max(p['feetL'][1],p['feetR'][1])-max(pts['L']['an'][1],pts['R']['an'][1])) if ground_dy is None else ground_dy
    sh=np.array([0,dy]);P=P+sh;neck=neck+sh
    for sd in 'LR':
        for k in pts[sd]: pts[sd][k]=pts[sd][k]+sh
    img=Image.new('RGB',(W*K,H*K),'white'); d=ImageDraw.Draw(img); Q=lambda v:(float(v[0])*K,float(v[1])*K)
    def line(a,b,w):
        d.line([Q(a),Q(b)],fill=INK,width=int(w*K))
        for q in (a,b): x,y=Q(q);r=w*K/2;d.ellipse([x-r,y-r,x+r,y+r],fill=INK)
    face=1 if yaw>12 else (-1 if yaw<-12 else 0)
    for sd in 'LR':  # legs + shoes
        q=pts[sd]; line(q['hp'],q['kn'],7*S**0.5); line(q['kn'],q['an'],7*S**0.5)
        sp=c.shoe[sd]; sp=sp.resize((int(sp.width*S*K),int(sp.height*S*K)),Image.LANCZOS)
        if face==1: sp=sp.transpose(Image.FLIP_LEFT_RIGHT) if sd=='R' else sp
        cx,cy=Q(q['an']); img.paste(sp,(int(cx-sp.width/2+face*8*K*S/1.2),int(cy-sp.height*0.35)),sp)
    # torso: the pale blob between the arm roots and the hips, as in the master
    tw=(40 if wf>0.9 else 30*wf+14)*S; L=m['torso']*S
    t=Image.new('RGBA',(int(tw*K),int(L*K)),(0,0,0,0)); td=ImageDraw.Draw(t)
    td.rounded_rectangle([0,0,t.width-1,t.height-1],radius=int(tw*K*0.32),fill=(214,216,230,255),outline=INK+(255,),width=int(4.5*K))
    ang=math.degrees(math.atan2(u[0],-u[1]))   # rotate so the blob's long axis follows the torso axis
    t=t.rotate(-ang,expand=True,resample=Image.BICUBIC); mid=(P+neck)/2; x,y=Q(mid); img.paste(t,(int(x-t.width/2),int(y-t.height/2)),t)
    d=ImageDraw.Draw(img)
    for sd in 'LR':  # arms + mitten hands
        q=pts[sd]; line(q['sh'],q['el'],7*S**0.5); line(q['el'],q['wr'],7*S**0.5)
        hs=c.hand[sd]; hs=hs.resize((int(hs.width*S*K),int(hs.height*S*K)),Image.LANCZOS)
        cv=Image.new('RGBA',(hs.width*2,hs.height*2),(0,0,0,0)); cv.paste(hs,(hs.width//2*2-hs.width//2,hs.height//2*2-hs.height//2-hs.height//2+int(hs.height*0.0)),hs)
        cv=Image.new('RGBA',(hs.height*2+4,hs.height*2+4),(0,0,0,0)); cv.paste(hs,(cv.width//2-hs.width//2,cv.height//2),hs)   # attach point (top-centre) at canvas centre
        fa=unit(q['el'],q['wr']); rot=math.degrees(math.atan2(fa[0],fa[1]))
        cv=cv.rotate(rot,resample=Image.BICUBIC); x,y=Q(q['wr']); img.paste(cv,(int(x-cv.width/2),int(y-cv.height/2)),cv)
    hd=c.head(yaw); hd=hd.resize((int(hd.width*S*K),int(hd.height*S*K)),Image.LANCZOS)
    hc=neck+u*m['head_up']*S; tilt=math.degrees(math.atan2(u[0],-u[1]))*0.5
    hd2=hd.rotate(-tilt,expand=True,resample=Image.BICUBIC); x,y=Q(hc); img.paste(hd2,(int(x-hd2.width/2),int(y-hd2.height*0.54)),hd2)
    out=dict(p); out.update(head=[float(hc[0]),float(hc[1])],neck=[float(neck[0]),float(neck[1])],root=[float(P[0]),float(P[1])],
        wrL=[float(pts['L']['wr'][0]),float(pts['L']['wr'][1])+m['hand_len']*S*0.5*0],wrR=[float(pts['R']['wr'][0]),float(pts['R']['wr'][1])],
        feetL=[float(pts['L']['an'][0]),float(pts['L']['an'][1])],feetR=[float(pts['R']['an'][0]),float(pts['R']['an'][1])])
    return img.resize((W,H),Image.LANCZOS),out
if __name__=='__main__':
    trk=json.load(open(sys.argv[1])); c=Char(sys.argv[2],sys.argv[3]); out=sys.argv[4]; n=int(sys.argv[5]); S=float(sys.argv[6]) if len(sys.argv)>6 else 1.2
    os.makedirs(out,exist_ok=True); nt=[]
    for i in range(n):
        im,o=render(c,trk[i],S); im.save(f'{out}/{i:04d}.png'); nt.append(o)
    json.dump(nt,open(out+'/track_draw.json','w')); print('drew',n)
