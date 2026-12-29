pub mod interval;
pub mod ode;
pub mod shoot;

#[cfg(test)]
mod tests {
    use crate::interval::{iv, Iv};
    use crate::ode::{corner_start, taylor_step, Region, Side, A, H, L, RK, TK};

    fn contains(x: Iv, y: f64) -> bool { x.lo <= y && y <= x.hi }

    fn adaptive_step(side: Side, region: Region, x: f64, requested: f64, y: &crate::ode::St, mu: Iv) -> (crate::ode::St, f64) {
        let mut h = requested;
        for _ in 0..24 {
            if let Some(next) = taylor_step(side, region, x, h, y, mu) {
                return (next, h);
            }
            h *= 0.5;
        }
        panic!("validated Taylor step failed after 24 halvings at x={x}");
    }

    #[test]
    fn interval_arithmetic_contains_exact_results() {
        let x=Iv::new(0.1,0.2); let y=Iv::new(0.3,0.4);
        let s=x+y; let p=x*y; let q=y/x;
        assert!(contains(s,0.4) && contains(s,0.6));
        assert!(contains(p,0.03) && contains(p,0.08));
        assert!(contains(q,1.5) && contains(q,4.0));
    }

    #[test]
    fn corner_start_constant_profile_has_correct_mass() {
        for side in [Side::Left,Side::Right] {
            let y=corner_start(side,iv(1.0),iv(0.0));
            assert!(contains(y[0],1.0)); assert!(contains(y[1],0.0));
            assert!(contains(y[2],std::f64::consts::PI*H*H));
        }
    }

    #[test]
    fn corner_taylor_step_preserves_constant_profile_and_mass() {
        let mut y=corner_start(Side::Left,iv(1.0),iv(0.0));
        let mut r=H; let end=RK.min(0.25);
        while r<end-1e-14 {
            let step=H.min(end-r);
            let (next, used) = adaptive_step(Side::Left, Region::Corner, r, step, &y, iv(0.0));
            y = next;
            r += used;
        }
        assert!(contains(y[0],1.0)); assert!(contains(y[1],0.0));
        assert!(contains(y[2],std::f64::consts::PI*end*end));
    }

    #[test]
    fn strip_taylor_step_preserves_constant_profile_and_mass() {
        let mut y=corner_start(Side::Left,iv(1.0),iv(0.0));
        let mut r=H;
        while r<RK-1e-14 {
            let step=H.min(RK-r);
            let (next, used) = adaptive_step(Side::Left, Region::Corner, r, step, &y, iv(0.0));
            y = next;
            r += used;
        }
        let mut x=TK; let target=TK+0.2;
        while x<target-1e-14 {
            let step=H.min(target-x);
            let (next, used) = adaptive_step(Side::Left, Region::Strip, x, step, &y, iv(0.0));
            y = next;
            x += used;
        }
        assert!(contains(y[0],1.0)); assert!(contains(y[1],0.0));
        let expected=std::f64::consts::PI*RK*RK+(target-TK);
        assert!(contains(y[2],expected));
    }

    #[test]
    fn rhs_mu_sensitivity_has_correct_forcing() {
        use crate::ode::{rhs,St};
        let mut y:St=[iv(0.0);9]; y[0]=iv(0.25);
        let d=rhs(Side::Left,Region::Strip,iv(1.0),&y,iv(0.0));
        assert!(contains(d[7],-1.0));
    }

    #[test]
    fn geometry_constants_are_consistent() {
        assert!((A-L*L).abs()<1e-14);
        assert!((TK-A/std::f64::consts::PI).abs()<1e-14);
        assert!((RK-L/std::f64::consts::PI).abs()<1e-14);
        assert!((TK-std::f64::consts::PI*RK*RK).abs()<1e-12);
    }
}


#[cfg(test)]
mod transition_tests {
    use crate::interval::{iv, Iv};
    use crate::ode::{rhs, Region, Side, St, RK, TK};

    #[test]
    fn corner_vector_field_transforms_to_strip_vector_field() {
        for side in [Side::Left, Side::Right] {
            let mut y: St = [iv(0.0); 9];
            y[0] = Iv::new(-0.7, -0.6);
            y[1] = Iv::new(0.03, 0.04);
            y[2] = Iv::new(-0.2, -0.1);
            y[3] = Iv::new(0.8, 0.9);
            y[4] = Iv::new(-0.1, 0.1);
            y[5] = Iv::new(0.2, 0.3);
            y[6] = Iv::new(-0.2, 0.2);
            y[7] = Iv::new(-0.3, -0.2);
            y[8] = Iv::new(0.1, 0.2);
            let mu = Iv::new(-0.02, 0.02);
            let corner = rhs(side, Region::Corner, iv(RK), &y, mu);
            let strip = rhs(side, Region::Strip, iv(TK), &y, mu);
            let scale = iv(2.0 * std::f64::consts::PI * RK);
            for i in 0..9 {
                let transformed = corner[i] / scale;
                assert!(transformed.inter(strip[i]).is_some(),
                    "corner/strip vector fields disagree for component {i}: {transformed:?} vs {:?}",
                    strip[i]);
            }
        }
    }
}
