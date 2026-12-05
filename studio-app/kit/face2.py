# Faceless head bases + procedural face layers for every head view (tutorial: head layer + eye / pupil / mouth layers)
import os
import cv2,numpy as np,math
from PIL import Image,ImageDraw,ImageChops
INK=(18,18,22); SKIN=tuple(int(v) for v in os.environ.get('FACE_SKIN','253,253,254').split(',')); K=4   # FACE_SKIN: the eyelid colour, the head's skin
# per view (px in the cut head image, stub already removed): eyes (cx,cy,rx,ry), mouth (cx,cy,w,tilt deg), look = pupil shift direction (-1 left .. 1 right), mirror flag handled by the caller
V=dict(
 front=dict(eyes=[(82,123,26,26),(158,124,26,26)],mouth=(115,178,70,0),look=0.0),
 three_left=dict(eyes=[(45,117,15,23),(103,117,22,25)],mouth=(76,170,44,12),look=-0.5),
 side_left=dict(eyes=[(51,112,14,22)],mouth=(62,166,26,25),look=-1.0),
 three_right=dict(eyes=[(122,120,22,25),(177,120,15,23)],mouth=(138,170,44,-12),look=0.5),
 down=dict(eyes=[(68,170,24,17),(147,172,24,17)],mouth=(112,196,60,0),look=0.0,down=True))
EMO=dict(
 calm=dict(lid=0.0,brow=(0,0),mouth='neutral',pup=(0,0)),
 happy=dict(lid=0.25,brow=(-4,8),mouth='grin',pup=(0,0)),
 unsure=dict(lid=0.1,brow=(10,-4),mouth='wave',pup=(0.35,-0.2)),
 frustrated=dict(lid=0.35,brow=(-14,4),mouth='flat',pup=(0,0)),
 tired=dict(lid=0.55,brow=(6,-6),mouth='flat_s',pup=(0,0.25)),
 proud=dict(lid=0.15,brow=(-3,10),mouth='smile_big',pup=(0,-0.15)),
 satisfied=dict(lid=0.22,brow=(0,4),mouth='smile',pup=(0,0.1)))
def faceless(path,view):
    im=cv2.imread(path)[:-24]; g=cv2.cvtColor(im,cv2.COLOR_BGR2GRAY); B,G,R=[im[:,:,i].astype(int) for i in range(3)]
    pink=(R-G)>18; brown=((R-B)>22)&(g<200); m=np.zeros(g.shape,np.uint8); cfg=V[view]
    for cx,cy,rx,ry in cfg['eyes']:
        e=np.zeros(g.shape,np.uint8); cv2.ellipse(e,(cx,cy),(rx+8,ry+8),0,0,360,255,-1); e[pink]=0; im[e>0]=SKIN[::-1]
        y0=max(0,cy-ry-30); y1=cy-ry+2; sub=((g[y0:y1,cx-rx-8:cx+rx+8]<225)&~brown[y0:y1,cx-rx-8:cx+rx+8]&~pink[y0:y1,cx-rx-8:cx+rx+8]).astype(np.uint8)*255
        m[y0:y1,cx-rx-8:cx+rx+8]|=cv2.dilate(sub,np.ones((9,9),np.uint8))   # old brows
    mx,my,mw,_=cfg['mouth']; y0,y1=my-24,my+26; x0,x1=int(mx-mw*0.7),int(mx+mw*0.7)
    sub=((g[y0:y1,x0:x1]<225)&~brown[y0:y1,x0:x1]&~pink[y0:y1,x0:x1]).astype(np.uint8)*255; m[y0:y1,x0:x1]|=cv2.dilate(sub,np.ones((9,9),np.uint8))
    m[pink]=0; m[brown]=0
    # protect the face outline: never touch pixels near the head silhouette
    return cv2.inpaint(im,m,5,cv2.INPAINT_TELEA)
def eye_sprite(lid,pup,R=40,s=K):
    S=2*R*s; img=Image.new('RGBA',(S,S),(0,0,0,0)); d=ImageDraw.Draw(img); c=S/2; r=R*s*0.92
    if lid<1.0:
        d.ellipse([c-r,c-r,c+r,c+r],fill=(255,255,255,255),outline=INK+(255,),width=int(4*s))
        px,py=c+pup[0]*r*0.45,c+pup[1]*r*0.45; pr=r*0.40
        d.ellipse([px-pr,py-pr,px+pr,py+pr],fill=INK+(255,)); h=pr*0.28; d.ellipse([px+pr*0.2-h,py-pr*0.5-h,px+pr*0.2+h,py-pr*0.5+h],fill=(255,255,255,255))
        if lid>0:
            ly=c-r+2*r*lid; cap=Image.new('L',(S,S),0); cd=ImageDraw.Draw(cap); cd.rectangle([0,0,S,ly],fill=255)
            ell=Image.new('L',(S,S),0); ImageDraw.Draw(ell).ellipse([c-r,c-r,c+r,c+r],fill=255); cap=ImageChops.multiply(cap,ell)
            img.paste(Image.new('RGBA',(S,S),SKIN+(255,)),(0,0),cap); d=ImageDraw.Draw(img); d.line([(c-r,ly),(c+r,ly)],fill=INK+(255,),width=int(4*s))
            d.arc([c-r,c-r,c+r,c+r],0,360,fill=INK+(255,),width=int(4*s))
    else: d.arc([c-r,c-r*0.35,c+r,c+r*0.7],200,340,fill=INK+(255,),width=int(5*s))
    return img
def mouth_sprite(kind,W=100,H=60,s=K):
    img=Image.new('RGBA',(W*s,H*s),(0,0,0,0)); d=ImageDraw.Draw(img); P=lambda x,y:(x*s,y*s); w=int(3.5*s); a=INK+(255,)
    if kind=='smile': d.arc([*P(4,-28),*P(96,42)],25,155,fill=a,width=w)
    elif kind=='smile_big': d.arc([*P(0,-38),*P(100,48)],18,162,fill=a,width=w)
    elif kind=='grin':
        d.pieslice([*P(12,0),*P(88,52)],0,180,fill=(40,20,24,255),outline=a,width=w); d.pieslice([*P(36,26),*P(64,52)],0,180,fill=(225,110,120,255))
    elif kind=='neutral': d.line([P(26,30),P(74,30)],fill=a,width=int(4*s))
    elif kind=='flat': d.line([P(14,30),P(86,28)],fill=a,width=int(4.5*s))
    elif kind=='flat_s': d.arc([*P(14,22),*P(86,40)],200,340,fill=a,width=w)
    elif kind=='wave': d.line([P(14,30),P(32,22),P(50,34),P(68,24),P(86,32)],fill=a,width=w,joint='curve')
    return img
def brow_sprite(tilt,raise_,W=70,s=K):
    img=Image.new('RGBA',(W*s,30*s),(0,0,0,0)); d=ImageDraw.Draw(img); y=15-raise_*0.4
    d.line([(4*s,(y+tilt*0.5)*s),((W-4)*s,(y-tilt*0.5)*s)],fill=INK+(255,),width=int(5*s)); return img
_cache={}
def head(view,emo,blink=False,path_dir='heads',variant=None):
    variant=variant or {}; key=(view,emo,blink,tuple(sorted(variant.items())))
    if key in _cache: return _cache[key]
    cfg=V[view]; e=EMO[emo]; base=Image.fromarray(cv2.imread(f"{os.environ.get('HEADS','heads_fl')}/{view}.png")[:-24][:,:,::-1]).convert('RGBA')   # generated faceless base: nothing to erase
    if variant.get('cap')=='light':   # same cap, light colourway (the Perfectionist's white hat)
        arr=np.array(base).astype(int); R,G,B=arr[:,:,0],arr[:,:,1],arr[:,:,2]; g=(R+G+B)//3; m=((R-B)>22)&(g<200)
        for c in range(3): arr[:,:,c]=np.where(m,np.clip(g*0.55+135+(0 if c!=2 else 8),0,255),arr[:,:,c])
        base=Image.fromarray(arr.astype(np.uint8),'RGBA')

    if os.environ.get('STYLE')=='round':
        sk=tuple(int(v) for v in os.environ.get('SKIN','244,200,160').split(',')); arr=np.array(base); m=(arr[:,:,:3].min(2)>238); arr[m,0],arr[m,1],arr[m,2]=sk; base=Image.fromarray(arr,'RGBA')
    for i,(cx,cy,rx,ry) in enumerate(cfg['eyes']):
        lid=1.0 if blink else e['lid']; far=(i==0 and cfg['eyes'][0][2]<cfg['eyes'][-1][2]) or (i==1 and len(cfg['eyes'])>1 and cfg['eyes'][1][2]<cfg['eyes'][0][2])
        pup=(e['pup'][0]+cfg['look'],e['pup'][1]+(0.6 if cfg.get('down') else 0))
        sp=eye_sprite(lid,pup).resize((int(2*rx*K*1.0*1.0)//1 or 1,int(2*ry*K)),Image.LANCZOS) if False else eye_sprite(lid,pup)
        sp=sp.resize((max(2,int(2*rx*1.06)),max(2,int(2*ry*1.06))),Image.LANCZOS); base.alpha_composite(sp,(int(cx*1-sp.width/2),int(cy-sp.height/2)))
        t,rz=e['brow']; bs=brow_sprite(t if i==0 else -t,rz); bs=bs.resize((max(4,int(2*rx*1.0)),max(4,int(30*rx/35.0))),Image.LANCZOS)
        bx,by=int(cx-bs.width/2),int(cy-ry-16-rz*0.5-bs.height/2)
        if 'FACE_SKIN' in os.environ:   # a sheet character: brows only on bare skin, never painted over the hair
            reg=np.array(base.crop((bx,by,bx+bs.width,by+bs.height)).convert('RGB')).astype(int); on=(np.abs(reg-np.array(SKIN)).sum(2)<45)
            a=np.array(bs.split()[3]); a=np.where(on,a,0).astype(np.uint8); bs.putalpha(Image.fromarray(a))
        base.alpha_composite(bs,(bx,by))
    if variant.get('glasses'):
        gd=ImageDraw.Draw(base)
        for cx,cy,rx,ry in cfg['eyes']: gd.ellipse([cx-rx-6,cy-ry-6,cx+rx+6,cy+ry+6],outline=INK+(255,),width=3)
        if len(cfg['eyes'])>1: (x0,y0,r0,_),(x1,y1,r1,_)=cfg['eyes'][0],cfg['eyes'][-1]; gd.line([(x0+r0+6,y0),(x1-r1-6,y1)],fill=INK+(255,),width=3)
    mx,my,mw,tl=cfg['mouth']; ms=mouth_sprite(e['mouth']); ms=ms.resize((int(mw),int(mw*0.6)),Image.LANCZOS).rotate(-tl,expand=True,resample=Image.BICUBIC)
    base.alpha_composite(ms,(int(mx-ms.width/2),int(my-ms.height/2)))
    from draw_master import load_head
    al=load_head(f"{os.environ.get('HEADS','heads_fl')}/{view}.png").split()[3]; base.putalpha(ImageChops.lighter(al,Image.new('L',base.size,0)))
    _cache[key]=base; return base
if __name__=='__main__':
    views=['front','three_left','side_left','three_right','down']; emos=['calm','happy','frustrated','tired','proud']
    W,H=232,250; sheet=Image.new('RGB',(W*5,H*5),'white')
    for j,e in enumerate(emos):
        for i,v in enumerate(views):
            h=head(v,e).convert('RGB'); sheet.paste(h.resize((h.width//2*2,h.height//2*2)),(i*W,j*H))
    sheet.save('face2_test.png')
