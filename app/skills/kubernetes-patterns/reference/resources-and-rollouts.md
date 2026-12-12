# Resources and Rollouts

Covers the failure modes **resource starvation** and **fragile rollouts**.

## Requests and limits

- Every container sets `requests.cpu` and `requests.memory`. The scheduler places
  pods by requests; without them a node is overcommitted and the pod is the first
  evicted (QoS class `BestEffort`).
- Set `limits.memory`. A container over its memory limit is OOM-killed, which is
  better than taking the node's memory from its neighbours.
- CPU limits throttle even when the node is idle. A common choice is a CPU request
  without a CPU limit for latency-sensitive services, and a CPU limit for batch work
  or noisy tenants. State which one you chose and why.
- QoS: requests equal to limits for CPU and memory in every container gives
  `Guaranteed` (evicted last); any request gives `Burstable`; none gives
  `BestEffort`.
- Size from measurement (metrics-server, Prometheus, VPA in recommendation mode),
  not from a guess copied between services.
- A namespace shared by teams gets a `ResourceQuota` and a `LimitRange` with
  defaults, so a manifest without requests still gets some.

## Availability

- Production runs at least two replicas, spread across nodes and zones:

```yaml
topologySpreadConstraints:
  - maxSkew: 1
    topologyKey: topology.kubernetes.io/zone
    whenUnsatisfiable: ScheduleAnyway
    labelSelector:
      matchLabels:
        app.kubernetes.io/name: api
```

- A `PodDisruptionBudget` (`policy/v1`) keeps replicas up during node drains:
  `maxUnavailable: 1` for most services. `minAvailable` equal to the replica count
  (or `minAvailable: 1` with one replica) blocks every drain and stalls cluster
  upgrades. An empty `selector: {}` in `policy/v1` selects every pod in the
  namespace.
- A HorizontalPodAutoscaler (`autoscaling/v2`) owns `replicas`. Leave `replicas` out
  of the Deployment it targets, or every `kubectl apply` or GitOps sync resets the
  count.

## Probes

| Probe | Answers | Failure does |
|---|---|---|
| `startupProbe` | Has the process finished starting? | Holds back the other probes; restarts after `failureThreshold` |
| `readinessProbe` | Should this pod get traffic now? | Removes the pod from Service endpoints, no restart |
| `livenessProbe` | Is the process stuck beyond recovery? | Restarts the container |

- A slow start gets a `startupProbe`, not a long `initialDelaySeconds` on liveness.
- Liveness checks the process itself. A liveness probe that calls the database
  restarts every replica when the database blips, turning a dependency outage into
  a crash loop. Dependency checks belong in readiness, if anywhere.
- Readiness and liveness use different endpoints or thresholds; identical probes
  restart pods that only needed to stop taking traffic.
- Give probes a `timeoutSeconds` the endpoint meets under load (default 1 second).

## Rolling updates

```yaml
strategy:
  type: RollingUpdate
  rollingUpdate:
    maxSurge: 25%
    maxUnavailable: 0      # keep full capacity during the rollout
minReadySeconds: 10
revisionHistoryLimit: 5
progressDeadlineSeconds: 600
```

- `Recreate` only when two versions cannot run side by side (a single-writer
  volume, an incompatible schema), and say so.
- Database migrations run as a separate Job or a Helm hook before the new version,
  and stay backward compatible with the version still running (expand, then
  contract).
- Config changes roll the pods only when the pod template changes: a
  `configMapGenerator` hash suffix (Kustomize) or a `checksum/config` annotation
  (Helm).

## Graceful shutdown

On termination the pod gets SIGTERM while endpoint removal propagates in parallel,
so new requests can still arrive for a few seconds.

- The process handles SIGTERM: stop accepting, finish in-flight work, exit.
- A short `preStop` delay (for example `exec: {command: ["sleep", "5"]}`, or the
  built-in `sleep` action where the cluster supports it) lets load balancers stop
  sending traffic first. The image needs a `sleep` binary for the `exec` form.
- `terminationGracePeriodSeconds` (default 30) covers the delay plus the longest
  request or job step.

## Jobs and CronJobs

- `batch/v1` for both. Set `backoffLimit`, `activeDeadlineSeconds` and
  `ttlSecondsAfterFinished` so failed jobs stop and finished ones are cleaned up.
- CronJob: `concurrencyPolicy: Forbid` unless runs may overlap,
  `startingDeadlineSeconds` so a missed schedule does not fire late, and a
  `timeZone` field instead of guessing the controller's zone.
- Make the job idempotent: a pod can be retried after doing part of its work.

## StatefulSets

- A headless Service (`clusterIP: None`) named in `serviceName` gives each pod a
  stable DNS name.
- `volumeClaimTemplates` create one PersistentVolumeClaim per replica. Deleting the
  StatefulSet keeps the claims by default; deleting a claim deletes its data when
  the StorageClass `reclaimPolicy` is `Delete`.
- Back up stateful data outside the cluster and test the restore. A database in a
  StatefulSet is an operational commitment; a managed database is often cheaper.
