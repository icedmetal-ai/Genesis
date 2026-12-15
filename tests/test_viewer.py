"""The replay viewer is built from a verified log and embeds what it shows."""

import json
import re

from experiments.manifest import ActorSpec, Budgets, Manifest
from experiments.runner import Runner
from observatory.viewer.build import build, collect
from substrate.params import Rung0Params


def test_viewer_embeds_every_cycle_and_checks(tmp_path):
    m = Manifest(arm="scripted-heuristic", params=Rung0Params(n=24, k=5, l_max=3, w=4),
                 actor=ActorSpec(kind="scripted-heuristic", seed=3), budgets=Budgets(cycles=40))
    Runner(tmp_path, m).start()
    run_dir = tmp_path / m.run_id()
    data = collect(run_dir)
    assert len(data["tapes"]) == 41 and data["ops"][0] is None and all(data["ops"][1:])
    assert data["run"]["chain_ok"] and data["run"]["replay_ok"]
    assert data["markers"][-1]["kind"] == "end"
    html = build(run_dir).read_text()
    assert m.run_id() in html and "__DATA__" not in html
    embedded = re.search(r'<script id="data" type="application/json">(.*?)</script>', html, re.S).group(1)
    assert json.loads(embedded.replace("<\\/", "</"))["run"]["id"] == m.run_id()
