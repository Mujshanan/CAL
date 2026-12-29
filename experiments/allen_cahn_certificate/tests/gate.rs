use allen_cahn_certificate::interval::{iv, Iv};
use allen_cahn_certificate::ode::*;
use allen_cahn_certificate::shoot::*;

fn contains(z: Iv, x: f64) -> bool { z.lo <= x && x <= z.hi }

// Rounded scan values are diagnostics, not exact interval witnesses.
fn near(z: Iv, x: f64, tol: f64) -> bool { z.lo <= x + tol && x - tol <= z.hi }

#[test]
fn constant_solution() {
    // v = 1, mu = 0: f = 0, profile stays at 1, p = 0, mass = A/2
    let y = shoot(Side::Left, iv(1.0), iv(0.0));
    assert!(contains(y[0], 1.0) && y[0].wid() < 1e-9);
    assert!(contains(y[1], 0.0) && y[1].wid() < 1e-9);
    assert!(contains(y[2], 12.5) && y[2].wid() < 1e-8);
}

#[test]
fn corner_mass_coefficient() {
    // a = a*, mu = 0, r = H = 0.05:
    // Full order-14 corner series at r=H.
    let y = corner_start(Side::Left, iv(-0.9590942673129915), iv(0.0));
    assert!(contains(y[0], -0.9589019057358696));
    assert!(contains(y[1],  0.0006049860478975711));
    assert!(contains(y[2], -0.007531953635335613));
    // right corner mirrors p sign
    let yr = corner_start(Side::Right, iv(0.9590942673129915), iv(0.0));
    assert!(contains(yr[0],  0.9589019057358696));
    assert!(contains(yr[1], -0.0006049860478975711));
    assert!(contains(yr[2],  0.007531953635335613));
}

#[test]
fn f_at_known_points() {
    let bx = Box3 { a: iv(-0.98), b: iv(0.98), mu: iv(0.0) };
    let (f, _) = f_and_jac(&bx);
    assert!(near(f[0], -0.588875, 5e-4));
    assert!(contains(f[1], 0.0) && f[1].wid() < 1e-8);
    assert!(contains(f[2], 0.0) && f[2].wid() < 1e-8);

    let bx = Box3 { a: iv(-0.90), b: iv(0.90), mu: iv(0.0) };
    let (f, _) = f_and_jac(&bx);
    assert!(near(f[0], 0.542468, 5e-4));

    let bx = Box3 { a: iv(-1.035), b: iv(0.914), mu: iv(-0.12) };
    let (f, _) = f_and_jac(&bx);
    assert!(near(f[0], -0.565959, 5e-4));
    assert!(near(f[1],  1.975168, 5e-4));
    assert!(near(f[2],  0.020378, 5e-4));
}

#[test]
fn central_root_enclosed() {
    let bx = Box3 {
        a: Iv::new(-0.960, -0.958),
        b: Iv::new( 0.958,  0.960),
        mu: Iv::new(-0.001, 0.001),
    };
    let (f, _) = f_and_jac(&bx);
    assert!(f.iter().all(|z| z.has0()));
}

#[test]
fn exclusion_sanity() {
    let bx = Box3 {
        a: Iv::new(-0.60, -0.58),
        b: Iv::new( 1.10,  1.12),
        mu: Iv::new( 0.37,  0.38),
    };
    let (f, _) = f_and_jac(&bx);
    assert!(f.iter().any(|z| !z.has0()));
}

#[test]
fn sensitivity_signs() {
    let bx = Box3 {
        a: iv(-0.9590942673129915),
        b: iv( 0.9590942673129915),
        mu: iv(0.0),
    };
    let (_, j) = f_and_jac(&bx);
    assert!(j[0][0].lo > 0.0);
}


#[test]
fn jacobian_matches_finite_difference_diagnostic() {
    let a = -0.9590942673129915;
    let b =  0.9590942673129915;
    let mu = 0.0;
    let h = 2.0e-5;
    let bx = Box3 { a: iv(a), b: iv(b), mu: iv(mu) };
    let (_, jac) = f_and_jac(&bx);

    let eval = |aa: f64, bb: f64, mm: f64| {
        f_and_jac(&Box3 { a: iv(aa), b: iv(bb), mu: iv(mm) }).0
    };
    let columns = [
        {
            let plus = eval(a+h,b,mu); let minus = eval(a-h,b,mu);
            std::array::from_fn::<_,3,_>(|i| (plus[i].mid()-minus[i].mid())/(2.0*h))
        },
        {
            let plus = eval(a,b+h,mu); let minus = eval(a,b-h,mu);
            std::array::from_fn::<_,3,_>(|i| (plus[i].mid()-minus[i].mid())/(2.0*h))
        },
        {
            let plus = eval(a,b,mu+h); let minus = eval(a,b,mu-h);
            std::array::from_fn::<_,3,_>(|i| (plus[i].mid()-minus[i].mid())/(2.0*h))
        },
    ];
    for row in 0..3 {
        for col in 0..3 {
            let analytic = jac[row][col].mid();
            let numeric = columns[col][row];
            assert!((analytic-numeric).abs() < 2.0e-2,
                "Jacobian mismatch at ({row},{col}): interval={:?}, finite_difference={numeric}",
                jac[row][col]);
        }
    }
}
