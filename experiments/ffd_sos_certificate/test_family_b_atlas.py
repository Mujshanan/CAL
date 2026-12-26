"""Tests for cell-wide affine-parameter geometry enclosures."""
import numpy as np

from audit_family_b_atlas import _cell_geometry, _relative_geometry
from family_b import C, PropF


def test_cell_geometry_encloses_interior_parameter_samples():
    C.NY = 2
    model = PropF(12, (1.5, 0.3), "camber+thick")
    boxes = [
        (-1.0, 1.0, -1.0, 1.0),
        (-1.0, 0.0, -1.0, -0.5),
        (0.0, 1.0, -0.5, 0.5),
        (-0.25, 0.75, 0.25, 1.0),
    ]
    for box in boxes:
        eta_u, jlo, jhi = _cell_geometry(model, box)
        x0, x1, y0, y1 = box
        for x in np.linspace(x0, x1, 7):
            for y in np.linspace(y0, y1, 7):
                eta, det_lo, det_hi, _ = _relative_geometry(model, (x, y))
                assert eta <= eta_u * (1.0 + 2e-12) + 2e-14
                assert jlo <= det_lo + 2e-14
                assert det_hi <= jhi + 2e-14
