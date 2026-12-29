#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Iv { pub lo: f64, pub hi: f64 }

impl Iv {
    pub fn new(lo: f64, hi: f64) -> Self {
        assert!(!lo.is_nan() && !hi.is_nan() && lo <= hi, "invalid interval");
        Self { lo, hi }
    }
    pub fn pt(x: f64) -> Self {
        assert!(!x.is_nan(), "NaN point interval");
        Self { lo: x, hi: x }
    }
    pub fn mid(&self) -> f64 { self.lo * 0.5 + self.hi * 0.5 }
    pub fn rad(&self) -> f64 { (self.hi - self.lo) * 0.5 }
    pub fn wid(&self) -> f64 { self.hi - self.lo }
    pub fn has0(&self) -> bool { self.lo <= 0.0 && 0.0 <= self.hi }
    pub fn hull(&self, o: Iv) -> Iv { Iv::new(self.lo.min(o.lo), self.hi.max(o.hi)) }
    pub fn inter(&self, o: Iv) -> Option<Iv> {
        let lo = self.lo.max(o.lo); let hi = self.hi.min(o.hi);
        (lo <= hi).then(|| Iv::new(lo, hi))
    }
    pub fn widen(&self, e: f64) -> Iv {
        assert!(e >= 0.0 && e.is_finite(), "widening must be finite and nonnegative");
        Iv::new((self.lo-e).next_down(), (self.hi+e).next_up())
    }
}
impl std::ops::Add for Iv {
    type Output = Iv;
    fn add(self, o: Iv) -> Iv {
        Iv::new((self.lo+o.lo).next_down(), (self.hi+o.hi).next_up())
    }
}
impl std::ops::Sub for Iv {
    type Output = Iv;
    fn sub(self, o: Iv) -> Iv {
        Iv::new((self.lo-o.hi).next_down(), (self.hi-o.lo).next_up())
    }
}
impl std::ops::Neg for Iv {
    type Output = Iv;
    fn neg(self) -> Iv { Iv::new(-self.hi, -self.lo) }
}
impl std::ops::Mul for Iv {
    type Output = Iv;
    fn mul(self, o: Iv) -> Iv {
        let p = [self.lo*o.lo, self.lo*o.hi, self.hi*o.lo, self.hi*o.hi];
        if p.iter().any(|x| x.is_nan()) { return Iv::new(f64::NEG_INFINITY, f64::INFINITY); }
        let lo = p.iter().copied().fold(f64::INFINITY, f64::min);
        let hi = p.iter().copied().fold(f64::NEG_INFINITY, f64::max);
        Iv::new(lo.next_down(), hi.next_up())
    }
}
impl std::ops::Div for Iv {
    type Output = Iv;
    fn div(self, o: Iv) -> Iv {
        assert!(!o.has0(), "division by interval containing zero");
        self * Iv::new((1.0/o.hi).next_down(), (1.0/o.lo).next_up())
    }
}
pub fn iv(x: f64) -> Iv { Iv::pt(x) }
