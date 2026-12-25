"""Render the measured capacity regimes and baseline commitment spectrum."""
import csv
from pathlib import Path
from collections import defaultdict
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle,Patch

root=Path(__file__).resolve().parent
with (root/'s4_capacity_sensitivity.csv').open() as f:
    groups=defaultdict(list)
    for row in csv.DictReader(f):
        groups[row['base_id']].append(row)
def title(case):
    return (case.replace('shipyard_n','Shipyard ').replace('_tight','')
        .replace('e23_forced_co_residence_n','Forced ').replace('e23_fragmented_locked_n','Fragmented ')
        .replace('_scale1','').replace('random_handoff_n','Handoff ').replace('_',' / '))
def order(case):
    r=groups[case][0]
    return r['regime'],int(r['n']),case

cases=sorted(groups,key=order)
palette={'AREA_DEFICIT':('#aa493e','Area deficit','A'),'GEOMETRIC_NO':('#e4b965','Geometric NO','G'),
         'FEASIBLE':('#387e81','Feasible','F'),'UNRESOLVED':('#e4e5e6','Unresolved','?')}
fig,(ax,qax)=plt.subplots(1,2,figsize=(12,7.1),gridspec_kw={'width_ratios':[1.11,1]})
fig.subplots_adjust(left=.18,right=.98,bottom=.16,top=.86,wspace=.13)
ax.set_title('A    Operational regime and bay capacity',loc='left',fontweight='bold',fontsize=12,pad=12)
qax.set_title('B    Persistent owners at baseline width',loc='left',fontweight='bold',fontsize=12,pad=12)
budgets=['0','1','2','4','8','16','esn']
qmax=max(int(r['q_'+b]) for v in groups.values() for r in v for b in budgets if int(r['delta_width'])==0)
for y,case in enumerate(cases):
    for r in groups[case]:
        x=int(r['delta_width'])+2
        color,label,letter=palette[r['zone']]
        ax.add_patch(Rectangle((x-.5,y-.5),1,1,facecolor=color,edgecolor='white',lw=1))
        ink='white' if r['zone'] in ('AREA_DEFICIT','FEASIBLE') else '#292b2c'
        ax.text(x,y,letter+' '+r['capacity'],ha='center',va='center',color=ink,fontsize=8.3)
        if int(r['delta_width'])!=0:continue
        for j,b in enumerate(budgets):
            val=int(r['q_'+b])
            level=val/max(1,qmax)
            qax.add_patch(Rectangle((j-.5,y-.5),1,1,facecolor=plt.cm.Blues(.06+.78*level),edgecolor='white',lw=1))
            qax.text(j,y,str(val),ha='center',va='center',fontsize=8.4,color='white' if level>.68 else '#1e2830')
for axis in (ax,qax):
    axis.set_xlim(-.5,6.5)
    axis.set_ylim(len(cases)-.5,-.5)
    axis.tick_params(length=0,pad=5)
    axis.set_facecolor('#f5f4f0')
    axis.spines[:].set_visible(False)
ax.set_yticks(range(len(cases)),[title(c) for c in cases],fontsize=9)
qax.set_yticks([])
ax.set_xticks(range(7),['−2','−1','0','+1','+2','+3','+4'])
qax.set_xticks(range(7),[b.upper() for b in budgets])
ax.set_xlabel('Change in width of the selected bay (integer units)',labelpad=8)
qax.set_xlabel('Commitment budget',labelpad=8)
fig.suptitle('Bay expansion and commitment sensitivity',x=.18,y=.98,ha='left',fontsize=18,fontweight='bold')
fig.legend(handles=[Patch(facecolor=c,label=letter+'  '+label) for c,label,letter in palette.values()],
           loc='lower left',bbox_to_anchor=(.175,.002),ncol=4,frameon=False,fontsize=9)
fig.savefig(root/'s4_capacity_map.png',dpi=180,facecolor='white')
plt.close(fig)
