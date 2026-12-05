Review the update against the deployed configuration and the versions
it crosses. Post an inline finding when merging can cause a concrete
failure, data loss, security regression, or loss of a working rollback.
Explain what changed, what is affected here, and the smallest fix or
pre-merge check that would address it. Cite the diff, rendered manifests,
or upstream evidence. If the impact depends on live state, say what
needs checking instead of assuming it.

Put routine readiness and smoke checks in the summary when useful.
Keep the summary short and avoid repeating findings there. Keep
pre-existing issues, unrelated cleanup, general hardening, and
documentation polish out of the update review.

Group findings with the same cause. On subsequent reviews, update
existing findings and raise a new one only for a distinct risk that
meets the same standard. A normal restart or a major version number
alone does not establish a rollout problem.
