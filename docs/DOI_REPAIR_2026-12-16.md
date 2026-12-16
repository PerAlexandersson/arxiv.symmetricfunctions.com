# DOI corrections, 16 December 2026

We resolved the 11 cases left open in the [initial review](DOI_QUEUE_REVIEW_2026-12-16.txt).
Of the original 215 proposals, 155 were approved and 60 were rejected.
Two of the latter were valid proceedings publications superseded in the
single DOI field by full journal articles. The final pending count was zero.

## Five transfers

| Candidate | DOI | Previous record | Record retained for this DOI |
| --- | --- | --- | --- |
| 56619 | [10.1007/s00373-021-02381-y](https://doi.org/10.1007/s00373-021-02381-y) | [2012.10362](https://arxiv.org/abs/2012.10362) | [1903.02523](https://arxiv.org/abs/1903.02523) |
| 56936 | [10.1007/s10801-020-00960-5](https://doi.org/10.1007/s10801-020-00960-5) | [2012.05378](https://arxiv.org/abs/2012.05378) | [1901.01619](https://arxiv.org/abs/1901.01619) |
| 56967 | [10.1016/j.disc.2020.111875](https://doi.org/10.1016/j.disc.2020.111875) | [2405.03477](https://arxiv.org/abs/2405.03477) | [1812.11010](https://arxiv.org/abs/1812.11010) |
| 57003 | [10.1007/s00029-023-00831-4](https://doi.org/10.1007/s00029-023-00831-4) | [1904.02754](https://arxiv.org/abs/1904.02754) | [1812.08345](https://arxiv.org/abs/1812.08345) |
| 57432 | [10.1016/j.dam.2015.11.004](https://doi.org/10.1016/j.dam.2015.11.004) | [1501.03591](https://arxiv.org/abs/1501.03591) | [1406.0940](https://arxiv.org/abs/1406.0940) |

For 56619 and 57432 we retained the active preprint. The first withdrawal
identifies a mistaken duplicate. For the second, the five authors and results
of [the withdrawn submission](https://arxiv.org/pdf/1501.03591v1) match
[the active manuscript](https://arxiv.org/pdf/1406.0940v2). The four-author
[chordal graph paper](https://arxiv.org/abs/1601.01188) mentioned in the
withdrawal notice cites the five-author work and has its own DOI.

We restored three distinct publications on the other records.

- [Homotopy Covers of Graphs](https://www.ejgta.org/index.php/ejgta/article/view/2107)
  has DOI [10.5614/ejgta.2026.14.1.1](https://doi.org/10.5614/ejgta.2026.14.1.1).
  We removed the note that misidentified it as *A Homotopy Category for Graphs*.
- Huang's later paper appears in the [Journal of Integer Sequences, 24.6.5](https://cs.uwaterloo.ca/journals/JIS/VOL27/Huang/huang9.html).
- The extended abstract by Garver, Patrias and Thomas appears in
  [FPSAC 2019, article 44](https://www.mat.univie.ac.at/~slc/wpapers/FPSAC2019/44.html).

## Two full journal articles

| Candidate | Full preprint | Proceedings version | DOI selected |
| --- | --- | --- | --- |
| 56810 | [1902.00815](https://arxiv.org/abs/1902.00815) | [TAMC 2019](https://doi.org/10.1007/978-3-030-14812-6_24) | [10.1007/s00012-022-00785-2](https://doi.org/10.1007/s00012-022-00785-2) |
| 57334 | [1608.07855](https://arxiv.org/abs/1608.07855) | [GD 2016](https://doi.org/10.1007/978-3-319-50106-2_35) | [10.7155/jgaa.00445](https://doi.org/10.7155/jgaa.00445) |

The authors identify the conference versions in the arXiv comments. Saving
the journal DOI automatically closed each pending conference proposal.

## Four partial matches

We declined each proposal with a version-specific reason in the review API.
All eight publication records in these pairs remained unchanged.

| Candidate | Proposed preprint | Record retaining the DOI | Reason |
| --- | --- | --- | --- |
| 56639 | [1903.01358](https://arxiv.org/abs/1903.01358) | [2201.00185](https://arxiv.org/abs/2201.00185) | The article expands the first part of the earlier preprint. |
| 57004 | [1812.08382](https://arxiv.org/abs/1812.08382) | [2206.08580](https://arxiv.org/abs/2206.08580) | The later signed book graph paper gives the journal reference and includes zero-free chromatic polynomials. |
| 57242 | [1802.09230](https://arxiv.org/abs/1802.09230) | [2009.07071](https://arxiv.org/abs/2009.07071) | The DOI covers *Beyond the Cube*. The [cube case](https://doi.org/10.37236/9848) appeared separately. |
| 57268 | [1709.04643](https://arxiv.org/abs/1709.04643) | [2309.15504](https://arxiv.org/html/2309.15504v1) | The rotation-system theorem appears in chapter 2. The DOI covers the entire Memoirs volume. |

## Checks

We compared all 11 pending candidates and their conflicts with the original
snapshots, then checked each affected record again before writing. We saved
private before and after records and receipts for 11 admin actions and four
review decisions. We verified the final candidate states, publication data,
links and editor notes on all 20 public paper pages. Twelve records changed.
No application code or deployment changed.
