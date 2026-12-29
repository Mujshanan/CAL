use crate::interval::{iv, Iv};
use crate::ode::{corner_start, taylor_step, Region, Side, St, H, L, RK, TK};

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
        let requested = H.min((end - x).abs());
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
    let zero = iv(0.0);
    let jac = [
        [left[3], -right[3], left[6] - right[6]],
        [left[4], -right[4], left[7] - right[7]],
        [left[5], right[5], left[8] + right[8]],
    ];
    let _ = zero;
    (f, jac)
}
