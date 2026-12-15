from fractions import Fraction

from cal_ml_opt_002.lifecycle import Decision, Disposition, assess_revision, decide
from cal_ml_opt_002.mesh_revision import check_1d_mesh_admissibility, mesh_component_digests, relocate_mesh
from cal_ml_opt_002.one_d_checker import check_certificate
from cal_ml_opt_002.one_d_solver import build_certificate


def reference_mesh():
    return {
        "node_ids": ["n0", "n1", "n2", "n3"],
        "coordinates": {
            "n0": ["0"], "n1": ["1/4"], "n2": ["2/3"], "n3": ["1"]
        },
        "elements": [
            {"element_id": "e0", "type": "line2", "connectivity": ["n0", "n1"]},
            {"element_id": "e1", "type": "line2", "connectivity": ["n1", "n2"]},
            {"element_id": "e2", "type": "line2", "connectivity": ["n2", "n3"]},
        ],
    }


def test_t02_relocation_preserves_topology_but_changes_geometry_digest():
    original = reference_mesh()
    relocated = relocate_mesh(original, {
        "n0": ["0"], "n1": ["1/5"], "n2": ["3/4"], "n3": ["1"]
    })
    old_digests = mesh_component_digests(original)
    new_digests = mesh_component_digests(relocated)

    assert old_digests["mesh_topology"] == new_digests["mesh_topology"]
    assert old_digests["mesh_geometry"] != new_digests["mesh_geometry"]
    assert old_digests["mesh_state"] != new_digests["mesh_state"]


def test_t02_old_mesh_certificate_becomes_stale_and_abstains():
    original = reference_mesh()
    relocated = relocate_mesh(original, {
        "n0": ["0"], "n1": ["1/5"], "n2": ["3/4"], "n3": ["1"]
    })
    old = {**mesh_component_digests(original), "physics": "p1", "solver": "s1"}
    new = {**mesh_component_digests(relocated), "physics": "p1", "solver": "s1"}

    disposition = assess_revision(
        old, new,
        {"mesh_topology", "mesh_geometry", "mesh_state", "physics", "solver"},
    )
    assert disposition is Disposition.STALE
    assert decide(
        closure_digest_matches=False,
        closure_complete=True,
        disposition=disposition,
    ) is Decision.ABSTAIN


def test_t02_fresh_certificate_can_pass_after_relocation():
    relocated = relocate_mesh(reference_mesh(), {
        "n0": ["0"], "n1": ["1/5"], "n2": ["3/4"], "n3": ["1"]
    })
    nodes = [Fraction(relocated["coordinates"][node][0]) for node in relocated["node_ids"]]
    certificate = build_certificate(nodes, [Fraction(1), Fraction(2), Fraction(3, 2)])
    check = check_certificate(certificate)
    assert check.decision is Decision.PASS
    assert decide(
        closure_digest_matches=True,
        closure_complete=True,
        disposition=Disposition.RE_CERTIFIED,
        checker_result=check.decision,
    ) is Decision.PASS


def test_t02_relocation_cannot_change_connectivity():
    mesh = reference_mesh()
    bad = {
        "n0": ["0"], "n1": ["1/5"], "n2": ["3/4"], "n3": ["1"], "n4": ["2"]
    }
    try:
        relocate_mesh(mesh, bad)
    except ValueError:
        pass
    else:
        raise AssertionError("relocation accepted a changed node set")


def test_t02_rejects_hidden_element_degeneracy_after_relocation():
    proposed = relocate_mesh(reference_mesh(), {
        "n0": ["0"], "n1": ["3/4"], "n2": ["1/2"], "n3": ["1"]
    })
    admissible, reason = check_1d_mesh_admissibility(proposed)
    assert not admissible
    assert "nonpositive 1D Jacobian" in reason


def test_t02_accepts_positive_jacobians_on_realized_relocation():
    proposed = relocate_mesh(reference_mesh(), {
        "n0": ["0"], "n1": ["1/5"], "n2": ["3/4"], "n3": ["1"]
    })
    admissible, reason = check_1d_mesh_admissibility(proposed)
    assert admissible
    assert "strictly positive" in reason
