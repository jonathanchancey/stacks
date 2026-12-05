# kanidm upgrade restore

these fixtures are outside flux. use them while the live server still runs the
image pinned in [verify.yaml](verify.yaml). confirm the managed volsync source
completed a fresh backup, then set `KANIDM_RESTORE_AS_OF` to a utc timestamp just
after that backup. run from the repository root with the bastille context.

```sh
kubectl --context bastille create -f tools/resources/kanidm/restore-pvc.yaml
jq -n --arg time "${KANIDM_RESTORE_AS_OF:?set the restore cutoff}" \
  '{spec:{kopia:{restoreAsOf:$time}}}' |
  kubectl patch --local -f tools/resources/kanidm/restore.yaml --type merge --patch-file /dev/stdin -o yaml |
  kubectl --context bastille create -f -
```

wait for the destination's `status.lastManualSync` to equal
`kanidm-upgrade-restore` and its latest sync to finish. record the selected kopia
snapshot identifier from the mover in the private recovery record. verify the
restored database opens with the old server:

```sh
kubectl --context bastille create -f tools/resources/kanidm/verify.yaml
kubectl --context bastille -n auth-system wait job/kanidm-upgrade-verify \
  --for=condition=Complete --timeout=5m
```

the job requires a nonempty restored database, copies it into scratch space, and
opens it with kanidm's offline server configuration test. it uses a generated
test certificate and starts no listener. the isolated claim remains available
through the rollback window.

remove the labeled resources when validation and rollback monitoring finish:

```sh
kubectl --context bastille delete -f tools/resources/kanidm/verify.yaml -f tools/resources/kanidm/restore.yaml
kubectl --context bastille delete -f tools/resources/kanidm/restore-pvc.yaml
```
