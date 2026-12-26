"""Uniform interval assembly and rational operator bound for Family B cells."""
from fractions import Fraction
from math import isqrt

import mpmath as mp
import numpy as np
from scipy.sparse import csc_matrix
from scipy.sparse.linalg import splu

from family_b import C, H, L


def _q(x):
    return x if isinstance(x, Fraction) else Fraction(str(x))


def _ivq(iv, x):
    """Convert a rational to an outward-rounded interval singleton."""
    x = _q(x)
    return iv.mpf(x.numerator) / x.denominator


def _iv_interval(iv, lower, upper):
    """Build an outward-rounded interval from rational endpoints.

    Do not pass interval singletons to iv.mpf([lower, upper]): that
    constructor expects scalar endpoints and may attempt to reconvert
    the interval objects (or their Fraction inputs). Interval arithmetic
    constructs the hull without a lossy float conversion.
    """
    lower, upper = _q(lower), _q(upper)
    if lower > upper:
        raise ValueError("interval lower endpoint exceeds upper endpoint")
    return _ivq(iv, lower) + iv.mpf([0, 1]) * _ivq(iv, upper - lower)


def _mpf_fraction(t):
    sign, man, exp, _ = t
    v = Fraction(man) * Fraction(2) ** exp
    return -v if sign else v


def _bounds(x):
    lo, hi = x._mpi_
    return _mpf_fraction(lo), _mpf_fraction(hi)


def _ceil_sqrt(x, scale=10**18):
    x = _q(x)
    if x < 0:
        raise ValueError("negative square-root argument")
    if not x:
        return Fraction(0)
    n, d = x.numerator * scale * scale, x.denominator
    k = isqrt(n // d)
    if k*k*d < n:
        k += 1
    return Fraction(k, scale)


def _assemble(model, z0, z1, iv):
    nx, ny = model.NX, C.NY
    free = list(range(2*(ny+1), model.NDOF))
    findex = {d:i for i,d in enumerate(free)}
    b0, b1 = _ivq(iv, model.b[0]), _ivq(iv, model.b[1])
    mu0, mu1 = b0*z0, b1*z1
    coords = []
    for i in range(nx+1):
        t = Fraction(i,nx)
        st = iv.sin(iv.pi*_ivq(iv,t))
        for j in range(ny+1):
            e = Fraction(j,ny)-Fraction(1,2)
            if model.family_name != "camber+thick":
                raise ValueError("only camber+thick is supported")
            t_iv = _ivq(iv, t)
            y = _ivq(iv,e*Fraction(str(H)))*(1+mu1*(1-2*t_iv))+mu0*st
            coords.append((_ivq(iv,Fraction(str(L))*t),y))

    g = 1/iv.sqrt(3)
    zero = iv.mpf(0)
    D = ((_ivq(iv,Fraction(100,91)),_ivq(iv,Fraction(30,91)),zero),
         (_ivq(iv,Fraction(30,91)),_ivq(iv,Fraction(100,91)),zero),
         (zero,zero,_ivq(iv,Fraction(35,91))))
    K, jac_lowers = {}, []
    for i in range(nx):
        for j in range(ny):
            nodes=(i*(ny+1)+j,(i+1)*(ny+1)+j,
                   (i+1)*(ny+1)+j+1,i*(ny+1)+j+1)
            dofs=[d for node in nodes for d in (2*node,2*node+1)]
            X=iv.matrix([[coords[k][0],coords[k][1]] for k in nodes])
            for xi in (-g,g):
                for et in (-g,g):
                    dN=iv.matrix([
                      [-(1-et)/4,(1-et)/4,(1+et)/4,-(1+et)/4],
                      [-(1-xi)/4,-(1+xi)/4,(1+xi)/4,(1-xi)/4]])
                    J=dN*X
                    det=J[0,0]*J[1,1]-J[0,1]*J[1,0]
                    dlo,_=_bounds(det)
                    jac_lowers.append(dlo)
                    if dlo<=0:
                        raise ArithmeticError("Jacobian interval is not strictly positive")
                    Ji=iv.matrix([[J[1,1]/det,-J[0,1]/det],
                                  [-J[1,0]/det,J[0,0]/det]])
                    G=Ji*dN
                    B=iv.matrix(3,8)
                    for a in range(4):
                        B[0,2*a]=G[0,a]; B[1,2*a+1]=G[1,a]
                        B[2,2*a]=G[1,a]; B[2,2*a+1]=G[0,a]
                    DB=iv.matrix(3,8)
                    for a in range(3):
                        for c in range(8):
                            DB[a,c]=sum((D[a][k]*B[k,c] for k in range(3)),zero)
                    for a in range(8):
                        ia=findex.get(dofs[a])
                        if ia is None: continue
                        for c in range(a,8):
                            ic=findex.get(dofs[c])
                            if ic is None: continue
                            val=sum((B[k,a]*DB[k,c] for k in range(3)),zero)*det
                            key=(min(ia,ic),max(ia,ic))
                            K[key]=K.get(key,zero)+val
    return K,tuple(jac_lowers),len(free)


def _symmetric_bounds(K):
    out={}
    for (i,j),v in K.items():
        out[(i,j)]=_bounds(v)
        if i!=j: out[(j,i)]=_bounds(v)
    return out


def certify_family_b_cell(model, cell_box, dps=60, inverse_digits=14,
                          include_proof_matrices=True, displacement_index=None,
                          max_free_dofs=2000, proof_dir=None, proof_name="cell"):
    """Enclose DeltaK uniformly and certify eta by an interval inverse residual.

    B is a rationalized numerical inverse proposal. Exact rational interval
    row/column sums prove ||I-BK0||2 < 1 and bound ||K0^-1||2. If proof_dir
    is set, compressed proof inputs are written to a separate artifact.
    """
    if model.family_name!="camber+thick":
        raise ValueError("only camber+thick is supported")
    if type(dps) is not int or not 30<=dps<=200:
        raise ValueError("dps must be in [30,200]")
    if type(inverse_digits) is not int or not 8<=inverse_digits<=17:
        raise ValueError("inverse_digits must be in [8,17]")
    if type(max_free_dofs) is not int or max_free_dofs < 1:
        raise ValueError("max_free_dofs must be a positive integer")
    if proof_dir is not None and (not isinstance(proof_name,str) or
        not proof_name or any(ch not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_.-" for ch in proof_name)):
        raise ValueError("proof_name must be a nonempty filename-safe token")
    box=tuple((_q(a),_q(b)) for a,b in cell_box)
    if len(box)!=2 or any(a>=b for a,b in box) or any(a< -1 or b>1 for a,b in box):
        raise ValueError("cell_box must be a positive-width sub-box of [-1,1]^2")

    iv=mp.iv
    old=iv.dps
    iv.dps=dps
    try:
        (a0,b0),(a1,b1)=box
        z0=_iv_interval(iv,a0,b0)
        z1=_iv_interval(iv,a1,b1)
        Kb,jacbox,n=_assemble(model,z0,z1,iv)
        c0,c1=[(a+b)/2 for a,b in box]
        Kr,jacref,_=_assemble(model,_ivq(iv,c0),_ivq(iv,c1),iv)
        jaclo,jacreflo=min(jacbox),min(jacref)
        Kbox,Kref=_symmetric_bounds(Kb),_symmetric_bounds(Kr)
        delta={}
        for key in set(Kbox)|set(Kref):
            l,h=Kbox.get(key,(Fraction(0),Fraction(0)))
            r,s=Kref.get(key,(Fraction(0),Fraction(0)))
            delta[key]=(l-s,h-r)

        if n > max_free_dofs:
            return {
              "status":"ABSTAIN_INVERSE_CERTIFICATION_SIZE_LIMIT",
              "cell_box":[[str(a),str(b)] for a,b in box],
              "jacobian_lower":str(jaclo),
              "reference_jacobian_lower":str(jacreflo),
          "reference_jacobian_lower_by_quadrature":[str(x) for x in jacref],
              "jacobian_lower_by_quadrature":[str(x) for x in jacbox],
              "free_dofs":n,
              "max_free_dofs":max_free_dofs,
              "reason":"dense rational inverse witness exceeds the registered size cap",
            }

        rr,cc,vv=[],[],[]
        for (i,j),(l,h) in Kref.items():
            v=float((l+h)/2)
            if v:
                rr.append(i);cc.append(j);vv.append(v)
        Kmid=csc_matrix((vv,(rr,cc)),shape=(n,n))
        Bf=splu(Kmid).solve(np.eye(n))
        Bf=0.5*(Bf+Bf.T)
        B=[[Fraction(format(float(Bf[i,j]),f".{inverse_digits}g")) for j in range(n)]
           for i in range(n)]
        brow=[sum(abs(x) for x in row) for row in B]
        bcol=[sum(abs(B[i][j]) for i in range(n)) for j in range(n)]
        bnorm=_ceil_sqrt(max(brow)*max(bcol))

        columns=[[] for _ in range(n)]
        for (k,j),(l,h) in Kref.items():
            columns[j].append((k,l,h))
        rrow=[Fraction(0) for _ in range(n)]
        rcol=[Fraction(0) for _ in range(n)]
        for i in range(n):
            for j in range(n):
                l=h=Fraction(int(i==j))
                for k,kl,kh in columns[j]:
                    x=B[i][k]
                    if x>=0: l-=x*kh; h-=x*kl
                    else: l-=x*kl; h-=x*kh
                m=max(abs(l),abs(h))
                rrow[i]+=m
                rcol[j]+=m

        drow=[Fraction(0) for _ in range(n)]
        dcol=[Fraction(0) for _ in range(n)]
        for (i,j),(l,h) in delta.items():
            m=max(abs(l),abs(h))
            drow[i]+=m
            dcol[j]+=m
        rnorm=_ceil_sqrt(max(rrow)*max(rcol))
        dnorm=_ceil_sqrt(max(drow)*max(dcol))
        base={
          "cell_box":[[str(a),str(b)] for a,b in box],
          "jacobian_lower":str(jaclo),
          "reference_jacobian_lower":str(jacreflo),
          "reference_jacobian_lower_by_quadrature":[str(x) for x in jacref],
          "jacobian_quadrature_checks":4*model.NX*C.NY,
          "jacobian_lower_by_quadrature":[str(x) for x in jacbox],
          "free_dofs":n,
          "inverse_candidate_operator_norm_upper":str(bnorm),
          "inverse_residual_operator_norm_upper":str(rnorm),
          "delta_stiffness_operator_norm_upper":str(dnorm),
          "uniformity_source":"outward interval Q4 element assembly over full parameter cell",
          "reference_spd_argument":"positive-definite material Gram form; positive Gauss Jacobians; full-integration Q4 element kernel consists only of rigid modes; connected mesh and full left clamp eliminate rigid modes",
          "load_contract":"fixed nonzero unit downward point load at the middle node of the right edge; self-weight and geometry-dependent surface pressure are excluded",
          "operator_inequality":"||K0^-1/2 DeltaK K0^-1/2||2 <= ||K0^-1||2 ||DeltaK||2",
        }
        if rnorm>=1:
            return base|{"status":"ABSTAIN_REFERENCE_INVERSE_RESIDUAL"}
        invnorm=bnorm/(1-rnorm)
        eta=invnorm*dnorm
        result=base|{
          "status":"ABSTAIN_ETA_NOT_BELOW_ONE" if eta>=1 else "CERTIFIED",
          "eta":str(eta),
          "eta_method":"sqrt(||B||1||B||inf)/(1-sqrt(||I-BK0||1||I-BK0||inf)) * sqrt(||DeltaK||1||DeltaK||inf)",
          "inverse_residual_operator_norm_upper":str(rnorm),
          "delta_operator_norm_upper":str(dnorm),
          "inverse_candidate_operator_norm_upper":str(bnorm),
        }
        if eta < 1:
            load_index = 2*(model.NX*(C.NY+1)+C.NY//2)+1-2*(C.NY+1)
            if displacement_index is None:
                displacement_index = load_index
            if type(displacement_index) is not int or not 0 <= displacement_index < n:
                raise ValueError("displacement_index must identify a free degree of freedom")
            v = [-B[i][load_index] for i in range(n)]
            rows = [[] for _ in range(n)]
            for (i,j),(lo,hi) in Kref.items():
                rows[i].append((j,lo,hi))
            residual_intervals = []
            residual_sq = Fraction(0)
            for i in range(n):
                lo = hi = Fraction(int(i == load_index))
                for j,klo,khi in rows[i]:
                    factor = v[j]
                    if factor >= 0:
                        lo -= factor*khi; hi -= factor*klo
                    else:
                        lo -= factor*klo; hi -= factor*khi
                residual_intervals.append((lo,hi))
                residual_sq += max(abs(lo),abs(hi))**2
            residual_norm = _ceil_sqrt(residual_sq)
            energy_lo = energy_hi = Fraction(0)
            for (i,j),(klo,khi) in Kref.items():
                factor = v[i]*v[j]
                if factor >= 0:
                    energy_lo += factor*klo; energy_hi += factor*khi
                else:
                    energy_lo += factor*khi; energy_hi += factor*klo
            fTv = -v[load_index]
            # For r=f-K_ref*v, the exact identity is
            # C_ref = f^T v + v^T r + r^T K_ref^{-1} r
            #       = 2 f^T v - v^T K_ref v + r^T K_ref^{-1} r.
            # The first two terms are enclosed by energy_lo/hi; the
            # final nonnegative term is bounded using
            # ||K_ref^{-1}||_2 <= invnorm and ||r||_2^2 <= residual_sq.
            # All quantities in this enclosure are rational outward bounds.
            reference_lower = 2*fTv-energy_hi
            reference_upper = 2*fTv-energy_lo+invnorm*residual_sq
            if reference_lower <= 0 or reference_upper <= 0:
                result["status"] = "ABSTAIN_REFERENCE_COMPLIANCE_INTERVAL"
            else:
                compliance_lower = reference_lower/(1+eta)
                compliance_upper = reference_upper/(1-eta)
                q0 = v[displacement_index]
                reference_displacement_radius = invnorm*residual_norm
                perturbation_radius = eta/(1-eta)*_ceil_sqrt(invnorm*reference_upper)
                displacement_radius = reference_displacement_radius+perturbation_radius
                result.update({
                  "reference_compliance_interval":[str(reference_lower),str(reference_upper)],
                  "compliance_interval":[str(compliance_lower),str(compliance_upper)],
                  "reference_displacement_center":str(q0),
                  "reference_displacement_radius":str(reference_displacement_radius),
                  "displacement_interval":[str(q0-displacement_radius),str(q0+displacement_radius)],
                  "displacement_index":displacement_index,
                  "displacement_point":"unit vertical displacement at the loaded right-edge node" if displacement_index==load_index else "declared free-DOF index",
                })
                result["_proof_vector"] = [str(x) for x in v]
                result["_proof_residual_norm"] = str(residual_norm)
                result["_proof_reference_energy_interval"] = [str(energy_lo),str(energy_hi)]
        if proof_dir is not None:
            import gzip, hashlib, json
            from pathlib import Path
            proof_payload={
              "inverse_candidate_rational":[[str(x) for x in row] for row in B],
              "reference_matrix_interval":[[i,j,str(l),str(h)] for (i,j),(l,h) in sorted(Kref.items())],
              "delta_matrix_interval":[[i,j,str(l),str(h)] for (i,j),(l,h) in sorted(delta.items())],
              "jacobian_lower_by_quadrature":[str(x) for x in jacbox],
              "reference_jacobian_lower_by_quadrature":[str(x) for x in jacref],
              "reference_trial_vector":[str(x) for x in v] if eta<1 and "v" in locals() else None,
              "reference_residual_norm":str(residual_norm) if eta<1 and "residual_norm" in locals() else None,
              "reference_energy_interval":[str(energy_lo),str(energy_hi)] if eta<1 and "energy_lo" in locals() else None,
              "inverse_residual_operator_norm_upper":str(rnorm),
              "delta_operator_norm_upper":str(dnorm),
            }
            outdir=Path(proof_dir)
            outdir.mkdir(parents=True,exist_ok=True)
            artifact=outdir/(proof_name+".proof.json.gz")
            with gzip.open(artifact,"wt",encoding="utf-8") as stream:
                json.dump(proof_payload,stream,separators=(",",":"),sort_keys=True)
            digest=hashlib.sha256(artifact.read_bytes()).hexdigest()
            result["proof_artifact"]={"path":str(artifact),"sha256":digest,"bytes":artifact.stat().st_size}
        if include_proof_matrices:
            result["proof"]={
              "inverse_candidate_rational":[[str(x) for x in row] for row in B],
              "reference_matrix_interval":[[i,j,str(l),str(h)] for (i,j),(l,h) in sorted(Kref.items())],
              "delta_matrix_interval":[[i,j,str(l),str(h)] for (i,j),(l,h) in sorted(delta.items())],
              "reference_trial_vector":result.pop("_proof_vector",None),
              "reference_residual_norm":result.pop("_proof_residual_norm",None),
              "inverse_residual_operator_norm_upper":str(rnorm),
              "delta_operator_norm_upper":str(dnorm),
              "reference_energy_interval":result.pop("_proof_reference_energy_interval",None),
            }
        else:
            result.pop("_proof_vector",None)
            result.pop("_proof_residual_norm",None)
            result.pop("_proof_reference_energy_interval",None)
        return result
    finally:
        iv.dps=old


def decide_cell_query(certificate, z, compliance_limit, displacement_limit):
    """Apply fail-closed three-state checks to a certified cell interval."""
    point=tuple(_q(x) for x in z)
    box=tuple((_q(a),_q(b)) for a,b in certificate["cell_box"])
    if len(point)!=2 or any(not lo<=x<=hi for x,(lo,hi) in zip(point,box)):
        return {"state":"REFUSED","reason":"OUT_OF_REGISTERED_CELL"}
    if certificate.get("status")!="CERTIFIED":
        return {"state":"ABSTAIN","reason":certificate.get("status","MISSING_CERTIFICATE")}
    cmax,dmax=_q(compliance_limit),_q(displacement_limit)
    if cmax<0 or dmax<0:
        raise ValueError("engineering limits must be nonnegative")
    clo,chi=map(_q,certificate["compliance_interval"])
    dlo,dhi=map(_q,certificate["displacement_interval"])
    if chi<=cmax:
        cs="CERTIFIED_PASS"
    elif clo>cmax:
        cs="CERTIFIED_FAIL"
    else:
        cs="UNDECIDED"
    if max(abs(dlo),abs(dhi))<=dmax:
        ds="CERTIFIED_PASS"
    elif dlo>dmax or dhi< -dmax:
        ds="CERTIFIED_FAIL"
    else:
        ds="UNDECIDED"
    if "CERTIFIED_FAIL" in (cs,ds):
        state="CERTIFIED_FAIL"
    elif cs==ds=="CERTIFIED_PASS":
        state="CERTIFIED_PASS"
    else:
        state="UNDECIDED"
    return {"state":state,"compliance_state":cs,"displacement_state":ds}
