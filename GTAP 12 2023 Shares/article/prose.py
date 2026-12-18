import os as _os
W = _os.path.dirname(_os.path.abspath(__file__)).replace("\\", "/")
MODEL = _os.path.normpath(_os.path.join(W, "..")).replace("\\", "/")
import re
L = open(W + "/art.txt", encoding="utf8").read().split("\n")
# Mathematical symbols of the article text (the source text carries them as flattened Unicode math-italic runs, e.g. z_ij as "zij").
# Known runs are mapped to proper LaTeX with real sub- and superscripts; the unknown ones fall back to base + subscript and are reported.
import unicodedata as _ud
_MATH = {
    "zij": r"z_{ij}", "aij": r"a_{ij}", "xj": r"x_{j}", "i": r"i", "j": r"j", "k": r"k", "c": r"c", "s": r"s",
    "Ek": r"E_{k}", "Eelec": r"E_{elec}", "rk": r"r_{k}", "Me": r"M_{e}", "IDe": r"ID_{e}", "wi": r"w_{i}",
    "pis": r"p_{i}^{s}", "pks": r"p_{k}^{s}", "dks": r"\delta_{k}^{s}", "HPI s": r"HPI^{s}", "HPIs": r"HPI^{s}",
    "DHPI s": r"\Delta HPI^{s}", "DHPIs": r"\Delta HPI^{s}", "AD": r"\mathbf{A}^{D}", "D": r"D",
    "yedom": r"\mathbf{y}^{e}_{dom}", "edom": r"{e}_{dom}",
}
_MI = r"[\U0001D400-\U0001D7FF\u0394\u03B4]"
_RUN = re.compile(r"(?:" + _MI + r")+(?: (?=" + _MI + r"))?(?:" + _MI + r")*")
_unknown = set()
def _plain(r):
    r = "".join(_ud.normalize("NFKC", ch) for ch in r)
    return r.replace("\u0394", "D").replace("\u03B4", "d").replace("\U0001D6E5", "D")
def _math_run(m):
    r = m.group()
    key = _plain(r)
    if key in _MATH: return "$" + _MATH[key] + "$"
    _unknown.add(r)
    return "$" + key[0] + "_{" + key[1:] + "}$" if len(key) > 1 else "$" + key + "$"
_PRE = [   # symbols written in the source with plain letters next to a math run
    (re.compile(r"\(I \u2212 A([\U0001D400-\U0001D7FF]) \)\u2212 ?1"), lambda m: "\x00$(\\mathbf{I}-\\mathbf{A}^{" + _plain(m.group(1)) + "})^{-1}$\x00"),
    (re.compile(r"\(I \u2212 A([\U0001D400-\U0001D7FF]) ?\)\u2212 ?1"), lambda m: "\x00$(\\mathbf{I}-\\mathbf{A}^{" + _plain(m.group(1)) + "})^{-1}$\x00"),
    (re.compile(r"\by([\U0001D452\U0001D451\U0001D45C\U0001D45A]{4})"), lambda m: "\x00$\\mathbf{y}^{e}_{dom}$\x00"),
    (re.compile(r"\bv([\U0001D450])"), lambda m: "\x00$\\mathbf{v}^{c}$\x00"),
    (re.compile(r"(?:s\u0302|\u015d)"), lambda m: "\x00$\\hat{\\mathbf{s}}$\x00"),
    (re.compile(r"(?:e\u0302|\u00ea)y"), lambda m: "\x00$\\hat{\\mathbf{e}}\\mathbf{y}$\x00"),
    (re.compile(r"(?:e\u0302|\u00ea)"), lambda m: "\x00$\\hat{\\mathbf{e}}$\x00"),
    (re.compile(r"\b1\u2032"), lambda m: "\x00$\\mathbf{1}'$\x00"),
    (re.compile(r"\U0001D7CF\u2032"), lambda m: "\x00$\\mathbf{1}'$\x00"),
]
def esc(s):
    s = s.replace("\\", " ")
    keep = []
    def stash(m):
        keep.append(m.group(1)); return "\x01%d\x01" % (len(keep) - 1)
    for rx, fn in _PRE: s = rx.sub(fn, s)
    s = re.sub("\x00(.*?)\x00", stash, s)
    s = _RUN.sub(lambda m: _stash_math(m, keep), s)
    for a, b in (("$", r"\$"), ("&", r"\&"), ("%", r"\%"), ("#", r"\#"), ("_", r"\_"), ("₂", "$_2$"), ("€", r"\texteuro{}"),
                 ("“", "``"), ("”", "''"), ("’", "'"), ("‘", "`"), ("–", "--"), ("—", "---"), ("≥", r"$\geq$"), ("≤", r"$\leq$"),
                 ("−", "$-$"), ("×", r"$\times$"), (" ", " "), ("~", r"\textasciitilde{}")):
        s = s.replace(a, b)
    s = re.sub("\x01(\\d+)\x01", lambda m: keep[int(m.group(1))], s)
    return s
def _stash_math(m, keep):
    keep.append(_math_run(m)); return "\x01%d\x01" % (len(keep) - 1)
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
