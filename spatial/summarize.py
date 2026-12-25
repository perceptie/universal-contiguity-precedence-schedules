"""Validate the frozen matrix, raw witnesses and certificates; export publication tables."""
import hashlib
import json
from collections import Counter,defaultdict
from datetime import datetime,timezone
from statistics import median

from bootstrap import ROOT,atomic,inputs
from collect import key,flatten,csvfile,compare,read
from gate import gate
from run import all_jobs,CPUS
from independent_area import verify,check_relaxed_word
from sensitivity import variants
from usn_spatial_solver import prepare_model,audit_positive
from s2_models import tabulate


def scaled_r4(cases,rows):
    """Check scale copies exactly, and lift the timed scale-1 MILP witnesses."""
    records=[]
    factor=2**80
    for c in cases.values():
        if c['regime']!='R4' or c['metadata']['scale']!=1:
            continue
        cid=c['case_id']
        other=cases[cid.removesuffix('scale1')+'scale'+str(factor)]
        d,e=c['model'],other['model']
        assert d['tasks']==e['tasks'] and d['predecessor_masks']==e['predecessor_masks']
        assert d['initial']['done']==e['initial']['done']
        assert [[v*factor for v in r] for r in d['regions']]==e['regions']
        assert [dict(b,width=b['width']*factor,height=b['height']*factor) for b in d['blocks']]==e['blocks']
        assert [[i,x*factor,y*factor] for i,x,y in d['initial']['active']]==e['initial']['active']
        lifted=[]
        for r in rows:
            if r['case_id']!=cid or r['backend']!='HiGHS-MILP' or r['status']!='YES':
                continue
            witness=[dict(a,position=[v*factor for v in a['position']] if a['position'] is not None else None)
                     for a in r['witness']]
            assert audit_positive(prepare_model(e),witness)==r['audit_events']
            lifted.append(r['raw_file'])
        records.append(dict(unit=cid,scaled=other['case_id'],factor=factor,lifted_witness_sources=lifted))
    assert len(records)==48
    atomic(ROOT/'checks/scale_equivalence.json',records)
    return sum(len(r['lifted_witness_sources']) for r in records)


def main():
    gate()
    frozen={c['case_id']:c for c in inputs()}
    jobs=all_jobs(list(frozen.values()))
    expected={(s,c['case_id'],r,m,b,cl):cpu for cpu,c,s,r,m,b,cl in jobs}
    expected_n={'control':702,'s1':972,'s2':936,'s3':1728,'s4a':84,'s4b':48}
    assert Counter(k[0] for k in expected)==expected_n
    cases=dict(frozen)
    cases.update((v['case_id'],v) for c in frozen.values() for v in variants(c))
    area={p.stem:read(p) for p in (ROOT/'checks/dual').glob('*.json')}
    extras={p.stem:read(p) for p in (ROOT/'checks/sensitivity').glob('*.json')}
    assert set(area)==set(frozen) and set(extras)==set(cases)-set(frozen)
    rows=[];seen={};counts=defaultdict(Counter);events=0;audits=0
    decisions=defaultdict(set);positive=set();certified=set()
    certificates={};prepared={};by_suite=defaultdict(list);s2_missing=0
    def verify_screen(c,screen,cert=None,source=None):
        cid,sha,d=c['case_id'],c['model_sha256'],c['model']
        if screen['status']=='RELAXED_FIT':
            check_relaxed_word(d,screen)
        if screen['status']!='NO':
            return
        ck=cid,tuple(screen['owners'])
        if ck not in certificates:
            report=verify(d,screen)
            if cert is not None:
                assert cert==report
            certificates[ck]=dict(case_id=cid,model_sha256=sha,regime=c['regime'],n=c['n'],
                                  standalone=False,integrated_rows=[],**report)
        entry=certificates[ck]
        assert entry['minimum_peak_area']==screen['minimum_peak_area'] and entry['capacity']==screen['capacity']
        if source:
            entry['integrated_rows'].append(source)
        else:
            entry['standalone']=True
        decisions[sha].add('NO')
        certified.add(sha)
    for cid,ck in {**area,**extras}.items():
        c=cases[cid]
        assert c['model_sha256']==ck['model_sha256']
        verify_screen(c,ck['standalone'],ck['independent_certificate'])
        if cid in frozen:
            decisions[c['model_sha256']].update(c['known'])
            if c.get('reference_witness') is not None:
                assert ck['historical_witness_events']==audit_positive(prepare_model(c['model']),c['reference_witness'])
                positive.add(c['model_sha256'])
    replay_src='frozen/reference/experiments/e13_completion_exact/audit_witnesses.py'
    replay_hash=hashlib.sha256((ROOT/replay_src).read_bytes()).hexdigest()
    assert replay_hash==read(ROOT/'frozen/sources.json')[replay_src][1]
    for p in sorted((ROOT/'rows').glob('*/*.json')):
        r=read(p); k=key(r); cid=r['case_id']; c=cases[cid]; s=r['suite'];sha=c['model_sha256']
        assert k not in seen and expected[k]==r['cpu'] and sha==r['model_sha256']
        assert r['cap_s']==(180 if s=='s4b' else 30) and 0<=r['seconds']<=r['cap_s']+.001
        status=r['status']; assert status in ('YES','NO','UNKNOWN')
        seen[k]=r; r['raw_file']=str(p.relative_to(ROOT))
        r['written_ns']=p.stat().st_mtime_ns
        r['row_written_utc']=datetime.fromtimestamp(r['written_ns']/1e9,timezone.utc).isoformat()
        if status!='UNKNOWN':
            decisions[sha].add(status)
        if status=='YES':
            if cid not in prepared:
                prepared[cid]=prepare_model(c['model'])
            assert r['audited'] and audit_positive(prepared[cid],r['witness'])==r['audit_events']==len(r['witness'])
            positive.add(sha); events+=r['audit_events']; audits+=1
        if s=='control':
            assert status==c['expected']
        if s=='s2':
            if 'selected' in r:
                assert r['selected']==area[cid]['interface']['selected']
            else:
                s2_missing+=1
        if 'dual' in r:
            if r['dual']['status']=='NO':
                assert status=='NO' and r['dual']['seconds']<=1.5
            verify_screen(c,r['dual'],source=r['raw_file'])
        counts[s][status]+=1;rows.append(r);by_suite[s].append(r)
    assert set(seen)==set(expected)
    conflicts={sha:sorted(ds) for sha,ds in decisions.items() if len(ds)>1}
    assert not conflicts and not positive&certified
    # Audit wall-clock order of each suite/input/repeat block on its actual lane.
    for cpu in CPUS:
        actual=[key(r) for r in sorted((r for r in rows if r['cpu']==cpu),key=lambda r:r['written_ns'])]
        planned=[(s,c['case_id'],r,m,b,cl) for lane,c,s,r,m,b,cl in jobs if lane==cpu]
        assert actual==[k for k in planned if k[0]=='control']+[k for k in planned if k[0]!='control']
    for s,name in [('control','s1_controls'),('s1','s1_scaling'),('s2','s2_contact_projection'),
                   ('s3','s3_primal_dual_r4_r5'),('s4b','s4_n80_extended')]:
        csvfile(name+'.csv',[dict(flatten(r),cap_s=r['cap_s']) for r in by_suite[s]])
    fields=[(k,lambda r,k=k:r.get('timing',{}).get(k)) for k in ('shared_encoding','backend_encoding','solve_and_read_model')]
    fields += [(k,lambda r,k=k:r.get('model',{}).get(k)) for k in ('variables','macro_coordinate_variables')]
    pairs=compare(by_suite['s2'],'explicit','contact',fields)
    assert len(pairs)==284
    csvfile('s2_paired.csv',pairs);tabulate()
    sp=[read(p) for p in sorted((ROOT/'checks/spectrum').glob('*.json'))]
    assert len(sp)==112 and all(r['esn']['status']=='OPTIMAL' for r in sp)
    atomic(ROOT/'spectrum_r4_r5.json',sp)
    csvfile('spectrum_r4_r5.csv',[dict(case_id=r['case_id'],regime=r['regime'],n=r['n'],model_sha256=r['model_sha256'],
        **{'q_'+k:v['q'] for k,v in r['budgets'].items()},q_esn=r['esn']['q'],whole_rank=r['whole_rank'],
        subblock_rank=r['subblock_rank'],singleton_bad_adjacent_pairs=r['adjacent_disjoint_failed_pairs'],
        mutual_pairs=len(r['mutual'])) for r in sp])
    atomic(ROOT/'dual_area_cores.json',dict(by_case=[v for v in certificates.values() if v['case_id'] in frozen],
            standalone=[{k:v for k,v in e.items() if k!='independent_certificate'} for e in area.values()],
            sensitivity_certificates=[v for v in certificates.values() if v['case_id'] in extras]))
    s4a=[]
    for r in by_suite['s4a']:
        cid=r['case_id'];ex=extras[cid];c=cases[cid];d=ex['standalone'];spc=ex['spectrum']
        assert ex['cpu']==r['cpu']
        zone=('AREA_DEFICIT' if d['status']=='NO' else 'FEASIBLE' if r['status']=='YES' else
              'GEOMETRIC_NO' if r['status']=='NO' and d['status']=='RELAXED_FIT' else 'UNRESOLVED')
        s4a.append(dict(flatten(r),base_id=c['base_id'],bay_index=c['bay_index'],
            moved_edge=c['moved_edge'],delta_width=c['delta_width'],area_delta=c['area_delta'],capacity=ex['capacity'],
            regions=json.dumps(c['model']['regions']),area_status=d['status'],area_seconds=d['seconds'],
            area_peak=d.get('minimum_peak_area',d.get('attained_peak')),zone=zone,U_after_closure=ex['U'],
            **{'q_'+b:rr['q'] for b,rr in spc['budgets'].items()},q_esn=spc['esn']['q'],
            cap_s=r['cap_s']))
    s4a.sort(key=lambda r:(r['base_id'],r['delta_width']))
    transitions=[]
    transfer_audit=[]
    fresh=defaultdict(dict)
    for r in rows:
        if r['status']!='UNKNOWN':
            fresh[r['model_sha256']].setdefault(r['status'],r)
    for cid in sorted(set(r['base_id'] for r in s4a)):
        v=[r for r in s4a if r['base_id']==cid]
        # Source decisions come only from the new campaign, including same-hash baseline calls.
        for r in v:
            d=r['delta_width']
            basis=None
            for rr in v:
                outcomes=fresh[rr['model_sha256']]
                if 'YES' in outcomes and rr['delta_width']<=d:
                    basis=('YES',rr,outcomes['YES']['raw_file'])
                    break
                if ('NO' in outcomes or rr['area_status']=='NO') and rr['delta_width']>=d:
                    source=outcomes['NO']['raw_file'] if 'NO' in outcomes else 'checks/sensitivity/'+rr['case_id']+'.json'
                    basis=('NO',rr,source)
                    break
            r['confirmed_decision']='UNKNOWN'
            r['decision_evidence']=''
            if basis:
                st,rr,source=basis
                r['confirmed_decision']=st
                r['decision_evidence']=source
                if st=='YES':
                    w=read(ROOT/source)['witness']
                    assert audit_positive(prepare_model(cases[r['case_id']]['model']),w)==len(w)
                transfer_audit.append(dict(case_id=r['case_id'],status=st,source=source,
                     source_delta_width=rr['delta_width'],target_delta_width=d,replayed=(st=='YES')))
            r['confirmed_zone']=('AREA_DEFICIT' if r['area_status']=='NO' else 'FEASIBLE' if r['confirmed_decision']=='YES'
                  else 'GEOMETRIC_NO' if r['confirmed_decision']=='NO' and r['area_status']=='RELAXED_FIT' else 'UNRESOLVED')
        fit=[r for r in v if r['confirmed_decision']=='YES']
        no=[r for r in v if r['confirmed_decision']=='NO']
        first=min(fit,key=lambda r:r['capacity']) if fit else None
        last=max(no,key=lambda r:r['capacity']) if no else None
        if first and last:
            assert last['capacity']<first['capacity']
        exact=bool(first and last and last['delta_width']+1==first['delta_width'])
        transitions.append(dict(base_id=cid,first_yes=first and first['capacity'],largest_no=last and last['capacity'],
            threshold_exact=exact,threshold_delta_area=(first['area_delta'] if exact else None),
            additional_area_from_baseline=(0 if first and first['area_delta']<=0 else first['area_delta'] if exact else None),
            max_tested=v[-1]['capacity'],min_tested=v[0]['capacity']))
    atomic(ROOT/'checks/sensitivity_implications.json',transfer_audit)
    csvfile('s4_capacity_sensitivity.csv',s4a)
    scaled=scaled_r4(frozen,rows)
    coverage_table=[]
    for suite in ('s1','s3','s4b'):
        for be,m in sorted({(r['backend'],r['method']) for r in by_suite[suite]}):
            selected=[r for r in by_suite[suite] if (r['backend'],r['method'])==(be,m)]
            gs=defaultdict(list)
            for r in selected:gs[r['case_id']].append(r)
            coverage_table.append(dict(suite=suite,backend=be,method=m,calls=len(selected),inputs=len(gs),
                all_decided=sum(all(r['status']!='UNKNOWN' for r in v) for v in gs.values()),
                counts=Counter(r['status'] for r in selected),
                median_capped_seconds=median(median(r['seconds'] if r['status']!='UNKNOWN' else r['cap_s'] for r in v) for v in gs.values())))
    loads=[v for p in (ROOT/'logs').glob('matrix-*-*.json') for v in [read(p)] if 'loadavg' in v]
    assert len(loads)==48 and all(l['affinity']==[l['cpu']] and l['cpu'] in CPUS for l in loads)
    assert all(e['env'][k]=='1' for e in loads for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'))
    samples=[read(p) for p in sorted((ROOT/'logs').glob('resource-*.json'))]
    assert samples
    active_counts=[]
    for snapshot in samples:
        assert all(b['physical_package_id']=='1' for b in snapshot['topology'].values())
        for proc in snapshot['processes']:
            cpu=int(proc['allowed']);assert cpu in CPUS
            assert all(t['affinity']==[cpu] for t in proc['threads'].values())
            active_counts.append(sum((t['delta_ticks'] or 0)>0 for t in proc['threads'].values()))
    atomic(ROOT/'audit_summary.json',dict(resource_samples=len(samples),sampled_processes=len(active_counts),
         max_sampled_threads_gaining_ticks_per_process=max(active_counts),matrix_runs=len(rows),counts=counts,coverage=coverage_table,
         frozen_inputs=len(frozen),s4_variant_scenarios=len(extras),audited_yes=audits,replayed_actions=events,replay_violations=0,
         decision_conflicts=conflicts,false_area_nos=0,frozen_known_yes_hashes=len({c['model_sha256'] for c in frozen.values()}&positive),
         area_standalone=Counter(ck['standalone']['status'] for ck in area.values()),separate_s4_area=Counter(e['standalone']['status'] for e in extras.values()),
         frozen_area_cores=sum(v['case_id'] in frozen for v in certificates.values()),s4_area_cores=sum(v['case_id'] in extras for v in certificates.values()),
         s4_zones=Counter(r['zone'] for r in s4a),s4_confirmed_zones=Counter(r['confirmed_zone'] for r in s4a),s4_thresholds=transitions,scaled_r4_lifted_yes=scaled,
         paired_lane_order_checked=True,s2_without_timed_selection_snapshot=s2_missing,
         replay_module_sha256=replay_hash,load1_observed_min=min(v['loadavg'][0] for v in loads),
         load1_observed_max=max(v['loadavg'][0] for v in loads),control_gate=read(ROOT/'logs/control_gate.json')))
if __name__=='__main__':
    main()
