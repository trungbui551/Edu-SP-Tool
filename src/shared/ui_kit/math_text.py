"""Chuyển công thức LaTeX trong câu trả lời AI ($x^2$, \\frac{a}{b}, \\Rightarrow...) thành ký hiệu Unicode.

QTextBrowser chỉ hiểu Markdown/HTML, không dựng được LaTeX, nên các mô hình AI viết `$x^2 - 4$` sẽ hiện
nguyên ký tự `$` và dấu gạch chéo. Hàm `latex_to_unicode_markdown` đổi các đoạn toán sang dạng dễ đọc
như `x² − 4`, `√(b² − 4ac)`, `x = ±2`, giữ nguyên phần Markdown và các khối code.
"""

from __future__ import annotations

import re

_SYMBOLS: dict[str, str] = {
    # Quan hệ và phép toán
    "cdot": "·", "times": "×", "div": "÷", "pm": "±", "mp": "∓", "ast": "∗",
    "le": "≤", "leq": "≤", "leqslant": "≤", "ge": "≥", "geq": "≥", "geqslant": "≥",
    "neq": "≠", "ne": "≠", "approx": "≈", "sim": "∼", "simeq": "≃", "equiv": "≡", "cong": "≅",
    "propto": "∝", "ll": "≪", "gg": "≫",
    # Mũi tên và logic
    "to": "→", "rightarrow": "→", "leftarrow": "←", "Rightarrow": "⇒", "Leftarrow": "⇐",
    "implies": "⇒", "iff": "⇔", "Leftrightarrow": "⇔", "leftrightarrow": "↔", "mapsto": "↦",
    "forall": "∀", "exists": "∃", "neg": "¬", "land": "∧", "lor": "∨", "wedge": "∧", "vee": "∨",
    # Tập hợp
    "in": "∈", "notin": "∉", "subset": "⊂", "subseteq": "⊆", "supset": "⊃", "cup": "∪", "cap": "∩",
    "emptyset": "∅", "varnothing": "∅", "setminus": "∖",
    # Giải tích và hình học
    "infty": "∞", "partial": "∂", "nabla": "∇", "sum": "Σ", "prod": "∏", "int": "∫", "oint": "∮",
    "angle": "∠", "perp": "⊥", "parallel": "∥", "triangle": "△", "circ": "°", "degree": "°",
    "cdots": "⋯", "ldots": "…", "dots": "…", "vdots": "⋮", "prime": "′",
    # Chữ Hy Lạp
    "alpha": "α", "beta": "β", "gamma": "γ", "delta": "δ", "epsilon": "ε", "varepsilon": "ε",
    "zeta": "ζ", "eta": "η", "theta": "θ", "vartheta": "ϑ", "iota": "ι", "kappa": "κ", "lambda": "λ",
    "mu": "μ", "nu": "ν", "xi": "ξ", "pi": "π", "rho": "ρ", "sigma": "σ", "tau": "τ", "upsilon": "υ",
    "phi": "φ", "varphi": "φ", "chi": "χ", "psi": "ψ", "omega": "ω",
    "Gamma": "Γ", "Delta": "Δ", "Theta": "Θ", "Lambda": "Λ", "Xi": "Ξ", "Pi": "Π", "Sigma": "Σ",
    "Phi": "Φ", "Psi": "Ψ", "Omega": "Ω",
    # Dấu ngoặc
    "{": "{", "}": "}", "lbrace": "{", "rbrace": "}", "langle": "⟨", "rangle": "⟩",
    "lfloor": "⌊", "rfloor": "⌋", "lceil": "⌈", "rceil": "⌉", "|": "‖", "%": "%", "$": "$", "#": "#",
    "&": "&", "_": "_",
}
# Tên hàm giữ nguyên dạng chữ thường (sin, cos, log...)
_FUNCTIONS = {
    "sin", "cos", "tan", "cot", "sec", "csc", "arcsin", "arccos", "arctan", "sinh", "cosh", "tanh",
    "log", "ln", "lg", "exp", "lim", "max", "min", "sup", "inf", "det", "gcd", "deg", "arg", "mod",
}
# Lệnh chỉ đổi kiểu chữ: lấy nguyên nội dung
_STYLE_COMMANDS = {
    "text", "mathrm", "mathbf", "mathit", "mathsf", "mathtt", "boldsymbol", "operatorname",
    "textbf", "textit", "displaystyle", "mbox", "hbox",
}
_BLACKBOARD = {"R": "ℝ", "N": "ℕ", "Z": "ℤ", "Q": "ℚ", "C": "ℂ"}
_SPACES = {",": " ", ";": " ", ":": " ", "!": "", "quad": "  ", "qquad": "   ", " ": " "}

_SUP = str.maketrans("0123456789+-=()niax−", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿⁱᵃˣ⁻")
_SUB = str.maketrans("0123456789+-=()aeoxnik−", "₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₐₑₒₓₙᵢₖ₋")
_SUP_OK = set("0123456789+-=()niax−")
_SUB_OK = set("0123456789+-=()aeoxnik−")


def _read_group(s: str, i: int) -> tuple[str, int]:
    """Đọc một nhóm {…} (có lồng nhau) hoặc một ký tự / một lệnh bắt đầu tại vị trí i."""
    while i < len(s) and s[i] == " ":
        i += 1
    if i >= len(s):
        return "", i
    if s[i] == "{":
        depth, j = 0, i
        while j < len(s):
            if s[j] == "{":
                depth += 1
            elif s[j] == "}":
                depth -= 1
                if depth == 0:
                    return s[i + 1 : j], j + 1
            j += 1
        return s[i + 1 :], len(s)
    if s[i] == "\\":
        m = re.match(r"\\([A-Za-z]+|.)", s[i:])
        if m:
            return m.group(0), i + len(m.group(0))
    return s[i], i + 1


def _needs_parens(text: str) -> bool:
    t = text.strip()
    if len(t) <= 1:
        return False
    if t.startswith("(") and t.endswith(")"):
        return False
    return bool(re.search(r"[\s+\-−±·×/=<>]", t))


def _script(text: str, table: dict, allowed: set[str], marker: str) -> str:
    t = text.strip()
    if t and all(ch in allowed for ch in t):
        return t.translate(table)
    if len(t) == 1:
        return marker + t
    return f"{marker}({t})"


def _convert(s: str) -> str:
    """Chuyển một đoạn toán LaTeX (không còn dấu $) sang Unicode."""
    out: list[str] = []
    i = 0
    while i < len(s):
        ch = s[i]
        if ch == "\\":
            m = re.match(r"\\([A-Za-z]+|.)", s[i:])
            if not m:
                i += 1
                continue
            name = m.group(1)
            i += len(m.group(0))
            if name in ("frac", "dfrac", "tfrac"):
                num, i = _read_group(s, i)
                den, i = _read_group(s, i)
                num, den = _convert(num), _convert(den)
                num = f"({num})" if _needs_parens(num) else num
                den = f"({den})" if _needs_parens(den) else den
                out.append(f"{num}/{den}")
            elif name == "sqrt":
                index = ""
                if i < len(s) and s[i] == "[":
                    end = s.find("]", i)
                    if end != -1:
                        index, i = s[i + 1 : end], end + 1
                body, i = _read_group(s, i)
                body = _convert(body)
                root = {"": "√", "2": "√", "3": "∛", "4": "∜"}.get(index.strip(), index.translate(_SUP) + "√")
                out.append(f"{root}({body})" if _needs_parens(body) or len(body.strip()) > 1 else f"{root}{body}")
            elif name in _STYLE_COMMANDS:
                if name == "displaystyle":
                    continue
                body, i = _read_group(s, i)
                out.append(_convert(body))
            elif name in ("mathbb", "Bbb"):
                body, i = _read_group(s, i)
                out.append("".join(_BLACKBOARD.get(c, c) for c in body))
            elif name in ("left", "right", "big", "Big", "bigg", "Bigg", "bigl", "bigr", "Bigl", "Bigr"):
                # \left( → (   ;   \left. → (không gì)
                if i < len(s) and s[i] == ".":
                    i += 1
                continue
            elif name in ("overline", "bar"):
                body, i = _read_group(s, i)
                out.append("".join(c + "\u0305" for c in _convert(body)))
            elif name in ("vec", "overrightarrow"):
                body, i = _read_group(s, i)
                out.append(_convert(body) + "\u20d7")
            elif name in ("hat", "widehat"):
                body, i = _read_group(s, i)
                out.append(_convert(body) + "\u0302")
            elif name in ("begin", "end"):
                _env, i = _read_group(s, i)
            elif name in _SPACES:
                out.append(_SPACES[name])
            elif name in _FUNCTIONS:
                out.append(name)
            elif name in _SYMBOLS:
                out.append(_SYMBOLS[name])
            elif name == "\\":
                out.append("; ")
            else:
                out.append(name)
        elif ch in "^_":
            body, i = _read_group(s, i + 1)
            body = _convert(body)
            if ch == "^":
                out.append(_script(body, _SUP, _SUP_OK, "^"))
            else:
                out.append(_script(body, _SUB, _SUB_OK, "_"))
        elif ch in "{}":
            i += 1
        elif ch == "&":
            out.append(" ")
            i += 1
        elif ch == "-":
            out.append("−")
            i += 1
        else:
            out.append(ch)
            i += 1
    text = "".join(out)
    return re.sub(r"[ \t]{2,}", " ", text).strip()


def _escape_markdown(text: str) -> str:
    # Ký hiệu toán có thể chứa * hoặc _ làm Markdown hiểu nhầm thành in nghiêng
    return text.replace("\\", "\\\\").replace("*", "\\*").replace("_", "\\_")


_CODE_SPLIT = re.compile(r"(```.*?```|`[^`\n]*`)", re.S)
_DISPLAY = re.compile(r"\$\$(.+?)\$\$|\\\[(.+?)\\\]", re.S)
_INLINE = re.compile(r"\\\((.+?)\\\)|(?<![\\$\w])\$(?!\s)([^$\n]+?)(?<!\s)\$(?![\w$])")


def latex_to_unicode_markdown(md_text: str) -> str:
    """Đổi mọi đoạn toán $…$, $$…$$, \\(…\\), \\[…\\] trong Markdown thành ký hiệu Unicode dễ đọc."""
    if not md_text or ("$" not in md_text and "\\(" not in md_text and "\\[" not in md_text):
        return md_text
    parts = _CODE_SPLIT.split(md_text)
    for idx, part in enumerate(parts):
        if idx % 2 == 1:  # khối code giữ nguyên
            continue
        part = _DISPLAY.sub(lambda m: "\n\n" + _escape_markdown(_convert(m.group(1) or m.group(2))) + "\n\n", part)
        part = _INLINE.sub(lambda m: _escape_markdown(_convert(m.group(1) or m.group(2))), part)
        parts[idx] = part
    return "".join(parts)
