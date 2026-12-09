"""Tests for runtime-eval helpers in tools/eval_skill.py (no network calls)."""
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))

import eval_skill as es  # noqa: E402


def test_load_api_config_rejects_placeholder(tmp_path):
    config = tmp_path / "api.json"
    config.write_text(
        '{"base_url": "http://x", "api_key": "PUT-YOUR-API-KEY-HERE", "model": "m"}',
        encoding="utf-8",
    )
    with pytest.raises(ValueError):
        es.load_api_config(config)


def test_load_api_config_builds_judge(tmp_path):
    config = tmp_path / "api.json"
    config.write_text(
        '{"base_url": "http://x", "api_key": "k", "model": "m", "judge_model": "j"}',
        encoding="utf-8",
    )
    loaded = es.load_api_config(config)
    assert loaded["model"] == "m"
    assert loaded["judge"]["model"] == "j"
    assert loaded["judge"]["base_url"] == "http://x"


def test_parse_judge_json_valid():
    parsed = es.parse_judge_json('{"correct": true, "score": 0.9, "reason": "ok"}')
    assert parsed == {"correct": True, "score": 0.9, "reason": "ok"}


def test_parse_judge_json_invalid():
    assert es.parse_judge_json("not json") is None
    assert es.parse_judge_json('{"score": 1}') is None


def test_numeric_recall():
    assert es.numeric_recall("512 and 64", "d_model 512, heads 64") == 1.0
    assert es.numeric_recall("27.3 and 28.4", "27.3 only") == 0.5
    assert es.numeric_recall("no numbers", "anything") is None


def test_build_skill_context(tmp_path):
    root = tmp_path / "skill"
    (root / "sections").mkdir(parents=True)
    (root / "SKILL.md").write_text(
        "---\nname: demo\ndescription: demo skill\n---\n\n# Body\nCore text.\n",
        encoding="utf-8",
    )
    (root / "sections" / "03-model.md").write_text(
        "# Section 3: Model\nSection body.\n", encoding="utf-8"
    )
    context = es.build_skill_context(root, "sec03")
    assert "Core text." in context
    assert "Section body." in context
