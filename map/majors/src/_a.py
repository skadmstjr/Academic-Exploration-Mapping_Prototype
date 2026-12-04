# 농생명·의약 계열: 선후관계 보기, 경험·처방 축
import runpy, os
H = runpy.run_path(os.path.join(os.path.dirname(__file__), "_h.py"))
def mk(*a, **k):
    k.setdefault("inner", "선후관계"); k.setdefault("axes", [["통계·경험적", "처방", 0.6], ["통계·경험적", "설명", 0.4]])
    k.setdefault("edge_types", ("선행", "사용한다", "같은 개념"))
    return H["mk"](*a, **k)
