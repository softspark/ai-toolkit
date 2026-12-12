# Network Exposure

Covers the failure mode **network exposure**: what can reach a workload and what it
can reach.

## Service types

| Type | Reachable from | Use for |
|---|---|---|
| `ClusterIP` (default) | Inside the cluster | Almost every service |
| Headless (`clusterIP: None`) | Inside, per-pod DNS | StatefulSets, client-side balancing |
| `NodePort` | Every node's IP on a high port | Rarely; it opens the port on all nodes |
| `LoadBalancer` | Outside, through a cloud load balancer | The ingress or gateway controller itself, or a deliberate public endpoint |
| `ExternalName` | DNS alias | Pointing at an external host by name |

An internal API exposed as `LoadBalancer` is public on the internet by default on
most clouds. Expose HTTP through one ingress or gateway and keep services
`ClusterIP`. On a cloud load balancer that must stay private, use the provider's
internal-load-balancer annotation and say which.

## Cross-resource consistency

Kubernetes does not reject these; check them by hand or with a policy:

- Service `spec.selector` matches the pod template labels (not the Deployment's
  own labels). `kubectl get endpointslices -l kubernetes.io/service-name=<svc>`
  shows an empty list when it does not.
- Service `targetPort` matches a `containerPort` number, or a named port
  (`name: http`) that exists on the container. Prefer named ports.
- Ingress or HTTPRoute backends name an existing Service and port.
- NetworkPolicy `podSelector` and `namespaceSelector` match real labels;
  `kubernetes.io/metadata.name` is set on every namespace and is the safe selector.

## NetworkPolicy

NetworkPolicy is enforced by the CNI. Check that the cluster's CNI enforces it
(Calico, Cilium and the managed offerings that use them do; plain flannel does not)
before relying on it.

Start every application namespace with a default deny, then allow what is needed:

```yaml
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: default-deny
spec:
  podSelector: {}
  policyTypes: ["Ingress", "Egress"]
---
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: allow-dns
spec:
  podSelector: {}
  policyTypes: ["Egress"]
  egress:
    - to:
        - namespaceSelector:
            matchLabels:
              kubernetes.io/metadata.name: kube-system
          podSelector:
            matchLabels:
              k8s-app: kube-dns
      ports:
        - { protocol: UDP, port: 53 }
        - { protocol: TCP, port: 53 }
```

- An egress default deny without the DNS rule breaks every name lookup. Check the
  DNS pods' labels in the target cluster; `k8s-app: kube-dns` is common but not
  universal.
- Policies are additive allow lists: a pod selected by any policy of a type is
  denied everything that no policy of that type allows.
- `ipBlock` for external destinations; cloud metadata endpoints
  (`169.254.169.254`) deserve an explicit deny for workloads that do not need them.

## Ingress and Gateway API

- The Kubernetes project recommends Gateway API over Ingress; the Ingress API is
  frozen (still GA, no new features). New setups use `Gateway` and `HTTPRoute`
  where the controller supports them.
- Ingress uses `networking.k8s.io/v1`: `ingressClassName` instead of the old
  annotation, `pathType` on every path (`Prefix`, `Exact` or
  `ImplementationSpecific`), backends as `service.name` and `service.port`.
- Terminate TLS at the ingress or gateway with certificates from cert-manager or
  the provider; redirect HTTP to HTTPS.
- Controller-specific annotations (timeouts, body size, auth) do not port between
  controllers. Name the controller when you use them.

## Service mesh

A mesh (Istio, Linkerd, Cilium) adds mTLS between pods and L7 policy. It does not
replace NetworkPolicy, and its sidecars or node proxies need their own resource
requests. Do not add one to solve a problem a NetworkPolicy and TLS at the edge
solve.
