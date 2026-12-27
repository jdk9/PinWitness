"""Resolve lettered contact identifiers before parsing references and net names."""
from __future__ import annotations

import re

from .lookup import _FLAGS, _LINK, _N, _R, PAD, STEP_WORD
from .native import BoardError


# A role and an adjacent owner are both mandatory. A bare F4 may be a fuse,
# an A may be a revision, and P/W identifiers belong to the step resolver.
_NAME = (r"(?!(?:[pw] *#? *[0-9]+|" + _N +
         r"|what|which|whose|any|each|every|this|that|the|an|is|are|of|on|at|for|to|and|or|"
         r"same|last|first|other|number|numbered|marked|labelled|labeled|rev|version|revision)"
         r"(?![a-z0-9_]))[a-z][a-z0-9]{0,31}")
_ZH = r"(?:焊球|焊盘|安装脚|固定脚|引脚|管脚|针脚|脚位|脚|端子|触点)"
_EN = r"(?:(?:solder|bga) +ball|ball|(?:mounting +)?(?:tab|pin|pad|contact|terminal))"
_UNIT = (r"(?:(?:" + _ZH + r" *|" + _EN + r" +)#? *(" + _NAME +
         r")(?![a-z0-9_+#/-]|\.[a-z0-9]| *(?:[版图]|(?:revision|version)\b))|"
         r"(" + _NAME + r")(?: *(?:" + _ZH + r"|端)| +(?:" + _EN + r"|end)\b)|"
         r"([a-z] */ *[a-z])(?: *两?端| +(?:ends|terminals)\b))")
_OWNER = r"(" + _R + r")"
_BARE = r"(?![pw][0-9]+(?![a-z0-9_]))" + _R
_MORE = r"(?:" + _LINK + r"| *或者? *| +or +| +to +| *[到至] *)"
GRAMMAR = dict(
    contact=(r"(?<![a-z0-9_.@+#/-])(?:" + _OWNER + r"(?:'s +| *(?:上?的|上)? *)" + _UNIT +
             r"|" + _UNIT + r" +(?:on|at|of|for) +" + _OWNER + r")"),
    physical=r"焊球|安装脚|固定脚|\b(?:ball|mounting)\b",
    # Check after replacing complete addresses, so independently written
    # operands cannot be mistaken for a list with a missing owner or role.
    unbound=(r"(?<!on )(?<!of )(?<!at )" + _BARE + _LINK + PAD.pattern +
             r"|" + PAD.pattern + r"(?: +(?:on|at|of|for) +" + _BARE + r"| +pin +" + _N +
             r"(?![a-z0-9_])|" + _MORE + r"(?:" + _UNIT + r"|" + _BARE + r"|[a-z])(?= *[.,]?$))"),
)
_CONTACT = re.compile(GRAMMAR["contact"], _FLAGS)


def expand(words, pool, board=None, prior=None, *, direct=False):
    """Substitute only a verified physical address. Leave net-only names intact."""
    tables = (pool if board is None else board, (prior or {}).get("pins"))

    def replace(m):
        if direct and m.span() != (0, len(words)):
            return m[0]
        ref = m[1] or m[8]
        label = next(n for n in m.groups()[1:-1] if n)
        if label == "a" and re.search(r"\ba +(?:pin|pad|contact|terminal)\b", m[0]):
            return m[0]  # indefinite article
        pins = []
        for name in label.replace(" ", "").split("/"):
            key = ref + "." + name
            matches = [p for p in pool if p.lower() == key.lower()]
            nets = {p for table in tables if isinstance(table, dict) for p, fact in table.items()
                    if isinstance(fact, dict) and p.split(".")[0].lower() == ref.lower()
                    and (fact.get("net") or "").lower() == name.lower()}
            if (not matches and "/" not in label and not re.search(GRAMMAR["physical"], m[0], _FLAGS)
                    and (nets or STEP_WORD.fullmatch(ref) or
                         len(name) > 1 and name.isalpha() and not name.isupper())):
                return m[0]
            if len(matches) != 1 or nets - set(matches):
                raise BoardError(f"不能唯一确定焊盘 {key}，请核对图纸并写出完整焊盘号或位号@网名")
            if matches[0] in pins:
                raise BoardError("重复脚号或位号不明确，请逐个写出完整焊盘号")
            pins.append(matches[0])
        return "/".join(pins)

    result = _CONTACT.sub(replace, words)
    if result != words and re.search(GRAMMAR["unbound"], result, _FLAGS):
        raise BoardError("位号或脚号不明确，请逐个写出完整焊盘号")
    return result
