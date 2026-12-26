"""The synthetic demo must work with both explicit and legacy read defaults."""

import pytest
from cortexmemory import Store


def test_demo_pair_permissions(tmp_path, monkeypatch):
    from pathlib import Path

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "examples"))
    from demo_pair import demo_pair

    with Store(tmp_path / "demo.db") as db:
        be, pl = demo_pair(db)
        assert "sans jambes" in be.introduce() == pl.introduce()
        for robot in (be, pl):
            with pytest.raises(PermissionError):
                robot.recall("", "home")
            robot.reset()
            with pytest.raises(PermissionError):
                robot.recall("", "shared")
