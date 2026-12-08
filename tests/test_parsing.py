from pathlib import Path

from src.parsing.loaders import iter_hadoop_lines, iter_hdfs_lines, read_hadoop_labels
from src.parsing.split import stratified_split
from src.parsing.templates import TemplateStore

FX = Path(__file__).parent / "fixtures"


# ---------------- loaders / line_ids

def test_hadoop_line_ids_are_stable_and_well_formed():
    a = [r["line_id"] for r in iter_hadoop_lines(FX / "hadoop", "application_1_0001")]
    b = [r["line_id"] for r in iter_hadoop_lines(FX / "hadoop", "application_1_0001")]
    assert a == b
    assert a[0] == "hadoop/application_1_0001/container_1_0001_01_000001#L1"
    assert len(a) == len(set(a)) == 5  # last line has no trailing newline and is still read


def test_hadoop_continuation_lines_inherit_header_fields():
    rows = list(iter_hadoop_lines(FX / "hadoop", "application_1_0001"))
    header, exc, frame = rows[1], rows[2], rows[3]
    assert not header["is_continuation"] and header["level"] == "WARN"
    assert exc["is_continuation"] and frame["is_continuation"]
    assert exc["level"] == frame["level"] == "WARN"
    assert exc["ts"] == header["ts"]
    assert exc["raw"] == "java.net.ConnectException: Connection refused"


def test_hadoop_labels():
    labels = read_hadoop_labels(FX / "hadoop" / "abnormal_label.txt")
    assert labels == {
        "application_1_0001": {"app": "WordCount", "label": "Normal"},
        "application_1_0002": {"app": "WordCount", "label": "Disk full"},
    }


def test_hdfs_line_maps_to_every_block_it_mentions():
    rows = list(iter_hdfs_lines(FX / "hdfs.log"))
    assert [r["line_id"] for r in rows] == ["hdfs/HDFS.log#L1", "hdfs/HDFS.log#L2", "hdfs/HDFS.log#L3"]
    assert rows[0]["session_ids"] == ["blk_-160"]
    assert rows[2]["session_ids"] == ["blk_-160", "blk_777"]
    assert rows[0]["level"] == "INFO" and rows[0]["component"] == "dfs.DataNode$DataXceiver"


# ---------------- templates

def test_messages_differing_only_in_parameters_share_a_template():
    s = TemplateStore("X")
    a = s.fit_one("Receiving block blk_-160 src: /10.250.19.102:54106 dest: /10.250.19.102:50010")
    b = s.fit_one("Receiving block blk_777 src: /10.250.10.6:40524 dest: /10.250.10.6:50010")
    c = s.fit_one("There is not enough space on the disk")
    assert a == b != c


def test_assign_matches_fitted_templates_and_does_not_change_them():
    s = TemplateStore("X")
    tid = s.fit_one("Retrying connect to server: msra-sa-41/10.190.173.170:9000. Already tried 3 time(s)")
    s.fit_one("Retrying connect to server: msra-sa-42/10.190.173.171:9000. Already tried 4 time(s)")
    s.finish_fit()
    before = s.templates()
    assert s.assign("Retrying connect to server: msra-sa-9/10.1.1.1:9000. Already tried 9 time(s)") == tid
    unseen = s.assign("Completely new message never seen")
    assert unseen.startswith("XU") and unseen == s.assign("Completely new message never seen")
    assert s.templates() == before


def test_template_ids_are_deterministic_across_runs():
    msgs = ["Started job 5", "Started job 7", "There is not enough space on the disk", "Connection refused"]
    runs = []
    for _ in range(2):
        s = TemplateStore("X")
        runs.append([s.fit_one(m) for m in msgs])
    assert runs[0] == runs[1]


# ---------------- split

def test_split_is_deterministic_stratified_and_disjoint():
    labels = {f"s{i}": ("A" if i < 20 else "B") for i in range(25)}
    a = stratified_split(labels, 0.4, seed=42)
    assert a == stratified_split(dict(reversed(list(labels.items()))), 0.4, seed=42)  # order-independent
    assert set(a) == set(labels)
    assert sum(1 for s, v in a.items() if labels[s] == "A" and v == "dev") == 8
    assert sum(1 for s, v in a.items() if labels[s] == "B" and v == "dev") == 2


def test_small_label_groups_get_both_sides():
    a = stratified_split({"x": "rare", "y": "rare"}, 0.1, seed=1)
    assert sorted(a.values()) == ["dev", "test"]
