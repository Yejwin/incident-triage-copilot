"""Layer 1: each fault type is caught on fixtures, and a correct hypothesis passes."""
import pytest

from src.agents.schemas import ClusterView, Evidence, Hypothesis, Incident, LogLine, PassageView
from src.verifier.layer1 import verify_layer1

L1 = "2015-10-18 18:06:26 FATAL TaskAttemptListenerImpl: exited : java.net.NoRouteToHostException: No route to host"
L2 = "2015-10-18 18:06:01 ERROR RMContainerAllocator: ERROR IN CONTACTING RM."
L3 = "2015-10-18 18:00:00 INFO MRAppMaster: Created MRAppMaster"  # in the session, not shown
SESSION = {"j#L1": L1, "j#L2": L2, "j#L3": L3}
CORPUS = {"doc:net#0": "A NoRouteToHostException means the host is unreachable. Check the network cable, routes "
                       "and firewall rules on both hosts.",
          "doc:other#0": "Configure two ResourceManagers for failover using ZooKeeper."}
INC = Incident(session_id="j", n_lines=3, query="q",
               clusters=[ClusterView(rank=1, template_id="T1", template="t", count=1, score=5.0,
                                     lines=[LogLine(line_id="j#L1", text=L1), LogLine(line_id="j#L2", text=L2)])],
               passages=[PassageView(passage_id="doc:net#0", title="Net", section="", text=CORPUS["doc:net#0"],
                                     source_path="x")])


def good(**kw) -> Hypothesis:
    h = dict(rank=1, cause_category="network_disconnection",
             claim="Tasks could not reach other nodes: NoRouteToHostException and lost contact with the RM.",
             evidence=[Evidence(line_id="j#L1", quote="java.net.NoRouteToHostException: No route to host"),
                       Evidence(line_id="j#L2", quote="ERROR IN CONTACTING RM")],
             passage_ids=["doc:net#0"], fix="Check the network cable, routes and firewall rules.",
             fix_passage_id="doc:net#0", fix_quote="Check the network cable, routes", confidence="high")
    h.update(kw)
    return Hypothesis(**h)


def run(h):
    return verify_layer1(h, INC, SESSION, CORPUS)


def test_correct_hypothesis_passes():
    r = run(good())
    assert r.passed, r.failed


def test_no_fix_is_allowed():
    assert run(good(fix="", fix_passage_id="", fix_quote="")).passed


@pytest.mark.parametrize("kw,check", [
    ({"evidence": []}, "has_evidence"),
    ({"evidence": [Evidence(line_id="j#L99", quote="No route to host")]}, "line_exists"),
    ({"evidence": [Evidence(line_id="j#L3", quote="Created MRAppMaster")]}, "line_shown"),
    ({"evidence": [Evidence(line_id="j#L1", quote="Connection refused by peer")]}, "quote_matches"),
    ({"evidence": [Evidence(line_id="j#L1", quote="No route")]}, "quote_matches"),  # too short
    ({"claim": "The disk filled up: DiskErrorException on the node."}, "error_in_lines"),
    ({"passage_ids": ["doc:missing#0"]}, "passage_exists"),
    ({"passage_ids": ["doc:other#0"]}, "passage_retrieved"),
    ({"fix_quote": "Replace the hard disk"}, "fix_traceable"),
    ({"fix": "Increase yarn.nodemanager.disk-health-checker.max-disk-utilization-per-disk-percentage"},
     "fix_traceable"),
    ({"fix_passage_id": ""}, "fix_traceable"),
])
def test_each_fault_is_caught(kw, check):
    r = run(good(**kw))
    assert not r.passed and check in r.failed, r.failed


class FakeJudge:
    def __init__(self, verdict, fix_applies="yes"):
        self.v, self.f = verdict, fix_applies

    def judge(self, h, session_lines, corpus):
        from src.verifier.layer2 import Entailment
        return Entailment(reason="r", verdict=self.v, fix_applies=self.f)


def test_decision_policy():
    from src.verifier.verify import verify
    assert verify(good(), INC, SESSION, CORPUS, FakeJudge("supported")).accepted
    p = verify(good(), INC, SESSION, CORPUS, FakeJudge("partial", "no"))
    assert p.accepted and len(p.warnings) == 2
    assert not verify(good(), INC, SESSION, CORPUS, FakeJudge("unsupported")).accepted
    bad = verify(good(evidence=[]), INC, SESSION, CORPUS, FakeJudge("supported"))
    assert not bad.accepted and bad.layer2 is None  # layer 2 skipped after a layer-1 failure


def test_layer2_prompt_shows_full_lines_and_flags_missing():
    from src.verifier.layer2 import render
    txt = render(good(evidence=[Evidence(line_id="j#L99", quote="x" * 12)]), SESSION, CORPUS)
    assert "(line does not exist)" in txt and "doc:net#0" in txt


def test_untraceable_fix_is_removed_not_rejected():
    from src.verifier.verify import verify
    v = verify(good(fix="Upgrade the cluster to the latest release."), INC, SESSION, CORPUS, FakeJudge("supported"))
    assert v.accepted and v.fix_removed and v.hypothesis.fix == "" and "fix removed" in v.warnings[0]
    # a citation fault is still a rejection even if the fix is also bad
    v = verify(good(fix="Upgrade the cluster.", evidence=[]), INC, SESSION, CORPUS, FakeJudge("supported"))
    assert not v.accepted
