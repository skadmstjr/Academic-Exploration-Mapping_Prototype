"""네트워크·API·CLI 없이 흐름 전체를 시험한다: python -m pipeline.tests.run_mock"""
import json
from pipeline.worker.common import load_config, run_id
from pipeline.worker import pipeline as P

cfg = load_config()
cfg["decider_order"] = ["mock"]
cfg["council"]["agents"] = []; cfg["council"]["min_agents"] = 1
cfg["council"]["allow_mock"] = True
items = json.load(open("pipeline/tests/sample_items.json", encoding="utf-8"))
run = "test_" + run_id()
print(json.dumps(P.full(cfg, run, items), ensure_ascii=False, indent=1))
