# Generic Blender director: story JSON (panels/beats/steps) -> driving video frames + prop tracks + events
# usage: python3 -I director.py <story.json> <panel_id> <actor> <outdir> [stride]     (NORENDER=1 plans only: no bpy needed)
# `build()` is pure Python (no bpy): it compiles one actor's steps into a timeline, the plan and the kit events. Only the render loop below needs bpy.
import sys,os,json
HERE=os.path.dirname(os.path.abspath(__file__))
try:
    from . import engine as E          # imported as oddstudio.blender_director.director (tests, the job)
except ImportError:
    sys.path.insert(0,HERE); import engine as E   # run as a script (python -I director.py ...)
def build(story,panel_id,actor):
    panel=[p for p in story['panels'] if p['id']==panel_id][0]; sc=panel.get('scene',{})
    tg={}
    for p in sc.get('piles',[]): tg[p['id']]=dict(id=p['id'],x=p.get('x',E.anchor_x(p.get('at','left'))),side=-1 if p.get('at','left')=='left' else (1 if p.get('at')=='right' else 0),obj=p.get('prop','block'),kind='pile',count=p.get('count',9))
    slots={}
    for s in sc.get('slots',[]):
        tg[s['id']]=dict(id=s['id'],x=E.anchor_x(s.get('at','right')),side=1 if s.get('at','right')=='right' else -1,kind='slots',cols=s.get('cols',3),rows=s.get('rows',3),colstep=s.get('colstep',0.15),x0=E.anchor_x(s.get('at','right'))+s.get('x0off',-0.05)); slots[s['id']]=0
    for f in sc.get('furniture',[])+sc.get('objects',[]):
        if isinstance(f,dict) and 'id' in f: tg[f['id']]=dict(id=f['id'],x=E.anchor_x(f.get('at','center')),side=0,kind='obj',obj=f.get('prop',f['id']))
    # start at the first pile (or centre)
    first=next((st for b in story['beats'] for st in b['steps'].get(panel_id,[]) if st['who']==actor),None)
    x0=tg.get(first.get('target'),{}).get('x',E.anchor_x('center')) if first else E.anchor_x('center')
    y0=0.0
    tl=E.TL(x0,y0); t=0.0; plan=[]; lastp=None   # lastp = the slot he placed last: tools and nudges default to it
    for bi,b in enumerate(story['beats']):
        B=b['seconds']; start=max(t,sum(x['seconds'] for x in story['beats'][:bi])); steps=[s for s in b['steps'].get(panel_id,[]) if s['who']==actor]
        fixed=sum(s.get('seconds',0) for s in steps); free=[s for s in steps if 'seconds' not in s]
        w=sum(E.default_dur(s['action']) for s in free); room=max(0.0,B-fixed)
        tt=start
        for s in steps:
            d=s.get('seconds') or max(E.DEF.get(s['action'],(1,0.4,0))[1],E.default_dur(s['action'])/w*room if w else 1.0)
            em=E.EM.get(s.get('emotion','calm'),E.EM['calm']); tl.post=em['post']; A=em['amp']
            tgt=dict(tg[s['target']]) if s.get('target') in tg else None
            if tgt and tgt['kind']=='slots' and s['action']=='place':
                n=slots[tgt['id']]; slots[tgt['id']]+=1; r=n//tgt['cols']; c=tgt['cols']-1-n%tgt['cols']; tgt.update(slot=n,col=c,rowi=r,x=tgt['x0']+c*tgt['colstep'])  # the actor walks along the wall: one block per column, filling right to left
            if tgt and tgt['kind']=='slots' and s['action']=='place': lastp=dict(tgt)
            elif tgt is None and lastp and s['action'] in ('measure_tape','spirit_level','nudge','inspect'): tgt=dict(lastp)
            f=E.ACT.get(s['action'])
            if not f: raise SystemExit('unknown action '+s['action'])
            f(tl,tt,d,tgt,em,A); plan.append(dict(beat=b['beat'],action=s['action'],emotion=s.get('emotion'),t0=round(tt,2),dur=round(d,2),target=s.get('target')))
            tt+=d
        t=max(tt,start+B)
    return tl,plan,t,tg
def write_plan(out,tl,plan,T,tg):
    """plan.json: every step with its time, and every grab / release / tool event (what the kit draws the props from)."""
    os.makedirs(out,exist_ok=True)
    with open(out+'/plan.json','w') as fh: json.dump(dict(plan=plan,events=tl.events,targets=tg,duration=T),fh,indent=1)
if __name__=='__main__':
    story=json.load(open(sys.argv[1])); panel=sys.argv[2]; actor=sys.argv[3]; out=sys.argv[4]; stride=int(sys.argv[5]) if len(sys.argv)>5 else 1
    tl,plan,T,tg=build(story,panel,actor); write_plan(out,tl,plan,T,tg)
    if os.environ.get('NORENDER')=='1': print('planned',T,len(tl.events)); sys.exit()
    try:
        from . import rig
    except ImportError:
        import rig
    sc=rig.setup(); rg=rig.Rig(sc); N=int(round(T*24)); track=[]
    holding=None; evs=sorted(tl.events,key=lambda e:e['t']); tools=set(); ei=0
    for f in range(N):
        t=f/24.0
        while ei<len(evs) and evs[ei]['t']<=t:
            e=evs[ei]; ei+=1
            if e['type']=='grab': holding=e['obj']
            elif e['type']=='release': holding=None
            elif e['type']=='tool_on': tools.add(e['tool'])
            elif e['type']=='tool_off': tools.discard(e['tool'])
        P={k:tl.val(k,t) for k in tl.ch}
        rg.apply(P,t,1/24.0)
        pts=rg.pts(); pts.update(f=f,t=round(t,3),holding=holding,tools=sorted(tools),level_tilt=0)
        track.append(pts)
        if f%stride==0 and not os.path.exists(out+'/f_%04d.png'%(f+1)):
            sc.render.filepath=out+'/f_%04d.png'%(f+1); import bpy; bpy.ops.render.render(write_still=True)
    with open(out+'/track.json','w') as fh: json.dump(track,fh)
    print('done',N)
