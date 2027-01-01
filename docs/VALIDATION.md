# Reading an invoice decision

An accounts payable reviewer needs to know **what failed, what could not
be checked, and whether any order balance changed**. These are different
questions. In the invoice view, expand **Validation results**. Compare the
first failed rule with the original PDF and order before acting.

- **01 on a fresh ledger:** R26 is skipped because there are fewer than five
  earlier approvals. R30 passes only after the debit is recorded. Approval
  means eligible for AP processing, never payment.
- **07:** the price exceeds tolerance. R16 fails. R30 is skipped because
  nothing was posted. A skipped posting is not a successful balance check.
- **A duplicate upload:** R07 can detect an already approved PDF even when
  the reader cannot extract the invoice number. A missing number does not
  prove the document is unique. R08 cannot assess the business key without it.

## Persisted results

Read `GET /api/v1/invoices/{id}/evidence` in the invoice's workspace.
New financial decisions store one `validation` row per rule in ID order.
Do not infer outcomes from the number of green observations in `checks`.

- `rule`, `title`, `rule_version`, `policy_version` and `evaluated_at`
  identify the control and its evaluation time (Unix seconds).
- `outcome` is PASS, FAIL or SKIPPED. See `reason`, `skip_reason`,
  `depends_on`, `unmet_dependencies` and `mandatory`. An independent check
  can still run after a failure. One failed line wins over successful lines;
  checking only part of a required set cannot establish a pass.
- `actual`, `expected`, `units`, `source` and `sources` describe the comparison.
  For a skip the actual value is null. An observation can be qualitative.
  `observations` gives zero-based indices into **that decision's** `checks`
  for line, component, order and receipt facts. A single skipped result may
  still have partial observations.
- `evidence` points to available original fields, pages and boxes. A changed
  reading may be marked `differs_from_reading`. Page scans list
  `scanned_pages`; a text screen is not a precise bounding box or independent
  verification. Do not send private evidence to a tracing or support endpoint.
- Rechecks capture a new decision and keep the earlier results in
  `prior_reviews`. Older decisions without this contract are not reconstructed
  against today's policy or balances. Technical failures are not AP decisions.

## What each rule checks

| Rule | What must be true | Depends on |
| --- | --- | --- |
| R01 · Document validity | Readable invoice with supported source evidence | — |
| R02 · Invoice number | Non-empty normalized business key | — |
| R03 · Invoice date | Valid ISO calendar date | — |
| R04 · Payable amount | Positive payable in declared currency | — |
| R05 · Approved vendor | One approved supplier | — |
| R06 · Supplier identifiers | Printed and submitted identifiers corroborate the supplier | R05 |
| R07 · Exact PDF duplicate | No approved file with the same digest | — |
| R08 · Business duplicate | No live invoice with this normalized key | R02 R05 |
| R09 · Lookalike number | No lookalike number for the same date, currency and total | R08 |
| R10 · Order selection | One supported order per line | R02 R05 R06 R08 |
| R11 · Order status | Open; when register dates are supplied, valid_from ≤ invoice date < valid_until. Check again under lock. | R10 |
| R12 · Order supplier | Same supplier on every order | R05 R10 |
| R13 · Currency | Supported currency shared by every order | R10 |
| R14 · Product identity | Unique supported products or explicit components | R10 R12 |
| R15 · Available quantity | One positive claim within available units | R14 |
| R16 · Price variance | Within tolerance; exact component sum for bundles | R14 |
| R17 · Line arithmetic | Positive quantity times price equals net | — |
| R18 · Subtotal | Sum of positive line amounts equals net | — |
| R19 · Tax | Declared tax equals tax on net under a single basis | — |
| R20 · Discount | No unreconciled invoice discount | — |
| R21 · Other charges | No unallocated extra charges | — |
| R22 · Gross total | Payable equals net plus reconciled tax | — |
| R23 · Outstanding net | Positive net within each line and order limit | R10 R12 R14 |
| R24 · Cumulative units | Prior usage plus all requested units within order quantity | R14 |
| R25 · Bundle allocation | Each component matched and allocated exactly once | R14 R18 |
| R26 · Historical anomaly | Within historical range or independently confirmed | R05 |
| R27 · Approval authority | Automatic threshold or independent authorised sign-off | R04 |
| R28 · Payment change | No unresolved payment-detail change | — |
| R29 · Revision consistency | New key or explicit link to a rejected predecessor with no active version | R02 R05 |
| R30 · Transactional recheck | Every allocation reconciles and posts atomically | R01–R29 (applicable controls) |

## Approval boundary

1. The deterministic worker, not a model, checks the source, supplier and PO
   against current workspace facts. It evaluates monetary rules with decimals.
   INR, USD, EUR and GBP use two places, JPY zero and KWD three, half-up.
   Unit price tolerance is inclusive, 2% by default. Bundles require exact
   component prices. Neither tolerance nor reviewer confirmation adds capacity.
2. R20, R21 and R28 screen the original source for supported phrases. Flagged
   invoice-level adjustments or changed payment instructions remain on hold;
   these controls do not allocate arbitrary charges or query a bank master.
   A negative or credit document is not an ordinary positive invoice.
3. With at least five previous approvals for the supplier and currency, R26
   flags absolute deviations from the median greater than the larger of four
   median absolute deviations and half the median. A reviewer can confirm an
   anomaly. With less history R26 may be skipped, not scored as a pass.
   R27 requires manager confirmation at or above INR 1,000,000 or outside
   the INR schedule. Reviewer permissions and limits still apply. No FX guess.
4. A missing mandatory observation prevents a proposed approval from spending.
   If the locked register and SQL lookup conflict, R10 fails. R30 separates
   a held transaction from failed reconciliation and confirmed posting.
   A missing final receipt-count observation aborts the transaction. No
   debit, allocation or approval notification survives the rollback.

See [posting and reconciliation](RECONCILIATION.md). Run
`python -m pytest -q tests/test_validation.py tests/test_writers.py` for
synthetic approval, review, rejection, rollback and contention examples.
