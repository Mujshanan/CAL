//! Conservative binary64 primitive enclosures.
//!
//! These helpers are implemented and tested but are not yet wired into the
//! verifier's verdict path. Non-finite operands/results/endpoints and
//! out-of-domain division return None.

#[inline(never)]
pub fn next_up_finite(value: f64) -> Option<f64> {
    if !value.is_finite() {
        return None;
    }
    let endpoint = value.next_up();
    endpoint.is_finite().then_some(endpoint)
}

#[inline(never)]
pub fn next_down_finite(value: f64) -> Option<f64> {
    if !value.is_finite() {
        return None;
    }
    let endpoint = value.next_down();
    endpoint.is_finite().then_some(endpoint)
}

#[inline(never)]
pub fn add_up(a: f64, b: f64) -> Option<f64> {
    if !(a.is_finite() && b.is_finite()) {
        return None;
    }
    next_up_finite(a + b)
}

#[inline(never)]
pub fn sub_down(a: f64, b: f64) -> Option<f64> {
    if !(a.is_finite() && b.is_finite()) {
        return None;
    }
    next_down_finite(a - b)
}

#[inline(never)]
pub fn div_up(a: f64, b: f64) -> Option<f64> {
    if !(a.is_finite() && b.is_finite() && a >= 0.0 && b > 0.0) {
        return None;
    }
    next_up_finite(a / b)
}


/// Conservative lower and upper Gershgorin row endpoints.
/// Returns None if any operand, intermediate, or required endpoint is unsupported.
pub fn gershgorin_row(diagonal: f64, off_diagonal: &[f64]) -> Option<(f64, f64)> {
    if !diagonal.is_finite() {
        return None;
    }
    let mut row_sum_upper = 0.0_f64;
    for value in off_diagonal {
        if !value.is_finite() {
            return None;
        }
        row_sum_upper = add_up(row_sum_upper, value.abs())?;
    }
    let lower = sub_down(diagonal, row_sum_upper)?;
    let upper = add_up(diagonal, row_sum_upper)?;
    Some((lower, upper))
}
