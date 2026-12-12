# API Drift

Covers the failure mode **API drift**: manifests written from old examples against
APIs the target cluster no longer serves. Training data holds years of pre-1.22
YAML, so check every `apiVersion` against the cluster version floor.

## Removed API versions

From the Kubernetes Deprecated API Migration Guide:

| Kind | Removed version | Use | Since | Not served from |
|---|---|---|---|---|
| Ingress | `extensions/v1beta1`, `networking.k8s.io/v1beta1` | `networking.k8s.io/v1` | 1.19 | 1.22 |
| IngressClass | `networking.k8s.io/v1beta1` | `networking.k8s.io/v1` | 1.19 | 1.22 |
| CronJob | `batch/v1beta1` | `batch/v1` | 1.21 | 1.25 |
| PodDisruptionBudget | `policy/v1beta1` | `policy/v1` | 1.21 | 1.25 |
| PodSecurityPolicy | `policy/v1beta1` | Pod Security Admission | 1.23 | 1.25 |
| HorizontalPodAutoscaler | `autoscaling/v2beta2` | `autoscaling/v2` | 1.23 | 1.26 |
| FlowSchema, PriorityLevelConfiguration | `flowcontrol.apiserver.k8s.io/v1beta2` | `flowcontrol.apiserver.k8s.io/v1` | 1.29 | 1.29 |

Deployments, DaemonSets, StatefulSets and ReplicaSets are `apps/v1` (the
`extensions/v1beta1` and `apps/v1beta*` versions went in 1.16). For a cluster newer
than this table, read the current migration guide on kubernetes.io rather than
trusting memory.

## Field changes that come with the new versions

- Ingress `networking.k8s.io/v1`: `spec.backend` became `spec.defaultBackend`,
  `serviceName`/`servicePort` became `service.name` and `service.port.number` (or
  `.name`), and `pathType` is required.
- HPA `autoscaling/v2`: `targetAverageUtilization` became
  `target: {type: Utilization, averageUtilization: N}` under a `resource` metric.
- PDB `policy/v1`: an empty `selector: {}` now selects every pod in the namespace
  (in `v1beta1` it selected none).
- `apps/v1` workloads require `spec.selector`, and it is immutable after creation.

## Finding drift

- `kubeconform -strict -kubernetes-version <x.y.z>` fails a manifest whose
  `apiVersion` or fields the target version does not have. `-strict` also rejects
  unknown fields, which catches misspelled keys Kubernetes would silently drop.
- `kubectl apply --dry-run=server` against the real cluster is the final word; it
  also runs admission (Pod Security, policy engines, webhooks).
- The API server reports deprecated requests in the
  `apiserver_requested_deprecated_apis` metric and as warnings on `kubectl` output.
- Rendered output matters, not the template: run the checks on `helm template` or
  `kubectl kustomize` output, since a chart can pick its `apiVersion` from
  `.Capabilities`.

## Tooling drift

- `kubectl` supports one minor version of skew with the API server in each
  direction. An old client produces old defaults and misses new fields.
- Helm 4 renamed `--atomic` to `--rollback-on-failure` and `--force` to
  `--force-replace`; the old flags still work with a deprecation warning.
- CRD-based tools (cert-manager, Argo CD, Gateway API, Prometheus Operator) version
  their own APIs. Check the CRD versions installed in the cluster
  (`kubectl api-resources`, `kubectl get crd <name> -o yaml`) before writing their
  resources.
