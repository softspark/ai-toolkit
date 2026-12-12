# Workload Security: Pod Defaults and Privileges

Covers the failure modes **insecure workload defaults** and **privilege sprawl**.
Source of truth: the Pod Security Standards and RBAC pages on kubernetes.io.

## Pod Security Standards

Three levels: `privileged` (no restrictions), `baseline` (blocks known privilege
escalations), `restricted` (current hardening practice). Target `restricted` for
application workloads; only node agents and some operators need `baseline` or
`privileged`, and they get a namespace of their own.

A container passes `restricted` when:

- `runAsNonRoot: true` (pod or container level) and `runAsUser` is not 0
- `allowPrivilegeEscalation: false`
- `capabilities.drop: ["ALL"]`, adding back at most `NET_BIND_SERVICE`
- `seccompProfile.type` is `RuntimeDefault` or `Localhost` (unset is rejected)
- no `privileged`, `hostNetwork`, `hostPID`, `hostIPC`, `hostPath` volumes or
  `hostPort`
- volumes are only `configMap`, `csi`, `downwardAPI`, `emptyDir`, `ephemeral`,
  `persistentVolumeClaim`, `projected` or `secret`

Not required by the standard but expected: `readOnlyRootFilesystem: true` with an
`emptyDir` mounted where the process writes (`/tmp`, a cache directory).

```yaml
spec:
  automountServiceAccountToken: false   # unless the pod calls the API server
  securityContext:
    runAsNonRoot: true
    runAsUser: 10001
    runAsGroup: 10001
    fsGroup: 10001
    seccompProfile:
      type: RuntimeDefault
  containers:
    - name: api
      securityContext:
        allowPrivilegeEscalation: false
        readOnlyRootFilesystem: true
        capabilities:
          drop: ["ALL"]
      volumeMounts:
        - name: tmp
          mountPath: /tmp
  volumes:
    - name: tmp
      emptyDir: {}
```

The image must run as that UID. An image built `USER root` fails at start with
`runAsNonRoot` rather than running as root; fix the image, not the policy.

## Enforce it per namespace

Pod Security Admission is built in (PodSecurityPolicy was removed in 1.25):

```yaml
apiVersion: v1
kind: Namespace
metadata:
  name: shop
  labels:
    pod-security.kubernetes.io/enforce: restricted
    pod-security.kubernetes.io/enforce-version: latest
    pod-security.kubernetes.io/warn: restricted
    pod-security.kubernetes.io/audit: restricted
```

To tighten an existing namespace, set `warn` and `audit` first, read the warnings,
fix the workloads, then set `enforce`. Rules beyond the standard (allowed registries,
required labels, no `:latest`) belong in Kyverno or OPA Gatekeeper policies.

## RBAC least privilege

- One ServiceAccount per workload. The `default` ServiceAccount gets no bindings.
- `Role` and `RoleBinding` in the workload's namespace; a `ClusterRole` only for
  cluster-scoped resources or a reusable rule set bound per namespace.
- Name verbs and resources. No `"*"` in `verbs`, `resources` or `apiGroups` outside
  of a break-glass admin role.
- Verbs that grant more than they say: `get`/`list`/`watch` on `secrets` reveals
  every secret in scope; `create` on `pods` (or Deployments, Jobs) lets the creator
  run as any ServiceAccount in the namespace; `escalate`, `bind` and `impersonate`
  bypass RBAC itself; `patch` on `nodes` or `namespaces` can change admission labels.
- No `ClusterRoleBinding` to `cluster-admin` for an application or a CI identity.
  CI deploys with a namespaced role limited to the kinds it applies.
- Check: `kubectl auth can-i --list --as=system:serviceaccount:<ns>:<sa> -n <ns>`.

## Secrets

- A Secret is base64, not encryption. Enable encryption at rest on the API server
  (managed clusters: the provider's KMS option) and restrict who can read Secrets.
- Never commit a Secret manifest with real values. Use an external secret operator,
  the Secrets Store CSI driver, or Sealed Secrets / SOPS for git-stored encrypted
  values.
- Prefer mounting a Secret as a file over `env`: environment variables leak into
  crash dumps, `kubectl describe` of some controllers and child processes.
- Cloud credentials come from workload identity (EKS Pod Identity or IRSA, GKE
  Workload Identity Federation, AKS Workload ID), never from a long-lived key in a
  Secret.

## Images

- Pin by version tag at least, by digest (`image@sha256:...`) for production.
  `:latest` with `imagePullPolicy: IfNotPresent` runs whatever each node cached.
- Pull from a registry you control or mirror; add `imagePullSecrets` on the
  ServiceAccount rather than on every pod.
- Scan images in CI and admit only signed or scanned images where a policy engine
  is available.
