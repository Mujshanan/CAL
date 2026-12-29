use crate::interval::{iv, Iv};
use crate::ode::{corner_start, taylor_step, Region, Side, St, H, RK, TK};

#[derive(Clone, Copy, Debug)]
pub struct Box3 {
    pub a: Iv,
    pub b: Iv,
    pub mu: Iv,
}

fn advance(side: Side, region: Region, mut x: f64, end: f64, y: &mut St, mu: Iv) {
    let direction = if end >= x { 1.0 } else { -1.0 };
    let mut attempts = 0usize;
    while direction * (end - x) > 2.0e-14 {
        let mut requested = H.min((end - x).abs());
        // The corner RHS has a singularity at r=0. Keep each Taylor step
        // strictly inside a conservative fraction of the distance to it.
        if region == Region::Corner { requested = requested.min(0.25 * x); }
        let mut h = requested;
        let mut accepted = None;
        for _ in 0..=24 {
            if let Some(next) = taylor_step(side, region, x, h, y, mu) {
                accepted = Some((next, h));
                break;
            }
            h *= 0.5;
        }
        let (next, used) = accepted.unwrap_or_else(|| {
            panic!("validated Taylor step failed: side={:?}, region={:?}, x={x}, end={end}", side, region)
        });
        *y = next;
        x += direction * used;
        attempts += 1;
        assert!(attempts < 2_000_000, "shooting step limit exceeded");
    }
}

fn shoot_full(side: Side, start: Iv, mu: Iv) -> St {
    // The corner coordinate is r and the strip coordinate is t = pi*r^2.
    // At r=RK=L/pi, t=pi*RK^2=A/pi=TK. The state (v,p,m) and
    // parameter sensitivities are unchanged by this coordinate relabeling:
    // dv/dt = (dv/dr)/(2*pi*r), while the corner equation gives
    // dv/dr = +/- 2*p/(pi*r), hence dv/dt = +/- p/L^2. Also
    // dm/dt = (2*pi*r*v)/(2*pi*r) = v. Thus identity transfer is correct.
    debug_assert!((TK - std::f64::consts::PI * RK * RK).abs() < 1.0e-12);
    let mut y = corner_start(side, start, mu);
    advance(side, Region::Corner, H, RK, &mut y, mu);
    advance(side, Region::Strip, TK, 12.5, &mut y, mu);
    y
}

/// Integrate from the left or right endpoint to the matching section t=12.5.
/// Returns (v, p, mass) at the matching section.
pub fn shoot(side: Side, start: Iv, mu: Iv) -> [Iv; 3] {
    let y = shoot_full(side, start, mu);
    [y[0], y[1], y[2]]
}

/// Matching residual and its Jacobian with columns (a,b,mu).
/// The third residual is the full-domain mass, m_left + m_right.
pub fn f_and_jac(bx: &Box3) -> ([Iv; 3], [[Iv; 3]; 3]) {
    let left = shoot_full(Side::Left, bx.a, bx.mu);
    let right = shoot_full(Side::Right, bx.b, bx.mu);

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
    (f, jac)
}
