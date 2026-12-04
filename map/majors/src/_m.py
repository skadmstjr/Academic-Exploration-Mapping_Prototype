# 음악대학 6개 학과
import runpy, os
H = runpy.run_path(os.path.join(os.path.dirname(__file__), "_h.py"))
def mk(slug, major, name, color, basis, courses, people, thr, fields, edges, **k):
    return H["mk"](f"majors/{slug}.json", major, "https://music.snu.ac.kr/", name, color, basis, courses, people, thr, fields, edges,
                   axes=[["해석적", "표현", 0.7], ["해석적", "설명", 0.3]], edge_types=("선행", "반박한다", "같은 개념", "영향"), kdc="670", **k)
