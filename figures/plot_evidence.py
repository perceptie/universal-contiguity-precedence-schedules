"""Numerical figures in the article and Online Resource 1.

Run with Python 3.10+ and Matplotlib. Supply --data-root DIR if the
combinatorial and spatial directories are outside this file's parent.
Each vector graphic has a CSV containing its measurements.
"""
import argparse
from collections import defaultdict, Counter
import csv
from functools import lru_cache
import gzip
import json
import os
from math import log10, sqrt, isclose
from pathlib import Path
from statistics import median

import matplotlib as mpl
mpl.use('Agg')
from matplotlib import font_manager, pyplot as plt
from matplotlib.patches import Rectangle
from matplotlib.colors import LinearSegmentedColormap

HERE = Path(__file__).resolve().parent
WIDTH = 372*72/72.27
ink, gray, rule, grid = '#19283E','#485C70','#A9B9CA','#E3EAF1'
blue, sea, orange, violet = '#165FC0','#007D6C','#B54B12','#6845A6'
bg, sky, leaf, gold = '#FFFFFF','#94BCEF','#96D5C0','#F4C5A0'
methods = ('USN-Opt','HiGHS-MILP','CP-SAT-Conflict','Z3-Rank','USN-Opt-v2','CP-SAT-LazyCut')
method_names = ('USN-Opt','HiGHS','CP-SAT','Z3','USN-Opt-v2','Lazy cuts')
styles = ((blue,'o','-',True),(orange,'D',(0,(6,2.5)),False),
          (sea,'s',(0,(4,2,1,2)),False),(violet,'^',(0,(1.5,1.8)),False))
families = ('sparse_pairs','dense_scc','coupled_chain','overlap_cycle','connected_incidence')
fam_names = ('Sparse pairs','Dense SCCs','Coupled chains','Overlapping cycles','Connected incidence')
u_levels = (100,300,600,1000,1500,2000)
backends = ('CP','HiGHS-MILP','Z3')
backend_names = ('CP-SAT','HiGHS','Z3')
regimes = ('R1','R2','R3')
# For an exact typographic match with the slides, point USN_FONT_DIR at the
# directory containing the regular and bold Liberation Sans TrueType files.
if os.environ.get('USN_FONT_DIR'):
    folder = Path(os.environ['USN_FONT_DIR'])
    for style in ('Regular', 'Bold', 'Italic', 'BoldItalic'):
        font_manager.fontManager.addfont(folder / ('LiberationSans-' + style + '.ttf'))
fonts = {item.name for item in font_manager.fontManager.ttflist}
font=next(n for n in ('Liberation Sans','Arial','DejaVu Sans') if n in fonts)
mpl.rcParams.update({'font.family':font,'font.size':8.4,'text.color':ink,'pdf.fonttype':42,
                     'svg.fonttype':'none','svg.hashsalt':'usnfig','lines.solid_capstyle':'round',
                     'lines.dash_capstyle':'butt','axes.unicode_minus':True,'pdf.compression':9})


def table(path):
    with path.open(encoding='utf-8',newline='') as stream:
        return list(csv.DictReader(stream))


def by(rows,*keys):
    out=defaultdict(list)
    for r in rows:
        idx=tuple(r[k] for k in keys)
        out[idx[0] if len(keys)==1 else idx].append(r)
    return out


def capped(r):
    if 'wall_s' in r:
        assert int(float(r['cap']))==20
        return float(r['wall_s']) if r['status']=='OPTIMAL' else 20.
    return float(r['seconds']) if r['status'] in ('YES','NO') else 30.


def quantile(values,q):
    xs=sorted(values)
    z=(len(xs)-1)*q
    a=int(z)
    return xs[a]+(xs[min(a+1,len(xs)-1)]-xs[a])*(z-a)


def scale(out0,out1,lo,hi,log=False):
    f=log10 if log else float
    return lambda v: out0+(out1-out0)*(f(v)-f(lo))/(f(hi)-f(lo))


def sheet(h):
    global fig, ax
    fig=plt.figure(figsize=(WIDTH/72,h/72),dpi=144)
    ax=fig.add_axes([0,0,1,1],xlim=(0,WIDTH),ylim=(h,0))
    ax.set_axis_off()


def text(x,y,s,size=8.4,col=ink,bold=False,ha='center',rotation=0):
    ax.text(x,y,s,ha=ha,va='center',fontsize=size,color=col,weight='bold' if bold else 'normal',
            rotation=rotation,zorder=14)


def segment(x,y,v,w,c=rule,lw=.55,ls='-',z=1):
    ax.plot([x,v],[y,w],lw=lw,ls=ls,color=c,zorder=z,solid_capstyle='butt')


def box(x,y,w,h,c,ec='none',lw=.55,z=2):
    ax.add_patch(Rectangle((x,y),w,h,facecolor=c,edgecolor=ec,lw=lw,zorder=z))


def mark(x,y,c,m='o',d=3.5,solid=True,lw=.75,z=6):
    ax.plot(x,y,marker=m,markersize=d,markeredgecolor=c,markeredgewidth=lw,
            markerfacecolor=c if solid else bg,linestyle='none',zorder=z)


def label(x,y,index,name):
    text(x,y,'('+index+')',9,ink,True,'left')
    text(x+16,y,name,9,ink,True,'left')


def legend(x,y,name,style,d=3.5):
    c,m,ls,solid=style
    segment(x,y,x+18,y,c,1.1,ls)
    mark(x+9,y,c,m,d,solid)
    text(x+22,y,name,8.35,ink,False,'left')


def faint(x,y,z,t):
    segment(x,y,z,t,grid,.44)


def ticks(X,values,base,top=None,labels=None,ref=None,offsets=None):
    for v,s in zip(values,labels if labels is not None else values):
        x=X(v)
        if top is not None:
            if v==ref:
                segment(x,top,x,base,gray,.73,(0,(2.5,2)),z=2)
            else:
                faint(x,top,x,base)
        segment(x,base,x,base+2,gray,.56)
        text(x+(offsets or {}).get(v,0),base+8,s,8.05,gray)


def interval(X,y,rr,color,significant=None):
    mid=median(rr)
    segment(X(quantile(rr,.25)),y,X(quantile(rr,.75)),y,color,2.0,z=7)
    mark(X(mid),y,color,'D' if significant is None else 'o',4.2,
         significant is None or significant,lw=.95,z=9)


def done(stem,data):
    fig.canvas.draw()
    viewer=fig.canvas.get_renderer()
    boxes=[]
    for artist in ax.texts:
        b=artist.get_window_extent(viewer)
        t=artist.get_text()
        if not (b.x0>=-.25 and b.x1<fig.bbox.width+.25 and b.y0>=-.25 and b.y1<fig.bbox.height+.25):
            raise ValueError((stem,'label outside figure',t,b))
        for other,s in boxes:
            if b.shrunk(.999,.98).overlaps(other):
                raise ValueError((stem,'overlapping labels',s,t))
        boxes.append((b,t))
    for ext in ('pdf','svg'):
        key = 'CreationDate' if ext=='pdf' else 'Date'
        fig.savefig(HERE/(stem+'.'+ext),metadata={key:None})
    svg=HERE/(stem+'.svg')
    svg.write_text('\n'.join(t.rstrip() for t in svg.read_text().splitlines())+'\n')
    fields=list(dict.fromkeys(k for r in data for k in r))
    with (HERE/(stem+'.csv')).open('w',encoding='utf-8',newline='') as f:
        out=csv.DictWriter(f,fieldnames=fields,lineterminator='\n')
        out.writeheader()
        out.writerows(data)
    print(stem,len(data),'measurements or input groups')
    plt.close(fig)


@lru_cache(None)
def scaling():
    rows=[r for r in table(C/'c1_benchmark.csv') if r['method'] in methods]
    assert len(rows)==2700
    cells={}
    for (fam,u,m),rr in by(rows,'family','u','method').items():
        cases=by(rr,'case')
        assert len(cases)==5 and all(len(triple)==3 for triple in cases.values())
        times=[median(map(capped,t)) for t in cases.values()]
        cells[fam,m,int(u)]=dict(family=fam,u=int(u),method=m,inputs=len(times),
                                optimal_runs=sum(r['status']=='OPTIMAL' for r in rr),
                                seconds=median(times))
    assert len(cells)==180
    return cells


def costs():
    cells=scaling()
    data=[dict(panel='C1',**cells['connected_incidence',m,u]) for m in methods[:4] for u in u_levels]
    rows=[r for r in table(C/'c3_dichotomy.csv') if r['suite']=='c3' and r['task']=='max'
          and r['track']=='compiled' and r['method'] in methods[:4]]
    assert len(rows)==800
    pairs=defaultdict(list)
    for (m,v,a,seed,enc),rr in sorted(by(rows,'method','v','ratio','seed','realization').items()):
        d={r['kind']:r for r in rr}
        assert len(rr)==2 and set(d)=={'plain','unary'}
        plain,unary=map(capped,(d['plain'],d['unary']))
        pairs[m,int(v)].append(plain/unary)
        data.append(dict(panel='C3',method=m,v=v,density=a,seed=seed,form=enc,plain_s=plain,unary_s=unary,
                         paired_ratio=plain/unary,plain_status=d['plain']['status'],unary_status=d['unary']['status']))
    assert len(pairs)==20 and all(len(x)==20 for x in pairs.values())
    vs=(10,15,20,25,30)
    sheet(169)
    for x,n,st in zip([36,122,200,289],method_names,styles):
        legend(x,8,n,st,4)
    for j in (0,1):
        left,right=32+187*j,176+187*j
        label(left-28,25,'ab'[j],('Incidence orders','Compiled pairs')[j])
        text(right,25,('Seconds','Plain / unary')[j],8.4,gray,False,'right')
        bottom,top=138,39
        X=scale(left,right,20 if not j else 9.3,2060 if not j else 30.7)
        Y=scale(bottom,top,.012 if not j else .78,30 if not j else 22,True)
        xs=(100,300,600,1000,1500,2000) if not j else vs
        levels=(.02,.1,1,10,20) if not j else (1,2,5,10,20)
        for v in levels:
            c,ls=(gray,(0,(2,2))) if v==(20 if not j else 1) else (grid,'-')
            segment(left,Y(v),right,Y(v),c,.65,ls)
            text(left-4,Y(v),str(v),8.05,gray,False,'right')
        segment(left,top,left,bottom,gray,.56)
        segment(left,bottom,right,bottom,gray,.56)
        ticks(X,xs,bottom,offsets=None if j else {100:-1.9,300:1.9})
        text((left+right)/2,161,('Owners','Variables')[j],8.5)
        xx=vs if j else u_levels
        for k in (2,1,3,0):
            m=methods[k]
            rr=[cells['connected_incidence',m,u]['seconds'] if not j else median(pairs[m,u]) for u in xx]
            c,mk,ls,fill=styles[k]
            ax.plot([X(u) for u in xx],[Y(v) for v in rr],lw=1.16 if k==0 else .91,
                    ls=ls,color=c,zorder=3)
            for u,t in zip(xx,rr):
                size=([4.0,5.6,7.2,3.4][k] if not j and t==20 else [4,4.3,4.0,4.3][k])
                mark(X(u),Y(t),c,mk,size,fill,z=10 if k==0 else 6)
    done('fig04_costs',data)


def mechanisms():
    sources=table(C/'c0_screening_compiler.csv')
    assert len(sources)==900
    data=[]
    sheet(284)
    for panel_no,(fam,mm,names) in enumerate([
        ('shared_pressure',('R_noSCC_single','R_SCC_single','R_full'),('Single','SCC','Batch')),
        ('overlap_cycle',('Full-Compile','Compile_fast'),('Full','Pruned'))]):
        shift=panel_no*186
        label(3+shift,7,'ab'[panel_no],('Screening','Compilation')[panel_no])
        ins=[r for r in sources if r['family']==fam and r['method'] in mm]
        levels=sorted({int(r['u']) for r in ins})
        assert len(levels)==7-panel_no
        left=34+shift
        right=176+shift
        X=scale(left,right,.00018,3.3,True)
        ticks(X,[.001,.01,.1,1],116,28)
        for j,u in enumerate(levels):
            y=33+12.8*j
            text(left-6,y,u,8,gray,False,'right')
            faint(left,y,right,y)
        for k,m in enumerate(mm):
            c,mk=[(gray,'s'),(orange,'^'),(blue,'o')][k if not panel_no else 2*k]
            ix=6+shift+56*k*(1+.42*panel_no)
            mark(ix+2,20,c,mk,3.5,solid=k==len(mm)-1)
            text(ix+9,20,names[k],8.05,gray,False,'left')
            for u,rs in sorted(by([r for r in ins if r['method']==m],'u').items()):
                vals=[median(float(r['primary_s']) for r in group) for group in by(rs,'case').values()]
                assert len(rs)==15 and len(vals)==5
                j=levels.index(int(u))
                t=median(vals)
                y=33+12.8*j+(k-(len(mm)-1)/2)*3.6
                segment(X(quantile(vals,.25)),y,X(quantile(vals,.75)),y,c,.75,z=4)
                mark(X(t),y,c,mk,2.9,k==len(mm)-1)
                data.append(dict(panel='C0',family=fam,method=m,u=u,inputs=len(vals),
                                 seconds=t,q25=quantile(vals,.25),q75=quantile(vals,.75)))
    text(WIDTH/2,136,'Operator time (s)',8.55)
    changes={'-lazy_cache':'Full compilation','-pure_kernel':'− Kernel','-deg2_fold':'− Fold',
             '+unconfined_2nb':'+ Reductions','-gated_nt':'Ungated checks','-odd_cycle_bound':'− Path/cycle bound',
             '-dep_dom_twin':'− Mixed dom./twins','-bidir_branch':'Edge branching'}
    src=table(C/'c2_ablation.csv')
    assert len(src)==540
    ref={(r['family'],r['alternative']):r for r in json.loads((C/'formal_anor_stats.json').read_text())['ablation']}
    for j,fam in enumerate(('connected_incidence','dense_scc')):
        groups=by([r for r in src if r['family']==fam],'case','method')
        times={k:median(map(capped,v)) for k,v in groups.items()}
        cases=sorted({k[0] for k in times})
        assert len(cases)==(15 if not j else 5)
        left=84+j*151
        right=213+j*151
        X=scale(left,right,.5,64,True)
        label(left,152,'cd'[j],('Incidence','Dense SCCs')[j])
        ticks(X,[.5,1,2,4,8,16,32,64],256,161,ref=1)
        for i,(m,name) in enumerate(changes.items()):
            y=167+12*i
            if not j:
                text(3,y,name,8.25,ink,False,'left')
            faint(left,y,right,y)
            tests=ref[fam,m]
            rr=[times[case,m]/times[case,methods[0]] for case in cases]
            assert isclose(median(rr),float(tests['median_ratio']),rel_tol=1e-10)
            for k,(case,r) in enumerate(zip(cases,rr)):
                mark(X(r),y+((k*7)%len(rr)/(len(rr)-1)-.5)*5.5,rule,'o',2.3,True,.4)
                data.append(dict(panel='C2',family=fam,method=m,case=case,
                                 changed_s=times[case,m],default_s=times[case,methods[0]],
                                 ratio=r,holm_p=tests['holm_p']))
            interval(X,y,rr,blue if not j else sea,float(tests['holm_p'])<.05)
    text(220,277,'Changed / default time',8.6)
    done('fig05_mechanisms',data)

@lru_cache(None)
def spatial_times():
    src=table(S/'s1_scaling.csv')
    assert len(src)==972
    items={}
    for (backend,fam,key,method),rr in by(src,'backend','regime','case_id','method').items():
        n,={int(r['n']) for r in rr}
        q,={int(r['q']) for r in rr}
        assert len(rr)==3
        items[backend,fam,key,method]=(median(map(capped,rr)),q,n,
          all(r['status'] in ('YES','NO') for r in rr))
    assert len(items)==324
    return items


def encodings():
    items=spatial_times()
    data=[]
    sheet(193)
    label(3,8,'a','Persistent placements')
    text(212,8,'TG / USN time',8.7,ink,True)
    text(3,24,'Layout',8.25,gray,False,'left')
    text(57,24,'TG → USN',8.3,gray)
    for col,b in enumerate(backends):
        a=93+col*93
        X=scale(a,a+82,.62,180,True)
        text(a+41,24,backend_names[col],8.5,ink,True)
        ticks(X,[1,10,100],81,33,ref=1)
        for i,fam in enumerate(regimes):
            y=40+i*17
            faint(a,y,a+82,y)
            rr=[]
            for backend,f,key,m in sorted(items):
                if (backend,f,m)!=(b,fam,'TG'):
                    continue
                t,q,n,ok=items[b,fam,key,'TG']
                u,p,_,yes=items[b,fam,key,'USN']
                assert yes
                r=dict(panel='S1',backend=b,regime=f,case_id=key,n=n,tg_q=q,usn_q=p,
                       baseline_s=t,denominator_s=u,paired_ratio=t/u,all_decided=ok)
                data.append(r)
                rr.append(r)
            assert len(rr)==12
            if col==0:
                text(3,y,fam,8.5,ink,True,'left')
                text(57,y,f"{median(t['tg_q'] for t in rr):g} → {median(t['usn_q'] for t in rr):g}",8.4,ink)
            for j,t in enumerate(rr):
                ok=t['all_decided']
                mark(X(t['paired_ratio']),y+((j*7)%12-5.5)*.84,rule if ok else orange,
                     'o' if ok else 's',2.55 if ok else 3.4,ok,.58)
            interval(X,y,[t['paired_ratio'] for t in rr],blue)
    label(3,108,'b','Coordinates')
    text(209,108,'Explicit / contact time',8.7,ink,True)
    paired=table(S/'s2_paired.csv')
    assert len(paired)==284
    for j,b in enumerate(('CP','Z3')):
        a=58+j*161
        X=scale(a,a+137,.07,2.1,True)
        text(a+68,124,backend_names[2*j],8.5,ink,True)
        ticks(X,[.1,.2,.5,1,2],174,132,ref=1)
        rows=sorted((r for r in paired if r['backend']==b),key=lambda r:r['case_id'])
        assert len(rows)==142
        for i,group in enumerate([[r for r in rows if r['all_decided']=='True'],rows]):
            y=141+22*i
            faint(a,y,a+137,y)
            if not j:
                text(3,y,('Joint','All')[i],8.45,ink,False,'left')
            text(a-5,y,len(group),8.15,gray,False,'right')
            for k,r in enumerate(group):
                assert r['left_method']=='explicit' and isclose(float(r['ratio']),
                       float(r['left_seconds'])/float(r['right_seconds']))
                ok=r['all_decided']=='True'
                val=float(r['ratio'])
                if i==1:
                    data.append(dict(panel='S2',backend=b,regime=r['regime'],case_id=r['case_id'],
                                     n=r['n'],baseline_s=r['left_seconds'],denominator_s=r['right_seconds'],
                                     paired_ratio=val,all_decided=ok))
                mark(X(val),y+(((k*43)%len(group))/(len(group)-1)-.5)*12,
                     '#C0CDD9' if ok else orange,'o' if ok else 's',1.62 if ok else 3,ok,.45 if ok else .72)
            interval(X,y,[float(t['ratio']) for t in group],sea)
    done('fig08_encodings',data)


def positions():
    raw=json.loads((S/'spectrum_r4_r5.json').read_text())
    src=[r for r in raw if r['regime']=='R5' or r['case_id'].endswith('_scale1')]
    assert Counter(r['regime'] for r in src)=={'R4':48,'R5':16}
    cols=['case_id','regime','n','whole_rank','subblock_rank','q_full','q_subblock']
    data=[{k:r[k] for k in cols} for r in sorted(src,key=lambda r:r['case_id'])]
    sheet(217)
    label(2,7,'a','Event ranks')
    label(107,7,'b','Persistent q')
    label(213,7,'c','Handoffs')
    for i,fam in enumerate(('R4','R5')):
        for j,(full,sub) in enumerate([('whole_rank','subblock_rank'),('q_full','q_subblock')]):
            pts=Counter((r[full],r[sub]) for r in src if r['regime']==fam)
            step=[[20,5],[125,30]][i][j]
            bound=[[48,13],[300,68]][i][j]
            u,v=34+89*j,26+87*i
            last=65
            X=scale(u,u+last,-.055*bound,bound)
            Y=scale(v+last,v,-.055*bound,bound)
            if j==0:
                text(6,v+last/2,fam,8.5,ink,True,rotation=90)
            for h in (0,step,2*step):
                faint(X(h),v,X(h),v+last)
                faint(u,Y(h),u+last,Y(h))
                text(u-3,Y(h),h,8,gray,False,'right')
                text(X(h),v+last+7,h,8,gray)
            segment(u,v,u,v+last,rule)
            segment(u,v+last,u+last,v+last,rule)
            segment(X(0),Y(0),X(bound),Y(bound),gray,.74,(0,(2.4,2)))
            for (a,b),freq in sorted(pts.items(),key=lambda x:-x[1]):
                mark(X(a),Y(b),orange if j and a!=b else blue if not j else sea,
                    'o',2.9*sqrt(freq),True,.2)
            if i==0 and j==1:
                assert pts[(9,8)]==2
                segment(X(9)+2,Y(8)+2,X(10.6),Y(5.6),orange,.6)
                text(X(10.7),Y(4.3),'×2',8.15,orange)
    text(109,197,'Whole (x) and sub-block (y)',8.45,ink)
    for x,n in [(41,1),(110,2),(178,10)]:
        mark(x-11,210,blue,'o',2.9*sqrt(n),True,.22)
        text(x,210,n,8,gray,False,'left')
    X=scale(220,319,0,5)
    Y=scale(160,43,0,60)
    for y in (0,15,30,45,60):
        faint(218,Y(y),363,Y(y))
        text(214,Y(y),y,8.1,gray,False,'right')
    segment(218,43,218,160,gray,.55)
    segment(218,160,363,160,gray,.55)
    segment(331,43,331,160,rule,.6,(0,(2,3)))
    levels=[0,1,2,4,8,16]
    ticks(X,list(range(6)),160,labels=levels)
    text(351,168,'ESN',8.15,ink)
    text(269,182,'Arc budget',8.5,ink)
    text(218,28,'Median q',8.45,gray,False,'left')
    budget={r['case_id']:r for r in table(S/'spectrum_r4_r5.csv') if r['regime']=='R5'}
    for row in data:
        if row['case_id'] in budget:
            row.update({'q_'+str(h):int(budget[row['case_id']]['q_'+str(h)]) for h in levels+['esn']})
    for k,n in enumerate((20,40,60,80)):
        st=styles[k]
        c,m,ls,solid=st
        a=[r for r in data if r['regime']=='R5' and r['n']==n]
        assert len(a)==4
        ys=[median(r['q_'+str(h)] for r in a) for h in levels+['esn']]
        xs=[X(z) for z in range(6)]
        ax.plot(xs,list(map(Y,ys[:-1])),lw=1.1,ls=ls,color=c,zorder=3)
        for x,v in zip(xs,ys):
            mark(x,Y(v),c,m,3.7,solid)
        mark(351,Y(ys[-1]),c,m,4.45,False,.95)
        legend(216+(k%2)*83,196+13*(k//2),f'N = {n}',st)
    done('fig09_positions',data)


def widths():
    src=table(S/'s4_capacity_sensitivity.csv')
    states={'AREA_DEFICIT':('A','#A7441D',bg,'Area NO'),
            'GEOMETRIC_NO':('G','#F9D9B7',ink,'Geometric NO'),
            'FEASIBLE':('Y',sea,bg,'Feasible'),'UNRESOLVED':('?','#E9EDF3',ink,'Timeout')}
    assert len(src)==84 and all(r['confirmed_zone']==r['zone'] for r in src)
    assert [sum(r['zone']==z for r in src) for z in states]==[35,14,28,7]
    def title(key):
        return (key.replace('e23_forced_co_residence','Forced').replace('e23_fragmented_locked','Split')
             .replace('random_handoff','Handoff').replace('shipyard','Yard').replace('_scale1','')
             .replace('_tight','').replace('_n',' ').replace('_','/'))
    def order(key):
        r=groups[key][0]
        return (r['regime'],title(key).split()[0],int(r['n']),key)
    groups=by(src,'base_id')
    assert len(groups)==14
    proofs={r['base_id']:r for r in table(root/'supplementary/widths/thresholds.csv')}
    assert set(groups)==set(proofs)
    sheet(242)
    text(4,8,'Layout',9,ink,True,'left')
    text(171,8,'Change in width (30 s limit)',9,ink,True)
    text(324,8,'Threshold d',9,ink,True)
    X=lambda k: 81+(k+2)*30
    for k in range(-2,5):
        text(X(k),24,('+' if k>0 else '')+str(k).replace('-','−'),8.7,gray,True)
    text(301,24,'Grid',8.5,gray,True)
    text(345,24,'Certified',8.5,ink,True)
    segment(66,16,276,16,rule,.62)
    segment(282,16,365,16,rule,.62)
    segment(322,19,322,217,rule,.47)
    data=[]
    last=None
    counts=Counter()
    for i,key in enumerate(sorted(groups,key=order)):
        yy=39+i*13.25
        rows=sorted(groups[key],key=lambda r:int(r['delta_width']))
        assert len(set(r['delta_width'] for r in rows))==6
        reg=rows[0]['regime']
        if last and reg!=last:
            segment(3,yy-6.62,365,yy-6.62,gray,.65,z=4)
        last=reg
        text(4,yy,title(key),8.5,ink,False,'left')
        lower,upper=[],[]
        for r in rows:
            v,c,col,_=states[r['zone']]
            d=int(r['delta_width'])
            if v in ('A','G'):
                assert r['status']=='NO'
                lower.append(d+1)
            if v=='Y':
                assert r['status']=='YES' and r['audited']=='True'
                upper.append(d)
            box(X(d)-14.7,yy-6.34,29.4,12.68,c)
            text(X(d),yy,v,8.55,col,True)
        lo=max(lower) if lower else None
        hi=min(upper) if upper else None
        exact=lo is not None and lo==hi
        if exact:
            bound=f'+{lo}'
            segment(X(lo)-15,yy-6.6,X(lo)-15,yy+6.6,ink,1.22,z=5)
        elif hi is None:
            bound=f'≥ +{lo}'
        elif lo is None:
            bound='≤ '+str(hi).replace('-','−')
        else:
            assert lo<hi
            bound=f'[{lo}, {hi}]'
        counts[(lo is not None,hi is not None,exact)]+=1
        text(301,yy,bound,8.7,gray)
        d=proofs[key]['threshold']
        if d=='none':
            assert hi is None
            label='None'
        else:
            assert (lo is None or lo<=int(d)) and (hi is None or int(d)<=hi)
            label=f'{int(d):+d}'.replace('-','−')
        text(345,yy,label,8.7,ink,True)
        data.extend(dict(base_id=key,regime=reg,delta_width=r['delta_width'],capacity=r['capacity'],
                         zone=r['zone'],min_lower=lo,min_upper=hi,certified_change=d) for r in rows)
    assert sorted(counts.values())==[1,3,5,5]
    box(X(0)-15,32.38,30,14*13.25,'none',ink,.87,4)
    for x,(v,c,col,desc) in zip((22,100,193,282),states.values()):
        box(x,223,13,13,c)
        text(x+6.5,229.5,v,8.4,col,True)
        text(x+19,229.5,desc,8.5,ink,False,'left')
    done('fig10_widths',data)

def weighted():
    raw=table(C/'c1_weighted.csv')
    assert len(raw)==480
    out=[]
    for key,rs in sorted(by(raw,'case').items()):
        with gzip.open(C/'inputs'/(key+'.json.gz'),'rt') as f:
            w=json.load(f)['weights']
        total=sum(w.values() if isinstance(w,dict) else w)
        obj,={int(r['objective']) for r in rs if r['method'] in methods[:2]}
        assert total>obj and all(r['status']=='OPTIMAL' for r in rs if r['method'] in methods[:2])
        for m in ['MaxFlow-2Approx','LP-Cycle']:
            costs=[total-int(r['objective']) for r in rs if r['method']==m]
            assert len(costs)==3
            out.append(dict(panel='Weighted',case=key,family=rs[0]['family'],u=int(rs[0]['u']),
                            method=m,min_exclusion=total-obj,exclusion=median(costs),
                            ratio=median(costs)/(total-obj)))
    assert len(out)==80
    return out


def aggregate():
    sheet(373)
    cells=scaling()
    data=[]
    vmax=log10(20)
    palette=LinearSegmentedColormap.from_list('elapsed',['#EBF3FB','#ADCFEF','#427DBB','#143766'],N=192)
    def shade(t):
        return palette((log10(t)+2)/(vmax+2))
    assert sum(r['seconds']==20 for r in cells.values())==25
    for j,f in enumerate(families):
        x=1.5+187*(j%2)
        y=7+(j//2)*108
        label(x+2,y,'abcde'[j],fam_names[j])
        for i,name in enumerate(method_names):
            yc=y+16+i*12.3
            text(x+50,yc,name,8.05,ink,False,'right')
            for k,u in enumerate(u_levels):
                t=cells[f,methods[i],u]
                xc=x+64+k*21.2
                box(xc-10.35,yc-5.94,20.7,11.88,shade(t['seconds']))
                if t['seconds']==20:
                    text(xc,yc,'20',8,bg,True)
                data.append(dict(panel='C1',**t))
        for k,u in enumerate(u_levels):
            text(x+64+k*21.2,y+91,u,8.0,gray)
    x,y=222,237
    label(190,223,'f','Weighted exclusion')
    sample=weighted()
    data.extend(sample)
    X=scale(x,361,.985,1.44)
    Y=scale(301,y,0,42)
    segment(x,y,x,301,gray)
    segment(x,301,361,301,gray)
    for t in [0,10,20,30,40]:
        text(x-4,Y(t),t,8,gray,False,'right')
        if t:
            faint(x,Y(t),361,Y(t))
    ticks(X,[1,1.1,1.2,1.3,1.4],301)
    for j,name in enumerate(['MaxFlow-2Approx','LP-Cycle']):
        vals=sorted(d['ratio'] for d in sample if d['method']==name)
        assert vals.count(1)==(10,29)[j]
        c,_,ls,_=styles[j]
        yy=[Y(0)]+[Y(i+1) for i in range(len(vals))]+[Y(len(vals))]
        ax.step([X(t) for t in [.985]+vals+[1.44]],yy,where='post',color=c,ls=ls,lw=1.23)
    text(194,270,'Inputs',8.3,gray,rotation=90)
    for j,name in enumerate(('Flow','LP')):
        c,_,ls,_=styles[j]
        start=229+63*j
        segment(start,326,start+20,326,c,1.2,ls)
        text(start+24,326,name,8.2,ink,False,'left')
    text(292,348,'Cost / optimum',8.6,ink)
    text(94,326,'Owners',8.5,ink)
    bar=scale(23,165,-2,vmax)
    for i in range(128):
        v=-2+(vmax+2)*i/128
        box(bar(v),340,142/128+.09,7,shade(10**v))
    for v in (.01,.1,1,10,20):
        x=bar(log10(v))
        segment(x,347,x,349,gray)
        text(x,355,v,8,gray)
    text(94,367,'Seconds',8.2,ink)
    done('figS1_selection',data)


def layout_costs():
    sheet(277)
    data=[]
    a=spatial_times()
    levels=(30,60,80,100,120,150)
    styl=((gray,'s',(0,(4,2)),False),(violet,'^',(0,(3,1.6,1,1.6)),False),styles[0])
    for x,method,st in zip((127,211,282),('Full','TG','USN'),styl):
        legend(x,8,method,st)
    for i,b in enumerate(backends):
        for j,f in enumerate(regimes):
            x,y=43+111*j,36+72*i
            if not i:
                text(x+50,23,f,9,ink,True)
            if not j:
                text(7,y+31,backend_names[i],8.6,ink,True,rotation=90)
            X=scale(x,x+99,24,156)
            Y=scale(y+63,y,.03,42,True)
            for t in (.1,1,10,30):
                if j==0:
                    text(x-4,Y(t),t,8.0,gray,False,'right')
                if t==30:
                    segment(x,Y(t),x+99,Y(t),gray,.6,(0,(2,2)))
                else:
                    faint(x,Y(t),x+99,Y(t))
            segment(x,y,x,y+63,rule)
            segment(x,y+63,x+99,y+63,rule)
            if i==2:
                ticks(X,levels,y+63)
            for k,m in enumerate(('Full','TG','USN')):
                times=[]
                for n in levels:
                    inputs=[v[0] for (bb,ff,case,mm),v in a.items() if (bb,ff,mm,v[2])==(b,f,m,n)]
                    assert len(inputs)==2
                    t=median(inputs)
                    times.append(t)
                    data.append(dict(regime=f,backend=b,method=m,n=n,layouts=len(inputs),seconds=t))
                c,mk,ls,solid=styl[k]
                ax.plot(list(map(X,levels)),list(map(Y,times)),lw=1.04,color=c,ls=ls,zorder=3)
                for n,t in zip(levels,times):
                    mark(X(n),Y(t),c,mk,[5.1,3.7,2.9][k],solid,.73,z=6+k)
    assert len(data)==162 and sum(r['seconds']==30 for r in data)==6
    text(204,269,'Owners',8.7,ink)
    text(3,8,'Capped time (s)',8.5,gray,False,'left')
    done('figS2_placement',data)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-root',type=Path,default=HERE.parent)
    root=parser.parse_args().data_root
    C=root/'combinatorial'
    S=root/'spatial'
    costs()
    mechanisms()
    encodings()
    positions()
    widths()
    aggregate()
    layout_costs()
