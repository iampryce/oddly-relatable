# Generic acting engine: channel timelines + action library + story compiler (no bpy needed)
import math
def smooth(u): u=max(0.0,min(1.0,u)); return u*u*(3-2*u)
REST=dict(x=0,dz=0,yaw=0,rpitch=0,rroll=0,sway=0,bend=0,twist=0,lean=0,np=0,ny=0,nr=0,shL=0,shR=0,
          aL=0,aR=0,aoL=14,aoR=14,tL=0,tR=0,eL=0,eR=0,eoL=0,eoR=0,wL=0,wR=0,gL=0.3,gR=0.3,hip=0,kn=0,
          walk=0,cad=1.8,stride=1.0,swing=1.0,breath=1.0,bounce_z=0)
# emotion -> amplitude + standing posture (added to rest) -- matches the engine's emotion names
EM=dict(calm=dict(amp=1.0,post={}),
        happy=dict(amp=1.15,post=dict(np=-3)),
        unsure=dict(amp=0.85,post=dict(nr=7,np=6)),
        frustrated=dict(amp=1.3,post=dict(shL=.035,shR=.035,np=4)),
        tired=dict(amp=0.7,post=dict(bend=5,np=10,shL=-.03,shR=-.03,hip=3,kn=6,dz=-0.0012)),
        proud=dict(amp=1.1,post=dict(bend=-4,np=-8,shL=.02,shR=.02)),
        satisfied=dict(amp=1.05,post=dict(np=-2)))
FACE=55.0
class TL:
    def __init__(s,x0=0.0,yaw0=0.0):
        s.ch={k:[(0.0,v)] for k,v in REST.items()}; s.ch['x']=[(0.0,x0)]; s.ch['yaw']=[(0.0,yaw0)]
        s.x=x0; s.yaw=yaw0; s.hold=None; s.events=[]; s.tools=[]; s.state='stand'; s.post={}
    def val(s,k,t):
        ks=s.ch[k]
        if t<=ks[0][0]: return ks[0][1]
        for i in range(1,len(ks)):
            if t<=ks[i][0]:
                a,va=ks[i-1]; b,vb=ks[i]
                return va+(vb-va)*smooth((t-a)/(b-a)) if b>a else vb
        return ks[-1][1]
    def mv(s,k,t0,t1,v):
        """channel k holds until t0, then eases to v by t1"""
        cur=s.val(k,t0); ks=[q for q in s.ch[k] if q[0]<t0-1e-9]
        if k=='yaw': t1=max(t1,t0+abs(v-cur)/170.0)
        if k=='bend': t1=max(t1,t0+abs(v-cur)/230.0)   # standing up from a bend is never a snap   # a body turn takes time: never snap through 100+ degrees in a few frames
        ks.append((t0,cur)); ks.append((max(t1,t0+1e-4),v)); s.ch[k]=ks
    def P(s,t0,t1,**kw):
        for k,v in kw.items(): s.mv(k,t0,t1,v+(s.post.get(k,0) if k in s.post else 0))
    def osc(s,k,t0,t1,c,a,hz,ph=0):
        n=max(2,int((t1-t0)*hz*4)); 
        for i in range(n+1):
            t=t0+(t1-t0)*i/n; v=c+a*math.sin(2*math.pi*hz*(t-t0)+ph)
            s.mv(k,max(s.ch[k][-1][0],t-1e-3) if i else t0, t, v) if False else None
        # explicit key insertion (sine sampled)
        ks=[q for q in s.ch[k] if q[0]<t0-1e-9]; ks.append((t0,s.val(k,t0)))
        for i in range(1,n+1):
            t=t0+(t1-t0)*i/n; ks.append((t,c+a*math.sin(2*math.pi*hz*(t-t0)+ph)))
        s.ch[k]=ks
    def rest(s,t0,t1,keep=()):
        for k,v in REST.items():
            if k in ('x','yaw','walk','cad','stride') or k in keep: continue
            s.mv(k,t0,t1,v+s.post.get(k,0))
    def ev(s,t,**kw): s.events.append(dict(t=round(t,3),**kw))
PRO=dict(torso=0.68,uarm=0.308,farm=0.308,thigh=0.362,shin=0.362,head_up=0.485,hip_half=0.13,sh_half=0.10,ground=0.10)  # character proportions in rig units, measured from the master image (px*1.2/265)
ROOTZ=PRO['ground']+PRO['thigh']+PRO['shin']+0.02
def crouch(h):
    """feet planted: knee = 2*hip flex, pelvis drops by the matching height"""
    return dict(hip=h,kn=2*h,dz=-(PRO['thigh']+PRO['shin'])*(1-math.cos(math.radians(h))))
def sgn(v): return 1 if v>0 else (-1 if v<0 else 0)
ANCH=dict(left=-0.08,center=0.035,right=0.15)
def anchor_x(at): return ANCH.get(at, at if isinstance(at,(int,float)) else -0.135)
def face_to(tl,t0,t1,tx):
    d=tx-tl.x; y= FACE*sgn(d) if abs(d)>0.01 else tl.yaw
    if y!=tl.yaw: tl.P(t0,t1,yaw=y-0)  # yaw has no post; P adds 0
    tl.yaw=y
def go(tl,t0,t1,tx,speed_ok=True,cad=None,stride=1.0):
    """walk (with facing) from tl.x to tx during [t0,t1]"""
    if abs(tx-tl.x)<0.01: return
    tl.mv('walk',t0,t0+0.08,1.0); face_to(tl,t0,t0+0.25,tx)
    if cad: tl.mv('cad',t0,t0+0.01,cad)
    tl.mv('stride',t0,t0+0.01,stride)
    tl.mv('x',t0+0.05,t1,tx); tl.mv('walk',t1-0.08,t1,0.0); tl.x=tx
ROWS=[(35,49.4,20,26),(44,32,22,0),(59,20,24,0),(66,14,26,0),(72,9,30,0),(110,-4,18,0)]   # (arm,bend,elbow,crouch) per wall row; row pitch = about one block (64 px)
def row_pose(ri):
    """reach pose for wall row index ri (0 = bottom row, floats ok) -> (arm,bend,el,crouch)"""
    ri=max(0.0,min(len(ROWS)-1,float(ri))); i=min(int(ri),len(ROWS)-2); u=ri-i
    return tuple(ROWS[i][k]+(ROWS[i+1][k]-ROWS[i][k])*u for k in range(4))
CARRY=dict(aL=34,aR=34,eL=42,eR=42,aoL=-6,aoR=-6,bend=-2,gL=1,gR=1,swing=0)   # both forearms held out in front, hands together at chest-belly height: reads as carrying a box even with no box in the frame
ACT={}; DEF={}
def action(name,dur,mn=0.5,face='target'):
    def deco(f): ACT[name]=f; DEF[name]=(dur,mn,face); return f
    return deco
def near(tl,t0,d,tgt,frac=0.35):
    """walk up to a target if away from it; return time after walking"""
    tx=tgt['x'] if tgt else tl.x
    if abs(tx-tl.x)<0.01:
        if tgt and tgt.get('side'): 
            y=FACE*sgn(tgt['side']); 
            if y!=tl.yaw: tl.P(t0,t0+0.25,yaw=y); tl.yaw=y
        return t0
    tw=t0+frac*d; go(tl,t0,tw,tx); 
    if tgt and tgt.get('side'):
        y=FACE*sgn(tgt['side']); tl.P(tw-0.1,tw+0.15,yaw=y); tl.yaw=y
    return tw
BAG_X=-0.08   # where the tool bag is set down: between the heap and the wall
@action('bring_bag',3.2,1.6)
def a_bring_bag(tl,t0,d,tgt,em,A):
    """walk in carrying a tool bag by its handle in the right hand"""
    tl.P(t0,t0+0.2*d,aR=6,eR=4,aoR=16,gR=1,swing=0.4)
    tl.hold='bag'; tl.ev(t0,type='grab',obj='bag',src=None)
    go(tl,t0+0.1*d,t0+d,BAG_X,cad=1.8)
@action('unpack_bag',3.0,1.5)
def a_unpack_bag(tl,t0,d,tgt,em,A):
    """set the bag down, open it, take the tape out, stand up with it in the hand"""
    t1=t0+0.28*d; tl.P(t0,t1,bend=70,aR=40,eR=10,aL=35,eL=10,np=-10,swing=0,gR=0.3,**crouch(40))
    tl.ev(t1,type='release',obj='bag',dst='ground'); tl.hold=None
    t2=t0+0.52*d; tl.P(t1,t2,aL=50,aR=50,eL=20,eR=20,gL=0.6,gR=0.6); tl.ev(t2,type='bag_open')
    t3=t0+0.78*d; tl.P(t2,t3,aR=62,eR=30,aL=30,eL=10,gR=1); tl.ev(t3,type='tool_in_hand',tool='tape')
    tl.P(t3,t0+d,aR=36,eR=50,aL=8,eL=8,bend=0,np=0,gR=1,hip=0,kn=0,dz=0)
@action('idle',2.0,0.3,'camera')
def a_idle(tl,t0,d,tgt,em,A):
    tl.P(t0,t0+0.3,yaw=0); tl.yaw=0
    tl.osc('ny',t0,t0+d,0,5*A,0.2); tl.osc('sway',t0,t0+d,tl.val('sway',t0),0.006,0.3)
    tl.rest(t0,t0+0.3)
@action('walk_to',1.0,0.4)
def a_walk_to(tl,t0,d,tgt,em,A):
    go(tl,t0,t0+d,tgt['x'] if tgt else tl.x)
@action('pick_up',1.3,0.7)
def a_pick(tl,t0,d,tgt,em,A):
    tw=near(tl,t0,d,tgt,0.4); r=t0+d-tw
    dp=tgt.get('depth',0.75) if tgt else 0.75
    tl.P(tw,tw+0.45*r,bend=30+75*dp,aL=30+30*dp,aR=30+30*dp,eL=15,eR=15,np=-12+tl.post.get('np',0),gL=0.2,gR=0.2,swing=0,**crouch(22+22*dp))  # reach down
    tg=tw+0.6*r
    tl.P(tg-0.05,tg+0.05,gL=1,gR=1)
    tl.hold=tgt.get('obj','block') if tgt else 'block'
    tl.ev(tg,type='grab',obj=tl.hold,src=tgt.get('id') if tgt else None)
    tl.P(tg+0.05,t0+d,**{**CARRY,'kn':0,'dz':0,'hip':0,'np':0})
@action('carry',0.8,0.4)
def a_carry(tl,t0,d,tgt,em,A):
    tl.P(t0,t0+0.15*d,**CARRY)
    tx=tgt['x'] if tgt else tl.x
    go(tl,t0+0.1*d,t0+d,tx,cad=2.1)
@action('place',1.1,0.5)
def a_place(tl,t0,d,tgt,em,A):
    tx=tgt['x'] if tgt else tl.x
    tw=t0
    if abs(tx-tl.x)>=0.01:
        tl.P(t0,t0+0.15*d,**CARRY); go(tl,t0+0.1*d,t0+0.5*d,tx,cad=2.1); tw=t0+0.5*d
        if tgt and tgt.get('side'): tl.P(tw-0.1,tw+0.15,yaw=FACE*sgn(tgt['side'])); tl.yaw=FACE*sgn(tgt['side'])   # square up to the wall after walking
    elif tgt and tgt.get('side'): tl.P(t0,t0+0.2,yaw=FACE*sgn(tgt['side'])); tl.yaw=FACE*sgn(tgt['side'])
    r=t0+d-tw; arm,bend,el,cr=row_pose(tgt.get('rowi',1) if tgt else 1)
    tl.P(tw,tw+0.45*r,aL=arm,aR=arm,bend=bend,eL=el,eR=el,**(crouch(cr) if cr else crouch(0)))
    tr=tw+0.6*r
    tl.P(tr-0.05,tr+0.1,gL=0.1,gR=0.1); tl.ev(tr,type='release',obj=tl.hold,dst=tgt.get('id') if tgt else None,slot=tgt.get('slot') if tgt else None,row=tgt.get('rowi') if tgt else None,col=tgt.get('col') if tgt else None)
    tl.hold=None; tl.rest(tr+0.1,t0+d); tl.mv('gL',tr+0.1,t0+d,0.3); tl.mv('gR',tr+0.1,t0+d,0.3)
@action('nudge',1.2,0.6)
def a_nudge(tl,t0,d,tgt,em,A):
    tw=near(tl,t0,d,tgt,0.25); r=t0+d-tw
    arm,bend,el,cr=row_pose(tgt.get('rowi',0) if tgt else 0)
    tl.P(tw,tw+0.25*r,bend=bend,aR=arm+4,eR=el,aL=arm-6,eL=el+10,np=10,gR=0.6,**crouch(cr))
    tl.P(tw+0.25*r,tw+0.45*r,aR=arm+4-10*A,eR=el+8,bend=bend-2)        # draw back
    tl.P(tw+0.45*r,tw+0.6*r,aR=arm+4+16*A,eR=max(0,el-12),bend=bend+6*A)   # push
    tl.P(tw+0.6*r,tw+0.8*r,aR=arm+8,eR=max(0,el-6),bend=bend-3)        # overshoot recover
    tl.P(tw+0.8*r,t0+d,aR=arm+4,eR=el,bend=bend-3,np=14)
    tl.ev(tw+0.5*r,type='nudge',row=tgt.get('rowi') if tgt else None,col=tgt.get('col') if tgt else None)
@action('inspect',2.0,1.0)
def a_inspect(tl,t0,d,tgt,em,A):
    tw=near(tl,t0,d,tgt,0.25); r=t0+d-tw
    tl.P(tw,tw+0.3*r,bend=20,np=14,aR=75,eR=110,aL=40,eL=80,gR=0.5)   # lean in, hand to chin
    tl.osc('ny',tw+0.3*r,t0+d,tl.yaw*0.0,8*A,0.6)
    tl.P(tw+0.3*r,t0+d,bend=24,np=18)
@action('measure_tape',2.5,1.2)
def a_tape(tl,t0,d,tgt,em,A):
    tw=near(tl,t0,d,tgt,0.2); r=t0+d-tw
    arm,bend,el,cr=row_pose(tgt.get('rowi',0) if tgt else 0)      # hands at the height of the block he is measuring
    tl.ev(t0,type='tool_in_hand',tool='tape'); tl.ev(tw,type='tool_on',tool='tape',row=tgt.get('rowi') if tgt else None,col=tgt.get('col') if tgt else None)
    tl.P(tw,tw+0.18*r,bend=bend+4,np=14,aL=arm,eL=el,aR=arm+3,eR=max(0,el-6),gL=1,gR=0.8,swing=0,twist=-6,ny=8,**crouch(cr))   # bend in, take the tape end
    tl.P(tw+0.18*r,tw+0.45*r,aR=arm+8,eR=max(0,el-12),aoR=26,np=16,twist=14*A,ny=-14*A,bend=bend+6)                              # pull along the edge, head follows
    tl.P(tw+0.45*r,tw+0.6*r,bend=bend+10,np=24,twist=14*A,ny=-14*A)                                                                # hold, lean closer and squint
    tl.P(tw+0.6*r,tw+0.78*r,aR=arm,eR=max(0,el-4),aoR=8,bend=bend+2,twist=-4,ny=6)                                                 # slide the tape back
    tl.P(tw+0.78*r,tw+0.84*r,aR=arm+4); tl.P(tw+0.84*r,tw+0.9*r,aR=arm)                                                            # two taps
    tl.P(tw+0.9*r,t0+d,aR=arm,eR=el,bend=bend,np=10,twist=0,ny=0)
    tl.ev(t0+d,type='tool_off',tool='tape')
@action('spirit_level',2.5,1.2)
def a_level(tl,t0,d,tgt,em,A):
    tw=near(tl,t0,d,tgt,0.2); r=t0+d-tw
    arm,bend,el,cr=row_pose(tgt.get('rowi',0) if tgt else 0)
    tl.ev(t0,type='tool_in_hand',tool='level'); tl.ev(tw,type='tool_on',tool='level',row=tgt.get('rowi') if tgt else None,col=tgt.get('col') if tgt else None)
    tl.P(tw,tw+0.25*r,bend=bend+2,np=14,aL=arm,aR=arm,eL=el,eR=el,gL=1,gR=1,swing=0,**crouch(cr))
    t1=tw+0.25*r
    tl.osc('aL',t1,t0+d,arm,4*A,0.8); tl.osc('aR',t1,t0+d,arm,4*A,0.8,math.pi)   # the level rocks as he settles it
    tl.osc('nr',t1,t0+d,0,8*A,0.8,math.pi/2); tl.osc('bend',t1,t0+d,bend+2,2.5,0.6)  # head follows the bubble
    tl.ev(t0+d,type='tool_off',tool='level')
@action('frown',1.5,0.5,'camera')
def a_frown(tl,t0,d,tgt,em,A):
    tl.P(t0,t0+0.25,yaw=0,aL=10,aR=10,eL=25,eR=25,gL=1,gR=1,shL=.04,shR=.04,np=6); tl.yaw=0
    tl.osc('ny',t0+0.25,t0+d,0,6*A,1.5); tl.rest(t0+0.8*d,t0+d,keep=('np','ny'))
@action('sigh',2.5,1.2,'camera')
def a_sigh(tl,t0,d,tgt,em,A):
    tl.P(t0,t0+0.2,yaw=0); tl.yaw=0
    tl.P(t0+0.1,t0+0.4*d,shL=.05*A,shR=.05*A,bend=-3,np=-3)               # breathe in
    tl.P(t0+0.4*d,t0+0.7*d,shL=-.02,shR=-.02,bend=6,np=12*A,**crouch(5)) # breathe out, sag
    tl.rest(t0+0.85*d,t0+d,keep=('np','bend'))
@action('slump',2.0,1.0,'camera')
def a_slump(tl,t0,d,tgt,em,A):
    y=tl.yaw if tl.yaw else FACE                      # slump in 3/4 view so the rounded spine reads on camera
    tl.P(t0,t0+0.25,yaw=y); tl.yaw=y
    tl.P(t0,t0+0.5*d,bend=45,np=32,aoL=14,aoR=14,aL=-8,aR=-8,shL=-.05,shR=-.05,swing=0,gL=0.1,gR=0.1,**crouch(10))
    tl.P(t0+0.5*d,t0+d,bend=55,np=38,shL=-.06,shR=-.06,**crouch(14))
@action('shrug',1.5,0.8,'camera')
def a_shrug(tl,t0,d,tgt,em,A):
    tl.P(t0,t0+0.25,yaw=0); tl.yaw=0
    tl.P(t0+0.05,t0+0.3*d,shL=.06*A,shR=.06*A,aoL=38,aoR=38,eL=-1,eR=-1)
    tl.P(t0+0.3*d,t0+0.45*d,eoL=95*A,eoR=95*A,np=-6)
    tl.P(t0+0.8*d,t0+d,shL=0,shR=0,aoL=14,aoR=14,eoL=0,eoR=0,np=0)
@action('nod',1.0,0.4,'camera')
def a_nod(tl,t0,d,tgt,em,A):
    tl.P(t0,t0+0.1,yaw=0); tl.yaw=0
    tl.osc('np',t0,t0+d,6,10*A,2.0)
@action('proud_pose',2.0,1.0,'camera')
def a_proud(tl,t0,d,tgt,em,A):
    tl.P(t0,t0+0.25,yaw=0); tl.yaw=0
    tl.P(t0,t0+0.4*d,aoL=40,aoR=40,eoL=-70,eoR=-70,shL=.03,shR=.03,np=-6,bend=-4)
    tl.osc('bend',t0+0.4*d,t0+d,-4,2,0.8)
# ---------------- everyday set ----------------
@action('sit',1.5,0.8,'camera')
def a_sit(tl,t0,d,tgt,em,A):
    tw=near(tl,t0,d,tgt,0.3); r=t0+d-tw
    tl.P(tw,tw+0.2,yaw=0); tl.yaw=0
    tl.P(tw+0.1*r,tw+0.5*r,bend=14,hip=30,kn=20,dz=-0.18,aL=30,aR=30,eL=15,eR=15)      # lean forward, start lowering
    tl.P(tw+0.5*r,t0+d,bend=2,hip=88,kn=88,dz=-0.62,aL=30,aR=30,eL=60,eR=60,swing=0)   # seated, hands on lap
    tl.state='sit'
@action('stand_up',1.2,0.7,'camera')
def a_stand(tl,t0,d,tgt,em,A):
    tl.P(t0,t0+0.4*d,bend=16,hip=70,kn=70,dz=-0.4)
    tl.P(t0+0.4*d,t0+d,bend=0,hip=0,kn=0,dz=0); tl.rest(t0+0.6*d,t0+d); tl.state='stand'
@action('sleep',3.0,1.5,'camera')
def a_sleep(tl,t0,d,tgt,em,A):
    tw=near(tl,t0,d,tgt,0.2); r=t0+d-tw
    tl.P(tw,tw+0.2,yaw=0); tl.yaw=0
    tl.P(tw,tw+0.3*r,bend=10,hip=60,kn=60,dz=-0.3)
    tl.P(tw+0.3*r,tw+0.7*r,rroll=-88,dz=-0.62,bend=0,hip=0,kn=0,aL=0,aR=0,np=0)       # lie down along the bed
    tl.P(tw+0.7*r,t0+d,breath=2.2); tl.state='lie'
@action('wake_up',2.5,1.2,'camera')
def a_wake(tl,t0,d,tgt,em,A):
    tl.P(t0,t0+0.35*d,rroll=0,dz=-0.62,bend=14,hip=88,kn=88)                            # sit up
    tl.P(t0+0.35*d,t0+0.65*d,aL=170,aR=170,aoL=18,aoR=18,np=-14,bend=0)                 # stretch + yawn
    tl.P(t0+0.65*d,t0+d,aL=75,aR=0,eL=130,eR=0,np=6,breath=1.0); tl.state='sit'          # rub eye
@action('use_phone',3.0,1.0,'camera')
def a_phone(tl,t0,d,tgt,em,A):
    tl.P(t0,t0+0.2,yaw=0); tl.yaw=0
    tl.ev(t0,type='tool_on',tool='phone')
    tl.P(t0,t0+0.25*d,aR=70,eR=95,aL=15,eL=25,np=25,gR=1,swing=0); tl.osc('wR',t0+0.25*d,t0+d,0,6,2.5)
    tl.ev(t0+d,type='tool_off',tool='phone')
@action('type_laptop',3.0,1.0,'camera')
def a_type(tl,t0,d,tgt,em,A):
    tl.P(t0,t0+0.2,yaw=0); tl.yaw=0
    tl.ev(t0,type='tool_on',tool='laptop')
    tl.P(t0,t0+0.25*d,aL=60,aR=60,eL=80,eR=80,np=14,bend=6,gL=0.5,gR=0.5,swing=0)
    tl.osc('wL',t0+0.25*d,t0+d,0,8,4); tl.osc('wR',t0+0.25*d,t0+d,0,8,3.3,1.2)
    tl.ev(t0+d,type='tool_off',tool='laptop')
@action('read',3.0,1.0,'camera')
def a_read(tl,t0,d,tgt,em,A):
    tl.P(t0,t0+0.2,yaw=0); tl.yaw=0
    tl.ev(t0,type='tool_on',tool='book')
    tl.P(t0,t0+0.25*d,aL=60,aR=60,eL=90,eR=90,aoL=8,aoR=8,np=22,gL=1,gR=1,swing=0)
    tl.osc('ny',t0+0.25*d,t0+d,0,5,1.0); tl.P(t0+0.6*d,t0+0.7*d,aR=68,eR=70); tl.P(t0+0.7*d,t0+0.8*d,aR=60,eR=90)
    tl.ev(t0+d,type='tool_off',tool='book')
@action('eat',3.0,1.5,'camera')
def a_eat(tl,t0,d,tgt,em,A):
    tl.P(t0,t0+0.2,yaw=0); tl.yaw=0
    tl.ev(t0,type='tool_on',tool='food'); n=2
    for i in range(n):
        a=t0+d*i/n; b=t0+d*(i+1)/n
        tl.P(a,a+0.35*(b-a),aR=70,eR=135,gR=1,np=4); tl.P(a+0.35*(b-a),a+0.7*(b-a),aR=70,eR=130,np=-2); tl.P(a+0.7*(b-a),b,aR=40,eR=70,np=8)
    tl.ev(t0+d,type='tool_off',tool='food')
@action('drink',2.5,1.2,'camera')
def a_drink(tl,t0,d,tgt,em,A):
    tl.P(t0,t0+0.2,yaw=0); tl.yaw=0
    tl.ev(t0,type='tool_on',tool='mug')
    tl.P(t0,t0+0.35*d,aR=85,eR=120,gR=1,swing=0); tl.P(t0+0.35*d,t0+0.7*d,np=-14,aR=95,eR=110)
    tl.P(t0+0.7*d,t0+d,np=2,aR=40,eR=70); tl.ev(t0+d,type='tool_off',tool='mug')
@action('run',1.5,0.6)
def a_run(tl,t0,d,tgt,em,A):
    tl.P(t0,t0+0.2,bend=14,aL=50,aR=50,eL=95,eR=95,swing=0.0)
    go(tl,t0,t0+d,tgt['x'] if tgt else tl.x,cad=3.4,stride=1.6)
    tl.osc('aL',t0+0.2,t0+d,45,25,3.4); tl.osc('aR',t0+0.2,t0+d,45,25,3.4,math.pi)
@action('jump',1.2,0.7,'camera')
def a_jump(tl,t0,d,tgt,em,A):
    tl.P(t0,t0+0.25*d,bend=14,aL=-30,aR=-30,**crouch(28))               # crouch + arms back
    tl.P(t0+0.25*d,t0+0.45*d,dz=0.25*A,kn=0,hip=0,bend=-4,aL=150,aR=150)        # launch
    tl.P(t0+0.45*d,t0+0.7*d,bend=10,aL=40,aR=40,**crouch(22))             # land
    tl.P(t0+0.7*d,t0+d,dz=0,kn=0,hip=0,bend=0); tl.rest(t0+0.8*d,t0+d)
@action('point',1.5,0.6)
def a_point(tl,t0,d,tgt,em,A):
    tx=tgt['x'] if tgt else tl.x
    y=FACE*sgn(tx-tl.x) if abs(tx-tl.x)>0.01 else tl.yaw
    tl.P(t0,t0+0.25,yaw=y); tl.yaw=y
    tl.P(t0,t0+0.4*d,aR=80,aoR=30,eR=5,gR=0.8,ny=-14*sgn(y) if y else 0,np=-2)
    tl.osc('aR',t0+0.4*d,t0+d,80,3,1.5)
@action('wave',2.0,0.8,'camera')
def a_wave(tl,t0,d,tgt,em,A):
    tl.P(t0,t0+0.25,yaw=0); tl.yaw=0
    tl.P(t0,t0+0.3*d,aR=40,aoR=95,eR=60,gR=0,nr=6); tl.osc('eoR',t0+0.3*d,t0+d,0,25*A,3.0)
@action('laugh',2.5,1.0,'camera')
def a_laugh(tl,t0,d,tgt,em,A):
    tl.P(t0,t0+0.25,yaw=0); tl.yaw=0
    tl.P(t0,t0+0.2*d,np=-12,bend=-6,aL=40,eL=90,aR=40,eR=90)
    tl.osc('shL',t0+0.2*d,t0+d,0.02,0.025*A,5); tl.osc('shR',t0+0.2*d,t0+d,0.02,0.025*A,5)
    tl.osc('bounce_z',t0+0.2*d,t0+d,0,0.015*A,5)
@action('cry',3.0,1.2,'camera')
def a_cry(tl,t0,d,tgt,em,A):
    tl.P(t0,t0+0.25,yaw=0); tl.yaw=0
    tl.P(t0,t0+0.3*d,np=24,bend=8,aL=95,aR=95,eL=125,eR=125,aoL=10,aoR=10,swing=0)
    tl.osc('shL',t0+0.3*d,t0+d,0.01,0.02*A,4); tl.osc('shR',t0+0.3*d,t0+d,0.01,0.02*A,4)
@action('celebrate',2.5,1.0,'camera')
def a_celebrate(tl,t0,d,tgt,em,A):
    tl.P(t0,t0+0.25,yaw=0); tl.yaw=0
    tl.P(t0,t0+0.2*d,aL=20,aR=20,aoL=150,aoR=150,np=-10,gL=0,gR=0)
    for i in range(2):
        a=t0+d*(0.25+0.35*i); tl.P(a,a+0.12*d,dz=0.2*A,kn=0,hip=0); tl.P(a+0.12*d,a+0.25*d,**crouch(16))
    tl.P(t0+0.95*d,t0+d,kn=0,hip=0,dz=0)
@action('think',2.5,1.0,'camera')
def a_think(tl,t0,d,tgt,em,A):
    tl.P(t0,t0+0.25,yaw=0); tl.yaw=0
    tl.P(t0,t0+0.35*d,aR=75,eR=125,aL=50,eL=95,aoL=-10,np=-6,nr=8,ny=15,gR=0.5)
    tl.osc('ny',t0+0.35*d,t0+d,15,4,0.35)
# ---------------- working together (supportive build): hold a board steady, drive a screw
def face(tl, t0, tgt, default=0):
    """turn to the side the story names ("face": "left"|"right" on the step); no step value keeps the current facing"""
    side = (tgt or {}).get('side', default)
    if side:
        y = 35 * sgn(side)                                  # three-quarter view: the head sheet's side-on view is rough on new hairstyles
        if y != tl.yaw: tl.P(t0, t0 + 0.25, yaw=y); tl.yaw = y
@action('brace_board',2.4,1.0)
def a_brace_board(tl,t0,d,tgt,em,A):
    """both hands take a long board and hold it level in front of the body, leaning in a little"""
    face(tl, t0, tgt)
    tl.ev(t0, type='grab', obj='board', src=None); tl.hold = 'board'
    tl.P(t0, t0+0.3*d, aL=50, aR=50, eL=40, eR=40, aoL=-4, aoR=-4, gL=1, gR=1, bend=8, np=12, swing=0)
    tl.osc('np', t0+0.4*d, t0+d, 12, 2*A, 0.7)                  # eyes stay on the board: the head barely moves
@action('steady_board',1.1,0.6)
def a_steady_board(tl,t0,d,tgt,em,A):
    """the board shifts; a quick correction pulls it back and it is still again"""
    tl.ev(t0+0.05, type='wobble', dur=0.75, amp=4.0)
    tl.P(t0, t0+0.2*d, aL=54, aR=54, eL=36, eR=36, bend=11, np=16)
    tl.P(t0+0.25*d, t0+0.5*d, aL=46, aR=46, eL=44, eR=44, bend=6)          # the pull back
    tl.P(t0+0.5*d, t0+d, aL=50, aR=50, eL=40, eR=40, bend=8, np=12)
@action('drive_screw',1.8,0.8)
def a_drive_screw(tl,t0,d,tgt,em,A):
    """a drill in the right hand goes to the board, leans in, and stays there while the screw goes in"""
    face(tl, t0, tgt)
    tl.ev(t0, type='tool_in_hand', tool='drill'); tl.ev(t0+0.15*d, type='tool_on', tool='drill')
    tl.P(t0, t0+0.25*d, aR=62, eR=56, aoR=-2, aL=22, eL=30, gR=1, gL=0.8, bend=12, np=16, swing=0)
    tl.osc('wR', t0+0.3*d, t0+0.95*d, 0, 5*A, 9.0)               # the drill's buzz in the hand
    tl.P(t0+0.3*d, t0+0.95*d, bend=15, np=19)
    tl.P(t0+0.95*d, t0+d, aR=54, eR=60, bend=10)
@action('finish_screw',1.0,0.6)
def a_finish_screw(tl,t0,d,tgt,em,A):
    """the board shifts and settles; the drill comes away and goes down by the side"""
    tl.ev(t0+0.05, type='wobble', dur=0.75, amp=4.0)
    tl.P(t0, t0+0.35*d, aR=56, eR=52, bend=14, np=18)
    tl.P(t0+0.5*d, t0+0.85*d, aR=30, eR=40, bend=4, np=8)
    tl.ev(t0+0.85*d, type='tool_off', tool='drill')
@action('glance',1.0,0.4,'camera')
def a_glance(tl,t0,d,tgt,em,A):
    """a small turn of the head toward the other person, a nod, held"""
    tl.P(t0, t0+0.3*d, ny=-18*sgn((tgt or {}).get('side', 1)), np=4, bend=0)
    tl.osc('np', t0+0.35*d, t0+0.8*d, 4, 6*A, 1.6)
@action('saw',3.0,1.2)
def a_saw(tl,t0,d,tgt,em,A):
    """hand saw through a plank on a sawhorse: the left hand presses the plank, the right arm pushes and pulls in long
    strokes (anticipation: a pull back first), the body rocks with each stroke, the head stays on the cut line"""
    tl.P(t0, t0+0.25, yaw=90); tl.yaw = 90                            # side view: the strokes read left-right on screen
    tl.ev(t0, type='tool_in_hand', tool='saw')
    tl.P(t0, t0+0.2*d, aL=38, eL=58, aoL=-4, gL=1, aR=30, eR=95, aoR=-2, gR=1, bend=18, np=22, swing=0)   # set up + pull back
    hz = 1.3
    tl.osc('aR', t0+0.2*d, t0+0.9*d, 48, 24*A, hz)                   # the stroke: shoulder swings forward and back
    tl.osc('eR', t0+0.2*d, t0+0.9*d, 55, -38*A, hz)                  # elbow opens on the push, closes on the pull
    tl.osc('bend', t0+0.2*d, t0+0.9*d, 20, 6*A, hz, 0.6)             # the body rocks a beat behind the arm (overlap)
    tl.osc('sway', t0+0.2*d, t0+0.9*d, 0, 1.5*A, hz, 0.6)
    tl.P(t0+0.9*d, t0+d, aR=30, eR=40, bend=8, np=14)                  # the piece drops: the saw comes up and away
@action('saw_rough',3.0,1.2)
def a_saw_rough(tl,t0,d,tgt,em,A):
    """sawing alone with a knee on the plank: short, uneven, effortful strokes; the plank jumps and he wobbles"""
    tl.P(t0, t0+0.25, yaw=90); tl.yaw = 90
    tl.ev(t0, type='tool_in_hand', tool='saw')
    tl.P(t0, t0+0.2*d, aL=30, eL=40, gL=1, aR=36, eR=80, gR=1, bend=24, np=24, **crouch(14), swing=0)
    tl.osc('aR', t0+0.2*d, t0+0.55*d, 46, 16*A, 2.2)                  # short choppy strokes
    tl.osc('eR', t0+0.2*d, t0+0.55*d, 56, -28*A, 2.2)
    tl.ev(t0+0.55*d, type='wobble', dur=0.6, amp=7.0)                  # the plank jumps
    tl.P(t0+0.55*d, t0+0.65*d, sway=-4, bend=12, np=12, aL=50, eL=20)   # he wobbles, the free arm flies out for balance
    tl.P(t0+0.65*d, t0+0.8*d, sway=0, bend=20, np=22, aL=30, eL=40)
    tl.osc('aR', t0+0.8*d, t0+d, 44, 7*A, 2.4)
@action('shake_hand',1.2,0.6,'camera')
def a_shake_hand(tl,t0,d,tgt,em,A):
    """drops the tool and shakes the sore right hand, shoulders sagging"""
    tl.ev(t0, type='tool_off', tool='saw')
    tl.P(t0, t0+0.2*d, aR=40, eR=70, bend=4, np=6, shL=-.02, shR=-.02)
    tl.osc('wR', t0+0.2*d, t0+0.8*d, 0, 22*A, 5.0)
    tl.osc('eR', t0+0.2*d, t0+0.8*d, 70, 10*A, 5.0, 1.0)
    tl.P(t0+0.8*d, t0+d, aR=12, eR=20, shL=-.03, shR=-.03, np=10)
def default_dur(name): return DEF.get(name,(1.5,0.5,'target'))[0]
