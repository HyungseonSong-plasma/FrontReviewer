# FrontReviewer 0.20: label-separated discovery evaluation

The public engine has three distinct audit lanes:

1. Existing active rules, using declared context semantics and executed
   observations.
2. Inactive report-candidate preview, bound to the exact active roster digest
   (no global activation).
3. Explicit project-specific contracts, compiled into a local project scope
   from authored normative requirements (not learned or inferred domain policy).

`benchmark_runner.run_benchmark(manifest, cases, screened=None)` consumes
Principia's sealed manifest and cases. Each case has exactly domain, case,
facts, probes. The runner never accepts labels or reads a truth file. Expected
check slots in the manifest are used for projection, not supplied as facts.
Principia scores sealed prediction receipts separately. Repair requests are
only emitted for observed mismatches, including proof and probe IDs. Rules
are not automatically applied to source and conflict/unobserved cases do not
create repair requests.

Probe evidence can declare a list of measured `preconditions`. Each entry
has id, status (satisfied, not_satisfied, unobserved) and nonempty evidence.
An unestablished prerequisite makes the downstream probe unobserved, even
if a downstream value was present; it does not become a second defect.
This avoids cascading false positives from blocked user actions.

`project_contracts.compile_project_contracts(project_id, contracts)` requires
an explicit product requirement source, rationale, noncircular conditions
and one expected property/value; `audit_project_contracts` checks only
facts with an exact project_scope. Local contracts never change the active
roster or claim generalizable truth.

A label-separated mutation benchmark tests mechanical inference against known
authored fixtures. It does not establish independent blind UX performance,
open-ended HTML interpretation, or real-world user-review reduction. A
project-specific adapter must establish context facts and map actual probe
observations. Browser measurements are separate from simulated state checks.
