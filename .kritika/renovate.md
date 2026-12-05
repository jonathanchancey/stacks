check upstream changes between the current and proposed versions
against the settings and consumers this cluster actually uses.
use the ci-rendered flux diff for the current commit when available.
check upstream templates at the pinned versions before making claims
about chart defaults the render does not establish. if the impact
depends on live state, say what needs checking.

post an inline finding when merging can cause a concrete failure, data
loss, security regression, or loss of a working rollback. cite the
change and the affected setting or consumer here, explain the impact,
and give the smallest fix or pre-merge check that addresses it.

put routine readiness and smoke checks in the summary when useful.
keep the summary short and avoid repeating findings there. keep
pre-existing issues, unrelated cleanup, general hardening, and
documentation polish out of the update review.

treat a documented merge prerequisite or deliberate deferral as known.
raise it again only if new evidence shows the change breaks that
condition or exposes a distinct risk. a stated prerequisite still
needs to be met. flag concrete security regressions even when the
pr acknowledges them.

group findings with the same cause and update existing findings on
subsequent reviews. a normal restart or a major version number alone
does not establish a rollout problem.
