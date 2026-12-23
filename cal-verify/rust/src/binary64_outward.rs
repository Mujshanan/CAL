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
