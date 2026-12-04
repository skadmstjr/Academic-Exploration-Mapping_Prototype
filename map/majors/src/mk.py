"""짧은 표기로 majors/*.json을 만든다. 사용: python3 mk.py <spec.py>
spec.py는 M(dict)을 정의한다. items는 문자열 'name|alias1,alias2|year|tag1,tag2|kind|person1,person2|src' 축약형도 받는다."""
import json, sys, runpy
spec = runpy.run_path(sys.argv[1])
M = spec["M"]
def item(s):
    if isinstance(s, dict): return s
    f = (s.split("|") + [""] * 7)[:7]
    d = {"n": f[0]}
    if f[1]: d["a"] = f[1].split(",")
    if f[2]: d["y"] = int(f[2])
    if f[3]: d["t"] = f[3].split(",")
    if f[4]: d["k"] = f[4]
    if f[5]: d["p"] = f[5].split(",")
    d["src"] = f[6] or M.get("default_src", "snu24:summary")
    return d
for fl in M["fields"]:
    fl["items"] = [item(x) for x in fl.get("items", [])]
    for u in fl.get("units", []): u["items"] = [item(x) for x in u["items"]]
def edge(e):
    if isinstance(e, list): return e
    a, t, b, *r = e.split("|")   # 'a|종류|b|라벨|상태|틀:출발역할+틀2' (틀은 선택)
    out = [a, t, b, (r[0] if r and r[0] else None), (r[1] if len(r) > 1 and r[1] else "후보")]
    return out + [r[2]] if len(r) > 2 and r[2] else out
M["edges"] = [edge(e) for e in M.get("edges", [])]
def course(c):
    if isinstance(c, dict): return c
    code, name, yr, cr, req, *t = c.split("|")
    d = {"code": code or None, "name": name, "credits": int(cr) if cr else None, "req": req or "전공선택", "status": "확정", "src": "snu24:list"}
    if yr: d["year"] = int(yr)
    if t and t[0]: d["topics"] = t[0]
    return d
M["courses"] = [course(c) for c in M["courses"]]
for k in M.get("more_majors", {}): M["more_majors"][k] = [course(c) for c in M["more_majors"][k]]
M.pop("default_src", None)
out = M.pop("out")
json.dump(M, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("wrote", out)
