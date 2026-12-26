import time

import pytest

from run_family_b_certified_reuse import (
    WallClockTimeout, cell_index, grid_points, wall_clock_timeout,
)


def test_registered_grids_and_cell_lookup_are_finite():
    assert len(grid_points(9)) == 81
    assert len(grid_points(17)) == 289
    assert cell_index((-1.0, -1.0)) == (0, 0)
    assert cell_index((1.0, 1.0)) == (3, 3)


def test_wall_clock_timeout_interrupts_a_blocking_stage():
    with pytest.raises(WallClockTimeout):
        with wall_clock_timeout(0.05):
            time.sleep(0.25)
