# 인문대 공통: 문학·어학 파일을 짧게 쓰기 위한 도우미
import runpy, os
C = runpy.run_path(os.path.join(os.path.dirname(__file__), "common.py"))
def mk(out, major, url, name, color, basis, courses, people, threshold, fields, edges, axes=None, kdc=None, places=(), edge_types=("선행", "영향", "반박한다", "같은 개념"), inner="시간순"):
    d = {"name": name, "color": color, "inner_view": inner, "basis": basis}
    if kdc: d["kdc"] = kdc
    return {"out": out, "major": major, "url": url, "default_src": "std:textbook", "discipline": d, "seminar": None,
            "sources": [C["SRC_LIST"], C["SRC_SUM"], C["SRC_STD"]], "courses": courses, "places": list(places), "people": people,
            "threshold": threshold, "fields": fields, "edges": edges, "axes": axes or [["해석적", "설명", 0.6], ["해석적", "표현", 0.4]], "edge_types": list(edge_types)}
