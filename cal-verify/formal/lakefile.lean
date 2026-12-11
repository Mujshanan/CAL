import Lake
open Lake DSL

package calVerifyFormal where
  version := v!"0.1.0"

require mathlib from git
  "https://github.com/leanprover-community/mathlib4" @ "v4.19.0"

lean_lib CalVerifyFormal
