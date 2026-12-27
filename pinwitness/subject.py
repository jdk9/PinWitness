"""Narrow only the identifier lookup. Classification and safety use the full question."""
from __future__ import annotations

import re
import unicodedata

from .intent import CODE
from .lookup import _FLAGS, _N, _ORD, _EN_PIN, _ZH_PIN, _R, _number
from .pin_groups import GRAMMAR
from .native import BoardError

# One expression, including the owner, is a possible antecedent. The two
# antecedents must be parallel, with no third designator or alternative.
_PAD = r"(?<![a-z0-9_.])[a-z]+[0-9]+\.[a-z0-9]+(?![a-z0-9_])"
_PIN = (r"(?:(?<![a-z0-9_.])(?:" + _EN_PIN + r" *#? *" + _N + r"(?![a-z0-9_])|"
        + _ORD + r" +" + _EN_PIN + r"\b)|(?:第 *|(?<![a-z0-9_.]))" + _N + r" *" + _ZH_PIN + r")")
_NAME = r"(?:" + _PAD + "|" + CODE + "|" + _R + ")"
_ENTITY = (r"(?:" + _PAD + "|" + _R + r"(?:'s| *上?的?)? *" + _PIN + "|"
           + _PIN + r" +(?:on|of|at|for) +" + _R + "|" + CODE + "|" + _R + ")")
_WRONG = (r"(?:(?:[说写报读抄填念打记]错|口误|笔误)(?:了)?|(?:was +)?(?:a +(?:typo|mistake)|"
          r"in +error|by +mistake))")
_ZH_ACTION = r"(?:核对|复核|检查|校对|确认|关心|关注|考虑|讨论|比较|问|看|查|论|要|算)"
_LINK = r"(?:但(?:是)?|不过|可是|而是|而|却|(?:but|however|instead) +)"
_LEAD = r"^ *(?:" + _LINK + r")? *"
# Shared, case-insensitive grammar. No knowledge of board names, row counts,
# pin numbering or readings is available to this pass.
PATTERNS = dict(
    boundary=r"[,。;?!]+|(?<!rev)(?<!vs)[.](?=\s)| +(?=but +)",
    name=_NAME, entity=_ENTITY, pin=_PIN, step="^" + CODE + "$",
    # A list of candidate steps can be narrowed by a following pin clause.
    # Keep that list even if a comma precedes "only show" or "只看".
    stepToken=CODE,
    stepScope=CODE + r" *(?:这|那)?(?:[一二两三四五六七八九十几0-9]+ *[条项行步个])? *"
              r"(?:的)?(?:步骤|检查项|记录|读数|实测记录|填报)? *(?:之?中|里|(?:范围|之)?内)|"
              r"\b(?:among(?:st)?|within|out of|between|of|in|from) +"
              r"(?:(?:the|these|those|steps?|rows?|checks?|range|entries|readings|two|three|four) +){0,4}" + CODE,
    padFilter=r"涉及|包含|相关|有关|(?:只|仅)(?:想|需|需要)?(?:看|查|要|列|筛|选|保留|核对)|"
              r"\b(?:involv(?:e[sd]?|ing)|touch(?:es|ing)?|using|containing|only|just|limited to|restricted to)\b",
    join=r"^ *(?:和|与|及|以及|跟|、|&|and) *$",
    pronoun=r"前者|后者|\bthe +(former|latter)\b(?= *(?:['.,;?!]|$|(?:one|only|alone|itself|"
            r"is|was|has|had|have|in|on|for|between|from|to|of|at|read|pass|fail|carry|call|"
            r"show|require|need|change|move|stay|match|compare|appear|use|say|and|with|against|versus)\b))",
    attach=r"^ *(?:上?的?|[:,]|'s|of|at|on|for) *$",
    first=r"^(?:前者|the +former)$",
    # An adjacent correction can replace one number inside a larger pair.
    # Leave the explicit owner and the other endpoint in place.
    corrected=_PIN + r" *" + _WRONG + r" *[,。;:.-]+ *(?:(?:应该|应当|其实)?是|应为|改成|"
              r"(?:i +)?mean(?:t)? +|it +(?:is|was) +|make +that +)? *(?=" + _PIN + ")",
    focus=_LEAD + r"(?:(?:(?:现在|这次|这回|本次|目前|今天|本轮|这轮|请|我|我们|想|要|需要|打算|就|真正|实际|先) *){0,6}"
          r"(?:只(?:想|要|需|需要)?(?:再|先)?" + _ZH_ACTION + r"|" + _ZH_ACTION + r"的(?:却|才|还)?是)|"
          r"(?:这[回次]|本[次轮]|现在|今天)(?:请|要|我|请帮我|先){0,3}" + _ZH_ACTION + r"|"
          r"(?:(?:i|we)(?:'m|'re| +am| +are)? +)?(?:please +)?"
          r"(?:(?:only|just) +(?:(?=" + _NAME + r"|" + _PIN + r")|(?:check(?:ing)?|need|want|look(?:ing)?|review(?:ing)?|ask(?:ing)?|"
          r"consider(?:ing)?|use|show|list|compare|interested +in|focus(?:ing)?)\b)|"
          r"(?:focus(?:ing)? +on|stick +to|concentrate +on|restrict .{0,18} to|limit .{0,18} to|corrected +to) +)|"
          r"(?:for|on|at|about|regarding|check|review) +(?:the +)?(?:only +|[^,。;?!]{1,48} +(?:only|alone|itself)\b))",
    contrast=r"^ *(?:but +|however +|instead +|但(?:是)?|不过|可是|而是|却)",
    shifted=r"\b(?:moved?|shift(?:ed)?|switch(?:ed)?|chang(?:e|ed)|turn(?:ed)?) +to\b|"
            r"\b(?:we(?: +are|'re)|i(?: +am|'m)) +(?:now +)?(?:grouping|checking|reviewing|looking +at|"
            r"working +on|focusing +on)\b|换到|改成|转到|改为",
    discarded=r"^ *(?:我?改口(?:了)?|我?更正(?:一下)?|scratch +that|correction|i +mean(?:t)?) *$|"
              r"\b(?:by +mistake|in +error|a +typo|crossed +out|struck +(?:out|through)|"
              r"scratched +out|ignore[ds]?|disregard(?:ed)?|put +aside|set +aside|withdrawn)\b|"
              r"(?:[说写报读抄念打记]错|[划删去]掉|作废|撤回|另(?:查|排|算|看|处理)|放一边|先搁置|口误|笔误)",
    historic=r"(?:昨天|先前|之前|上次|刚才|上一[次轮班]|上回|原先|\b(?:yesterday|previously|earlier|last +time)\b)",
    replace=r"(?:换成|改成|改为|取代|更换|\b(?:changed|replaced|swapped|switched)\b)",
    relative=_LEAD + r"(?:[^,。;?!]{0,36}\b(?:back|forward|ahead|away|up|down) +(?:from +)?"
             r"(?:that|this|there|it)\b|(?:从|比)(?:这|那|它).{0,12}(?:往[前后]|[前后]移))",
)
# Restrict discourse-only pairs to overt labels, never ordinary "A from B"
# prepositional phrases. The board still validates both labels later.
_LABEL = (r"(?<![a-zA-Z0-9_.])(?:(?=[A-Z0-9_+-]*[A-Z])[A-Z0-9_+-]{2,}|"
          r"[a-zA-Z0-9]+_[a-zA-Z0-9_]+|ground|接地|地网|地线|地)(?![a-zA-Z0-9_]|\.[a-zA-Z0-9])")
PATTERNS["pair"] = _LABEL + r" *(?:和|与|跟|对|到|至|、|↔|&|/|and|versus|to|against|with|vs\.?) *" + _LABEL
_PAT = {k: re.compile(v, re.ASCII if k == "pair" else _FLAGS) for k, v in PATTERNS.items()}


def _kind(token):
    if _PAT["step"].fullmatch(token):
        return "step"
    return "pad" if "." in token or _PAT["pin"].search(token) else "owner"


def _pronoun(text):
    pronouns = list(_PAT["pronoun"].finditer(text))
    if len(pronouns) != 1:
        return text
    p, = pronouns
    entities = list(_PAT["entity"].finditer(text[:p.start()]))
    first = _PAT["first"].fullmatch(p[0])
    prefix = text[:p.start()]
    if len(entities) == 1:
        # A single connector with exactly two explicitly numbered positions.
        # Use the same units and numbering as the full pin-group parser.
        names = list(_PAT["name"].finditer(prefix))
        slots = list(re.finditer(GRAMMAR["slots"], prefix, _FLAGS))
        if len(names) == len(slots) == 1 and _kind(names[0][0]) == "owner":
            nums = [_number(n) for n in re.findall(GRAMMAR["digit"], slots[0][0], _FLAGS)]
            a, b = sorted((names[0], slots[0]), key=lambda m: m.start())
            if (len(nums) == len(set(nums)) == 2 and a.end() <= b.start()
                    and _PAT["attach"].fullmatch(prefix[a.end():b.start()])):
                key = names[0][0] + "." + nums[0 if first else 1]
                return prefix[:a.start()] + prefix[b.end():] + key + text[p.end():]
    if len(entities) != 2:
        raise BoardError("前后指代缺少两个明确的位号、焊盘或步骤，请直接写出目标")
    a, b = entities
    if (a[0].lower() == b[0].lower() or _kind(a[0]) != _kind(b[0]) or
            not _PAT["join"].fullmatch(text[a.end():b.start()])):
        raise BoardError("前后指代的焊盘或步骤不能唯一确定，请直接写出目标")
    keep = a if first else b
    # Resolve in place, so "the latter against C" keeps both operands.
    return prefix[:a.start()] + prefix[b.end():] + keep[0] + text[p.end():]


def _has(key, text):
    return _PAT[key].search(text)


def narrows_steps(text):
    return bool(_has("stepScope", text) or _has("padFilter", text))


def _scope(text):
    cuts = list(_PAT["boundary"].finditer(text))
    for i in reversed(range(len(cuts))):
        cut = cuts[i]
        before, rest = text[:cut.start()], text[cut.end():].lstrip()
        if not rest or "?" in text[:cut.end()]:
            continue
        clause = text[cut.end():cuts[i+1].start() if i+1 < len(cuts) else None]
        if _has("pronoun", clause):
            continue  # the target still needs its antecedents
        last = text[cuts[i-1].end() if i else 0:cut.start()]
        moved = _has("contrast", clause) and _has("shifted", clause)
        replaced = _has("historic", before) and _has("replace", last) and _has("pair", clause)
        relative = _has("relative", clause)
        refocused = moved or replaced or relative or _has("focus", clause)
        if not (refocused or _has("discarded", last)):
            continue
        names = _PAT["name"].findall(before)
        if not names and not _has("pair", before):
            continue
        if (not (moved or replaced or relative or _has("discarded", last) or _has("historic", last))
                and _has("stepToken", before) and not _has("stepToken", clause)
                and (_has("stepScope", before) or cut[0] == "," and _has("padFilter", clause))):
            continue
        if _has("name", clause) or _has("pair", clause):
            # Retracting one entry does not retract the preceding list.
            if not refocused and i and _has("name", last):
                start = cuts[i-1].end()
                if _has("name", text[:start]):
                    return text[:start] + " " + rest
            return rest
        # A number-only correction may borrow one explicit connector, never
        # an endpoint chosen from a list, or a number inferred by arithmetic.
        if relative or _has("pin", clause):
            owners = {s.split(".")[0].lower(): s.split(".")[0] for s in names if _kind(s) != "step"}
            if not owners and not relative:
                continue
            if len(owners) != 1 or _has("name", rest) or not _has("pin", rest):
                raise BoardError("更正后的脚号缺少唯一位号，请写出完整焊盘号")
            return next(iter(owners.values())) + ", " + rest
    return text


def select(text):
    """Recognise an explicit change of subject. A later mention alone never wins."""
    text = unicodedata.normalize("NFKC", text).replace("’", "'")
    return _pronoun(_scope(_PAT["corrected"].sub(" ", text)))
