# Security policy

This is a personal setup guide, maintained by one person. There is no
response-time promise, and nothing here is a supported product.

## Reporting a vulnerability

Report it privately on this repository's **Security** tab, with
**Report a vulnerability**. Do not open a public issue for a vulnerability.

## In scope

- The scripts in `scripts/`, and both patches in `patches/`.
- The configuration they install from `config/`: the firewall rules, the SSH
  settings, the LaunchAgent, and the tailnet policy.
- The bench settings and configs in `bench/`.
- The docs' instructions about the API key, for example a step that would
  expose it.

## Out of scope

Report these to their own projects:

- The bench harness, which passes the API key to the candidate server and
  writes a LaunchAgent plist in its results folder: deep-mountain, the
  submodule at `deep-mountain/`.
- mlx-serve: [ddalcu/mlx-serve](https://github.com/ddalcu/mlx-serve). A flaw
  in either patch is in scope, so report it here. A flaw in
  `patches/inkling2-m1.patch` may also belong to
  [namp/mlx-serve-inkling2-m1](https://github.com/namp/mlx-serve-inkling2-m1).
- Tailscale: <https://tailscale.com/security>.
- The model's behavior or output: report it to whoever published the model.
