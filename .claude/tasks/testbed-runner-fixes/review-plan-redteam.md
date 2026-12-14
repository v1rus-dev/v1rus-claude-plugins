# Plan review — challenger red-team (2026-12-14)

15 gaps; full text was returned to the orchestrator and forwarded to the planner. Summary:
1 (blocker) lab steps S9/S10 commit only in the lab → mission marks "done without a new commit" → retry/block; evidence must be `git add -f` + committed here.
2 (blocker) A-P13/AC-28 still describe the rejected m054 path.
3 (blocker) A-P9 null param → error breaks art-lifecycle/cmt-lifecycle (D-5 captures updatedAt null); bind None as text `null` like 1.0.0 pgq.
4 (major) pgq2sql converter spec incomplete (component, captures, 2-column, <null>, contains, JWT `\.`); dry-run "0 unconverted" check.
5 (major) trailing `;` vs subquery wrap; lexer states unspecified.
6 (major) S10 art-lifecycle deviation list incomplete (D-14 steps 13/16/17); iterate-until-pass rule with defects.md citation; 1-based vs 0-based steps.
7 (major) mutant jar poisons deviations; rebuild + sha256 check vs clean-1.1.json.
8 (major) lab run duration vs 10-min foreground Bash; detached command + poll; record suite timing vs 71 s.
9 (major) real psql first in S7; move PGD cases next to S3; allow runner fixes with bump in S7/S9/S10; AC-27 pass rule.
10 (major) absolute per-step versions collide; rule "patch +1 from HEAD per commit touching plugins/, S8 = 6.11.0".
11 (major) epilog on the `run` subparser; REL-02 exact phrases.
12 (major) "same verdicts for 1.0.0 templates" false for reset: none (wipe/unclean-retry); trace.py companions/effects in lab.
13 (major) lab steps not idempotent; resume rules; commit results/freeze on spike/runner-1.1; clean-status check.
14 (minor) result.json under N attempts: which attempt feeds known_defects/coverage, "retry interrupted", mark_flaky, pg zero-row columns.
15 (minor) stale line refs (locate by symbol); PGD-04 message; PGF-04 duration; AC-26 vs RTD-04; design §11 oracle.md.
