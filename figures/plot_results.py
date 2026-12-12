"""Rebuild the statistical figures and their plotted values from the archived trials."""
from pathlib import Path
import argparse,json
import matplotlib as mpl
mpl.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
from matplotlib import font_manager as fm
import numpy as np
import pandas as pd
HERE=Path(__file__).resolve().parent
if not __debug__:
    raise RuntimeError("Run without -O to retain validation checks.")
parser=argparse.ArgumentParser()
parser.add_argument('--data-root',type=Path,default=HERE.parent,help='Directory containing combinatorial/ and spatial/')
root=parser.parse_args().data_root
C=root/'combinatorial'; S=root/'spatial'
font=next((f for f in ('Times New Roman','Liberation Serif') if any(v.name==f for v in fm.fontManager.ttflist)),'STIXGeneral')
ink='#192F43';teal='#006E67';red='#AC4228';gray='#4A6272';rule='#BACAD1';white='#FFFFFF'
mpl.rcParams.update({'font.family':font,'text.color':ink,'font.size':8.7,'mathtext.fontset':'stix',
 'svg.fonttype':'none','svg.hashsalt':'contiguity','pdf.fonttype':42,'ps.fonttype':42})
W=372*72/72.27
def sheet(h):
    global ax,fig
    fig=plt.figure(figsize=(W/72,h/72))
    ax=fig.add_axes((0,0,1,1),xlim=(0,W),ylim=(h,0));ax.set_axis_off()
def text(x,y,s,size=8.7,c=ink,b=False,a='center'):
    ax.text(x,y,s,ha=a,va='center',fontsize=size,color=c,weight='bold' if b else 'normal')
def line(x,y,u,v,c=rule,w=.52,ls='-',z=1):
    ax.plot([x,u],[y,v],color=c,lw=w,ls=ls,zorder=z,solid_capstyle='butt')
def rect(x,y,w,h,c,edge='none',lw=.5):
    ax.add_patch(Rectangle((x,y),w,h,fc=c,ec=edge,lw=lw))
def dot(x,y,c,m='o',d=3,fill=True,z=3):
    ax.plot(x,y,marker=m,ms=d,mec=c,mfc=c if fill else white,mew=.61,linestyle='none',zorder=z)
def save(name,frame):
    fig.canvas.draw();r=fig.canvas.get_renderer()
    boxes=[t.get_window_extent(r) for t in ax.texts]
    for k,b in enumerate(boxes):
        assert b.x0>=-.2 and b.x1<=fig.bbox.width+.2 and b.y0>=-.2 and b.y1<=fig.bbox.height+.2,(name,ax.texts[k].get_text())
        for j,prev in enumerate(boxes[:k]):
            assert not b.shrunk(.995,.96).overlaps(prev),(name,ax.texts[k].get_text(),ax.texts[j].get_text())
    for ext in ('svg','pdf'):fig.savefig(HERE/f'{name}.{ext}',metadata={'Date':None} if ext=='svg' else {'CreationDate':None})
    svg=HERE/(name+'.svg')
    svg.write_text(''.join(line.rstrip()+'\n' for line in svg.read_text(encoding='utf-8').splitlines()),encoding='utf-8')
    frame.to_csv(HERE/(name+'.csv'),index=False,float_format='%.12g')
    plt.close(fig)
def proof_grid():
    runs=pd.read_csv(C/'c1_benchmark.csv',low_memory=False)
    sat=pd.read_csv(C/'c3_dichotomy.csv',low_memory=False)
    sat=sat.query("track=='compiled' and task=='max' and kind in ['plain','unary']").copy()
    methods={'USN-Opt':'USN-Opt','USN-Opt-v2':'USN-Opt-v2','HiGHS-MILP':'HiGHS','CP-SAT-Conflict':'CP-SAT (conflict)','Z3-Rank':'Z3 (rank)'}
    runs=runs[runs.method.isin(methods)].copy()
    runs['ok']=runs.status.eq('OPTIMAL')
    grouped=runs.groupby(['method','u','case']).ok
    assert grouped.size().eq(3).all()
    sizes=sorted(runs.u.unique());count=grouped.all().groupby(level=[0,1]).agg(['sum','size'])
    assert sat.groupby(['method','kind','v','ratio','seed']).size().eq(1).all()
    sat['ok']=sat.status.eq('OPTIMAL')
    other=sat.groupby(['method','kind']).ok.agg(['sum','size'])
    rows=[];sheet(134)
    text(2,9,'Solver',9.5,b=True,a='left')
    text(181,9,'(a)  Structured orders (C1)',9.5,b=True)
    text(324,9,'(b)  Compiled (C3)',9.5,b=True)
    line(82,19,281,19,ink);line(287,19,369,19,ink)
    for i,(m,label) in enumerate(methods.items()):
        y=43+17*i
        text(2,y,label,8.6,ink,i==0,'left')
        for j,u in enumerate(sizes+['plain','unary']):
            if j<len(sizes):
                x=98.5+33*j;w=32;a,b=count.loc[(m,u)]
            else:
                x=307.5+41*(j-len(sizes));w=40;a,b=other.loc[(m,u)]
            if not i:text(x,27,{'plain':'3-SAT','unary':'Unary'}.get(u,str(u)),8.45,ink,True)
            pct=a/b
            fill=mpl.colors.LinearSegmentedColormap.from_list('rate',['#F4F7F8','#C9E6DF',teal])(float(pct)**2)
            rect(x-w/2,y-8,w,16,fill)
            text(x,y,str(a),9,white if pct>.88 else ink,pct==1)
            rows.append((m,u,a,b,pct))
    text(181,128,'All three proofs per input, out of '+str(count['size'].iloc[0]),8.1)
    text(327,128,'Out of '+str(other['size'].iloc[0]),8.1)
    save('fig03_coverage',pd.DataFrame(rows,columns=['method','size_or_control','covered','inputs','fraction']))
def axes(x0,x1,y0,y1,lo,hi,ticks):
    def f(v):return x0+(x1-x0)*np.log(v/lo)/np.log(hi/lo)
    for t in ticks:
        x=f(t);line(x,y0,x,y1,gray if t==1 else '#DDE5E8',.7 if t==1 else .46,'--' if t==1 else '-')
        text(x,y1+7,str(t),8.2)
    return f
def ablation():
    d=pd.read_csv(C/'c2_ablation.csv')
    d['cost']=np.where(d.status.eq('OPTIMAL'),np.minimum(d.wall_s,d.cap),d.cap)
    wide=d.groupby(['family','case','method']).cost.median().unstack()
    ratios=wide.div(wide['USN-Opt'],axis=0).drop(columns='USN-Opt')
    stats=pd.DataFrame(json.loads((C/'formal_anor_stats.json').read_text())['ablation']).set_index(['family','alternative'])
    labels={'-lazy_cache':'Full compilation','-pure_kernel':'− Graph kernel','-deg2_fold':'− Degree-two fold',
     '+unconfined_2nb':'+ Extra reductions','-gated_nt':'Ungated NT checks','-odd_cycle_bound':'− Odd-cycle bound',
     '-dep_dom_twin':'− Dominance / twins','-bidir_branch':'− Two-way branch'}
    sheet(224)
    for x,c,m,n in [(6,teal,'o','Incidence (15)'),(106,red,'s','Dense SCC (5)')]:
        dot(x,7,c,m,4,m=='o');text(x+6,7,n,8.5,c,True,'left')
    text(368,7,'Large markers show medians',8.3,gray,False,'right')
    text(2,24,'Change',9,b=True,a='left');text(154,24,'Capped time / default',9,b=True)
    text(274,24,'Median [Q1, Q3]',9,b=True);text(349,24,'Holm p',9,b=True)
    f=axes(90,220,33,211,.5,64,[.5,1,2,4,8,16,32,64])
    for j,key in enumerate(ratios.loc['connected_incidence'].median().sort_values(ascending=False).index):
        y=44+j*22
        text(2,y,labels[key],8.45,ink,False,'left')
        if j:line(1,y-11,369,y-11,'#E1E8EB')
        for family,c,m,shift in [('connected_incidence',teal,'o',-5),('dense_scc',red,'s',5)]:
            z=ratios.loc[family,key].to_numpy();a,med,b=np.quantile(z,[.25,.5,.75])
            rec=stats.loc[(family,key)]
            assert np.isclose(med,rec.median_ratio) and min(z)>=.5 and max(z)<=64
            yy=y+shift
            for k,v in enumerate(sorted(z)):dot(f(v),yy+(k%3-1)*1.7,'#539890' if m=='o' else '#C47B65',m,1.9,True,2)
            line(f(a),yy,f(b),yy,c,1.55,z=3);dot(f(med),yy,c,m,3.4,m=='o',4)
            text(273,yy,f'{med:.2f}  [{a:.2f}, {b:.2f}]',8.1,c)
            text(349,yy,'<0.001' if rec.holm_p<.001 else f'{rec.holm_p:.3f}',8.3,c,rec.holm_p<.05)
    save('fig04_ablation',ratios.reset_index())

def spatial():
    d=pd.read_csv(S/'s1_scaling.csv')
    d['cost']=np.where(d.status.eq('UNKNOWN'),d.cap_s,np.minimum(d.seconds,d.cap_s))
    d['unknown']=d.status.eq('UNKNOWN')
    ids=['regime','backend','case_id','method']
    assert d.groupby(ids).size().eq(3).all() and d.groupby(ids).q.nunique().eq(1).all()
    t=d.groupby(ids).agg({'cost':'median','unknown':'any','q':'first'}).unstack()
    t.columns=['_'.join(s) for s in t.columns];t['ratio']=t.cost_TG/t.cost_USN
    assert not t.unknown_USN.any()
    sheet(186)
    text(2,8,'Layout',9,b=True,a='left');text(99,8,'Median q',9,b=True)
    text(206,8,'Capped time, TG / USN',9,b=True);text(322,8,'Median [Q1, Q3]',9,b=True)
    f=axes(136,269,19,149,.72,160,[1,3,10,30,100])
    for i,(reg,lab) in enumerate([('R1','Shipyard'),('R2','Transfer'),('R3','Cycle')]):
        y=40+i*43
        if i:line(2,y-21,369,y-21)
        text(1,y-6,reg,9.3,b=True,a='left');text(1,y+6,lab,8.5,a='left')
        for k,(be,title) in enumerate([('CP','CP-SAT'),('HiGHS-MILP','HiGHS'),('Z3','Z3')]):
            yy=y-13+k*13
            r=t.loc[(reg,be)];v=r.ratio
            if k==0:text(99,y,f'{r.q_TG.median():g} → {r.q_USN.median():g}',9,ink,True)
            text(69,yy,title,8.25,gray,False,'right')
            for j,(_,p) in enumerate(r.sort_values('ratio').iterrows()):
                dot(f(p.ratio),yy+(-2.8 if j%2 else 2.8),red if p.unknown_TG else '#59948E','s' if p.unknown_TG else 'o',2.7,not p.unknown_TG,2)
            a,med,b=np.quantile(v,[.25,.5,.75])
            line(f(a),yy,f(b),yy,ink,1.5,z=3);dot(f(med),yy,ink,'D',3,True,4)
            text(324,yy,f'{med:.2f}  [{a:.2f}, {b:.2f}]',8.2,ink,True)
    for x,c,m,n in [(6,ink,'D','Median and IQR'),(103,'#59948E','o','All runs decided'),(212,red,'s','At least one TG timeout')]:
        dot(x,176,c,m,3.7,m!='s');text(x+7,176,n,8.35,ink,False,'left')
    save('fig07_spatial',t.reset_index())
def widths():
    d=pd.read_csv(S/'s4_capacity_sensitivity.csv')
    assert d.groupby('base_id').size().eq(6).all() and not d.duplicated(['base_id','delta_width']).any()
    keys={'AREA_DEFICIT':('A','#AC4228',white,'Area NO'),'GEOMETRIC_NO':('G','#F0C889',ink,'Geometric NO'),
          'FEASIBLE':('Y','#006E67',white,'Replayed YES'),'UNRESOLVED':('?','#E4EBEF',ink,'Undecided')}
    base=d[d.delta_width.eq(0)].sort_values(['regime','base_id']).set_index('base_id')
    sheet(267)
    text(1,9,'Layout',9.3,b=True,a='left');text(172,9,'Change in bay width',9.3,b=True)
    text(317,9,'At original width',9.3,b=True)
    line(83,18,262,18,ink);line(268,18,369,18,ink)
    for j,h in enumerate(['$q_0$','$q_{16}$','ESN']):text(284+33*j,26,h,9,ink,True)
    x=lambda i:96+25.5*(i+2)
    for i in range(-2,5):text(x(i),26,str(i) if i<=0 else f'+{i}',8.6,ink,True)
    for j,(key,row) in enumerate(base.iterrows()):
        y=42+j*14
        name=key.replace('e23_forced_co_residence','Forced').replace('e23_fragmented_locked','Split').replace('random_handoff','Handoff').replace('shipyard','Yard').replace('_scale1','').replace('_tight','').replace('_n',' ').replace('_',' / ')
        if j and base.iloc[j-1].regime!=row.regime:line(1,y-7,369,y-7,ink,.5)
        text(1,y,name,8.6,a='left')
        for r in d[d.base_id.eq(key)].itertuples():
            s,c,k,_=keys[r.zone];xx=x(r.delta_width)
            rect(xx-12.35,y-6.55,24.7,13.1,c)
            text(xx,y,s,8.7,k,True)
        for i,f in enumerate(['q_0','q_16','q_esn']):text(284+33*i,y,str(int(row[f])),8.65,ink,i==0)
    rect(x(0)-12.7,35,25.4,196,'none',ink,1.15)
    for i,(s,c,k,lab) in enumerate(keys.values()):
        a=[2,79,177,277][i];rect(a,237,12,12,c);text(a+6,243,s,8.1,k,True);text(a+16,243,lab,8.3,a='left')
    text(1,260,'Blank cells were not tested. The outline marks the original width.',8.3,gray,False,'left')
    save('fig08_widths',d[['base_id','delta_width','capacity','zone','q_0','q_16','q_esn']].sort_values(['base_id','delta_width']))

if __name__=='__main__':
    proof_grid();ablation();spatial();widths()
