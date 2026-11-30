"""Kiểm tra nối với engine thật (repo vietsub_video có app/cli.py). Không có ENGINE_DIR hợp lệ thì bỏ qua.

Chỉ chạy lệnh `info` (không tải, không gọi AI)."""
import os

import pytest

from server.engine import Engine, EngineError
from server.settings import load_settings

S = load_settings()
pytestmark = pytest.mark.skipif(not (S.engine_dir / "app" / "cli.py").exists(),
                                reason=f"không thấy engine ở {S.engine_dir}")


def test_info_that():
    info = Engine(S.engine_dir, os.environ.get("ENGINE_PYTHON") or S.engine_python).run("info", [], timeout=120)
    assert info["protocol"] == 1 and "providers" in info


def test_sai_tham_so_tra_ma_2():
    with pytest.raises(EngineError) as e:
        Engine(S.engine_dir, S.engine_python).run("check", ["khong-co-file.srt"], timeout=120)
    assert e.value.code == 2 and not e.value.retryable
