# ARC runner image tracking

Runner images live in inline values in Flux HelmReleases, so the custom manager
in `.github/renovate.json5` tracks their stock and forked image forms. GitHub
enforces a rolling minimum runner version, and an outdated pin can wedge ARC
0.14.2 in `Outdated`, taking self-hosted CI down. See upstream
actions/actions-runner-controller issues [#4595](https://github.com/actions/actions-runner-controller/issues/4595),
[#4596](https://github.com/actions/actions-runner-controller/issues/4596), and
[#4600](https://github.com/actions/actions-runner-controller/issues/4600).

The stock matcher is active in `k8s-cluster-ci` and `ha-restarter`; keep it
alongside the `ghcr.io/falcondev-oss/actions-runner` matcher. Keep the falcondev
fork pinned by both tag and digest so Renovate updates them together.
