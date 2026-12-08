from pathlib import Path

import pytest

from src.retrieval.corpus import chunk_changelog, chunk_file
from src.retrieval.search import Hit, Retriever, tokenize

CORPUS = [
    {"passage_id": "doc:a#0", "title": "NodeManager", "section": "Disk Checker",
     "text": "The disk health checker marks a local dir bad when the disk is full or there is not enough space."},
    {"passage_id": "doc:b#0", "title": "Network", "section": "Troubleshooting",
     "text": "A NoRouteToHostException means the host is unreachable: check the network cable, routes and firewall."},
    {"passage_id": "doc:c#0", "title": "ResourceManager", "section": "High availability",
     "text": "Configure two ResourceManagers for failover using ZooKeeper."},
]


def test_tokenize_splits_camel_case_and_keeps_compound():
    t = tokenize("java.net.NoRouteToHostException: No route to host")
    assert "noroutetohostexception" in t and "route" in t and "host" in t and "exception" in t
    assert "java" not in t  # stopword


def test_bm25_finds_expected_passage(tmp_path: Path):
    import bm25s
    r = Retriever(CORPUS, tmp_path)
    bm = bm25s.BM25()
    bm.index([tokenize(p["title"] + " " + p["text"]) for p in CORPUS], show_progress=False)
    r._bm25 = bm
    assert r.search_bm25("There is not enough space on the disk", k=3)[0].passage_id == "doc:a#0"
    assert r.search_bm25("java.net.NoRouteToHostException: No route to host", k=3)[0].passage_id == "doc:b#0"
    assert r.search_bm25("zzzz qqqq", k=3) == []


def test_rrf_rewards_agreement_and_is_deterministic():
    a = [Hit("x", 9, 0), Hit("y", 8, 1), Hit("z", 7, 2)]
    b = [Hit("y", 0.9, 0), Hit("x", 0.8, 1), Hit("w", 0.7, 2)]
    fused = Retriever.rrf(a, b, k=4)
    assert {h.passage_id for h in fused[:2]} == {"x", "y"}
    assert [h.passage_id for h in fused] == [h.passage_id for h in Retriever.rrf(a, b, k=4)]
    assert fused[-1].passage_id in {"z", "w"}


def test_doc_chunking_handles_setext_headings_and_ids_are_stable():
    md = "Title\n=====\n\nIntro paragraph that is long enough to stand alone as a passage. " * 3 + \
         "\n\nSection\n-------\n\n" + "Body text about disks. " * 20
    a = chunk_file("x-project/x-site/src/site/markdown/Page.md", md)
    b = chunk_file("x-project/x-site/src/site/markdown/Page.md", md)
    assert [p["passage_id"] for p in a] == [p["passage_id"] for p in b]
    assert a[0]["passage_id"] == "doc:x-site/Page.md#0"
    assert any(p["section"].endswith("Section") for p in a)
    assert all(len(p["text"]) <= 1900 for p in a)


def test_changelog_keeps_bug_fixes_only_and_drops_names():
    md = ("## Release 1.0 - 2015\n### NEW FEATURES:\n| JIRA | Summary | Priority | Component | Reporter | Contributor |\n"
          "| [X-1](u) | New thing |  Major | . | Alice Person | Bob Person |\n### BUG FIXES:\n"
          "| JIRA | Summary | Priority | Component | Reporter | Contributor |\n"
          "| [X-2](u) | Job fails when disk is full |  Major | nodemanager | Alice Person | Bob Person |\n")
    release, chunks = chunk_changelog(md)
    assert release == "Release 1.0 - 2015"
    assert chunks == [{"section": "Bug fixes", "text": "X-2 (Major) [nodemanager]: Job fails when disk is full"}]


def test_config_chunking_one_passage_per_described_property_and_unique_ids():
    xml = ("<configuration>"
           "<property><name>ipc.client.connect.max.retries.on.timeouts</name><value>45</value>"
           "<description>Indicates the number of retries a client will make on socket timeout.</description></property>"
           "<property><name>no.description</name><value>1</value></property>"
           "<property><name>dup.name</name><value>a</value><description>First definition text here.</description></property>"
           "<property><name>dup.name</name><value>b</value><description>Second definition text here.</description></property>"
           "</configuration>")
    ps = chunk_file("hadoop-common-project/hadoop-common/src/main/resources/core-default.xml", xml)
    ids = [p["passage_id"] for p in ps]
    assert ids == ["config:core-default.xml#ipc.client.connect.max.retries.on.timeouts",
                   "config:core-default.xml#dup.name", "config:core-default.xml#dup.name~2"]
    assert ps[0]["text"].startswith("ipc.client.connect.max.retries.on.timeouts (default: 45)")


@pytest.mark.slow
def test_dense_and_rerank_end_to_end(tmp_path: Path):
    """Downloads two small models (~150 MB) on first run."""
    r = Retriever(CORPUS, tmp_path)
    r.build()
    assert r.search("NoRouteToHostException no route to host", mode="hybrid_rerank", k=1)[0].passage_id == "doc:b#0"
