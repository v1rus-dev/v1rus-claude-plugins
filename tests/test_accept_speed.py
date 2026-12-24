"""Acceptance that costs less time: work side by side, no repeated work, a search by risk."""

import json
import unittest

from tests.test_accept import AcceptCase, command, scenario


class TestSpeed(AcceptCase):
    def ready(self, *checks, text="echo fine\n", **kw):
        self.start(*(checks or (command(),)), **kw)
        self.work(text)

    def due(self):
        return self.accept("searches", code=0).stdout

    # the contract is reviewed beside the code

    def test_the_code_starts_before_the_review_and_finish_waits_for_it(self):
        self.start(command(), flow="full", freeze=False)
        self.assertIn("beside the coding", self.accept("freeze", code=0).stdout)
        self.commit("plan")
        self.work()
        self.accept("run", code=0)
        self.accepted("final")
        self.assertIn("not reviewed this version", self.accept("finish", code=1).stdout)
        self.review()
        self.accept("report", code=0)
        self.accept("finish", code=0)

    def amend(self, version, run):
        c = self.contract()
        c["version"] = version
        c["amendments"].append({"version": version, "criterion": "AC-1", "reason": "a stronger check"})
        c["criteria"][0]["checks"][0]["run"] = run
        self.save(c)
        self.commit("amend %d" % version)

    def test_a_second_review_looks_only_at_what_changed(self):
        self.start(command(), command(), flow="full", freeze=False)
        self.accept("freeze", code=0)
        self.commit("plan")
        ok, bad = ({"id": "AC-2", "verdict": "ok", "evidence": "app.sh:1"},
                   {"id": "AC-1", "verdict": "reject", "evidence": "app.sh:1", "reason": "r", "better": "b"})
        self.accept("record", "contract", data={"criteria": [ok, bad], "missing": []}, code=1)
        self.amend(2, "./app.sh | cat")
        self.assertEqual(json.loads(self.accept("brief", "contract", code=0).stdout)["accepted_before"], ["AC-2"])
        self.assertIn("must judge each", self.accept("record", "contract", data={"criteria": [], "missing": []}, code=4).stderr)
        self.accept("record", "contract", data={"criteria": [dict(ok, id="AC-1")], "missing": []}, code=0)

    def test_after_two_refusals_the_final_judgement_decides(self):
        self.start(command(), flow="full", freeze=False)
        self.accept("freeze", code=0)
        self.commit("plan")
        self.review("reject", code=1)
        self.amend(2, "./app.sh | cat")
        self.work()
        self.accept("run", code=0)
        self.accepted("final")
        self.assertIn("not reviewed this version", self.accept("finish", code=1).stdout)     # one refusal is not enough
        self.review("reject", code=1)
        self.amend(3, "./app.sh | cat | cat")                 # taken over from the reviewer, nobody reviews it a third time
        self.accept("run", code=0)
        self.accepted("final")
        self.assertEqual(json.loads(self.accept("brief", "final", code=0).stdout)["contract_objections"][0]["better"], "b")
        self.judge("final")
        self.accept("report", code=0)
        self.accept("finish", code=0)

    def test_a_wish_without_a_criterion_is_not_waved_through(self):
        self.start(command(), flow="full", freeze=False)
        self.accept("freeze", code=0)
        self.commit("plan")
        for _ in range(2):
            self.accept("record", "contract", data={"criteria": [{"id": "AC-1", "verdict": "ok", "evidence": "app.sh:1"}],
                                                    "missing": ["an export"]}, code=1)
        self.work()
        self.accept("run", code=0)
        self.accepted("final")
        self.assertIn("rejected the contract", self.accept("finish", code=1).stdout)

    def test_a_contract_changed_during_the_review_is_not_the_reviewed_one(self):
        self.start(command(), flow="full", freeze=False)
        self.accept("freeze", code=0)
        self.commit("plan")
        self.accept("brief", "contract", code=0)
        self.amend(2, "./app.sh | cat")
        self.assertIn("changed while you worked", self.accept("record", "contract", data={
            "criteria": [{"id": "AC-1", "verdict": "ok", "evidence": "app.sh:1"}], "missing": []}, code=4).stderr)

    # the search for non-obvious breakage

    def test_a_small_plain_change_needs_no_second_search(self):
        self.ready()
        self.assertNotIn("mode explore", self.due())
        self.assertIn("small change", self.accept("brief", "explore", code=4).stderr)
        self.accept("run", code=0)
        self.search()
        self.judge()
        self.accept("report", code=0)
        self.accept("finish", code=0)
        self.assertIn("nobody searched for non-obvious breakage", self.report())

    def test_risk_size_and_tier_call_for_it(self):
        self.ready(text="unitPrice=1\necho fine\n")
        self.assertIn("mode explore: price in app.sh", self.due())
        self.work("echo fine\n" * 70)
        self.assertIn("changed lines", self.due())
        self.work("echo fine\n")
        self.assertNotIn("mode explore", self.due())
        self.put("docs/prices.md", "price\n" * 100)          # prose and tests are no risk
        self.put("tests/test_price.py", "price = 1\n" * 100)
        self.commit("docs")
        self.assertNotIn("mode explore", self.due())
        self.put("package.json", "{}\n")
        self.commit("dependency")
        self.assertIn("build file package.json", self.due())

    def test_a_full_task_always_searches(self):
        self.ready(flow="full")
        self.assertIn("mode explore: a full task", self.due())

    def test_the_first_acceptor_can_ask_for_it(self):
        self.ready()
        self.search(explore="every screen draws with this file")
        self.assertIn("every screen draws", self.due())
        self.accept("run", code=0)
        self.judge()
        self.assertIn("non-obvious search", self.accept("finish").stdout)

    def test_the_search_holds_when_the_fix_is_amended_into_the_commit(self):
        self.ready()
        self.search()
        self.put("app.sh", "echo fine\necho twice\n", 0o755)
        self.git("commit", "-aq", "--amend", "--no-edit")
        self.assertIn("nothing to start", self.due())

    # a refused record

    def test_a_refused_record_is_corrected_and_not_rewritten(self):
        self.ready(command(), command())
        self.accept("run", code=0)
        self.search()
        r = self.judge(code=4, AC_1={"evidence": "looks fine"}, AC_2={"verdict": "maybe"}).stderr
        self.assertIn("AC-2: verdict", r)
        self.assertIn("--fix", r)
        r = self.accept("record", "full", "--fix", data={"criteria": [{"id": "AC-2", "verdict": "confirmed"}], "headline": ""}, code=4).stderr
        self.assertIn("AC-1: evidence", r)                    # both mistakes in one answer
        self.assertIn("headline", r)
        self.accept("record", "full", "--fix", data={"criteria": [{"id": "AC-1", "evidence": "app.sh:1"}], "headline": "It works"}, code=0)
        rec = json.loads((self.home / "reviews/full.json").read_text())[-1]
        self.assertEqual((rec["headline"], len(rec["criteria"])), ("It works", 2))
        self.accept("record", "full", "--fix", data={"headline": "It really works"}, code=0)      # an accepted one too
        rec = json.loads((self.home / "reviews/full.json").read_text())[-1]
        self.assertEqual((rec["headline"], len(rec["criteria"])), ("It really works", 2))

    def test_a_correction_never_crosses_to_other_code(self):
        self.ready()
        self.accept("run", code=0)
        self.search()
        self.judge(code=4, AC_1={"evidence": "looks fine"})
        self.work("echo fine\necho more\n")
        self.assertIn("no record of this state", self.accept("record", "full", "--fix", data={"criteria": [
            {"id": "AC-1", "evidence": "app.sh:1"}]}, code=4).stderr)

    def test_a_failed_scenario_still_needs_a_judgement(self):
        self.ready()
        self.accept("run", code=0)
        self.search(scenario("N-1", "./app.sh | grep -c broken", "1"), scenario("N-2"))
        self.accept("run", "--nearby", code=1)
        self.assertIn("must judge each", self.judge(code=4).stderr)
        self.judge(nearby=[{"id": "N-1", "verdict": "confirmed", "evidence": "app.sh:1"}])
        self.assertIn("evidence", self.judge(code=4, nearby=[{"id": "N-1", "verdict": "confirmed", "by": "script", "evidence": "trust me"}]).stderr)


if __name__ == "__main__":
    unittest.main()
