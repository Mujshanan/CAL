# Two-atom endpoint opening: exact Jacobian and tangent audit

**Scope:** research-only symbolic audit of the lower endpoint of the two-atom continuation. No CAL runtime, API, contract, or compatibility changes.

## Endpoint system

Use the six reduced equations in variables
`x=(A,B,N,mu,a_plus,a_minus)` and parameter `delta`:

```
F1 = (A-B)(a_minus-a_plus-mu+1) + delta*(mu-a_minus)
F2 = A*a_plus + B + N*(mu-a_minus) - 1
F3 = A*(a_minus-mu+1) - B - N*(a_minus+1) - delta + mu + 1
F4 = (A-B)*(mu-1) + delta*(1-a_minus) + 2*mu - 2
F5 = -A^2 + A*N + A*delta + A + B*N - B - 4*N - delta + 3
F6 = -A^2 + 2*A*B + 2*A*N + A*delta - N^2 - N*delta
```

The endpoint is parameterized by the unique root
```
R(b) = 4*b^4 - 8*b^3 - 11*b^2 - 3*b + 9 = 0,
0.688829199973 < b < 0.688829199974,
```
with
```
A0 = (4*b^3 - 10*b^2 - 6*b + 9)/6
B0 = b
N0 = 3/2 - b
mu0 = 1
a_plus0 = a_minus0 = 3/(2*b^2*(5-2*b))
delta0 = 0.
```

## Exact Jacobian determinant

Symbolic differentiation of the six equations and substitution of the endpoint gives
```
det(F_x) =
 -b^2*(2*b-5)*(2*b+1)
 *(4*b^3-10*b^2-12*b+9)
 *(4*b^3-10*b^2-12*b+21)
 *(8*b^5-44*b^4+48*b^3+36*b^2-18*b+27)/972.
```

The rational isolating interval gives the factor signs
```
b > 0; 2*b+1 > 0; 2*b-5 < 0;
4*b^3-10*b^2-12*b+9 < 0;
4*b^3-10*b^2-12*b+21 > 0;
8*b^5-44*b^4+48*b^3+36*b^2-18*b+27 > 0.
```
Hence `det(F_x)<0`; the endpoint Jacobian is nonsingular. Its numerical value is approximately `-4.0898585584528288`.

## Exact endpoint tangent

The implicit tangent is
```
x'(0) = -F_x(x0,0)^(-1) * F_delta(x0,0).
```
Symbolic elimination gives the two degenerate dual-margin derivatives
```
m1 = 1 - mu - a_plus + a_minus
m4 = 1 - mu

m1'(0) = -3*(2*b+1)*(2*b^2-6*b+3)
         / (b^2*(2*b-5)*(4*b^3-10*b^2-12*b+9))

m4'(0) =  3*(2*b+1)*(2*b^2-6*b+3)
         / (b^2*(2*b-5)*(4*b^3-10*b^2-12*b+21)).
```

On the isolating interval, `2*b^2-6*b+3<0`; the factor signs above imply
```
m1'(0) > 0,  m4'(0) > 0.
```
Numerically:
- `m1'(0) = 0.282466547957982...`
- `m4'(0) = 0.0821416255498933...`

The full numerical tangent, in the coordinate order `(A,B,N,mu,a_plus,a_minus)`, is
```
( 0.2373172785158373,
 -0.3508495198893651,
 -0.1232563984257762,
 -0.0821416255498933,
 -0.6782000081681876,
 -0.4778750857600990 )
```

At the endpoint `m1=m4=0`; the other two slope margins are `m2=a_plus>0` and `m3=1-a_minus>0`. The kink margins `m5=-phi(1)` and `m6=phi(2)` agree and are positive:
```
m5 = m6 = (2*b+1)*(2*b^2-6*b+3)/(4*b^2*(2*b-5))
     = 0.0636361527211742... .
```

By the implicit-function theorem, the branch is locally unique and smooth. The positive first derivatives imply that all six dual margins are strictly positive for sufficiently small `delta>0`. This is a qualitative local result: no explicit rational neighborhood or uniform derivative enclosure has yet been computed.

## Two-atom residual contact identity

For
```
D = B+N+delta, E=D+1-A, T_plus=A+B, T_minus=D+N-A,
phi(h)=K(h)-lambda-mu*(4-h)
       -a_plus*(T_plus-h)_+ + a_minus*(T_minus-h)_+,
```
under the ordering `T_plus<D<2<T_minus<E`, direct piecewise evaluation gives
```
phi(D)-phi(E) = -F3.
```
Thus `F3=0` and the `E)-switching contact `phi(E)=tau` imply the missing contact `phi(D)=tau`. This is an exact algebraic identity conditional on the stated breakpoint ordering.

The corrected topology is
```
0 < A < B < T_plus < 1 < C < D < 2 < T_minus < E < F < 4.
```
The residual slopes are
```
(0,T_plus): mu-1+a_plus-a_minus
(T_plus,1): mu-1-a_minus
(1,2): mu-a_minus
(2,T_minus): mu-1-a_minus
(T_minus,4): mu-1.
```
The two kink checks are `phi(1)+tau <= 0` and `phi(2)-tau >= 0`, together with the slope signs, switching contacts, multiplier signs, and strict ordering. This establishes the finite dual-feasibility reduction under those hypotheses; it does not establish those hypotheses uniformly along the branch.

## Evidence classification

- **PROVED (symbolic):** determinant factorization; endpoint nonsingularity from the isolating interval; exact formulas and signs of `m1'(0)` and `m4'(0)`; local right-opening of the two degenerate margins; identity `phi(D)-phi(E)=-F3`.
- **VERIFIED NUMERICAL:** endpoint tangent coordinates and decimal evaluations.
- **CONDITIONAL:** full two-atom dual certificate, conditional on strict ordering, multiplier signs, state feasibility, and all branch inequalities.
- **OPEN:** explicit rational `delta)-neighborhood with interval derivative bounds; independent interval continuation over the entire two-atom branch; first-hit/transition isolation; global low-`Gamma` optimality.
- **ABSTAIN:** do not treat stored Krawczyk margins as independently reproduced. Preserve the one-atom archive quarantine and its original SHA-256.

## Validation and provenance

The symbolic equations, Jacobian, determinant, tangent solve, and margin derivatives were independently reconstructed with exact symbolic differentiation. Decimal values were evaluated at the isolated quartic root. This is not a proof-assistant checked result and is not a substitute for a full outward-rounded interval continuation.

The preceding PR head `00764ee553e6309b8a28bd89a34fe40c7a1661f1` had CI run `52243354266` (run 1366) completed successfully: Lean proof build, Python 3.11/3.12 tests and lint, repository-wide conformance, and Tessera sidecar compatibility. This CI result predates the documentation commit adding this file; the updated PR must receive its own CI run.

The quarantined one-atom archive hash remains unchanged:
`29162705212497340b7e0a8eccb58d9ed7291e4e357cb5f753db8223be2e9d82`.

No runtime/API/contract/compatibility files are changed.
