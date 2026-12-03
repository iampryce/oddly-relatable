# Rig + pose engine for the generic Blender director (headless bpy)
import bpy, math, os, json
from engine import PRO, ROOTZ
from math import radians as R
W,H=720,960
def setup(res=(W,H)):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc=bpy.context.scene
    sc.render.engine='BLENDER_WORKBENCH'; sc.render.resolution_x,sc.render.resolution_y=res
    sc.render.fps=24
    sc.display.shading.light='STUDIO'; sc.display.shading.color_type='OBJECT'
    sc.display.shading.background_type='VIEWPORT'; sc.display.shading.background_color=(1,1,1)
    sc.view_settings.view_transform='Standard'; sc.render.film_transparent=False
    sc.render.image_settings.file_format='PNG'
    cam=bpy.data.objects.new('cam',bpy.data.cameras.new('cam')); sc.collection.objects.link(cam)
    cam.location=(0,-5.8,1.0); cam.rotation_euler=(R(90),0,0); cam.data.lens=60; cam.data.sensor_width=36; sc.camera=cam
    return sc

class Rig:
    def __init__(s,sc):
        s.sc=sc
        def empty(name,parent=None,loc=(0,0,0)):
            e=bpy.data.objects.new(name,None); sc.collection.objects.link(e); e.parent=parent; e.location=loc; e.rotation_mode='XYZ'; return e
        def limb(parent,length,r,col=(0.35,0.35,0.4)):
            bpy.ops.mesh.primitive_cylinder_add(radius=r,depth=length); c=bpy.context.object
            bpy.ops.mesh.primitive_uv_sphere_add(radius=r); b=bpy.context.object
            for o in (c,b): o.parent=parent; o.color=(*col,1); bpy.ops.object.shade_smooth()
            c.location=(0,0,-length/2); b.location=(0,0,-length)
        def blob(parent,r,loc,col=(0.35,0.35,0.4),sc3=(1,1,1)):
            bpy.ops.mesh.primitive_uv_sphere_add(radius=r); o=bpy.context.object
            o.scale=sc3; o.parent=parent; o.color=(*col,1); o.location=loc; bpy.ops.object.shade_smooth(); return o
        s.root=empty('root',loc=(0,0,ROOTZ)); s.spine=empty('spine',s.root)       # s0: hip hinge
        t3=PRO['torso']/3; s.s1=empty('spine1',s.spine,(0,0,t3)); s.s2=empty('spine2',s.s1,(0,0,t3))  # lumbar, thoracic
        blob(s.spine,0.2,(0,0,0.13),sc3=(1.0,0.6,0.95)); blob(s.s1,0.2,(0,0,0.13),sc3=(1.0,0.6,0.95)); blob(s.s2,0.2,(0,0,0.13),sc3=(1.0,0.6,0.95))
        s.neck=empty('neck',s.s2,(0,0,t3)); s.head=empty('head',s.neck,(0,0,0))
        blob(s.neck,0.04,(0,0,0.02),sc3=(1,1,2)); blob(s.head,0.36,(0,0,PRO['head_up']),col=(0.8,0.8,0.85))
        blob(s.head,0.09,(0,-0.36,PRO['head_up']-0.02),col=(0.15,0.15,0.18),sc3=(0.8,1.5,0.8))   # nose: an unambiguous front cue so Wan always knows which way the head faces
        s.J={}
        for side,sx in (('L',-1),('R',1)):
            sh=empty('sh'+side,s.s2,(sx*PRO['sh_half'],0,t3)); ua=empty('ua'+side,sh); limb(ua,PRO['uarm'],0.03)
            el=empty('el'+side,ua,(0,0,-PRO['uarm'])); limb(el,PRO['farm'],0.03)
            wr=empty('wr'+side,el,(0,0,-PRO['farm'])); hand=blob(wr,0.05,(0,0,-0.05),col=(0.8,0.8,0.85))
            hp=empty('hp'+side,s.root,(sx*PRO['hip_half'],0,-0.02)); limb(hp,PRO['thigh'],0.03)
            kn=empty('kn'+side,hp,(0,0,-PRO['thigh'])); limb(kn,PRO['shin'],0.03)
            ft=empty('ft'+side,kn,(0,0,-PRO['shin'])); blob(ft,0.05,(0,-0.05,-0.03),col=(0.2,0.2,0.25),sc3=(1,2,0.8))
            s.J[side]=dict(sh=sh,ua=ua,el=el,wr=wr,hand=hand,hp=hp,kn=kn,ft=ft,sx=sx)
        s.phase=0.0
    def apply(s,P,t,dt):
        """P: dict of channel values at time t. Pure pose application, no keyframes."""
        LIM=dict(bend=(-30,140),twist=(-50,50),lean=(-30,30),np=(-55,65),ny=(-85,85),nr=(-45,45),hip=(-25,125),kn=(0,150),
                 aL=(-60,190),aR=(-60,190),eL=(0,150),eR=(0,150),wL=(-70,70),wR=(-70,70),aoL=(-15,170),aoR=(-15,170))
        def g(k,d=0):
            v=P.get(k,d)
            if k in LIM: v=max(LIM[k][0],min(LIM[k][1],v))
            return v
        br=math.sin(t*2*math.pi*0.28)*g('breath',1.0)
        walk=g('walk',0); cad=g('cad',1.8)
        s.phase+=2*math.pi*cad*dt*walk
        sw=math.sin(s.phase)*walk
        stride=g('stride',1.0)
        s.root.location=(g('x',0)+g('sway',0)+0.006*br*0, 0, ROOTZ+g('dz',0)+0.018*abs(math.sin(s.phase))*walk*stride+0.004*br+g('bounce_z',0))
        s.root.rotation_euler=(R(g('rpitch',0)),R(g('rroll',0)),R(g('yaw',0)))
        B=g('bend',0)+0.8*br; Lc=g('lean',0); Tw=g('twist',0)
        s.spine.rotation_euler=(R(0.50*B),R(0.3*Lc),R(0.2*Tw)); s.s1.rotation_euler=(R(0.30*B),R(0.4*Lc),R(0.4*Tw)); s.s2.rotation_euler=(R(0.20*B),R(0.3*Lc),R(0.4*Tw))
        s.neck.rotation_euler=(R(0.4*g('np',0)),R(0.4*g('nr',0)),R(0.4*g('ny',0))); s.head.rotation_euler=(R(0.6*g('np',0)),R(0.6*g('nr',0)),R(0.6*g('ny',0)))
        swing=g('swing',1.0)*walk
        for side,sgn,sh in (('L',1,-1),('R',-1,1)):
            j=s.J[side]
            j['sh'].location.z=PRO['torso']/3+g('sh'+side,0)+0.004*br
            a=g('a'+side,0)+(-sgn)*12*sw*swing*(1 if g('a'+side,0)<20 else 0)
            j['ua'].rotation_euler=(R(-a),-sh*R(g('ao'+side,15)),sh*R(g('t'+side,0)))
            j['el'].rotation_euler=(R(-g('e'+side,0)),-sh*R(g('eo'+side,0)),0)
            j['wr'].rotation_euler=(R(g('w'+side,0)),0,0)
            gr=g('g'+side,0.3); j['hand'].scale=(1.0+0.3*(1-gr),1.0,1.0+0.25*(1-gr))
            hip=g('hip',0)  # both-hip flex (negative = thigh forward)
            lift=sgn*R(34)*sw*stride
            j['hp'].rotation_euler=(lift+R(-hip),R(-sh*g('hipab',0)),0)
            kn=g('kn',0)+R(30)*max(0,-sgn*sw)*stride*57.2958 if False else g('kn',0)+30*max(0,-sgn*sw)*stride
            j['kn'].rotation_euler=(R(kn),0,0)
            flat=max(0.0,1.0-walk*1.6); j['ft'].rotation_euler=(R((hip-kn)*flat)+0.0*sw,0,0)
    def pts(s):
        bpy.context.view_layer.update()
        from bpy_extras.object_utils import world_to_camera_view as wv
        sc=s.sc
        def pj(v):
            p=wv(sc,sc.camera,v); return [round(p.x*sc.render.resolution_x,1),round((1-p.y)*sc.render.resolution_y,1)]
        from mathutils import Vector
        return dict(head=pj(s.head.matrix_world@Vector((0,0,PRO['head_up']))),wrL=pj(s.J['L']['wr'].matrix_world.translation),
                    wrR=pj(s.J['R']['wr'].matrix_world.translation),root=pj(s.root.matrix_world.translation),
                    feetL=pj(s.J['L']['ft'].matrix_world.translation),feetR=pj(s.J['R']['ft'].matrix_world.translation),
                    **{k+sd:pj(s.J[sd][k].matrix_world.translation) for sd in 'LR' for k in ('sh','el','hp','kn')},
                    neck=pj(s.neck.matrix_world.translation),
                    yaw=round(math.degrees((s.head.matrix_world.to_euler('XYZ')[2])),1))
