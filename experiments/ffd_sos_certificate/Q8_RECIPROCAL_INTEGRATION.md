# Q8 reciprocal-majorant integration (m=4, amplitude=0.1)

## Geometry reduction

The Q8 tapered-beam geometry is
`x=8t`,
`y=eta*h0(t)*(1+A*sum_j phi_j(t) z_j)`,
with `h0(t)=7/5-3t/5`. The FFD hat breakpoints align with element boundaries.
On each element the map is bilinear, so the Q8 interpolation reproduces it.
For natural element coordinates, `dx/dxi=4/nx` and
`dy/deta=h(t)/(2*ny)`. Therefore

`det(J)=d0(t)*(1+alpha(t)^T z)`,
`d0(t)=2*h0(t)/(nx*ny)`,
`alpha_j(t)=A*phi_j(t)`.

All `alpha_j` are nonnegative. Over the full physical box
`z in [-1,1]^m`, a conservative contraction bound is
`theta(t)=sum_j alpha_j(t)`. This full-box bound is conservative relative
to the volume-preserving affine slice.

## Interval treatment

The Gauss abscissa `sqrt(3/5)` is enclosed by rational endpoints. The
coordinate `t`, hat values, `alpha`, `theta`, `d0`, and determinant lower
bound are propagated with rational intervals. The scalar verifier then proves
`(1+r)P(r)-1 >= 0` over `[-theta,theta]` by Bernstein coefficients and
exact-rational subdivision. The left endpoint Bernstein coefficient is set
to exact zero only because the analytic tail identity establishes
`(1-theta)P(-theta)=1` for both constructions.

## Reproduction

```bash
python -m pip install numpy scipy
python experiments/ffd_sos_certificate/q8_reciprocal_integration.py
python -m unittest discover -s experiments/ffd_sos_certificate -p 'test_q8_reciprocal_integration.py' -v
```

Default configuration: `m=4`, `A=0.1`, mesh `5x2`, 10 elements,
90 Gauss points, reciprocal degree 4. The implementation certifies the 15
unique x-Gauss profiles; each occurs at six y-Gauss locations.

## Scope and exclusions

This is a geometry and scalar reciprocal-majorant certificate only. It does
not certify FE compliance, stiffness positivity, a numerator polynomial, a
Gram matrix, or an SOS decomposition. It does not compare SOS gaps or solver
runtimes. The floating-point FE implementation is not used to produce the
geometry bounds in this integration.
