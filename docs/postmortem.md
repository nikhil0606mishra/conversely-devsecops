# Blameless incident postmortem — fictional case from assignment

## Summary and impact
On the fictional Friday deployment, a frontend build shipped referencing a development-only local API. Video generation broke for customers while signup remained available. The provided scenario records 312 failed generation attempts and credits not yet refunded; it does not say how many distinct users or their exact credit amounts. Do not infer those figures. The failure created a loss of trust, operational support load and possible inaccurate balances. Detection lag was 2 hours 20 minutes from first observed failure to first complaint, and restoration lag was 3 hours 50 minutes from failure to rollback. Times are supplied by the fictional assignment, not observations about a real system.

## Incident timeline (IST)
| Time | Event |
|---|---|
| 10:05 | Frontend deployed manually |
| 10:20 | Generate calls fail, credits deducted |
| 12:40 | First customer complaint |
| 13:30 | Developer identifies incorrect localhost API base |
| 14:10 | Previous frontend restored; reconciliation outstanding |

## Root cause and detection gap
The frontend was built/deployed with a development API base. The browser resolved localhost to the customer's own device, not the production backend. A successful deployment did not check a complete authenticated synthetic generation journey. A backend-only error alert may remain quiet because requests never reached the backend. The synchronous credit deduction coupled acceptance to charge without verifying generation success. No coordinated, monitored rollback or reconciliation process was in place. This is a systems/process failure, not a blame assignment.

## Immediate containment and recovery
1. Stop affected generation/charge path; preserve deployment manifests, build config, audit events and request/job/credit IDs.
2. Roll back to last known-good version and verify same-origin API routing. Test signup **and generation** with isolated fictional account and confirm worker, credits and read-back.
3. Extract the affected time window 10:20–14:10, join invoices/credit ledger against job IDs and authenticated user IDs. Check each unique debit that has no success event; distinguish refunds already issued and retries or duplicate callbacks.
4. Reconcile in a transaction using a unique refund idempotency key per original charge, record original transaction ID, amount, refund reason and timestamp. Dry-run and have finance/operations review counts and totals. Credit only validated failed debits; preserve exact audit totals. Contact affected users, and publish factual status without exposing personal data.
5. Monitor generation and error-rate alerts, verify balances and hold release until synthetic checks pass. Do not assume all 312 attempts represent unique charges or users.

## Prevent recurrence
| Priority | Action | Proposed owner |
|---|---|---|
| P0 | Reject frontend builds with non-relative API configuration; deployment smoke check | Frontend lead |
| P0 | Adopt reserve-on-enqueue / deduct-on-success ledger, unique per-job debit | Backend lead |
| P0 | Check public frontend runtime config and authenticated synthetic journey every minute | SRE |
| P1 | Canary deploy and automatic rollback on failed smoke tests | Platform lead |
| P1 | Add request/job correlation and alert on queue lag/failure ratio | SRE |
| P1 | Scheduled ledger reconciliation and idempotent refund playbook | Finance/engineering |
| P2 | Review on-call handover and incident communications | Operations |

## Prevention in this prototype
Public API base validation is surfaced by a protected monitoring snapshot checked every 15 s when the monitor runs; a local deliberately bad configuration fired the alert. A production synthetic journey must be run against the actual externally served frontend, not just backend config. SQLite transactions reserve and deduct credits atomically with job state; expired worker leases reconcile reservations. CI gates are configured but must run in a real environment. An operator must investigate alerts and use versioned deployment rollback. This report is fictional and no real customer refund has occurred.
