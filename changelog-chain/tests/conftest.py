import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


@pytest.fixture(scope="session")
def small_data(tmp_path_factory):
    """A small generated dataset (150 changes), shared by the tests that need one."""
    from smchain.generate import generate

    d = tmp_path_factory.mktemp("data")
    generate(d, n_events=150, seed=3)
    return d


@pytest.fixture(scope="session")
def cfg():
    from smchain.bench import load_config

    c = load_config(ROOT / "config" / "chain.yaml")
    c["mode"] = "sim"
    return c
