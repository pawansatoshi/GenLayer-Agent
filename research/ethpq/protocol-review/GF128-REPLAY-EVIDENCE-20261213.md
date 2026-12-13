# GF128 complete proposed-checker replay — 13 December 2026

The original run 49066034731 was red overall due to the original Falcon job, but both GF128 replay jobs passed. Inspected the individual JSON reports, not merely the aggregate workflow status. The GF128 patch is byte-identical at the first proposal commit eff3016fc03de3caad13516874313e3960c88548 and the handoff commit 6160392a7b15108b98e827a579b165669d0a1bf3 (Git blob 095de80d2438c3a352a7dba88ae30c3edd0527a3). Reported patch SHA-256 d28ced0c75bcdaa8a690c3d2c98e8efc2a31e34d68d702fa8e649dd9edb51150.

| Fixture | Runtime bytes | Worst-case gas | revm witness gas | Wall seconds | Local proposed-checker result |
|---|---:|---:|---:|---:|---|
| Original gf | 959 | 9687 | 9687 | 84.629 | PASS |
| Improved paired | 743 | 9129 | 9129 | 102.376 | PASS |

- [Original full replay](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/49066034731/job/150928464047)
- [Improved full replay](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/49066034731/job/150928464133)
- Exact runtime SHA-256 original: 8c50b8d36f30bd7d0ad1abff5917545d3e5e689e983a61aed01e216d308c757a.
- Improved: 27d86d57cefc9de19a9c8b517d11e463ae965113eb023dd832be2e65e7210128.
- Both reports record 1 bilinear pair, 6 BV pairs, 8 identical outcomes skipped by the checker, no int/refined pairs.
- [Three compiled GF128 negative fixtures declined by proposed rule](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/49066455063/job/150929840538). Concrete discrepancies were confirmed; declining the rule is not in itself a stock-verifier verdict.
- [Later scoped run](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/49066455063) passed the corrected Falcon replays and protocol tests. GF128 positive replay was not part of that run; the earlier individual results establish the missing evidence.

These are local research-checker results only, explicitly official_preflight=false. They are not hosted acceptance, reward eligibility or a request to bypass the official verifier. The remaining dependency is maintainers' independent soundness review and ordinary enrollment/verification. No unchanged preflight rerun, signing, or spending. Preserve the currently submitted heads.
