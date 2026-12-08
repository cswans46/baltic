import os as _os
W = _os.path.dirname(_os.path.abspath(__file__)).replace("\\", "/")
MODEL = _os.path.normpath(_os.path.join(W, "..")).replace("\\", "/")
import re
L = open(W + "/art.txt", encoding="utf8").read().split("\n")
def esc(s):
    s = s.replace("\\", " ")
    for a, b in (("&", r"\&"), ("%", r"\%"), ("#", r"\#"), ("_", r"\_"), ("₂", "$_2$"), ("€", r"\texteuro{}"),
                 ("“", "``"), ("”", "''"), ("’", "'"), ("‘", "`"), ("–", "--"), ("—", "---"), ("≥", r"$\geq$"), ("≤", r"$\leq$"),
                 ("−", "$-$"), ("×", r"$\times$"), (" ", " "), ("~", r"\textasciitilde{}"), ("$", r"\$")):
        s = s.replace(a, b)
    return s
def prose(a, b, bullets=False):
    lines = L[a - 1:b]
    paras, cur, prev = [], [], ""
    for ln in lines:
        raw = ln.rstrip()
        if not raw.strip():
            if cur: paras.append(" ".join(cur)); cur = []
            prev = ""; continue
        indent = len(raw) - len(raw.lstrip())
        t = raw.strip()
        newp = False
        if cur:
            if indent >= 5: newp = True
            elif prev.endswith((".", ")", ":")) and len(prev) < 95 and t[:1].isupper(): newp = True
            if t.startswith("➢"): newp = True
        if newp:
            paras.append(" ".join(cur)); cur = []
        cur.append(t); prev = t
    if cur: paras.append(" ".join(cur))
    out = []
    for p in paras:
        p = re.sub(r"(\w)- (\w)", r"\1-\2", p) if False else p
        if p.startswith("➢"):
            out.append(("item", esc(p.lstrip("➢ ").strip())))
        else:
            out.append(("p", esc(p)))
    res, inlist = [], False
    for k, t in out:
        if k == "item":
            if not inlist: res.append(r"\begin{itemize}"); inlist = True
            res.append(r"\item " + t)
        else:
            if inlist: res.append(r"\end{itemize}"); inlist = False
            res.append(t + "\n")
    if inlist: res.append(r"\end{itemize}")
    return "\n".join(res)
if __name__ == "__main__":
    import sys
    print(prose(int(sys.argv[1]), int(sys.argv[2])))
