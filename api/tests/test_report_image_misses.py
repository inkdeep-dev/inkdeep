import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

from game.images import ASSET_ISSUE_LABELS, description_key

_SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "report_image_misses.py"
_spec = importlib.util.spec_from_file_location("report_image_misses", _SCRIPT)
assert _spec and _spec.loader
report = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = report
_spec.loader.exec_module(report)


def _record(description: str, score: float = 0.4, **overrides: Any) -> dict[str, Any]:
    record = {
        "kind": "encounter",
        "mode": "fantasy",
        "description": description,
        "description_hash": description_key(description),
        "best_score": score,
        "nearest_id": "rusty-bridge",
        "embedding_model": "sentence-transformers/all-MiniLM-L6-v2",
        "library_version": "test",
    }
    record.update(overrides)
    return record


def _write_log(tmp_path: Path, records: list[dict[str, Any]]) -> Path:
    path = tmp_path / "asset_misses.jsonl"
    path.write_text(
        "\n".join(json.dumps(record) for record in records) + "\n",
        encoding="utf-8",
    )
    return path


class FakeGh:
    def __init__(
        self,
        issues: list[dict[str, Any]] | None = None,
        labels: list[str] | None = None,
        fail_keys: set[str] | None = None,
    ) -> None:
        self.issues = list(issues or [])
        self.labels = list(ASSET_ISSUE_LABELS if labels is None else labels)
        self.fail_keys = fail_keys or set()
        self.created: list[dict[str, Any]] = []
        self.created_labels: list[str] = []

    def list_issues(self, repo: str) -> list[dict[str, Any]]:
        return list(self.issues)

    def list_labels(self, repo: str) -> list[str]:
        return list(self.labels)

    def create_label(
        self, repo: str, name: str, color: str, description: str
    ) -> None:
        self.created_labels.append(name)
        self.labels.append(name)

    def create_issue(
        self, repo: str, title: str, body: str, labels: tuple[str, ...]
    ) -> str:
        if any(key in body for key in self.fail_keys):
            raise report.GhError("simulated failure")
        url = f"https://github.com/{repo}/issues/{len(self.issues) + 1}"
        self.created.append(
            {"repo": repo, "title": title, "body": body, "labels": labels, "url": url}
        )
        self.issues.append(
            {"number": len(self.issues) + 1, "title": title, "body": body, "url": url}
        )
        return url


class ExplodingGh:
    def __getattr__(self, name: str):
        raise AssertionError(f"github should not be called ({name})")


def test_record_key_is_stable_for_hash_less_records() -> None:
    record = {"description": "  A RUSTED bridge. "}
    assert report.record_key(record) == description_key("A rusted bridge.")


def test_filed_keys_reads_markers_from_issue_bodies() -> None:
    key = "a" * 64
    issues = [
        {"body": f"Request\n<!-- inkdeep-asset-request:{key} -->"},
        {"body": None},
        {"body": "<!-- unrelated -->"},
    ]
    assert report.filed_keys(issues) == {key}


def test_default_mode_prints_links_without_touching_github(
    tmp_path: Path, capsys
) -> None:
    log = _write_log(tmp_path, [_record("A rusted bridge over a chasm.")])

    assert report.main(["--log", str(log)], gh=ExplodingGh()) == 0

    output = capsys.readouterr().out
    assert "https://github.com/inkdeep-dev/assets/issues/new?" in output
    assert "A rusted bridge" in output


def test_empty_log_returns_success(tmp_path: Path, capsys) -> None:
    assert report.main(["--log", str(tmp_path / "missing.jsonl")]) == 0
    assert "No image misses found" in capsys.readouterr().out


def test_create_files_pending_records_with_marker_and_labels(
    tmp_path: Path, capsys
) -> None:
    filed = _record("An office corridor with a broken turnstile.", score=0.5)
    pending = _record("A flooded cistern under a stone cellar.", score=0.45)
    log = _write_log(tmp_path, [filed, pending])
    gh = FakeGh(
        issues=[
            {
                "number": 1,
                "title": "already filed",
                "body": f"<!-- inkdeep-asset-request:{filed['description_hash']} -->",
            }
        ]
    )

    assert report.main(["--log", str(log), "--create"], gh=gh) == 0

    assert len(gh.created) == 1
    issue = gh.created[0]
    assert issue["repo"] == "inkdeep-dev/assets"
    assert "flooded cistern" in issue["title"]
    assert f"inkdeep-asset-request:{pending['description_hash']}" in issue["body"]
    assert "- mode: fantasy" in issue["body"]
    assert issue["labels"] == ASSET_ISSUE_LABELS
    output = capsys.readouterr().out
    assert "filed: https://github.com/inkdeep-dev/assets/issues/2" in output
    assert "1 already filed" in output


def test_second_create_run_is_a_noop(tmp_path: Path, capsys) -> None:
    log = _write_log(tmp_path, [_record("A rusted bridge over a chasm.")])
    gh = FakeGh()

    assert report.main(["--log", str(log), "--create"], gh=gh) == 0
    assert len(gh.created) == 1

    assert report.main(["--log", str(log), "--create"], gh=gh) == 0
    assert len(gh.created) == 1
    assert "No new requests" in capsys.readouterr().out


def test_create_requires_labels_unless_ensure_labels(
    tmp_path: Path, capsys
) -> None:
    log = _write_log(tmp_path, [_record("A rusted bridge over a chasm.")])
    gh = FakeGh(labels=["bug"])

    assert report.main(["--log", str(log), "--create"], gh=gh) == 2
    assert gh.created == []
    assert "--ensure-labels" in capsys.readouterr().err

    assert (
        report.main(["--log", str(log), "--create", "--ensure-labels"], gh=gh) == 0
    )
    assert gh.created_labels == list(ASSET_ISSUE_LABELS)
    assert len(gh.created) == 1


def test_create_respects_max_create(tmp_path: Path, capsys) -> None:
    log = _write_log(
        tmp_path,
        [
            _record("A rusted bridge over a chasm.", score=0.5),
            _record("A flooded cistern under a stone cellar.", score=0.45),
            _record("A collapsed ossuary behind a chapel.", score=0.4),
        ],
    )
    gh = FakeGh()

    assert report.main(["--log", str(log), "--create", "--max-create", "1"], gh=gh) == 0

    assert len(gh.created) == 1

    assert report.main(["--log", str(log), "--create", "--max-create", "1"], gh=gh) == 0
    assert len(gh.created) == 2


def test_create_continues_after_a_failed_issue(tmp_path: Path, capsys) -> None:
    failing = _record("A rusted bridge over a chasm.", score=0.5)
    succeeding = _record("A flooded cistern under a stone cellar.", score=0.45)
    log = _write_log(tmp_path, [failing, succeeding])
    gh = FakeGh(fail_keys={failing["description_hash"]})

    assert report.main(["--log", str(log), "--create"], gh=gh) == 1

    assert len(gh.created) == 1
    assert succeeding["description_hash"] in gh.created[0]["body"]
    assert "failed" in capsys.readouterr().err


def test_dry_run_writes_nothing(tmp_path: Path, capsys) -> None:
    log = _write_log(tmp_path, [_record("A rusted bridge over a chasm.")])
    gh = FakeGh(labels=[])

    assert (
        report.main(
            ["--log", str(log), "--create", "--dry-run", "--ensure-labels"],
            gh=gh,
        )
        == 0
    )

    assert gh.created == []
    assert gh.created_labels == []
    output = capsys.readouterr().out
    assert "would create label: asset" in output
    assert "would file: [asset] Encounter scene:" in output


def test_list_failure_exits_2(tmp_path: Path, capsys) -> None:
    log = _write_log(tmp_path, [_record("A rusted bridge over a chasm.")])

    class BrokenGh(FakeGh):
        def list_issues(self, repo: str) -> list[dict[str, Any]]:
            raise report.GhError("not logged in")

    assert report.main(["--log", str(log), "--create"], gh=BrokenGh()) == 2
    assert "not logged in" in capsys.readouterr().err
