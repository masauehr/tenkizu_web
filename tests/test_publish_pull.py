"""公開分の取り込み（publish.fetch_tip・git の時間制限）のテスト。"""
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import publish  # noqa: E402


def _site(tmp_path):
    """公開ブランチ（gh-pages）相当の origin と、それを手元で fetch するクローンを作る。作業用リポジトリ work から公開を更新する。"""
    origin, work, clone = tmp_path / "origin.git", tmp_path / "work", tmp_path / "clone"

    def sh(cwd, *a):
        r = subprocess.run(list(a), cwd=cwd, capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
    sh(tmp_path, "git", "init", "-q", "--bare", "-b", "main", str(origin))
    sh(tmp_path, "git", "clone", "-q", str(origin), str(work))
    sh(work, "git", "config", "user.email", "t"), sh(work, "git", "config", "user.name", "t")
    (work / "a.txt").write_text("m")
    sh(work, "git", "add", "."), sh(work, "git", "commit", "-q", "-m", "m"), sh(work, "git", "push", "-q", "origin", "main")
    sh(tmp_path, "git", "clone", "-q", str(origin), str(clone))

    def publish_site(files, msg="p"):
        """files は {相対パス: バイト列}。履歴なしの単独コミットで gh-pages を更新する（実際の公開と同じ）。"""
        sh(work, "git", "checkout", "-q", "--orphan", "gp")
        sh(work, "git", "rm", "-rqf", "--cached", ".")
        for old in work.glob("output"):
            shutil.rmtree(old)
        for rel, data in files.items():
            f = work / rel
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(data)
        sh(work, "git", "add", "-A", "output"), sh(work, "git", "commit", "-q", "-m", msg)
        sh(work, "git", "push", "-q", "-f", "origin", "gp:gh-pages")
        sh(work, "git", "checkout", "-qf", "main"), sh(work, "git", "branch", "-qD", "gp")
    return clone, publish_site


def test_fetch_tip_missing_branch_is_none_but_failure_raises(tmp_path, monkeypatch):
    """ブランチが無いときだけ None。通信の失敗は例外にして、取り込めないまま公開しない。"""
    clone, publish_site = _site(tmp_path)
    monkeypatch.setattr(publish, "ROOT", clone)
    monkeypatch.setattr(publish.time, "sleep", lambda s: None)
    assert publish.fetch_tip("origin", "gh-pages") is None
    publish_site({"output/ecmwf/2026121000/a.png": b"A"})
    assert len(publish.fetch_tip("origin", "gh-pages")) == 40
    with pytest.raises(RuntimeError):
        publish.pull_many(str(tmp_path / "nowhere.git"), "gh-pages", ["ecmwf"])


def test_git_timeout_raises(tmp_path, monkeypatch):
    """git が終わらないときは、時間制限で子プロセスごと止めて例外にする。"""
    monkeypatch.setattr(publish, "ROOT", tmp_path)
    with pytest.raises(RuntimeError, match="終わりません"):
        publish.git("-c", "alias.wait=!sleep 30", "wait", timeout=1)
