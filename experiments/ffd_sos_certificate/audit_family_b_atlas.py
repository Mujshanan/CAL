"""Family B atlas audit for the audited camber+thickness box.

Run from the repository root:
  python experiments/ffd_sos_certificate/audit_family_b_atlas.py \
      --meshes 40x2 80x2 160x2 --box 1.5 0.3 \
      --sample-n 9 --json experiments/ffd_sos_certificate/results/family_b_atlas.json

Outputs are diagnostics, not a proof of a continuous-domain or h-uniform bound.
The geometry coefficient gate uses a floating-point discrete Korn estimate.
The sampled stiffness extrema and rotation-alignment ratio are also numerical.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
from pathlib import Path

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import eigsh

from family_b import C, D, H, L, PropF


def _json_safe(value):
    """Convert NumPy values and non-finite floats to strict-JSON values."""
    if isinstance(value, (bool, np.bool_)):
        return bool(value)
    if isinstance(value, np.ndarray):
        return _json_safe(value.tolist())
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(v) for v in value]
    if isinstance(value, (float, np.floating)):
        return float(value) if np.isfinite(value) else None
    if isinstance(value, (int, np.integer)):
        return int(value)
    return value


def _strict_json_dumps(value, **kwargs):
    return json.dumps(_json_safe(value), allow_nan=False, **kwargs)


def _mesh(value):
    try:
        nx, ny = (int(v) for v in value.lower().split("x"))
    except Exception as exc:
        raise argparse.ArgumentTypeError("mesh must be NXxNY") from exc
    if nx < 1 or ny < 1:
        raise argparse.ArgumentTypeError("mesh dimensions must be positive")
    return nx, ny


def _dofs(model, i, j):
    nodes = (model.nid(i, j), model.nid(i + 1, j),
             model.nid(i + 1, j + 1), model.nid(i, j + 1))
    return np.asarray([d for node in nodes for d in (2*node, 2*node+1)], int)


def _sparse_element_matrix(model, z, kind="elastic"):
    """Assemble a clamped sparse Q4 matrix; elastic uses source model.quad."""
    ndof = model.NDOF
    free = np.arange(2*(C.NY+1), ndof)
    rows, cols, data = [], [], []
    if kind == "elastic":
        for dofs, ke, _det in model.quad(model.b*np.asarray(z, dtype=float)):
            loc = {int(d): k for k, d in enumerate(dofs)}
            kept = [(d, loc[int(d)]) for d in dofs if d in set(free)]
            for da, ia in kept:
                for db, ib in kept:
                    rows.append(int(da - free[0]))
                    cols.append(int(db - free[0]))
                    data.append(float(ke[ia, ib]))
    else:
        g = 1.0 / np.sqrt(3.0)
        X = np.zeros((ndof//2, 2), float)
        for i in range(model.NX+1):
            for j in range(C.NY+1):
                X[model.nid(i,j)] = (L*i/model.NX, H*(j/C.NY-0.5))
        W = np.diag((1.0, 1.0, 0.5)) if kind == "sym" else None
        for i in range(model.NX):
            for j in range(C.NY):
                dofs = _dofs(model, i, j)
                nodes = (model.nid(i,j), model.nid(i+1,j),
                         model.nid(i+1,j+1), model.nid(i,j+1))
                ke = np.zeros((8,8))
                for xi in (-g,g):
                    for et in (-g,g):
                        dN = 0.25*np.array([
                            [-(1-et),1-et,1+et,-(1+et)],
                            [-(1-xi),-(1+xi),1+xi,1-xi]])
                        J = dN @ X[list(nodes)]
                        det = float(np.linalg.det(J))
                        G = np.linalg.solve(J, dN)
                        if kind == "sym":
                            B = np.zeros((3,8))
                            B[0,0::2], B[1,1::2] = G[0], G[1]
                            B[2,0::2], B[2,1::2] = G[1], G[0]
                            ke += B.T @ W @ B * det
                        else:
                            Grad = np.zeros((4,8))
                            Grad[0,0::2], Grad[1,0::2] = G[0], G[1]
                            Grad[2,1::2], Grad[3,1::2] = G[0], G[1]
                            ke += Grad.T @ Grad * det
                keep = [(int(d), k) for k,d in enumerate(dofs) if d >= free[0]]
                for da, ia in keep:
                    for db, ib in keep:
                        rows.append(da-free[0]); cols.append(db-free[0])
                        data.append(float(ke[ia,ib]))
    n = len(free)
    return coo_matrix((data,(rows,cols)), shape=(n,n)).tocsr()


def _korn_estimate(nx, ny):
    C.NY = ny
    model = PropF(nx, (0.0,0.0), "camber+thick")
    ks = _sparse_element_matrix(model, (0,0), "sym")
    kg = _sparse_element_matrix(model, (0,0), "grad")
    vals, vecs = eigsh(ks, k=1, M=kg, which="SA", tol=1e-9,
                       maxiter=max(5000, 20*ks.shape[0]))
    lam = float(vals[0])
    if not np.isfinite(lam) or lam <= 0:
        raise ArithmeticError(f"discrete Korn eigenvalue not positive: {lam}")
    v = vecs[:,0]
    residual = np.linalg.norm(ks @ v - lam*(kg @ v))
    denom = np.linalg.norm(ks @ v) + abs(lam)*np.linalg.norm(kg @ v)
    return {
        "lambda_min": lam,
        "C_K": 1.0/np.sqrt(lam),
        "eigenpair_residual_relative": float(residual/max(denom,1e-300)),
        "status": "FLOATING_POINT_DISCRETE_ESTIMATE",
    }


def _jacobian_samples(model):
    """Yield (element, natural point, J0, dN) in source Q4 ordering."""
    nx, ny = model.NX, C.NY
    X0 = np.zeros((model.NDOF//2,2))
    for i in range(nx+1):
        for j in range(ny+1):
            X0[model.nid(i,j)] = (L*i/nx, H*(j/ny-0.5))
    g = 1.0/np.sqrt(3.0)
    for i,j,xi,et in model.ELQ:
        nodes = (model.nid(i,j),model.nid(i+1,j),
                 model.nid(i+1,j+1),model.nid(i,j+1))
        dN = 0.25*np.array([
            [-(1-et),1-et,1+et,-(1+et)],
            [-(1-xi),-(1+xi),1+xi,1-xi]])
        yield (i,j,xi,et), nodes, dN @ X0[list(nodes)], dN


def _relative_geometry(model, z):
    """Return eta=max||A^-1-I||2 and determinant extrema at Gauss points."""
    nx, ny = model.NX, C.NY
    X = np.zeros((model.NDOF//2,2))
    for i in range(nx+1):
        t=i/nx
        for j in range(ny+1):
            X[model.nid(i,j)] = model.fam(model.b*np.asarray(z),t,j/ny-0.5)
    eta, jlo, jhi = 0.0, float("inf"), 0.0
    cache=[]
    for key,nodes,J0,dN in _jacobian_samples(model):
        J = dN @ X[list(nodes)]
        A = J @ np.linalg.inv(J0)
        detA = float(np.linalg.det(A))
        if detA <= 0:
            raise ArithmeticError(f"nonpositive det(A) at {key}, z={z}")
        M = np.linalg.solve(A,np.eye(2))-np.eye(2)
        eta=max(eta,float(np.linalg.norm(M,2)))
        jlo=min(jlo,detA); jhi=max(jhi,detA)
        cache.append((key,nodes,J0,dN,M))
    return eta,jlo,jhi,cache


def _gate(eta,jlo,jhi,ck,kappa):
    rho=float(np.sqrt(kappa)*ck*eta)
    if rho >= 1 or jhi*(1+rho)**2 >= 2:
        return float("inf"),rho
    theta=max(1-jlo*(1-rho)**2,jhi*(1+rho)**2-1)
    return float(theta),rho


def _sample_true_theta(model,z,K0=None):
    K=_sparse_element_matrix(model,z,"elastic")
    if K0 is None:
        K0=_sparse_element_matrix(model,(0,0),"elastic")
    vals,vecs=eigsh(K,k=2,M=K0,which="BE",tol=2e-8,
                    maxiter=max(5000,20*K.shape[0]))
    idx=int(np.argmax(np.abs(vals-1.0)))
    lam=float(vals[idx]); v=vecs[:,idx]
    residual=np.linalg.norm(K@v-lam*(K0@v))
    denom=np.linalg.norm(K@v)+abs(lam)*np.linalg.norm(K0@v)
    return abs(lam-1.0),lam,v,float(residual/max(denom,1e-300))


def _rotation_ratio(*_args, **_kwargs):
    """Retired diagnostic: never use the Frobenius proxy as rotation R."""
    raise RuntimeError(
        "The Frobenius rotation proxy is retired. Use rotation_cs_ratio in "
        "run_family_b_small_atlas.py, which implements the signed omega-gamma definition."
    )


def _outward_lo(x, steps=8):
    for _ in range(steps):
        x = float(np.nextafter(x, -np.inf))
    return x


def _outward_hi(x, steps=8):
    for _ in range(steps):
        x = float(np.nextafter(x, np.inf))
    return x


def _cell_geometry(model, zbox):
    """Bound geometry over a whole parameter rectangle, not just its corners.

    For camber+thick, each fixed-element/Gauss-point relative Jacobian has
    A=[[1,0],[a(z),b(z)]], where a and b are affine in normalized parameters.
    Thus extrema of a and b on a rectangle occur at its vertices. Recover
    a,b at those vertices and use
      ||A^-1-I||_2 <= ||A^-1-I||_F
                         <= hypot(max|a|/b_min, max|1/b-1|).
    nextafter expands computed endpoints. This is a floating-point enclosure,
    not formal interval arithmetic or a certified continuum elasticity bound.
    """
    z0lo, z0hi, z1lo, z1hi = map(float, zbox)
    corners = [(x, y) for x in (z0lo, z0hi) for y in (z1lo, z1hi)]
    point_data = {}
    for z in corners:
        _eta, _jlo, _jhi, cache = _relative_geometry(model, z)
        for key, _nodes, _J0, _dN, M in cache:
            inv_b = 1.0 + float(M[1, 1])
            if not np.isfinite(inv_b) or inv_b <= 0.0:
                raise ArithmeticError(f"invalid inverse thickness at {key}: {inv_b}")
            b = 1.0 / inv_b
            a = -float(M[1, 0]) * b
            point_data.setdefault(key, []).append((a, b))

    eta_upper = 0.0
    jlo = float("inf")
    jhi = 0.0
    for key, values in point_data.items():
        if len(values) != 4:
            raise ArithmeticError(f"incomplete parameter-corner data at {key}")
        amax = _outward_hi(max(abs(a) for a, _b in values))
        bmin = _outward_lo(min(b for _a, b in values))
        bmax = _outward_hi(max(b for _a, b in values))
        if bmin <= 0.0:
            raise ArithmeticError(f"cell includes nonpositive thickness Jacobian at {key}")
        shear_upper = _outward_hi(amax / bmin)
        vertical_upper = _outward_hi(max(abs(1.0/bmin - 1.0),
                                          abs(1.0/bmax - 1.0)))
        local_eta = _outward_hi(float(np.hypot(shear_upper, vertical_upper)))
        # Cover floating-point departure from the exact triangular structure.
        guard = 128.0 * np.finfo(float).eps * max(1.0, local_eta, abs(bmin), abs(bmax))
        eta_upper = max(eta_upper, _outward_hi(local_eta + guard))
        jlo = min(jlo, _outward_lo(bmin - guard))
        jhi = max(jhi, _outward_hi(bmax + guard))
    return eta_upper, jlo, jhi


def _atlas(model, ck, kappa, sample_grid, sample_cache, nx_cells, ny_cells, label):
    rows=[]
    for a in range(nx_cells):
        for b in range(ny_cells):
            x0=-1+2*a/nx_cells; x1=-1+2*(a+1)/nx_cells
            y0=-1+2*b/ny_cells; y1=-1+2*(b+1)/ny_cells
            eta,jlo,jhi=_cell_geometry(model,(x0,x1,y0,y1))
            gate,rho=_gate(eta,jlo,jhi,ck,kappa)
            pts=[z for z in sample_grid if x0-1e-12<=z[0]<=x1+1e-12
                               and y0-1e-12<=z[1]<=y1+1e-12]
            true=max((sample_cache[z]["true_theta"] for z in pts),default=float("nan"))
            rows.append({"atlas":label,"cell":[a,b],"z_box":[x0,x1,y0,y1],
                         "eta_cell_upper":eta,"j_minus_cell_lower":jlo,
                         "j_plus_cell_upper":jhi,
                         "geometry_enclosure":"FLOATING_POINT_AFFINE_PARAMETER_ENCLOSURE",
                         "rho":rho,"cell_theta_gate":gate,
                         "cell_sampled_true_theta":true,
                         "gate_to_sampled_truth":gate/true if true>0 and np.isfinite(gate) else float("inf")})
    return rows


def audit_one(nx,ny,box,sample_n):
    C.NY=ny
    model=PropF(nx,tuple(box),"camber+thick")
    korn=_korn_estimate(nx,ny)
    kappa=float(np.linalg.eigvalsh(np.asarray(D,float))[-1]/
                np.linalg.eigvalsh(np.asarray(D,float))[0])
    grid=np.linspace(-1,1,sample_n)
    sample_grid=[(float(x),float(y)) for x in grid for y in grid]
    K0=_sparse_element_matrix(model,(0,0),"elastic")
    worst={"theta":-1.0}
    sampled=[]
    for z in sample_grid:
        theta,lam,v,res=_sample_true_theta(model,z,K0)
        eta,jlo,jhi,cache=_relative_geometry(model,z)
        if theta>worst["theta"]:
            worst={"theta":theta,"z":list(z),"lambda_extreme":lam,
                   "eigenpair_residual_relative":res,
                   "rotation_diagnostic_status":"RETIRED_FROBENIUS_PROXY_NOT_COMPUTED"}
        sampled.append({"z":list(z),"true_theta":theta,"lambda_extreme":lam,
                        "eigenpair_residual_relative":res})
    # Full-box coefficient gate is the one-cell atlas.
    full_eta,full_jlo,full_jhi=_cell_geometry(model,(-1,1,-1,1))
    full_gate,full_rho=_gate(full_eta,full_jlo,full_jhi,korn["C_K"],kappa)
    true_global=max(x["true_theta"] for x in sampled)
    sample_cache={tuple(row["z"]):row for row in sampled}
    atlases=[]
    atlases += _atlas(model,korn["C_K"],kappa,sample_grid,sample_cache,1,4,"1x4")
    atlases += _atlas(model,korn["C_K"],kappa,sample_grid,sample_cache,1,8,"1x8")
    atlases += _atlas(model,korn["C_K"],kappa,sample_grid,sample_cache,4,4,"4x4")
    summary={
        "mesh":f"{nx}x{ny}","nx":nx,"ny":ny,"box_halfwidths":list(box),
        "mu0":"1.5*z0" if abs(box[0]-1.5)<1e-12 else f"{box[0]}*z0",
        "mu1":"0.3*z1" if abs(box[1]-0.3)<1e-12 else f"{box[1]}*z1",
        "sample_n_per_axis":sample_n,"sample_count":len(sampled),
        "sampled_true_theta":true_global,"worst_sample":worst,
        "full_box_eta_cell_upper":full_eta,
        "full_box_j_minus_cell_lower":full_jlo,
        "full_box_j_plus_cell_upper":full_jhi,
        "geometry_enclosure":"FLOATING_POINT_AFFINE_PARAMETER_ENCLOSURE",
        "full_box_rho":full_rho,"full_box_coefficient_gate_theta":full_gate,
        "full_box_gate_to_sampled_truth":full_gate/true_global if true_global>0 and np.isfinite(full_gate) else float("inf"),
        "korn":korn,"kappa_D":kappa,
        "atlas_summaries":{},
    }
    for name in ("1x4","1x8","4x4"):
        cells=[r for r in atlases if r["atlas"]==name]
        finite=[r["cell_theta_gate"] for r in cells]
        summary["atlas_summaries"][name]={
            "cell_count":len(cells),
            "max_cell_theta_gate":max(finite,default=float("inf")),
            "max_cell_sampled_true_theta":max(r["cell_sampled_true_theta"] for r in cells),
            "all_cells_gate_below_one":all(np.isfinite(x) and x<1 for x in finite),
            "max_cell_gate_to_truth":max(r["gate_to_sampled_truth"] for r in cells),
        }
    return summary,{"sampled_points":sampled,"atlas_cells":atlases}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--meshes",nargs="+",type=_mesh,default=[(40,2),(80,2),(160,2)])
    p.add_argument("--box",nargs=2,type=float,default=(1.5,0.3))
    p.add_argument("--sample-n",type=int,default=9,
                   help="odd tensor grid per normalized parameter axis")
    p.add_argument("--json",type=Path,default=Path(
        "experiments/ffd_sos_certificate/results/family_b_atlas.json"))
    p.add_argument("--csv",type=Path,default=None)
    p.add_argument("--shard-dir",type=Path,default=None,
                   help="per-mesh resumable JSONL checkpoints (default: JSON output sibling/shards)")
    p.add_argument("--no-resume",action="store_true",
                   help="ignore existing matching per-mesh checkpoints")
    a=p.parse_args()
    if a.sample_n<3 or a.sample_n%2==0:
        p.error("--sample-n must be odd and at least 3")
    if any(not np.isfinite(x) or x<0 for x in a.box):
        p.error("--box requires two finite nonnegative half-widths")
    shard_dir = a.shard_dir or (a.json.parent / "shards")
    shard_dir.mkdir(parents=True, exist_ok=True)
    commit_sha = os.environ.get("GITHUB_SHA", "LOCAL")
    config = {"commit_sha":commit_sha,"box":[float(x) for x in a.box],
              "sample_n":a.sample_n}
    results=[]
    for nx,ny in a.meshes:
        mesh=f"{nx}x{ny}"
        checkpoint_key={**config,"mesh":mesh}
        shard=shard_dir/f"mesh_{mesh}.jsonl"
        item=None
        if shard.exists() and not a.no_resume:
            try:
                rows=[json.loads(line) for line in shard.read_text(encoding="utf-8").splitlines() if line.strip()]
                if len(rows)==1 and rows[0].get("checkpoint_key")==checkpoint_key:
                    item=rows[0]["result"]
                    print(f"Resuming {mesh} from {shard}")
            except (OSError, ValueError, KeyError, TypeError):
                item=None
        if item is None:
            summary,detail=audit_one(nx,ny,a.box,a.sample_n)
            item={"summary":summary,**detail}
            payload={"checkpoint_key":checkpoint_key,"result":item}
            tmp=shard.with_suffix(shard.suffix+".tmp")
            tmp.write_text(_strict_json_dumps(payload,separators=(",",":"))+"\n",encoding="utf-8")
            tmp.replace(shard)
            print(f"Checkpointed {mesh} to {shard}")
        results.append(item)
        summary=item["summary"]
        print(f"{summary['mesh']}: true theta={summary['sampled_true_theta']:.6g}; "
              f"full gate={summary['full_box_coefficient_gate_theta']:.6g}; "
              f"CK={summary['korn']['C_K']:.6g}; "
              "rotation diagnostic=RETIRED")
        for name,row in summary["atlas_summaries"].items():
            print(f"  {name}: cells={row['cell_count']}, "
                  f"max gate theta={row['max_cell_theta_gate']:.6g}, "
                  f"max sampled truth={row['max_cell_sampled_true_theta']:.6g}, "
                  f"all <1={row['all_cells_gate_below_one']}")
    a.json.parent.mkdir(parents=True,exist_ok=True)
    a.json.write_text(_strict_json_dumps(results,indent=2)+"\n",encoding="utf-8")
    print(f"Wrote {a.json}")
    if a.csv:
        a.csv.parent.mkdir(parents=True,exist_ok=True)
        fields=["mesh","sampled_true_theta","full_box_coefficient_gate_theta",
                "full_box_gate_to_sampled_truth","korn_C_K","korn_residual",
                "rotation_alignment_R","worst_z","worst_eigenpair_residual",
                "atlas_1x4_max_gate","atlas_1x4_cells","atlas_1x4_all_below_one",
                "atlas_1x8_max_gate","atlas_1x8_cells","atlas_1x8_all_below_one",
                "atlas_4x4_max_gate","atlas_4x4_cells","atlas_4x4_all_below_one"]
        with a.csv.open("w",newline="",encoding="utf-8") as f:
            w=csv.DictWriter(f,fieldnames=fields);w.writeheader()
            for item in results:
                s=item["summary"]; row={
                    "mesh":s["mesh"],"sampled_true_theta":s["sampled_true_theta"],
                    "full_box_coefficient_gate_theta":s["full_box_coefficient_gate_theta"],
                    "full_box_gate_to_sampled_truth":s["full_box_gate_to_sampled_truth"],
                    "korn_C_K":s["korn"]["C_K"],
                    "korn_residual":s["korn"]["eigenpair_residual_relative"],
                    "rotation_alignment_R":"RETIRED",
                    "worst_z":s["worst_sample"]["z"],
                    "worst_eigenpair_residual":s["worst_sample"]["eigenpair_residual_relative"]}
                for name in ("1x4","1x8","4x4"):
                    key=name.replace("x","x")
                    r=s["atlas_summaries"][name]
                    row[f"atlas_{key}_max_gate"]=r["max_cell_theta_gate"]
                    row[f"atlas_{key}_cells"]=r["cell_count"]
                    row[f"atlas_{key}_all_below_one"]=r["all_cells_gate_below_one"]
                w.writerow(row)
        print(f"Wrote {a.csv}")


if __name__=="__main__":
    main()
