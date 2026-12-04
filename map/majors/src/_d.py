# 사범대 교과교육: 과목개요(2024)가 국어교육과까지만 있어 교과목 목록 + 교과교육 표준 개념으로 채운다
import runpy, os
H = runpy.run_path(os.path.join(os.path.dirname(__file__), "_h.py"))
R = "필수 표시(*)"
def mk(slug, major, name, color, basis, courses, people, threshold, fields, edges):
    cs = [c if c.count("|") >= 5 else c for c in courses]
    return H["mk"](f"majors/{slug}.json", major, "https://edu.snu.ac.kr/", name, color, basis, cs, people, threshold, fields, edges,
                   inner="선후관계", axes=[["해석적", "처방", 0.5], ["통계·경험적", "처방", 0.5]], edge_types=("선행", "사용한다", "같은 개념", "반박한다", "영향"))
