---
title: SZL Constellation
emoji: 🌌
colorFrom: blue
colorTo: purple
sdk: gradio
sdk_version: 6.26.0
python_version: '3.13'
app_file: app.py
pinned: true
short_description: Estate map of SZL sources, receipts and live Hub state
license: apache-2.0
tags:
  - szl
  - governed-ai
  - receipts
  - holographic
  - constellation
---

<p><a href="https://huggingface.co/spaces/SZLHOLDINGS/szl-command-lab"><img src="https://raw.githubusercontent.com/szl-holdings/szl-brand/27d12e77fc0f9f1a0e5fae8b34adf2380d51d070/kit/logos/orbit-v2/suite/szl-icon-32.svg" alt="SZL Holdings" width="40" height="40" /></a></p>

# SZL Constellation
<!-- HOLO3D:v1 -->
## SZL Holo-Stats 3D

![SZL Holo-Stats 3D](assets/holo_stats_3d.svg)

*Live hub metrics, isometric holo render, geometrically non-overlapping, 2026-11-28T22:37Z. Receipts: SZLHOLDINGS/wave-logs mesh/2026-11-26/ouroboros/holo3d-cards/*

<p align="center"><img src="https://huggingface.co/spaces/SZLHOLDINGS/szl-constellation/resolve/main/holo/banner.svg" alt="SZL Holo Banner"></p>


Explore the retained estate topology through its visual fabric and source-bound publication evidence.

**Artifact:** Portfolio visualization · **Stage:** Historical topology and live source checks

[Explore in Command Lab](https://huggingface.co/spaces/SZLHOLDINGS/szl-command-lab) · [Build](https://github.com/szl-holdings/szl-constellation) · [Evidence](https://github.com/szl-holdings/szl-constellation/blob/664b066fc0bc53f4c679aa46abc211a11639b69c/space/README.md)

## Before you use it

- Dated topology counts and render observations are not the current public inventory.
- Source and content integrity do not establish availability, readiness or performance.

<details>
<summary>Technical details and original evidence</summary>

The retained source below is exact and may contain historical observations. Its dates, use restrictions, licenses and evidence boundaries continue to apply.

<!-- SZL-PRESERVED-TECHNICAL-BODY:START -->

# SZL Constellation - the living archive

49 estates, unarchived as light.

[Canonical GitHub source](https://github.com/szl-holdings/szl-constellation) |
[Receipt ledger](https://huggingface.co/datasets/SZLHOLDINGS/szl-lake) |
[Product](https://a-11-oy.com) |
[Proof](https://a11oy.net)

## Shader Fabric v1.1 - deployed, hash-verified

Open the hologram: https://szlholdings-szl-constellation.hf.space/fabric

In the September 24 snapshot, served engine and demo bytes matched GitHub source
82399278d299db78e88070e6f88e5b8fbc6585d3 by SHA-256; this is not a claim
about the current main branch. `/healthz` reports the running app.py hash. The
headless Edge observation was WEBGL_CONTEXT_INITIALIZED, 49 estates, 0 dropped
(https://huggingface.co/datasets/SZLHOLDINGS/szl-lake/blob/main/receipts/2026-09-24/constellation-fabric-render-20260924T222547Z.json).
No-WebGL browsers get an explicit static honest fallback.

Runtime receipt: https://huggingface.co/datasets/SZLHOLDINGS/szl-lake/blob/main/receipts/2026-09-24/constellation-fabric-runtime-20260924T214759Z.json

| State | Visual treatment | Meaning |
|---|---|---|
| MEASURED | Bright | Measured evidence exists |
| PROMOTED | Bright cool | Promotion gate passed |
| UNKNOWN | Neutral | No claim |
| BLOCKED | Dim | Gate denial is visible |
| INVALID | No rendering | Fail-closed input or comparison |

## Developer start

~~~text
git clone https://github.com/szl-holdings/szl-constellation.git
cd szl-constellation
git checkout 82399278d299db78e88070e6f88e5b8fbc6585d3
python -m http.server 8000
# open http://localhost:8000/holo/demo.html
~~~

## Governance

Hub repository: SZLHOLDINGS/szl-constellation

`GET /api/build-info` reports the running Hub revision and a separate
`publisher_binding` with the protected GitHub source revision and publisher run
declared in `szl-source-binding.json`. `LOCAL_BYTES_VERIFIED` means the running
Space recomputed every managed file's size and SHA-256, the managed-tree digest,
and the packaged manifest hash. It does not independently attest the GitHub
commit at request time. A missing or inconsistent manifest makes `GET /readyz`
return 503; `GET /healthz` remains a basic process-health check.

- Source authority: https://github.com/szl-holdings/szl-constellation
- Current publisher-declared source: inspect `publisher_binding.source_revision`
  and its state at `GET /api/build-info`; confirm the protected publisher run
  and immutable Hub revision independently before treating it as deployed.
- Historical source snapshot: 82399278d299db78e88070e6f88e5b8fbc6585d3
  (September 24 render receipt above).
- Receipt authority: https://huggingface.co/datasets/SZLHOLDINGS/szl-lake
- Formal campaign: https://github.com/szl-holdings/lutar-lean/issues/287
- Incident: INC-05-ORIGIN-SHA-LAG-4 CLOSED_VERIFIED 2026-09-24 (a-11-oy.com/honest git_sha equals GitHub a11oy main).
- Evidence boundary: verification proves integrity and declared origin, not availability, readiness, or performance.

Doctrine v11 - nothing glows that did not earn it.

<!-- SZL-PRESERVED-TECHNICAL-BODY:END -->

</details>

SZL Orbit artwork · [CC BY 4.0](https://github.com/szl-holdings/szl-brand/blob/27d12e77fc0f9f1a0e5fae8b34adf2380d51d070/kit/LICENSE).

### 2026 public 3D atlas

Open `/atlas/` for the public-only WebGL graph of all anonymously listed
SZLHOLDINGS Spaces, models and datasets. View the bounded, metadata-only JSON
at `/api/atlas/public`. Private resources are never published, inferred or
counted. The dated vertical associations are declarations, not live readiness.
The standalone directory remains useful without WebGL, and JS is fully
same-origin with locally vendored MIT-licensed Three.js. See the canonical
GitHub [atlas documentation](https://github.com/szl-holdings/szl-constellation/blob/main/docs/PUBLIC_FRONTIER_ATLAS_20261117.md).
