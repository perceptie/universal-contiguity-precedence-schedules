"""Single-threaded OR-Tools/HiGHS feasibility model for locked occupancy.

Each owner chooses one fitting physical bay. Owners assigned to the same bay
must be separated in rank time or along one of four spatial directions. The
bounded affine comparisons give exact integer, row-specific Big-M constants.
"""
from itertools import chain, combinations, product

from ortools.linear_solver import linear_solver_pb2, pywraplp
from rank_geometry import Formula, const, offset


def solve_geometry(m, state, unstarted, selected, projection, check, stats, backend_start):
    units, edges, lo, hi, before = projection
    solver = pywraplp.Solver.CreateSolver("HIGHS")
    if not solver or not solver.SetNumThreads(1):
        raise RuntimeError("single-threaded HiGHS unavailable")
    f = Formula()
    variables = {}
    limbs = {}
    base = 1024
    wide = any(abs(v)>=2**38 for bay in m.regions for v in bay) or any(
        max(b.width,b.height)>=2**38 for b in m.blocks)
    def digits(n,count):
        return [(n//base**i)%base for i in range(count)]
    def compare_digits(left,right,flag):
        # Subtract from the least significant end. The last borrow means left > right.
        borrow = 0
        for a,b in zip(left,right):
            nxt = solver.BoolVar('')
            difference = b-a-borrow+base*nxt
            solver.Add(difference>=0)
            solver.Add(difference<=base-1)
            borrow = nxt
        solver.Add(borrow==0 if flag is None else borrow<=1-flag)
    def integer(name, low, high):
        if wide and name[0] in 'xy':
            span = high-low
            count = max(1,(span.bit_length()+9)//10)
            limbs[name] = [solver.IntVar(0,min(base-1,span//base**i),f'{name}_limb{i}') for i in range(count)]
            compare_digits(limbs[name],digits(span,count),None)
        else:
            assert max(abs(low),abs(high)) < 2**40
            variables[name] = solver.IntVar(low, high, name)
        return f.var(name, low, high)
    def value(e):
        return (0 if e[0] is None else variables[e[0]]) + e[1]
    def endpoint(e,origin,count):
        # Shift before conversion while every constant is still a Python integer.
        name,off = e
        fixed = (0 if name is None else f.bounds[name][0])+off-origin
        ds = digits(fixed,count)
        if name is None:
            return ds
        assert name in limbs
        out=[]
        carry=0
        for k,d in enumerate(ds):
            digit = solver.IntVar(0,base-1,'')
            nxt = solver.BoolVar('')
            raw = limbs[name][k] if k<len(limbs[name]) else 0
            solver.Add(raw+d+carry==digit+base*nxt)
            out.append(digit)
            carry=nxt
        solver.Add(carry==0)
        return out
    def enforce(atom, flag=None):
        left, right = atom
        if left[0] in limbs or right[0] in limbs:
            origin = min(f.bound(left,0),f.bound(right,0))
            high = max(f.bound(left,1),f.bound(right,1))-origin
            count = max(1,(high.bit_length()+9)//10)
            compare_digits(endpoint(left,origin,count),endpoint(right,origin,count),flag)
            return
        diff = value(left)-value(right)
        big_m = f.bound(left,1)-f.bound(right,0)
        assert 0 < big_m < 2**42
        solver.Add(diff <= (0 if flag is None else big_m*(1-flag)))
    def enforce_group(atoms, flag):
        for atom in atoms:
            if atom is not True:
                assert atom is not False
                enforce(atom,flag)
    ranks = {u:integer(u,lo[u],hi[u]) for u in lo}
    for a,b in sorted(edges):
        enforce_group([f.le(offset(ranks[a],1),ranks[b])],None)
    # A fixed marker also keeps empty residual models well-defined in HiGHS.
    marker = solver.IntVar(1,1,"feasibility_marker")
    solver.Add(marker == 1)
    residents = {i:(x,y) for i,x,y in state.active}
    persistent = sorted(set(residents) | (unstarted-selected))
    owners = sorted(set(persistent)|selected)
    bays = list(m.regions)
    def interiors_overlap(a,b):
        return all(max(a[d],b[d]) < min(a[d]+a[d+2],b[d]+b[d+2]) for d in (0,1))
    # The reported physical-bay model assumes distinct, disjoint interiors.
    assert all(not interiors_overlap(a,b) for a,b in combinations(bays,2))
    assign,xy,size,entry,release = {},{},{},{},{}
    for i in owners:
        check()
        size[i] = (m.blocks[i].width,m.blocks[i].height)
        fits = {k:r for k,r in enumerate(bays) if all(size[i][d]<=r[d+2] for d in (0,1))}
        if i in residents:
            fits = {k:r for k,r in fits.items() if all(r[d]<=residents[i][d]<=r[d]+r[d+2]-size[i][d] for d in (0,1))}
            xy[i] = tuple(map(const,residents[i]))
            entry[i] = ()
        else:
            xy[i] = tuple(integer(f'{axis}{i}',min((r[d] for r in fits.values()),default=0),
                                  max((r[d]+r[d+2]-size[i][d] for r in fits.values()),default=0))
                          for d,axis in enumerate('xy'))
            entry[i] = tuple(dict.fromkeys(units[t] for t in m.entries[i]))
        release[i] = units[m.carries[i]]
        assign[i] = {k:solver.BoolVar(f'bay_{i}_{k}') for k in fits}
        if not fits:
            solver.Add(marker == 0)
        else:
            solver.Add(sum(assign[i].values())==1)
        for k,r in fits.items():
            enforce_group([atom for d in (0,1) for atom in (
                f.le(const(r[d]),xy[i][d]), f.le(offset(xy[i][d],size[i][d]),const(r[d]+r[d+2])))],assign[i][k])
    def released_first(a,b):
        if not entry[b]:
            return [False]
        rel = release[a]
        if any(e==rel or before(e,rel) for e in entry[b]):
            return [False]
        return [f.le(offset(ranks[rel],1),ranks[e]) for e in entry[b] if not before(rel,e)]
    disjunctions = 0
    for i,j in chain(combinations(persistent,2),product(sorted(selected),persistent)):
        check()
        common = sorted(assign[i].keys() & assign[j].keys())
        if not common:
            continue
        choices = [released_first(i,j),released_first(j,i)]
        choices += [[f.le(offset(xy[a][d],size[a][d]),xy[b][d])] for a,b in ((i,j),(j,i)) for d in (0,1)]
        choices = [[v for v in group if v is not True] for group in choices if False not in group]
        if [] in choices:
            continue
        flags = []
        for k,group in enumerate(choices):
            flag = solver.BoolVar(f'dir_{i}_{j}_{k}')
            flags.append(flag)
            enforce_group(group,flag)
        for k in common:
            solver.Add(sum(flags) >= assign[i][k]+assign[j][k]-1)
            disjunctions += 1
    stats.update(variables=solver.NumVariables(),constraints=solver.NumConstraints(),
                 ranks=len(ranks),bay_assignment_binaries=sum(len(a) for a in assign.values()),
                 guarded_bay_pairs=disjunctions,solver="HiGHS 1.12.0",threads=1,scale="exact base-1024 coordinate limbs" if wide else "raw integer coordinates")
    request = linear_solver_pb2.MPModelRequest(solver_type=linear_solver_pb2.MPModelRequest.HIGHS_MIXED_INTEGER_PROGRAMMING,
        solver_specific_parameters="threads=1,parallel=off,random_seed=0")
    solver.ExportModelToProto(request.model)
    request.solver_time_limit_seconds = backend_start()
    response = linear_solver_pb2.MPSolutionResponse()
    solver.SolveWithProto(request,response)
    result = response.status
    stats['solver_status_code'] = result
    if result == pywraplp.Solver.INFEASIBLE:
        return 'NO',{}
    if result not in (pywraplp.Solver.OPTIMAL,pywraplp.Solver.FEASIBLE):
        return 'UNKNOWN',{}
    if len(response.variable_value) != solver.NumVariables():
        stats['reason'] = 'solver returned no complete incumbent vector'
        return 'UNKNOWN',{}
    values = {}
    for name,var in variables.items():
        raw = response.variable_value[var.index()]
        n = round(raw)
        if abs(raw-n)>1e-5 or not f.bounds[name][0]<=n<=f.bounds[name][1]:
            raise ArithmeticError(f"nonintegral HiGHS witness {name}: {raw}")
        values[name] = n
    for name,ds in limbs.items():
        values[name] = f.bounds[name][0]+sum(base**i*round(response.variable_value[v.index()]) for i,v in enumerate(ds))
        assert f.bounds[name][0]<=values[name]<=f.bounds[name][1]
    return 'YES',values
