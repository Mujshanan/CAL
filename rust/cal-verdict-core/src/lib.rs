#![no_std]
//! Pure deterministic verdict resolution for CAL.
//! No I/O, clock, randomness, persistence, cryptography, solver integration,
//! networking, or ambient authority is permitted in this kernel.

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum CheckStatus {
    Ok,
    Violated,
    Indeterminate,
    /// Input adapter uses this for an unrecognized status token.
    Unknown,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Verdict {
    Pass,
    Fail,
    Abstain,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct CheckOutcome<'a> {
    pub check_id: &'a str,
    pub status: CheckStatus,
}

/// Resolve mandatory checks with fail-closed CAL semantics.
///
/// An empty required set abstains. Each required check must occur exactly once.
/// Unexpected or duplicate outcomes abstain. Unknown or indeterminate statuses
/// abstain. A violation yields FAIL unless any abstention condition exists.
/// PASS requires complete, exact coverage with every status OK.
///
/// Duplicate required identifiers have set semantics, matching Python's
/// frozenset(required_checks) behavior.
pub fn resolve_verdict(
    required_checks: &[&str],
    outcomes: &[CheckOutcome<'_>],
) -> Verdict {
    if required_checks.is_empty() {
        return Verdict::Abstain;
    }

    let mut i = 0;
    while i < outcomes.len() {
        let mut j = i + 1;
        while j < outcomes.len() {
            if outcomes[i].check_id == outcomes[j].check_id {
                return Verdict::Abstain;
            }
            j += 1;
        }
        i += 1;
    }

    i = 0;
    while i < outcomes.len() {
        if !required_checks.contains(&outcomes[i].check_id) {
            return Verdict::Abstain;
        }
        i += 1;
    }

    let mut has_violation = false;
    for required in required_checks {
        let mut found = false;
        for outcome in outcomes {
            if outcome.check_id == *required {
                found = true;
                match outcome.status {
                    CheckStatus::Ok => {}
                    CheckStatus::Violated => has_violation = true,
                    CheckStatus::Indeterminate | CheckStatus::Unknown => {
                        return Verdict::Abstain;
                    }
                }
            }
        }
        if !found {
            return Verdict::Abstain;
        }
    }

    if has_violation {
        Verdict::Fail
    } else {
        Verdict::Pass
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn abstention_precedes_failure() {
        let required = ["geometry", "stability"];
        let outcomes = [
            CheckOutcome {
                check_id: "geometry",
                status: CheckStatus::Violated,
            },
            CheckOutcome {
                check_id: "stability",
                status: CheckStatus::Indeterminate,
            },
        ];
        assert_eq!(resolve_verdict(&required, &outcomes), Verdict::Abstain);
    }

    #[test]
    fn duplicate_required_ids_have_set_semantics() {
        let required = ["geometry", "geometry"];
        let outcomes = [CheckOutcome {
            check_id: "geometry",
            status: CheckStatus::Ok,
        }];
        assert_eq!(resolve_verdict(&required, &outcomes), Verdict::Pass);
    }
}
