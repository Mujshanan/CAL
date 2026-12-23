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
pub fn add_down(a: f64, b: f64) -> Option<f64> {
    if !(a.is_finite() && b.is_finite()) {
        return None;
    }
    next_down_finite(a + b)
}

#[inline(never)]
pub fn sub_down(a: f64, b: f64) -> Option<f64> {
    if !(a.is_finite() && b.is_finite()) {
        return None;
    }
    next_down_finite(a - b)
}

#[inline(never)]
pub fn mul_down(a: f64, b: f64) -> Option<f64> {
    if !(a.is_finite() && b.is_finite()) {
        return None;
    }
    next_down_finite(a * b)
}

#[inline(never)]
pub fn mul_up(a: f64, b: f64) -> Option<f64> {
    if !(a.is_finite() && b.is_finite()) {
        return None;
    }
    next_up_finite(a * b)
}

#[inline(never)]
pub fn div_down(a: f64, b: f64) -> Option<f64> {
    if !(a.is_finite() && b.is_finite() && a >= 0.0 && b > 0.0) {
        return None;
    }
    next_down_finite(a / b)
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

/// Enclose global Gershgorin spectral endpoints from row data.
/// The selected min/max are existing conservative row endpoints, so selection
/// introduces no additional floating-point arithmetic.
pub fn gershgorin_global(rows: &[(f64, Vec<f64>)]) -> Option<(f64, f64)> {
    if rows.is_empty() {
        return None;
    }
    let mut global_lower = f64::INFINITY;
    let mut global_upper = f64::NEG_INFINITY;
    for (diagonal, off_diagonal) in rows {
        let (lower, upper) = gershgorin_row(*diagonal, off_diagonal)?;
        global_lower = global_lower.min(lower);
        global_upper = global_upper.max(upper);
    }
    (global_lower.is_finite() && global_upper.is_finite())
        .then_some((global_lower, global_upper))
}

/// Conservative condition-number upper bound, only for a positive lower bound.
pub fn condition_number_upper(lower: f64, upper: f64) -> Option<f64> {
    if !(lower.is_finite() && upper.is_finite() && lower > 0.0 && upper >= 0.0) {
        return None;
    }
    div_up(upper, lower)
}
