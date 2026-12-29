use crate::interval::Iv;
use crate::ode::{corner_start, taylor_step, Region, Side, St, H, RK, TK};

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum IntegrationError {
    InvalidRange,
    StepFailure,
    NoProgress,
    StepLimitExceeded,
}

impl std::fmt::Display for IntegrationError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            Self::InvalidRange => write!(f, "integration range must be finite"),
            Self::StepFailure => write!(f, "validated Taylor step failed after 24 halvings"),
            Self::NoProgress => write!(f, "integration step made no floating-point progress"),
            Self::StepLimitExceeded => write!(f, "shooting step limit exceeded"),
        }
    }
}

impl std::error::Error for IntegrationError {}

#[derive(Clone, Copy, Debug)]
pub struct Box3 {
    pub a: Iv,
    pub b: Iv,
    pub mu: Iv,
}

fn advance(
    side: Side,
    region: Region,
    mut x: f64,
    end: f64,
    y: &mut St,
    mu: Iv,
) -> Result<(), IntegrationError> {
    if !x.is_finite() || !end.is_finite() {
        return Err(IntegrationError::InvalidRange);
    }
    let direction = if end >= x { 1.0 } else { -1.0 };
    let mut attempts = 0usize;
    while direction * (end - x) > 2.0e-14 {
        let mut requested = H.min((end - x).abs());
        // The corner RHS has a singularity at r=0. Keep each Taylor step
        // strictly inside a conservative fraction of the distance to it.
        if region == Region::Corner {
            if x <= 0.0 {
                return Err(IntegrationError::InvalidRange);
            }
            requested = requested.min(0.25 * x);
        }
        if !requested.is_finite() || requested <= 0.0 {
            return Err(IntegrationError::NoProgress);
        }

        let mut h = requested;
        let mut accepted = None;
        for _ in 0..=24 {
            if let Some(next) = taylor_step(side, region, x, h, y, mu) {
                accepted = Some((next, h));
                break;
            }
            h *= 0.5;
        }
        let (next, used) = accepted.ok_or(IntegrationError::StepFailure)?;
        let next_x = x + direction * used;
        if !next_x.is_finite() || direction * (next_x - x) <= 0.0 {
            return Err(IntegrationError::NoProgress);
        }

        *y = next;
        x = next_x;
        attempts += 1;
        if attempts >= 2_000_000 {
            return Err(IntegrationError::StepLimitExceeded);
        }
    }
    Ok(())
}

fn try_shoot_full(side: Side, start: Iv, mu: Iv) -> Result<St, IntegrationError> {
    // The corner coordinate is r and the strip coordinate is t = pi*r^2.
    // At r=RK=L/pi, t=pi*RK^2=A/pi=TK. The state (v,p,m) and
    // parameter sensitivities are unchanged by this coordinate relabeling:
    // dv/dt = (dv/dr)/(2*pi*r), while the corner equation gives
    // dv/dr = +/- 2*p/(pi*r), hence dv/dt = +/- p/L^2. Also
    // dm/dt = (2*pi*r*v)/(2*pi*r) = v. Thus identity transfer is correct.
    debug_assert!((TK - std::f64::consts::PI * RK * RK).abs() < 1.0e-12);
    let mut y = corner_start(side, start, mu);
    advance(side, Region::Corner, H, RK, &mut y, mu)?;
    advance(side, Region::Strip, TK, 12.5, &mut y, mu)?;
    Ok(y)
}

/// Fallible integration from an endpoint to the matching section.
pub fn try_shoot(side: Side, start: Iv, mu: Iv) -> Result<[Iv; 3], IntegrationError> {
    let y = try_shoot_full(side, start, mu)?;
    Ok([y[0], y[1], y[2]])
}

/// Compatibility wrapper. Prefer try_shoot when callers need to handle failures.
pub fn shoot(side: Side, start: Iv, mu: Iv) -> [Iv; 3] {
    try_shoot(side, start, mu).unwrap_or_else(|e| panic!("shooting integration failed: {e}"))
}

/// Fallible matching residual and Jacobian with columns (a,b,mu).
/// The third residual is the full-domain mass, m_left + m_right.
pub fn try_f_and_jac(
    bx: &Box3,
) -> Result<([Iv; 3], [[Iv; 3]; 3]), IntegrationError> {
    let left = try_shoot_full(Side::Left, bx.a, bx.mu)?;
    let right = try_shoot_full(Side::Right, bx.b, bx.mu)?;

    let f = [
        left[0] - right[0],
        left[1] - right[1],
        left[2] + right[2],
    ];
    let jac = [
        [left[3], -right[3], left[6] - right[6]],
        [left[4], -right[4], left[7] - right[7]],
        [left[5], right[5], left[8] + right[8]],
    ];
    Ok((f, jac))
}

/// Compatibility wrapper. Prefer try_f_and_jac when callers need to handle failures.
pub fn f_and_jac(bx: &Box3) -> ([Iv; 3], [[Iv; 3]; 3]) {
    try_f_and_jac(bx).unwrap_or_else(|e| panic!("matching integration failed: {e}"))
}


#[cfg(test)]
mod integration_loop_tests {
    use super::{advance, IntegrationError};
    use crate::interval::iv;
    use crate::ode::{Region, Side, St};

    #[test]
    fn advance_reports_underflowed_corner_step() {
        let mut state: St = [iv(0.0); 9];
        let result = advance(
            Side::Left,
            Region::Corner,
            f64::from_bits(1),
            1.0,
            &mut state,
            iv(0.0),
        );
        assert_eq!(result, Err(IntegrationError::NoProgress));
    }

    #[test]
    fn advance_rejects_non_finite_range() {
        let mut state: St = [iv(0.0); 9];
        let result = advance(
            Side::Left,
            Region::Strip,
            1.0,
            f64::INFINITY,
            &mut state,
            iv(0.0),
        );
        assert_eq!(result, Err(IntegrationError::InvalidRange));
    }
}
