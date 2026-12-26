# Chebyshev reciprocal-majorant benchmark

This experiment compares Chebyshev and Taylor polynomial majorants for
\[
(1+r)^{-1},\qquad |r|\leq \vartheta<1.
\]

For each supplied model thickness gate \(\vartheta_m\), it reports the
first polynomial order meeting a requested reciprocal-slack tolerance,
the analytic tail bound, the corresponding two-sided majorant-slack bound,
the monomial coefficient \(\ell_1\) norm, and polynomial-construction time.

## Run

From this directory:

```bash
python -m pip install numpy
python chebyshev_reciprocal_benchmark.py \
  --B 0.1 --mesh 4x2 --parameters 4 5 6 \
  --theta 4:0.15 5:0.20 6:0.25 \
  --slack-tolerance 1e-4
```

The three theta values above are illustrative smoke-test inputs, not
measurements from the thickness-family FEM model. For a scientific run, replace
them with the corresponding model-derived values
\[
\vartheta_m=\max_q\|\boldsymbol\alpha_{q,m}\|_1
\]
and retain the determinant positivity checks \(d_{0,q}>0\) and
\(\vartheta_{q,m}<1\).

## Interpretation and current boundary

The output's `majorant_slack_upper_bound` is the reciprocal approximation
slack bound \(2\varepsilon_n\). It is **not** the SOS certificate gap
\(100(UB-b_d)/UB\), and `construction_seconds` is not SDP solver time.
The JSON therefore reports `sos_gap_pct: null` and
`sos_runtime_seconds: null` explicitly.

The previous experiment supplied by the researcher imports
`exp4_bernstein_scaling`, `exp8_exchange_u`, and
`exp5b_sos_direct`. Those FEM assembly, exchange, and SOS solver modules are
not present in this repository snapshot; the only existing file in this
experiment directory on the base branch was `q8_volume_cubic.py`. The
benchmark does not invent replacements for those missing structural-model
components or present illustrative theta values as measured data.

Before reporting the requested \(m=4,5,6\), \(B=0.1\), 4x2 mesh SOS gaps
and times, restore the exact model/backend modules and derive each
\(\vartheta_m\) from its quadrature-point determinant data. Then connect this
kernel to the original assembly and SOS exchange pipeline. The current tests
verify the reciprocal majorant inequalities and fail-closed reporting of
unavailable SOS metrics; they do not certify a structural stiffness bound.

## Validation

```bash
python -m pip install numpy pytest
python -m pytest -q test_chebyshev_reciprocal_benchmark.py
```


## Confirmed Q8 interpretation: B = geometry amplitude

For the Q8 tapered-beam model, the confirmed interpretation is
`B = amplitude`. Thus the first requested case is `m=4, amplitude=0.1`,
on the Q8 mesh `nx=5, ny=2` (the existing Q8 front end requires
`nx` divisible by `m+1`). This is not the generic reciprocal-kernel
smoke test above: its `theta` values must be derived from the exact
quadrature-point determinant data for this precise geometry.

The existing Q8 certificate implementation on branch
`experiment/ffd-sos-certificate` is **not an SOS/Gram-matrix pipeline**.
Its lower bound uses rational-interval reciprocal majorants followed by
exact slab Bernstein subdivision; its upper bound uses interval stiffness
and an approximate-inverse residual enclosure. The certificate entry point
also validates a frozen source artifact with `m=4`, `amplitude=0.30`,
`mesh=[5,2]`, 20 cubic monomials, and 80 free DOFs. It cannot be reused
as evidence for amplitude 0.1 without a newly fitted/rationalized field and
a fresh source artifact. More importantly, it cannot produce the requested
`Gram size`, `K_s-K_m` minimum eigenvalue, or SOS solver runtime.

Consequently, the clean `m=4, amplitude=0.1` SOS comparison remains
**blocked**, not merely unrun. A valid continuation requires restoring or
implementing the actual SOS assembly/exchange/solver backend, generating a
new rationalized Q8 trial field at amplitude 0.1, and independently checking
the resulting Gram PSD and polynomial coefficient residuals. Do not
substitute the Bernstein bracket for an SOS gap, or label its runtime as
SOS time. The historical `0.0015%` value remains unverified until that
same SOS backend reproduces it under the corrected model and cache-free
conditions.
