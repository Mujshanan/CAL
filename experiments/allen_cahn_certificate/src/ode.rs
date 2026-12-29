use crate::interval::{iv, Iv};
pub const L: f64 = 5.0;
pub const A: f64 = 25.0;
pub const TK: f64 = A / std::f64::consts::PI;
pub const RK: f64 = L / std::f64::consts::PI;
pub const ORDER: usize = 14;
pub const H: f64 = 0.05;
pub type St = [Iv; 9];
# [derive(Clone, Copy, Debug, PartialEq)] pub enum Side { Left, Right }
# [derive(Clone, Copy, Debug, PartialEq)] pub enum Region { Corner, Strip }

pub fn rhs(side: Side, reg: Region, x: Iv, y: &St, mu: Iv) -> St {
    let pi = std::f64::consts::PI;
    let (v,p) = (y[0],y[1]);
    let f = v*v*v-v-mu;
    let fp = iv(3.0)*v*v-iv(1.0);
    let sgn = if side==Side::Left { 1.0 } else { -1.0 };
    let mut d = [iv(0.0);9];
    match reg {
        Region::Corner => {
            let c=iv(sgn*2.0/pi)/x; let g=iv(sgn*2.0*pi)*x; let gm=iv(2.0*pi)*x;
            d[0]=c*p; d[1]=g*f; d[2]=gm*v;
            for k in 0..2 {
                d[3+3*k]=c*y[4+3*k];
                d[4+3*k]=g*(fp*y[3+3*k]-if k==1 {iv(1.0)} else {iv(0.0)});
                d[5+3*k]=gm*y[3+3*k];
            }
        }
        Region::Strip => {
            let c=iv(sgn/(L*L)); d[0]=c*p; d[1]=iv(sgn)*f; d[2]=v;
            for k in 0..2 {
                d[3+3*k]=c*y[4+3*k];
                d[4+3*k]=iv(sgn)*(fp*y[3+3*k]-if k==1 {iv(1.0)} else {iv(0.0)});
                d[5+3*k]=y[3+3*k];
            }
        }
    }
    d
}
type Jet = Vec<St>;

// x0 is a point for the Taylor polynomial and the whole step interval
// for the uniform Lagrange remainder coefficient.
fn jet_rhs(side: Side, reg: Region, x0: Iv, c: &Jet, mu: Iv, upto: usize) -> Jet {
    let pi=std::f64::consts::PI;
    let sgn=if side==Side::Left {1.0} else {-1.0};
    let get=|j:usize,k:usize| -> Iv { if k<c.len(){c[k][j]} else {iv(0.0)} };
    let mut v2=vec![iv(0.0);upto+1]; let mut v3=vec![iv(0.0);upto+1];
    for k in 0..=upto { for i in 0..=k { v2[k]=v2[k]+get(0,i)*get(0,k-i); } }
    for k in 0..=upto { for i in 0..=k { v3[k]=v3[k]+v2[i]*get(0,k-i); } }
    let mut inv=vec![iv(0.0);upto+1];
    if reg==Region::Corner {
        assert!(x0.lo>0.0,"corner Taylor step at r=0");
        inv[0]=iv(1.0)/x0;
        for k in 1..=upto { inv[k]=-inv[k-1]/x0; }
    }
    let mut w=[[iv(0.0);2];ORDER+1];
    for k in 0..=upto { for q in 0..2 {
        let mut s=iv(0.0);
        for i in 0..=k {
            let a=iv(3.0)*v2[i]-if i==0 {iv(1.0)} else {iv(0.0)};
            s=s+a*get(3+3*q,k-i);
        }
        if q==1 && k==0 {s=s-iv(1.0);}
        w[k][q]=s;
    }}
    let mut out=vec![[iv(0.0);9];upto+1];
    for k in 0..=upto {
        let fk=v3[k]-get(0,k)-if k==0 {mu} else {iv(0.0)};
        match reg {
            Region::Corner => {
                let mut s=iv(0.0);
                for i in 0..=k {s=s+inv[i]*get(1,k-i);}
                out[k][0]=iv(sgn*2.0/pi)*s;
                let fprev=if k==0 {iv(0.0)} else {
                    v3[k-1]-get(0,k-1)-if k==1 {mu} else {iv(0.0)}
                };
                let vprev=if k==0 {iv(0.0)} else {get(0,k-1)};
                out[k][1]=iv(sgn*2.0*pi)*(x0*fk+fprev);
                out[k][2]=iv(2.0*pi)*(x0*get(0,k)+vprev);
                for q in 0..2 {
                    let mut s2=iv(0.0);
                    for i in 0..=k {s2=s2+inv[i]*get(4+3*q,k-i);}
                    out[k][3+3*q]=iv(sgn*2.0/pi)*s2;
                    let wp=if k==0 {iv(0.0)} else {w[k-1][q]};
                    out[k][4+3*q]=iv(sgn*2.0*pi)*(x0*w[k][q]+wp);
                    let dvp=if k==0 {iv(0.0)} else {get(3+3*q,k-1)};
                    out[k][5+3*q]=iv(2.0*pi)*(x0*get(3+3*q,k)+dvp);
                }
            }
            Region::Strip => {
                out[k][0]=iv(sgn/(L*L))*get(1,k); out[k][1]=iv(sgn)*fk; out[k][2]=get(0,k);
                for q in 0..2 {
                    out[k][3+3*q]=iv(sgn/(L*L))*get(4+3*q,k);
                    out[k][4+3*q]=iv(sgn)*w[k][q]; out[k][5+3*q]=get(3+3*q,k);
                }
            }
        }
    }
    out
}

pub fn taylor_step(side:Side,reg:Region,x0:f64,h:f64,y0:&St,mu:Iv)->Option<St> {
    if !x0.is_finite() || !h.is_finite() || h<=0.0 || (reg==Region::Corner && x0<=0.0) {return None;}
    let xstep=Iv::new(x0,(x0+h).next_up());
    let mut enc=*y0;
    for z in enc.iter_mut(){*z=z.widen(0.1);}
    let mut ok=false;
    for _ in 0..50 {
        let d=rhs(side,reg,xstep,&enc,mu);
        let mut image=*y0;
        for i in 0..9 {image[i]=(y0[i]+Iv::new(0.0,h)*d[i]).widen(1e-12);}
        if (0..9).all(|i|image[i].lo>=enc[i].lo && image[i].hi<=enc[i].hi) {
            ok=true; break; // retain the self-mapping enclosure
        }
        for i in 0..9 {enc[i]=enc[i].hull(image[i]).widen(1e-12);}
        if enc.iter().any(|z|!z.wid().is_finite() || z.wid()>10.0){return None;}
    }
    if !ok{return None;}
    let mut c:Jet=vec![[iv(0.0);9];ORDER+1]; c[0]=*y0;
    for k in 0..ORDER {
        let r=jet_rhs(side,reg,iv(x0),&c,mu,k);
        for i in 0..9 {c[k+1][i]=r[k][i]/iv((k+1) as f64);}
    }
    // Uniform derivative bound: x ranges over the complete step and the
    // state ranges over the Picard enclosure. ce[ORDER] encloses y^(14)/14!
    // at every intermediate point, giving a Lagrange remainder enclosure.
    let mut ce:Jet=vec![[iv(0.0);9];ORDER+1]; ce[0]=enc;
    for k in 0..ORDER {
        let r=jet_rhs(side,reg,xstep,&ce,mu,k);
        for i in 0..9 {ce[k+1][i]=r[k][i]/iv((k+1) as f64);}
    }
    let mut hpow=iv(1.0);
    for _ in 0..ORDER {hpow=hpow*iv(h);}
    let mut y=ce[ORDER];
    for i in 0..9 {y[i]=y[i]*hpow;}
    for k in (0..ORDER).rev(){for i in 0..9 {y[i]=c[k][i]+iv(h)*y[i];}}
    Some(y)
}

pub fn corner_start(side:Side,start:Iv,mu:Iv)->St {
    let pi=std::f64::consts::PI; let sgn=if side==Side::Left {1.0} else {-1.0};
    let n=ORDER/2;
    let mut vc=vec![iv(0.0);n+1]; let mut pc=vec![iv(0.0);n+1];
    let mut dvc=vec![[iv(0.0);2];n+1]; let mut dpc=vec![[iv(0.0);2];n+1];
    vc[0]=start; dvc[0]=[iv(1.0),iv(0.0)];
    for k in 0..n {
        let mut v3=iv(0.0);
        for i in 0..=k {for j in 0..=(k-i){v3=v3+vc[i]*vc[j]*vc[k-i-j];}}
        let fk=v3-vc[k]-if k==0 {mu} else {iv(0.0)};
        pc[k+1]=iv(sgn*2.0*pi)*fk/iv((2*k+2) as f64);
        vc[k+1]=iv(sgn*2.0/pi)*pc[k+1]/iv((2*k+2) as f64);
        for q in 0..2 {
            let mut w=iv(0.0);
            for i in 0..=k {
                let mut v2i=iv(0.0);
                for j in 0..=i {v2i=v2i+vc[j]*vc[i-j];}
                let a=iv(3.0)*v2i-if i==0 {iv(1.0)} else {iv(0.0)};
                w=w+a*dvc[k-i][q];
            }
            if q==1 && k==0 {w=w-iv(1.0);}
            dpc[k+1][q]=iv(sgn*2.0*pi)*w/iv((2*k+2) as f64);
            dvc[k+1][q]=iv(sgn*2.0/pi)*dpc[k+1][q]/iv((2*k+2) as f64);
        }
    }
    let h2=H*H; let (mut v,mut p,mut m)=(iv(0.0),iv(0.0),iv(0.0));
    let (mut dv,mut dp,mut dm)=([iv(0.0);2],[iv(0.0);2],[iv(0.0);2]);
    let mut pw=1.0;
    for k in 0..=n {
        v=v+iv(pw)*vc[k]; p=p+iv(pw)*pc[k];
        m=m+iv(pi*pw*h2/(k+1) as f64)*vc[k];
        for q in 0..2 {
            dv[q]=dv[q]+iv(pw)*dvc[k][q]; dp[q]=dp[q]+iv(pw)*dpc[k][q];
            dm[q]=dm[q]+iv(pi*pw*h2/(k+1) as f64)*dvc[k][q];
        }
        pw=pw*h2;
    }
    // Provisional only: the 1e-13 tail has no majorant proof yet.
    let tail=1e-13;
    [v.widen(tail),p.widen(tail),m.widen(tail),
     dv[0].widen(tail),dp[0].widen(tail),dm[0].widen(tail),
     dv[1].widen(tail),dp[1].widen(tail),dm[1].widen(tail)]
}
