# 미술대학 5개 학과. 학과마다 학문 하나씩
import runpy, os; H = runpy.run_path(os.path.join(os.path.dirname(__file__), "_h.py"))
AX = [["해석적", "표현", 0.8], ["해석적", "설명", 0.2]]
def mk(*a, **k): k.setdefault("axes", AX); k.setdefault("edge_types", ("선행", "반박한다", "같은 개념", "영향")); return H["mk"](*a, **k)
