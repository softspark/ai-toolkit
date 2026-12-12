---
name: kubernetes-patterns
description: "Kubernetes manifests, Helm and Kustomize reviewed by failure mode: insecure pod defaults, privilege sprawl, resource starvation, fragile rollouts, network exposure, removed APIs. Triggers: Kubernetes, k8s, kubectl, manifest, Deployment, StatefulSet, Helm chart, Kustomize, RBAC, NetworkPolicy, Ingress, probe."
effort: medium
user-invocable: false
allowed-tools: Read
---

# Kubernetes Patterns

Kubernetes accepts most wrong manifests without an error. A Service whose selector
matches no pod deploys and routes to nothing; a NetworkPolicy with a mistyped label
selects nothing and blocks nothing; an `apiVersion` removed three releases ago is
copied from old examples with full confidence. Work through the steps below before
writing YAML, and load only the reference the task needs.

## 1. Capture the context

Write down before generating anything, and state an assumption for every unknown:

- cluster version (the floor that the manifests must support) and distribution
  (EKS, GKE, AKS, k3s, kind, vanilla)
- namespace and environment criticality (dev, staging, prod)
- workload kind (Deployment, StatefulSet, Job, CronJob, DaemonSet)
- delivery method (raw YAML, Helm, Kustomize, GitOps controller)
- admission policy (Pod Security Admission level, Kyverno, OPA Gatekeeper)
- ingress controller, CNI (does it enforce NetworkPolicy?), storage classes

## 2. Name the failure modes in play

| Failure mode | Typical symptom | Reference |
|---|---|---|
| Insecure workload defaults | root user, no `securityContext`, writable root filesystem, host namespaces | [workload-security.md](reference/workload-security.md) |
| Privilege sprawl | `*` verbs or resources in RBAC, `cluster-admin` bindings, default ServiceAccount token mounted everywhere, secrets in env literals | [workload-security.md](reference/workload-security.md) |
| Resource starvation | no requests or limits, no PodDisruptionBudget, one replica in prod | [resources-and-rollouts.md](reference/resources-and-rollouts.md) |
| Fragile rollouts | liveness probe that kills a slow start, `:latest` tags, no `maxUnavailable`, no graceful shutdown | [resources-and-rollouts.md](reference/resources-and-rollouts.md) |
| Network exposure | `LoadBalancer` or `NodePort` for an internal service, no default-deny policy, selector or port mismatch | [network-exposure.md](reference/network-exposure.md) |
| API drift | removed `apiVersion`, renamed fields, flags of an old `kubectl` | [api-drift.md](reference/api-drift.md) |

A review usually touches two or three modes. Name them in the answer.

## 3. Propose the fix with its risk

For each change say why it addresses the failure mode, what can still go wrong at
deploy time or at runtime, and how it is checked and rolled back.

## 4. Generate the artifacts

- Labels: `app.kubernetes.io/name`, `app.kubernetes.io/instance`,
  `app.kubernetes.io/version`, `app.kubernetes.io/component`,
  `app.kubernetes.io/part-of`. Selectors use a stable subset (name and instance),
  never the version, because a Deployment's `spec.selector` is immutable.
- Every container has a `securityContext` that passes the `restricted` Pod Security
  Standard, requests, a memory limit, readiness and liveness probes, and an image
  pinned to a version tag or digest.
- Ship the companions a workload needs: ServiceAccount, Role and RoleBinding,
  NetworkPolicy, PodDisruptionBudget, HorizontalPodAutoscaler where load varies.
- Secrets come from a Secret, an external secret operator or a CSI driver, never a
  literal in a manifest or values file committed to git.

### Helm

- Defaults in `values.yaml` are the safe production values; a dev override relaxes
  them, not the other way round.
- Template labels through one helper (`_helpers.tpl`) so selectors and labels never
  drift apart.
- Add `checksum/config` annotations for ConfigMaps and Secrets the pod reads, so a
  config change rolls the pods.
- Render and validate: `helm lint`, `helm template ... | kubeconform -strict`.
  `helm upgrade --install --rollback-on-failure` (Helm 4; `--atomic` in Helm 3,
  deprecated in 4) rolls back a failed release by itself and waits for readiness.

### Kustomize

- A `base/` with the shared resources, one overlay per environment. Patch only what
  differs; an overlay that rewrites half the base is a second base.
- Use `images:` to pin tags per overlay and `configMapGenerator` so the generated
  name hash rolls the pods on a change.
- Render and validate: `kubectl kustomize overlays/prod | kubeconform -strict`.

## 5. Validate before calling it done

| Check | Command |
|---|---|
| Schema for the target version | `kubeconform -strict -kubernetes-version <x.y.z> -summary <files>` (add `-schema-location` for CRDs) |
| The API server accepts it | `kubectl apply --dry-run=server -f <files>` |
| What changes in the cluster | `kubectl diff -f <files>` |
| Pod Security level | label a test namespace `pod-security.kubernetes.io/enforce=restricted` and apply with `--dry-run=server` |
| Cross-resource consistency | Service `selector` matches pod labels; Service `targetPort` matches a `containerPort` name or number; NetworkPolicy selectors match real labels; PDB selector matches the workload |
| Policy engine | `kyverno apply` or `gator test` against the cluster's policies |

A check whose tool is not installed is reported as skipped, never as passed. Never
recommend applying to production without a reviewed `kubectl diff` and an explicit
approval.

## 6. Output contract

Every answer that changes manifests ends with:

1. Assumptions and the cluster version floor
2. Failure modes addressed
3. The change and its trade-offs
4. Validation steps (from the table above)
5. Rollback: `kubectl rollout undo deployment/<name>` (with `--to-revision`),
   `helm rollback <release> <revision>`, or reverting the GitOps commit; and what
   cannot be rolled back (a deleted PersistentVolumeClaim, a migrated database)

## When NOT to Load

- Dockerfiles and Compose: use `docker-devops`
- CI/CD pipelines that deploy to a cluster: use `ci-cd-patterns`
- Metrics, logs and tracing design: use `observability-patterns`
- Writing Terraform or Ansible for the cluster itself: use the `devops-implementer` agent
