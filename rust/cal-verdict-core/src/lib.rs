#![no_std]
//! Pure deterministic verdict resolution for CAL.
//! External string identifiers must be validated and interned by the adapter.
//! This kernel accepts only compact, copyable identifiers.

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct CheckId(pub u16);

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum CheckStatus {
    Ok,
    Violated,
    Indeterminate,
    Unknown,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Verdict {
    Pass,
    Fail,
    Abstain,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct CheckOutcome {
    pub check_id: CheckId,
    pub status: CheckStatus,
}

/// Resolve mandatory checks with fail-closed CAL semantics.
///
/// Empty required sets, unknown/extra outcomes, missing outcomes, duplicate
/// outcome records, and indeterminate statuses abstain. A determinate
/// violation yields FAIL unless an abstention condition exists. PASS requires
/// exact coverage and all outcomes OK.
///
/// Duplicate required identifiers have set semantics, matching Python's
/// frozenset(required_checks) behavior.
pub fn resolve_verdict(required_checks: &[CheckId], outcomes: &[CheckOutcome]) -> Verdict {
    if required_checks.is_empty() {
        return Verdict::Abstain;
    }

    let mut unexpected_outcome = false;
    let mut outcome_index = 0;
    while outcome_index < outcomes.len() {
        let outcome = outcomes[outcome_index];
        let mut found = false;
        let mut required_index = 0;
        while required_index < required_checks.len() {
            if required_checks[required_index] == outcome.check_id {
                found = true;
            }
            required_index += 1;
        }
        if !found {
            unexpected_outcome = true;
        }
        outcome_index += 1;
    }
    if unexpected_outcome {
        return Verdict::Abstain;
    }

    let mut missing_required = false;
    let mut duplicate_required_outcome = false;
    let mut has_indeterminate = false;
    let mut has_violation = false;
    let mut required_index = 0;
    while required_index < required_checks.len() {
        let required = required_checks[required_index];
        let mut match_count = 0;
        let mut outcome_index = 0;
        while outcome_index < outcomes.len() {
            let outcome = outcomes[outcome_index];
            if outcome.check_id == required {
                match_count += 1;
                match outcome.status {
                    CheckStatus::Ok => {}
                    CheckStatus::Violated => has_violation = true,
                    CheckStatus::Indeterminate | CheckStatus::Unknown => {
                        has_indeterminate = true;
                    }
                }
            }
            outcome_index += 1;
        }
        if match_count == 0 {
            missing_required = true;
        }
        if match_count > 1 {
            duplicate_required_outcome = true;
        }
        required_index += 1;
    }

    if duplicate_required_outcome {
        return Verdict::Abstain;
    }
    if missing_required || has_indeterminate {
        Verdict::Abstain
    } else if has_violation {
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
        let required = [CheckId(1), CheckId(2)];
        let outcomes = [
            CheckOutcome {
                check_id: CheckId(1),
                status: CheckStatus::Violated,
            },
            CheckOutcome {
                check_id: CheckId(2),
                status: CheckStatus::Indeterminate,
            },
        ];
        assert_eq!(resolve_verdict(&required, &outcomes), Verdict::Abstain);
    }

    #[test]
    fn duplicate_required_ids_have_set_semantics() {
        let required = [CheckId(1), CheckId(1)];
        let outcomes = [CheckOutcome {
            check_id: CheckId(1),
            status: CheckStatus::Ok,
        }];
        assert_eq!(resolve_verdict(&required, &outcomes), Verdict::Pass);
    }

    #[test]
    fn extra_identifier_abstains() {
        let required = [CheckId(1)];
        let outcomes = [CheckOutcome {
            check_id: CheckId(2),
            status: CheckStatus::Ok,
        }];
        assert_eq!(resolve_verdict(&required, &outcomes), Verdict::Abstain);
    }

    #[test]
    fn duplicate_outcome_abstains() {
        let required = [CheckId(1)];
        let outcomes = [
            CheckOutcome {
                check_id: CheckId(1),
                status: CheckStatus::Ok,
            },
            CheckOutcome {
                check_id: CheckId(1),
                status: CheckStatus::Ok,
            },
        ];
        assert_eq!(resolve_verdict(&required, &outcomes), Verdict::Abstain);
    }
}
