# pull request checks

[ci.yaml](ci.yaml) runs the required `ci` check on every pull request.
[ci-changes.py](../../tools/scripts/ci-changes.py) selects the jobs for each
change. if a selected job fails or stops early, `ci` fails.

## inspect a manifest change

[ci-diff.sh](../../tools/scripts/ci-diff.sh) renders the full tree at the
merge base and the pull request head. both renders need the shared chart
sources. the artifact contains the resource diff and new images. image checks
query registries without cluster access.

[ci-comment.yaml](ci-comment.yaml) reads the diff as text. it never runs pull
request code. the preview stops at 12,000 bytes. follow the artifact link
for the full diff.

the [rendered checks](../../tools/readme.md#validate-manifests) try chart crd
schemas first, then kubernetes schemas, then home-operations schemas.
the report lists missing schemas and excludes those resources from the
validated total.

## require ci

once the workflow exists on the default branch, import the
[ci ruleset](../rulesets/ci.json) in the repository settings.
github does not activate the file on commit. use the same name for the
required context and the `ci` job. failed checks must block renovate updates.
