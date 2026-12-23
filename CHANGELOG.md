# Changelog

## 1.0.0 — 2026-12-23

- Promote the validated 1.0 release candidate to the stable API version;
  no modification of inference, source matching, or browser oracles.
- Depend on the exact stable Principia 1.0.0 and pin its reviewed Git commit
  for reproducible source-based build and validation.
- Add explicit manual publication of validated artifacts to GitHub, TestPyPI
  and PyPI, with index dependency equivalence checks before publishing.
- The private declared browser qualification is separate from full product
  verification. No private sources or receipts are included in the package.

## 1.0.0rc1 — 2026-12-23

- First installable release candidate: wheel, source distribution, pinned
  Principia API dependency and optional Playwright browser extra.
- Unified CLI for specification completion, static review, host-driven
  refinement, bounded browser qualification, contracts, dependencies and parity.
- Ship generic JavaScript runners and web helpers as dependency-free package
  assets; preserve legacy source file and module interfaces.
- Build, install from both artifacts, run out-of-tree CLI/JS smoke tests, and
  retain public CI evidence.
- Public real Chromium scope passed at v0.41. Private pilot workflows still
  require actual local requalification. This candidate is not a stable product
  release or a blanket guarantee of functionality for arbitrary apps.
