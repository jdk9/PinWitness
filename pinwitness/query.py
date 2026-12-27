"""Look up evidence. Only the topic selector is allowed to see the question."""
from __future__ import annotations

import os
import json
import re
import unicodedata
from pathlib import Path
import subprocess
import sys
import tempfile

from .native import BoardError, revision_labels
from . import intent, lookup, placement

TOPICS = {"changes": "接口变化", "probes": "双表笔步骤", "log": "测量记录", "coverage": "检查范围"}
GRAMMAR = r'root ::= " " ("changes" | "probes" | "log" | "coverage" | "other") "\n"'
FLAGS = ("--device", "none", "-ngl", "0", "--no-op-offload", "--no-kv-offload",
         "--offline", "--no-warmup", "-t", "2", "-tb", "2", "--temp", "0",
         "--no-display-prompt", "--simple-io", "--no-escape", "--color", "off",
         "--no-conversation", "-c", "2048", "-n", "7", "-r", "\n", "--grammar", GRAMMAR)


# A suggestion from the fitted classifier, visible to every optional model.
# It may be wrong. The model's own selection is still recorded without correction.
HINTS = {"changes":"pinout", "probes":"probe pair", "log":"readings",
         "coverage":"scope", "other":"unavailable"}

# A request for a list concerns the original checked observations. A skipped
# step is outstanding and does not belong to either pass or failure lists.
# Serialize these expressions for the offline viewer as well.
_WRONG_READING = (r"(?:相反|不符|不符合|不相符|不一致|不匹配|不吻合|不一样|对不上|异常|有出入|错项|[测填记量录写]错|[填记录]反|"
                  r"不达标|未通过|没通过|没对上|失败|偏差|有误|错(?:误)?的?(?:读数|实测值|填报值|记录))")
_PICK = (r"(?:哪些|哪[几些]|只抄|只要|我要|凡是|逐[条项行]|列[出个来一下]|[只仅](?:想|要|需)?[列看查给挑取筛留报]|"
         r"挑出|找出|筛出|选出|标出|圈出|报出|单独|所有|每[项条行]|全部|摘(?:一下|出|给|下)|"
         r"(?:[里中]|要|帮我|请|只|仅|来|^)\s*(?:找|挑|筛|选)(?:一下|一找)?)")
_RIGHT_READING = (r"(?:[填量测记录写]对(?!应|照|比|着|方|象|预期|图纸|设计)|(?<![不未没])(?:相符|一致|吻合|对得上|符合预期|符合要求)|"
                  r"(?:读数|记录|填报|实测值)(?:都|完全)?正确)")
_MEASURED = (r"(?:已(?:经)?(?:[测量][过完]|实测|[填记录写](?:过|了)?(?:通断|[实测读]数|实测值))|"
             r"(?<![没未所])(?:有(?:了)?(?:实测值|通断值|实测结果|实测读数|通断读数|测量值|读数)|"
             r"(?:真正|实际|确实|真的)(?:测|量)(?:了|过)|实测过|[填记录写](?:了|过)(?:通断值?|读数)))")
_BLANK = (r"(?:空着没填|空白|空着|留空|空项|空格|未填写?|没(?:有)?填[过写]?|漏填|"
          r"没写(?:字|过|(?=$|[的了吗呀,。?!]))|没动过)")
_BLANK_EN = r"(?:blanks?|empty|unfilled|untouched|missing entr(?:y|ies))"
_LIST_EN = (r"(?<![a-z])(?:all|show|which|list|extract|give|return|identify|pull|every|only|flag|find|display|audit|select|filter|where did|report|i (?:want|need)|"
            r"what (?:entries|steps|rows|readings|checks|results|are(?= (?:the )?(?:incorrect|wrong|failed|skipped|blank|mismatched))))(?![a-z])")
_TO_STATE = r"(?:(?![.]\s)[^?!。？！]){0,140}"
_SHOW = r"(?:" + _LIST_EN + r"|\b(?:isolate|print|each)\b)" + _TO_STATE
LOG_LISTS = {
    "mismatch": (_PICK + r".{0,56}" + _WRONG_READING + r"|" +
                 _WRONG_READING + r".{0,24}(?:哪[几些]|逐[条项行]|单独|列[出个来一下]|编号)|" +
                 _SHOW + r"(?:mismatch(?:ed|es)?|disagree(?:d|s)?|differ(?:ed|s|ent)? from|(?:went|go|going) against|"
                 r"fail(?:s|ed)? to (?:match|agree)|"
                 r"at odds with|(?:did not|didn't|don't|doesn't|do not|does not) (?:match|agree|meet)|"
                 r"(?:wrong|incorrect|erroneous) (?:readings?|entries|values?|results?)|"
                 r"(?:(?:recorded|entered|filled in|logged) (?:incorrectly|wrong))|(?:not |in)consistent with|"
                 r"exceptions?|failures?|failed)(?![a-z])"),
    "match": (_PICK + r".{0,56}" + _RIGHT_READING + r"|" +
              _RIGHT_READING + r".{0,24}(?:哪[几些]|列出|筛出|挑出)|" +
              _SHOW + r"(?<![a-z])(?<!not )(?<!n't )(?<!never )(?<!not a )(?<!fail to )(?<!fails to )(?<!failed to )"
              r"(?:match(?:es|ed|ing)?(?: (?:the |our |a )?(?:design|expectation|expected|drawing|prediction|plan|specification|schematic)|(?=[,.]|$))|"
              r"agree(?:d|s)? with|consistent with|passed|(?:correct|matched) (?:readings?|entries|values?|results?)|"
              r"(?:recorded|entered|logged) correctly)(?![a-z])"),
    "measured": (_PICK + r".{0,56}" + _MEASURED + r"|" +
                 _MEASURED + r".{0,32}(?:列出|挑出|筛出|哪几|哪些)|" +
                 _SHOW + r"(?<![a-z])(?<!not )(?<!n't )(?<!never )(?:measured values? only|(?:have|has|with) (?:an? )?"
                 r"(?:(?:measured|observed|actual|meter) values?|(?:recorded )?(?:open or closed|closed or open) (?:reading|result)s?))(?![a-z])"),
    "skip": (_PICK + r".{0,48}(?:跳过|略过|标跳|打了跳|明确跳测)|"
             r"(?:明确|手动)(?:写了|填了|记了|标为|标了)?跳过.{0,28}(?:列出|哪些|哪几|找出)|"
             r"(?:跳过|略过|跳测)(?:的)?(?:记录|项|那些|步骤|行|条|请|单独){0,4}(?:摘给|挑出|列出|报出|筛出)|"
             r"\b(?:skips?|skip(?:ped)? (?:marks?|rows?|entries|checks?)) only\b|"
             + _LIST_EN + _TO_STATE + r"\b(?:skips?|skipped|marked skip)\b"),
    "pending": (_PICK + r".{0,48}" + _BLANK + "|" +
                _BLANK + r".{0,22}(?:列出|挑出|摘出|找出|列个|哪几|哪些|步骤号)|"
                r"(?<![a-z])(?:list|show|which|only(?! (?:have|know|had|remember|need to know))|identify|extract|give|pull|find|return|select|filter|display|report|i (?:want|need)|what (?:rows|entries|readings))"
                r".{0,96}\b" + _BLANK_EN + r"\b"),
}
LOG_LABELS = {
    "mismatch":"已填通断与设计预期相反", "skip":"明确跳过", "pending":"未填且未标跳过",
    "match":"已填通断且与设计预期一致", "measured":"已填通断值",
    "notSkipped":"没有标跳过（包括未填）", "notBlank":"已有记录（包括标跳过）",
    "notMismatch":"未列为不符（包括跳过和未填）",
}
# Measured values have two independent dimensions. Keep skip and blank
# separate; neither can satisfy a positive measured-value predicate.
LOG_LABELS.update(
    unmeasured="尚无通断读数（包括跳过和未填）", notMatch="未列为相符（包括跳过和未填）",
    open="填报断", closed="填报通", openMismatch="预期通、填报断", closedMismatch="预期断、填报通",
    openMatch="预期断、填报断", closedMatch="预期通、填报通",
    notOpen="未填报断（包括跳过和未填）", notClosed="未填报通（包括跳过和未填）",
)
_MATCH = ["openMatch", "closedMatch"]
_MISS = ["openMismatch", "closedMismatch"]
_UNREAD = ["skip", "pending"]
LOG_ACCEPTS = {
    **{k:[k] for k in _MATCH + _MISS + _UNREAD},
    "match":_MATCH, "mismatch":_MISS, "measured":_MATCH + _MISS, "unmeasured":_UNREAD,
    "notSkipped":_MATCH + _MISS + ["pending"], "notBlank":_MATCH + _MISS + ["skip"],
    "notMismatch":_MATCH + _UNREAD, "notMatch":_MISS + _UNREAD,
    "open":["openMatch","openMismatch"], "closed":["closedMatch","closedMismatch"],
    "notOpen":["closedMatch","closedMismatch",*_UNREAD],
    "notClosed":["openMatch","openMismatch",*_UNREAD],
}


def log_accepts(kind, card):
    state = card["result"]
    if state in ("match","mismatch"):
        state = card["recorded"] + state.capitalize()
    return state in LOG_ACCEPTS[kind]


LOG_ASK = _PICK + "|" + _LIST_EN + r"|\bjust\b"
_NEG_ENTRY = (r"(?<![a-z])(?:no|not|never|weren't|wasn't|isn't|aren't|didn't|did not|haven't been|hasn't been|"
              r"except(?: for)?|excluding|exclude|without(?: counting| including)?|other than|omit(?:ting)?|leav(?:e|ing) out|"
              r"(?:don't|do not) (?:include|count|copy|show|list)|ignore|ignoring) "
              r"(?:(?:the|all|any|both|those|ones|are|been|marked|as|an?|explicit|explicitly|were|entries|rows|"
              r"that|left|completely|recorded|written|entered|logged|show|read|measure) ){0,5}")
_CN_EXCEPT = (r"(?:除去|除开|除[了掉]?|排除|去掉|不含|不包括|不算|不列|别列|忽略|不看|别看|不要|未曾|未|不曾|"
              r"没(?:有)?|不是|不[曾再]?|没有被)(?:明确|手动|标成|标记为|标为|所有|那些|已|被|打了|算作|填了|写了|标了|记了|留){0,4}")
# Mask an excluded state before searching for a positive request. A blank
# row isn't a skipped row, and neither one is a successful observation.
LOG_MODIFIERS = {
    "match":(r"(?:从未|没(?:有)?|未曾|未|不曾)(?:被)?(?:测|量|记|写|报|录|填)错|"
             r"(?<![a-z])(?:did not|didn't|do not|don't|does not|doesn't|never) "
             r"(?:mismatch|disagree|differ|fail)(?![a-z])"),
    "notSkipped":(r"(?:别|不要|不用|不必|不能|请勿|未|没|没有)(?:再)?把(?:已|标记为|明确)?(?:跳过|跳测|略过|标跳)"
                  r"(?:的|项|行|这些|步骤|那些|记录){0,3}(?:算入|算进|列入|包括|算上|混进|计入|算作)|"
                  + _CN_EXCEPT + r"(?:跳过|跳测|略过|标跳|打跳)|"
                  + _NEG_ENTRY + r"(?:skips?|skipped|marked skip)(?![a-z])|(?<![a-z])(?:unskipped|non[- ]?skipped)(?![a-z])"),
    "notBlank":(_CN_EXCEPT + _BLANK + "|" + _NEG_ENTRY +
                r"(?:whose (?:results?|(?:result )?cells?) (?:are|were|remain) )?" + _BLANK_EN + r"(?![a-z])|"
                r"(?<![a-z])non[- ]?(?:blank|empty)(?![a-z])|"
                r"\b(?:as opposed to|instead of|rather than|not) (?:just |simply |merely )?left " + _BLANK_EN + r"\b|"
                r"\bskip(?:ping)? (?:(?:the|all|any|completely) ){0,3}" + _BLANK_EN + r"\b"),
    "notMismatch":(_CN_EXCEPT + _WRONG_READING + r"|"
                   + _NEG_ENTRY + r"(?:mismatch(?:ed|es)?|errors?|wrong|incorrect|erroneous|exceptions?|failures?|failed)(?![a-z])"),
}
LOG_EITHER = r"或|还是|(?<![a-z])(?:or|either)(?![a-z])"
# Reading back the requested rows and judging them is not a request to
# discard rows that fail the comparison. Keep both outcomes in that case.
LOG_JUDGEMENT = (
    r"(?:是否|是不是|能否|(?<!所)有没(?:有)?|会不会|算不算|对不对|合不合|符不符|对不对得上)"
    r".{0,32}(?:一致|相符|符合|吻合|相反|预期|图纸|要求|对得上|对不上|读数|[测填写记量][对错]|"
    r"空白|留空|跳过|填过|实测值|没填|实测结果|通过)|"
    r"(?:一致|相符|符合|吻合|对得上|对不上|相反|错了|[测填写记量][对错]|留空|空白|跳过|填过|"
    r"没填|开路|导?通|断[开路]?|闭合|读数|实测值|实测结果)"
    r"(?:了|的|过|设计|预期|要求|图纸|记录){0,3}\s*(?:吗|么|没有|了没)|"
    r"(?<![a-z])(?:whether|if(?! any\b)|and (?:do|does|did|is|are|was|were)|, *(?:do|does|did|is|are|was|were)) "
    r"[^,]{0,80}(?<![a-z])(?:(?:mis)?match(?:ed|es)?|(?:dis)?agree(?:d|s)?|consistent|(?:in)?correct|wrong|"
    r"pass(?:ed)?|fail(?:ed|ures?)?|skip(?:s|ped)?|blanks?|empty|open|closed|measured)(?![a-z])"
)
LOG_MISSING = r"未测|没测|未完|没做|没量|未做|待测|欠测|未检查|漏测|(?<![a-z])(?:unmeasured|untested|outstanding|pending)(?![a-z])"
LOG_SCOPE = (r"(?:^|[,，。;；?!？！]\s*)"
             r"(?:(?:请|现在|再|只|就|先|从|看|查|核对|检查|把|在|对|通看|翻|按|回到|至于|复核|纵观|这){0,4}"
             r"(?:全表(?=给|列|查|统计|汇总|报|算|[,，])|(?:整[张份本套个]|全[部张份表]|所有|全部的)(?:的)?(?:通断|模拟|测量|检查|实测|填报|测试|回传)?"
             r"(?:记录|读数|数据|表单?|日志|回单|单子|结果))|"
             r"(?:(?:now |across |for |on |in |check |taking |looking at |through |throughout |from ){0,4})"
             r"(?:the |our |my |this )?(?:whole|full|entire|complete) (?:results? |measurement |test |simulated |mock )?"
             r"(?:sheet|table|log|file|record|set of readings)(?![a-z]))")
LOCAL_RECORD = (r"(?:[pw] *#? *[0-9]+(?![0-9a-z])|\b[a-z]+[0-9]+[._:/-][a-z0-9]+|"
                r"(?:pin|pad|terminal|contact) *#? *[a-z0-9]+|[0-9一二三四五六七八九十] *号?(?:脚|针|焊盘))")


def _log_revision(question, *, addressing):
    """A withdrawn filter can leave the original row selection intact.

    Discard an earlier scope only for a complete new log request with its
    own positive steps or an explicit reset to the whole sheet. Bare ID
    edits belong to the regular address parser.
    """
    from . import check_selection
    rules = READING_RULES
    question = re.sub(rules["blankTail"], "未填", question)
    source = unicodedata.normalize("NFKC", question).replace("’", "'")
    for cut in reversed(list(re.finditer(rules["withdraw"], source, lookup._FLAGS))):
        before, after = source[:cut.start()].lower(), source[cut.end():].strip()
        if (re.search(rules["wholeLog"], after, lookup._FLAGS) and
                not re.search(rules["sameScope"], after, lookup._FLAGS) and
                re.search(rules["logCue"], after, lookup._FLAGS)):
            return after
        if not re.search(rules["logCue"], before, re.ASCII):
            continue
        target = lookup.STEP_WORD.search(after)
        if not addressing:
            if (target and not re.search(rules["logCue"], after.lower(), re.ASCII) and
                    not re.search(rules["filterOnly"], cut[0], lookup._FLAGS)):
                continue
            return after
        if (target and not check_selection.matches("omit", after[:target.start()]) and
                re.search(rules["logCue"], after.lower(), re.ASCII) and
                re.search(rules["newAsk"], after.lower(), re.ASCII)):
            return after
    return question


def log_request(question):
    """Preserve every active address, including invalid or excluded ones."""
    question = _log_revision(question, addressing=True)
    words = intent.normalize(question)
    start = re.search(LOG_SCOPE, words)
    if (start and start.start() and words[start.end():].strip(" .,?!。？！") and
            not re.search(LOCAL_RECORD, words[:start.start()])):
        return question if len(words) != len(question) else question[start.start():]
    return question


_NOT_LISTED = (r"(?:的|项|行|这些|步骤|那些|记录){0,3}(?:先|也|都|全|均|请|一律|一概|统统){0,3}"
               r"(?:除外|忽略|排除|略过|(?:(?:别|不|不要|不用|不能|不必|无需)(?:再)?"
               r"(?:算|找|查|列|带|要|抄|管|报|念|收|写|复核|显示|包括|包含|计入)))")
# The target value and the observed value may occur in either order. Remove
# targets first so "should read open" cannot serve as an observed open.
_OBS_CN = (r"(?:实填|实测|实际[测量]|填报|记录|读数|量到|量出|测到|测出|填|记|写|标|勾)"
           r"(?:值|结果|读数)?的?(?:也|却|确实|同样|反而){0,2}(?:了|是|成|为|作|过|为的是|出来是)? *")
_OBS_EN = (r"\b(?:record(?:ed)?|actual|read|logged|measured|entered|marked|showed|wrote|got|observed|"
           r"reported|returned|came back|(?:meter|reading|entry|result) (?:was|is|says?|shows?)|"
           r"shows?(?! (?:continuity|isolation) (?:checks?|tests?|steps?|rows?|entries|readings?)\b)) "
           r"(?:(?:as|an?|the|it|down|(?:value|reading|result) (?:of|is|was)) ){0,3}")
_PLAN_CN = (r"(?:预期|按图(?:纸)?|图纸|设计|本(?:来)?应|应当|应该|本该|要求)"
            r"(?:上|规定|要求|值|为|是|应|该|读数|测得|测到|要|应该|应当){0,3} *")
_PLAN_EN = (r"\b(?:call(?:ed|s|ing)? for|expect(?:ed|s|ing)?|plan(?:ned)? for|require[ds]?|"
            r"specif(?:ies|ied)|should|supposed to|meant to|(?:drawing|design|print|plan) (?:says?|shows?)) "
            r"(?:(?:to|be|read|show|get|have|remain|an?|reading of|result of|value of|was|is) ){0,4}")
_OPEN_CN, _CLOSED_CN = r"(?:断(?!电)[开路]?|开路|不导?通(?!过)|\bopen\b)", r"(?:导?通(?!断|过)|闭合|\bclosed\b)"
_OPEN_EN = r"(?:opens?|open circuits?|break|disconnect(?:ed|ion)?|no continuity)\b"
_CLOSED_EN = r"(?:closed|connected|continuity|short)\b"
_LOG_OPEN = _OBS_CN + _OPEN_CN + "|" + _OBS_EN + _OPEN_EN
# "Recorded continuity disagrees" compares the continuity field itself.
# "Recorded continuity instead of an open" names a positive observation.
_CONTINUITY_NOUN = r"(?:actual|recorded|measured|logged|entered|observed|reported) continuity\b"
_CONTINUITY_FIELD = (r"(?:(?<=the )|(?<=their )|(?<=its ))" + _CONTINUITY_NOUN + "|" +
                     _CONTINUITY_NOUN + r" (?:(?:state|reading|value|result|check|test|measurement)s?|"
                     r"(?:and|versus|vs[.]?) (?:the )?(?:expected|planned|specified)|"
                     r"(?:that |which )?(?:is |was )?(?:(?:mis)?match(?:es|ed)?|(?:dis)?agree[ds]?|"
                     r"differ(?:s|ed|ent)?|(?:not |in)?consistent with|fail(?:s|ed)? to|"
                     r"(?:does|did|do)(?: not|n't)))\b")
_LOG_CLOSED = _OBS_CN + _CLOSED_CN + "|(?!" + _CONTINUITY_FIELD + ")" + _OBS_EN + _CLOSED_EN
_NO_VALUE = (r"(?:还)?(?:没(?:有)?|尚无|未有|没有给出|无)(?:(?:通断值?|实测值?|实际|有效)?读数|实测结果|通断值|实测值)|"
             r"\b(?:with(?:out| no)|have no|has no|lacks?|lacking|no|missing) (?:an? |any )?"
             r"(?:(?:actual|measured|recorded|meter|open or closed|closed or open) ){0,2}"
             r"(?:readings?|measurements?|results?|values?)\b|\bunmeasured\b")
# The same pair of labels under a single exclusion means measured only.
# Match this before removing either individual negative.
_SKIP = r"(?:跳过|跳测|略过|标跳|打跳)"
_SKIP_EN = r"(?:skips?|skipped)"
_AND_CN = r"(?:的)?(?:项|行|步骤)? *(?:以及|和|与|及|或|、|还是) *(?:明确|标了|填了|写了|记了|仍然|完全|还)?"
_AND_EN = (r"(?: rows| entries| ones| cells| boxes)? (?:and|or|nor|plus|separately from|versus) "
           r"(?:(?:the|those|rows|entries|ones|explicit|marked|as|left|still|completely) ){0,5}")
_UNREAD_PAIR = ("(?:" + _BLANK + _AND_CN + _SKIP + "|" + _SKIP + _AND_CN + _BLANK + ")")
_UNREAD_PAIR_EN = (r"\b(?:" + _BLANK_EN + _AND_EN + _SKIP_EN + "|" +
                   _SKIP_EN + _AND_EN + _BLANK_EN + r")\b")
_OMIT_EN = r"(?: rows| entries| ones| cells| boxes)? (?:do not|don't|should not|shouldn't) (?:count|belong|qualify|appear|apply)\b"
# Only distribute a shared omission over adjacent, fully recognized state
# names. An intervening step, connector, or arbitrary clause ends the list.
_STATE_CN = "(?:" + "|".join((_SKIP, _BLANK, _WRONG_READING, r"相符|一致|吻合|填对")) + ")"
_STATE_EN = (r"\b(?:skips?|skipped|blanks?|empty|unfilled|untouched|mismatches|matches|matching|"
             r"failures?|failed|passed|open|closed)\b")
_CELL_OPTION = r"\b(?:readings?|results?|values?|measurements?|skips?|skipped|blanks?|empty|unfilled)\b"
_DROP_BOTH = (_UNREAD_PAIR + _NOT_LISTED + "|" + _CN_EXCEPT + _UNREAD_PAIR +
              "|" + _NEG_ENTRY + _UNREAD_PAIR_EN + "|" + _UNREAD_PAIR_EN + _OMIT_EN +
              r"|\b(?:skip|neither) (?:rows |entries )?(?:marked )?" + _UNREAD_PAIR_EN)
LOG_MODIFIERS = {"measured": _DROP_BOTH, **LOG_MODIFIERS}
LOG_MODIFIERS.update(
    notOpen=_NEG_ENTRY + r"(?:opens?|break|disconnected)\b|" + _OBS_CN + _OPEN_CN + _NOT_LISTED +
            "|" + _CN_EXCEPT + _OBS_CN + _OPEN_CN,
    notClosed=_NEG_ENTRY + r"(?:closed|connected|continuity)\b|" + _OBS_CN + _CLOSED_CN + _NOT_LISTED +
              "|" + _CN_EXCEPT + _OBS_CN + _CLOSED_CN,
    notMatch=_NEG_ENTRY + r"(?:matches|matching|correct|passing|passed)\b|" + r"(?:去掉|排除|不列|不含|不要|忽略|不包括)(?:预期)?(?:相符|一致|吻合|填对)",
    unmeasured=r"(?:已(?:经)?|有)(?:有|填过|填了)?(?:通断读数|实测读数|读数|实测值|实测结果)" + _NOT_LISTED,
)
LOG_MODIFIERS["notSkipped"] += "|" + _SKIP + _NOT_LISTED + "|" + _SKIP_EN + _OMIT_EN
LOG_MODIFIERS["notSkipped"] += r"|\bskip (?:the |all )?(?:rows |entries )?marked (?:as )?skips?\b"
LOG_MODIFIERS["notBlank"] += "|" + _BLANK + _NOT_LISTED + "|" + _BLANK_EN + _OMIT_EN
LOG_MODIFIERS["notMismatch"] += "|(?:" + _WRONG_READING + ")" + _NOT_LISTED
LOG_LISTS["mismatch"] += "|" + _SHOW + r"\b(?:readings?|results?|checks?|measurements?|entries) (?:are|were|that are|that were) (?:incorrect|wrong)\b"
LOG_LISTS["match"] += "|" + _SHOW + r"\bmatching (?:readings?|results?|rows?|entries|checks?)\b"
LOG_LISTS["match"] += "|" + _SHOW + r"\b(?:that|which) (?:match|agree)(?=[.,]|$)"
LOG_LISTS["match"] += "|" + _SHOW + r"\b(?:opens?|closed|entries|results?|readings?) (?:were|was|are|is) correct\b"
LOG_LISTS["pending"] += ("|" + _PICK + r".{0,44}(?:(?:读数格|读数栏|结果栏|填报栏|实填栏|格子)(?:还|仍|是|为){0,2}空(?:的|着|白)|"
                          r"(?:一个字|什么)(?:都|也)没(?:填|写|记))|" +
                          _SHOW + r"\b(?:nothing (?:at all )?(?:written|entered|recorded)|no (?:entry|marks?) at all|contains? nothing)\b")
LOG_LISTS["notBlank"] = (_PICK + r".{0,36}(?:(?<![没未所])有(?:字|东西|内容)|写[了过]东西|不是空的|非空)|" +
                         _SHOW + r"\b(?:have|has|with) (?:any (?:entry|mark)|(?:some|any)thing (?:written|entered|recorded|filled in))\b")
LOG_LISTS["unmeasured"] = (_NO_VALUE + r"|(?:尚未|还没|没|未)(?:测|量)(?!错|对|到|出|得)|"
                           r"\b(?:untested|not (?:yet )?measured|haven't been measured)\b")
LOG_LISTS["open"] = _LOG_OPEN + r"|\bopen (?:readings?|entries|results?)\b"
LOG_LISTS["closed"] = _LOG_CLOSED + r"|\bclosed (?:readings?|entries|results?)\b"
LOG_LISTS["measured"] += ("|" + _SHOW + r"\b(?:(?:have|has|with|show(?:ed|s)?(?= (?:an?|actual|meter) )) (?:an? )?(?:actual |real |recorded )?(?:meter )?"
                          r"readings?(?: (?:entered|recorded|logged|on file))?|"
                          r"(?:have|has|with) (?:an? )?(?:entry|value|result) of (?:either )?(?:open or closed|closed or open)|"
                          r"(?:have|has|with) (?:either )?(?:an? )?(?:open or (?:a )?closed|closed or (?:an )?open) (?:recorded|entered|logged)|"
                          r"(?:been |were |was )(?:really |actually |already )?(?:measured|tested)|"
                          r"(?:have|has|with) (?:an? )?measurements? (?:taken|recorded|on file)|"
                          r"measured (?:entries|rows|ones|checks)|"
                          r"did (?:we|they|the operator|the tech(?:nician)?) (?:actually |already )?measure|"
                          r"(?:(?:meter|actual|recorded|measured) )?(?:readings?|values?) (?:entered|logged|recorded))\b")
LOG_LISTS["measured"] += (r"|\b(?:only (?:recorded )?|with (?:a recorded |an? )?|have (?:an? )?)"
                         r"(?:open or closed|closed or open) (?:readings?|results?|values?|entries|status)\b|"
                         r"\b(?:open or closed|closed or open) (?:readings?|results?|values?|entries) only\b|\b(?:only |with |have |has |already )(?:an? )?(?:actual |recorded |measured )"
                         r"(?:readings?|measurements?)\b|(?:只看|只抄|只要|找出|列出).{0,42}已(?:经)?有(?:通断)?读数")
LOG_LISTS["mismatch"] += (r"|\b(?:despite|instead of|rather than|contrary to) "
                          r"(?:(?:an?|the|expected|expecting|planned|intended|expectation of) ){0,3}"
                          r"(?:continuity|open|closed|isolation|break)\b")
READING_RULES = dict(
    # Canonicalize a complete trailing status object for the address guard.
    # A number after 排除 must always be validated as a row exclusion.
    blankTail=_BLANK + r"值?(?=(?:的|记录|行|项){0,3}(?:都|均|一律)?(?:先|暂时)?排除[ 。.?!？！]*$)",
    withdraw=r"(?:^|[,。;?!:.…]) *(?:(?:其实|等等|等一下|actually|wait|hang on|sorry|no) *[,.:] *)?"
             r"(?:(?:scratch|strike|cancel|drop|withdraw|forget|retract|disregard) (?:that|this|the previous)"
             r"(?: (?:filter|question|request|selection))?\b|"
             r"(?:that|this) was (?:my |the )?(?:previous|last|earlier|yesterday's) (?:question|request)\b|"
             r"(?:clear|remove|cancel|drop) (?:the |my |that )?(?:status |result )?filter\b|"
             r"(?:change|switch|replace) (?:the |my |that )?(?:status |result )?(?:filter|condition)(?: (?:to|with)\b|(?= *[.,;:!?]))|"
             r"no *, *(?=(?:i (?:need|want|meant)|show|give|list|read|tell|report)\b)|"
             r"(?:现在|这回|这次|请)?(?:改成|改为|换成|换为)(?= *(?:只|仅|请|列出|找出|筛出|挑出|查|报|看|列|给我))|"
             r"(?:先|暂时)?(?:别筛|不筛选?|取消筛选|撤回筛选|改问|改查|改看|重新问|问错了|说反了|算了(?=[,。;?!:.… ]))|"
             r"(?:上|前|刚才)(?:一|那一?)?(?:个问题|句|条|次筛选|个条件)(?:作废|撤回|不算了?))"
             r"[,。;?!:.… ]*(?:and +)?",
    logCue=r"工单|记录|结果|实测|读数|判定|跳过|空白|空着|留空|没填|未填|漏填|没测|未测|测错|不符|相符|没过|错误|异常|有出入|错项|"
           r"\b(?:log|worksheet|work order|readings?|entries|results?|recorded|entered|measured|failed|failures?|pass(?:ed)?|"
           r"skipped|skips?|blanks?|empty|exceptions?|mismatch(?:es)?|disagree[ds]?|[pw] rows)\b",
    wholeLog=r"(?:全单|全表|整[张份个本套](?:工单|表单?|日志|记录|单子))|"
             r"\b(?:whole|full|entire|complete) (?:(?:test|measurement|inspection) )?(?:work ?order|worksheet|sheet|table|log|record)\b",
    sameScope=r"(?:原来?的?|同一)(?:范围|[一这那]?组|几[个行项步])|[这那](?:些|几|组)|"
              r"\b(?:same (?:set|group|range|rows|scope)|(?:of|among|for) (?:those|these|them))\b",
    filterOnly=r"筛选?|条件|\b(?:filter|condition)\b",
    newAsk=LOG_ASK + r"|读|念|各自|分别|怎么|什么|\b(?:read|what|tell|how|report|check|recite)\b",
    quotes=r"""["“”‘’「」『』]|(?<![a-z])'|'(?![a-z])""",
    skipToken=r"((?:写|记|填|标|勾|打)(?:了|的是|作|为|成)?|明确|手动) *\bskip\b",
    expectedOpen=_PLAN_CN + _OPEN_CN + "|" + _PLAN_EN + _OPEN_EN,
    expectedClosed=_PLAN_CN + _CLOSED_CN + "|" + _PLAN_EN + _CLOSED_EN,
    # A concession keeps both correct and incorrect values. Its embedded
    # predicate is not an extra constraint.
    concession=r"\b(?:even (?:when|if|where|though)|regardless of whether|whether or not|"
               r"irrespective of whether|no matter (?:if|whether)) [^,]{0,55}?"
               r"\b(?:mismatch(?:es|ed)?|(?:dis)?agree[ds]?|match(?:es|ed)?|differ(?:s|ed)?|"
               r"correct|wrong|pass(?:es|ed)?|fail(?:s|ed)?)\b|"
               r"\bnot (?:just|only) (?:the )?(?:(?:ones|rows|those) that )?(?:failed|passed|failures?|mismatches|errors|matches|correct ones|blanks?|skips?)\b|"
               r"\b(?:passes and failures|failures and passes|matches and mismatches|mismatches and matches|"
               r"correct and incorrect|incorrect and correct)\b|"
               r"(?:即使|哪怕|就算|无论|不论|不管|不看|不分|不考虑)[^,]{0,22}?"
               r"(?:不?一致|不?符合?|不?相符|不?吻合|对不对|对错|相反|对不上|对得上)",
    # A note about how to count skip is not a request for the skip rows.
    skipNote=r"\b(?:count|treat) (?:an? |the )?(?:written |explicit |recorded )?skips? "
             r"as (?:an? )?(?:entry|non[- ]?blank|filled)\b|"
             r"\b(?:a |an |the )?(?:written |explicit |recorded )?skips? "
             r"(?:also )?(?:counts?|qualif(?:y|ies)) as (?:an? )?(?:entry|non[- ]?blank|filled)\b|"
             r"(?:写了|标了|填了|记了)?跳过(?:的)?(?:也|就)?算(?:作|是)?(?:有记录|填过|已填|填写|填了|非空)",
    noValue=r"(?:" + _NO_VALUE + r")(?: (?:entered|recorded|logged|on file)\b)?|"
            r"\b(?:lack(?:s|ing)?|without|have no|has no|missing) (?:an? )?"
            r"(?:(?:recorded|actual|measured|logged) )?(?:open or closed|closed or open)\b|"
            r"(?:尚未|没(?:有)?|未)(?:记录|填报|写入|填写|填过|填)(?:过)?(?:通断|实测值|实测结果|读数)",
    nothingWritten=r"连(?:个)?跳过(?:都|也)没(?:标|写|记|填)",
    noContinuity=_OBS_EN + r"no continuity\b",
    confirmsOpen=r"\b(?:readings?|results?|measurements?) (?:that |which )?confirm(?:ed|s)? isolation\b",
    confirmsClosed=r"\b(?:readings?|results?|measurements?) (?:that |which )?confirm(?:ed|s)? continuity\b",
    requireBoth=r"同时(?:满足|符合|是|有|标|记|为)|既.{0,22}又|"
                r"\b(?:simultaneously|at the same time|both (?:marked |recorded |measured )?(?:open|closed|blank|skipped) and)\b",
    ambiguous="记录条件互相冲突，请分开查询或明确要保留的状态",
    # Reading the other rows too, or annotating a range, is not a filter.
    replay=r"\b(?:what did|what does) (?:the |our |this )?(?:log|record|sheet) (?:show|say|contain)\b|"
           r"\b(?:read back|read off|recite|repeat) (?:all |the |these |those )*(?:rows|entries|records|values|results) "
           r"(?:for|of|on|at)\b.{0,100}\b(?:distinct|separate|distinguish|tell apart)\b|"
           r"\b(?:the rest|(?:remaining|other) (?:(?:reading|log|result|status|record|data) )?(?:entries|rows|records|checks|ones|values|cells|boxes|fields))\b"
           r".{0,24}\b(?:too|as well|also|say|show|read)\b|"
           r"(?:剩下|其余|其他|剩余)(?:的|几|各|这些|那|项|条|行|步){0,6}.{0,16}(?:怎么填|什么|原记录|列出|写出|也报|也说|也念)|"
           r"(?:原记录|记录|实填|原始值)(?:逐[个行项条]|分别|依次|都|全部)*(?:念|读|报|复述|照抄)|"
           r"(?:逐[条项行个]|每一?[条项行个]|分别|各自|都[要报])[^,]{0,38}.{0,18}"
           r"(?:没测|未测|没填|未填|空白|跳过)(?:的|了)?(?:也|都|同样)(?:请|要)?(?:说|报|读|念|写|标|列|显示|算)|"
           r"\bwith and without (?:an? )?(?:readings?|measurements?)\b|\b(?:blank|empty|skipped|measured) or not\b|"
           r"(?:看不清|分不清|没看懂).{0,28}(?:还是|或者).{0,48}(?:逐[个行项条]|分别|依次)",
    # Keep the plan grammar's narrow exception for "or" limited to these
    # unambiguous status combinations. Richer phrasing is log-only.
    bothUnread=r"(?:空白|留空|未填|没填)(?:的)?(?:以及|和|与|或|、)(?:明确)?跳过|"
               r"跳过(?:的)?(?:以及|和|与|或|、)(?:空白|留空|未填|没填)|"
               r"\b(?:skips?|skipped)(?: rows| entries| ones)? (?:and|or) (?:left )?(?:blanks?|unfilled|empty)\b|"
               r"\b(?:blanks?|unfilled|empty)(?: rows| entries| ones)? (?:and|or) (?:explicit )?(?:skips?|skipped)\b",
    pairedStates=_UNREAD_PAIR + "|" + _UNREAD_PAIR_EN,
    # "Include blanks and skips" annotates a readback. An independent
    # predicate, such as "list rows without a reading", still applies.
    includePair=r"(?:包括|包含|算上|一并列出)" + _UNREAD_PAIR + "|" +
                _UNREAD_PAIR + r"(?:的|了)?(?:也|同样)(?:请|要|帮我){0,2}(?:列|报|标|注明|算|显示)|"
                r"\b(?:include|including|also show) (?:(?:the|any|all|explicit) ){0,3}" + _UNREAD_PAIR_EN +
                r"|\bwith " + _UNREAD_PAIR_EN + r"(?: rows| entries| cells)? (?:too|as well)\b|"
                r"\b(?:include|including|even if|even the) (?:(?:the|any|all|those|with) ){0,4}no reading\b",
    splitUnread=r"哪[些几][^,]{0,32} *(?:,|、|和|以及) *哪[些几]|"
                r"\bwhich\b[^,]{0,65}(?:, *| and )(?:and )?which\b|"
                r"\b(?:split|group|divide|sort)\b[^,]{0,40}\b(?:into|by)\b|"
                r"分开(?:报|抄|列)|分成|分两组|两类都|两种都",
    includeSkip=r"(?:跳过|跳测|略过)(?:的|了)?(?:也|同样)(?:请|要|帮我){0,2}(?:算|列|报|标|注明|包括|包含|在内)|"
                r"(?:包括|包含|算上)(?:标了|记了|写了)?跳过|"
                r"\beven if (?:it is|it's|marked|recorded) (?:an? |as )?skip\b|"
                r"\b(?:include|including|also show|even the|even if) "
                r"(?:(?:the|all|any|those|ones|explicit|explicitly|marked|as|rows|entries|that|were|are) ){0,7}"
                r"(?:skips?|skipped)\b",
    perRow=r"逐[条行项个]|每一?[条行项个]|分别|各自|\b(?:each|every|all|one by one|row by row|read back|read off)\b",
    # Enumerating possible answers to a question about a cell does not
    # select those statuses. Keep an independent earlier filter intact.
    statusChoice=r"(?:(?:^|, *)(?:did|does|was|were|is|are|has|have) (?:there|it|we|they|each|every|the|anyone|someone)\b|"
                 r"\b(?:whether|tell me if|say if)\b)[^,]{0,52}?" + _CELL_OPTION +
                 r"[^,]{0,36}(?:, *(?:mark|marked|was|were|is|did|a|an|skipped|left)\b[^,]{0,28})? *"
                 r"\bor\b[^,]{0,34}?" + _CELL_OPTION,
    annotation=r"(?:, *| and )(?:and )?(?:then |also )?(?:annotate|indicate|mark|note|noting|label|tell me|say|flag) "
               r"(?:which|for each|each|any|where|whether|entries|those|skipped|failures|mismatches)\b.*|"
               r"[,、] *(?:并|再|然后|同时)?(?:标出|标明|注明|标注|写明|说明|备注)(?:其中|每一?[条行项]|哪些|哪几|是|有无|是否).*",
    summary=r"(?:进度|总步数|总共多少|计数|分别统计|数量|多少条).{0,90}(?:跳过|空白|未填|没填|相符|符合)|"
            r"\b(?:progress|how far|how many|total).{0,140}\b(?:and how many|how many|skips?|skipped|blanks?|separately)\b",
    listOnly=r", *(?=(?:只[列报给抄]|仅[列报给抄]|(?:only (?:list|give|show)|(?:list|show|give) only)\b))",
    revise=r"(?:说反了|条件.{0,10}改成|术语用错了|\bon second thought\b|\bwrong term\b|\blet me rephrase\b|"
           r"\b(?:wait|hang on|hold on)\b(?= *,)|(?:等等|等一下)(?= *,))"
           r"[^,]{0,24}, *(?=.{0,100}(?:" + LOG_ASK + r"))",
    # Preserve two-state output requests as such, not two competing predicates.
    eitherValue=r"\b(?:open or closed|closed or open)(?: (?:state|circuit))?\b|(?:通还是断|断还是通|通或断|断或通)",
    distinguish=r"(?:区分|分清|分开列|分别说明|区别).{0,25}(?:空白|留空|未填|没填|跳过)|"
                r"\b(?:distinguish|tell apart|separate)\b.{0,44}\b(?:skips?|skipped|blanks?|empty)\b",
    includeBlank=_BLANK + r"(?:的|了|项|行|格子|单元格){0,3}(?:(?:也|同样)(?:请|要|帮我|给我|一并){0,3}"
                 r"(?:标|写|报|算|保留|列|包括|说明|显示|说|指出|注明|备注|提醒|别漏)|算进|计入|别漏掉)|"
                 r"(?:包括|包含|算上|一并列出)(?:所有|那些|尚|还)?" + _BLANK + r"|"
                 r"\b(?:include|including|even if|even the|also show) "
                 r"(?:(?:the|any|all|those|left|still|rows|cells|entries|that|are|were) ){0,6}" +
                 _BLANK_EN + r"\b|\b" + _BLANK_EN + r"(?: rows| entries| cells)? (?:too|as well)\b",
    eitherAllowed=r"(?:不限|无论|不管|不分|不区分|不论)(?:实填|实测|填|测|记)?(?:了|为|是)?(?:通还是断|断还是通|通或断|断或通)|"
                  r"\b(?:whether|irrespective of|regardless of) (?:recorded |read |entered )?(?:open or closed|closed or open)\b",
    # A single exclusion verb may govern a pair of states.
    statesEn=_STATE_EN,
    statesZh=_STATE_CN,
    offList=r"(?<!not )(?<!n't )\b(?:keep(?:ing)?|kept|leav(?:e|ing)|left|tak(?:e|ing)) "
            r"(?:(?:all|any|the|explicit|completely|marked|as) ){0,4}(" + _STATE_EN + r")"
            r"(?: (?:rows|entries|ones|cells|boxes|checks|steps))? (?:off|out of) "
            r"(?:(?:the|our|my|this|that|your) )?(?:(?:skip|blank|failure|result|review|handoff) )?"
            r"(?:list|report|queue|tally|count|summary)\b",
    omitEn=r"\b(?:exclude|omit|ignore|leave out|(?:do not|don't) (?:count|include|show)) (?:the )?(" +
           _STATE_EN + r"(?:(?:, *(?:(?:and|or) )?| (?:and|or) )" + _STATE_EN + r"){1,4})",
    omitZh="(" + _STATE_CN + r"(?:的? *(?:、|和|及|与|或|以及) *" + _STATE_CN + r"){1,4})" + _NOT_LISTED,
    omitPair=r"\bleave +((?:explicit |recorded )?(?:skips?|blanks?|failures?|mismatches)) +and +"
             r"((?:explicit |recorded )?(?:skips?|blanks?|failures?|mismatches)) +off\b",
)


def list_kind(question):
    from . import check_selection, row_scope
    rules = READING_RULES
    question = _log_revision(question, addressing=False)
    # "Skip P004" is an exclusion, "which rows were skipped" is a status.
    # Resolve the former before reading the latter, exactly as requested().
    raw = lookup.references(question, keep_exclusions=True)
    words, omitted = check_selection.exclusions(raw)
    words = (words if omitted else lookup.references(question)).lower()
    words = re.split(rules["revise"], words, flags=re.ASCII)[-1]
    words = re.sub(rules["quotes"], "", words)
    words = re.sub(rules["skipToken"], r"\1跳过", words, flags=re.ASCII)
    if re.search(rules["summary"], words, re.ASCII):
        parts = re.split(rules["listOnly"], words, flags=re.ASCII)
        if len(parts) == 1:
            return None
        words = parts[-1]
    if re.search(rules["replay"], words, re.ASCII) or re.search(row_scope.RULES["consistency"], words, re.ASCII):
        return None
    if re.search(rules["perRow"], words, re.ASCII):
        words = re.sub(rules["annotation"], " ", words, flags=re.ASCII)
    for rule in ("statusChoice", "concession", "skipNote", "distinguish"):
        words = re.sub(rules[rule], " ", words, flags=re.ASCII)
    words = re.sub(rules["offList"], r"omit \1", words, flags=re.ASCII)
    words = re.sub(rules["omitPair"], r"omit \1 and omit \2", words)
    for language, verb in (("En", "omit "), ("Zh", "排除")):
        labels = rules["states" + language]
        words = re.sub(rules["omit" + language], lambda m:
                       " ".join(verb + state for state in re.findall(labels, m[1], re.ASCII)), words, flags=re.ASCII)
    words = re.sub(rules["noValue"], "no reading", words, flags=re.ASCII)
    words = re.sub(rules["nothingWritten"], "留空", words)
    # A request such as "list measured entries and say whether each matched"
    # still has a valid measured-only predicate outside the judgement phrase.
    words = re.sub(LOG_JUDGEMENT, " ", words)
    modifiers = set()
    targets = set()
    ask = re.search(LOG_ASK, words)
    if ask:
        for value in ("open", "closed"):
            words, count = re.subn(rules["expected" + value.capitalize()], " ", words, flags=re.ASCII)
            if count:
                targets.add(value)
            if re.search(rules["confirms" + value.capitalize()], words, re.ASCII):
                modifiers.update((value, "match"))
        words = re.sub(rules["noContinuity"], "measured open", words, flags=re.ASCII)
        for kind, pattern in LOG_MODIFIERS.items():
            words, count = re.subn(pattern, " ", words, flags=re.ASCII)
            if count:
                modifiers.add(kind)
        words = re.sub(rules["includePair"], " ", words, flags=re.ASCII)
        words, count = re.subn(rules["pairedStates"], " ", words, flags=re.ASCII)
        if count:
            modifiers.add("unmeasured")
    words, include_skip = re.subn(rules["includeSkip"], " ", words, flags=re.ASCII)
    words, include_blank = re.subn(rules["includeBlank"], " ", words, flags=re.ASCII)
    alternatives = re.sub(rules["eitherValue"], "value", words)
    unrestricted = re.search(rules["eitherAllowed"], words)
    choices = set()
    for kind, pattern in LOG_LISTS.items():
        if kind in ("open", "closed", "unmeasured"):
            if ask and (kind == "unmeasured" or not unrestricted) and re.search(pattern, alternatives, re.ASCII):
                choices.add(kind)
        elif re.search(pattern, words, re.ASCII):
            choices.add(kind)
    if (({"skip", "pending"} <= choices and re.search(rules["splitUnread"], words, re.ASCII)) or
            ("pending" in choices and include_skip) or ("skip" in choices and include_blank)):
        choices.difference_update(_UNREAD)
        choices.add("unmeasured")
    if modifiers == {"notSkipped"} and not choices and re.search(LOG_MISSING, words):
        return "pending"
    requests = modifiers | choices
    # A design value alone says nothing about what the operator entered.
    # Constrain the measured value only when its role is independently given.
    observed = requests & {"open", "closed"}
    if len(targets) == len(observed) == 1:
        requests.add("match" if observed == targets else "mismatch")
    elif len(targets) == 1 and not observed and len(requests & {"match", "mismatch"}) == 1:
        requests.add("open" if ("open" in targets) == ("match" in requests) else "closed")
    if not requests or (len(requests) > 1 and re.search(LOG_EITHER, alternatives)):
        return None
    allowed = set.intersection(*(set(LOG_ACCEPTS[k]) for k in requests))
    if not allowed and re.search(rules["requireBoth"], words, re.ASCII):
        raise BoardError(rules["ambiguous"])
    return next((name for name, states in LOG_ACCEPTS.items() if set(states) == allowed), None)


def log_note(selection):
    within = selection.get("within")
    where = f"指定的 {len(within)} 步中" if within else "整份记录中"
    return f"{where}{selection['label']}的有 {selection['count']} 步。"


def examples(choice):
    """Two local analogues and one example of every competing intent."""
    support = [(x, t) for _, x, t in choice.neighbors if t == choice.topic][:2]
    rivals = [t for _, t in choice.scores if t != choice.topic]
    contrast = [next((x, t) for _, x, t in choice.neighbors if t == rival) for rival in rivals]
    return list(reversed(support + contrast))


def neutral_examples(neighbors):
    """The closest seven in the request's language. Nearest last, no class quotas or scores."""
    return [(text, tag) for _, text, tag in neighbors[:7][::-1]]


def prompt(question, choice, *, no_hint=False):
    lines = ["Choose a topic using the request and relevant evidence."]
    if no_hint:
        lines.extend(f"{text} -> {tag}" for text, tag in neutral_examples(choice.neighbors))
        lines.append(f"{question.strip()} ->")
    else:
        lines.extend(f"{text} | {HINTS[tag]} -> {tag}" for text, tag in examples(choice))
        lines.append(f"{question.strip()} | {HINTS[choice.topic]} ->")
    request = "\n".join(lines)
    if len(request.encode("utf-8")) > 2020:
        raise BoardError("问题过长，请缩短或直接指定 --topic")
    return request


def run_model(question, runner, model, choice, *, no_hint=False):
    """Run one trusted local binary with no report, board, log or shell arguments."""
    if not runner or runner.name not in ("llama-completion", "llama-completion.exe") or not runner.is_file():
        raise BoardError("请用 --runner 指定本地 llama-completion 程序")
    if not model or model.suffix.lower() != ".gguf" or not model.is_file():
        raise BoardError("请用 --model 指定本地 GGUF 模型文件")
    # No inherited LLAMA_ARG_* overrides, proxies, model tokens or user prompt caches.
    env = {k: os.environ[k] for k in ("SystemRoot", "WINDIR", "LANG") if k in os.environ}
    with tempfile.TemporaryDirectory(prefix="pw-query-") as folder:
        env.update(HOME=folder, USERPROFILE=folder, TMPDIR=folder, TEMP=folder, TMP=folder)
        request = Path(folder) / "question.txt"
        request.write_bytes(prompt(question, choice, no_hint=no_hint).encode("utf-8"))
        cmd = [str(runner.resolve()), "-m", str(model.resolve()), *FLAGS, "-f", str(request)]
        try:
            proc = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True,
                                  cwd=folder, env=env, timeout=90)
        except subprocess.TimeoutExpired as ex:
            raise BoardError("本地模型超时，未选择主题。可改用 --topic") from ex
    if proc.returncode:
        raise BoardError(f"本地推理失败（{proc.returncode}），检查程序版本和模型文件，或使用 --topic")
    return proc.stdout.decode("utf-8")


def choose(topic, question, runner, model, *, no_hint=False):
    if topic:
        if runner or model:
            raise BoardError("--topic 无需模型。使用模型时改用 --question")
        return topic, None, None
    question = intent.validate(question)
    if len(question) < 2:
        raise BoardError("请用简短问题说明想查询的内容")
    choice = intent.classify(question)
    if not runner and not model:
        return choice.topic, None, choice
    raw = run_model(question, runner, model, choice, no_hint=no_hint)
    label = raw.strip()
    if label != "other" and label not in TOPICS:
        raise BoardError("未识别到可查的主题。请用 --topic 指定 " + " / ".join(TOPICS))
    return label, raw, choice


def _source(board, pad):
    if not pad:
        return "无该脚"
    return f"{pad['net'] or '未接'} [{board['source']}:{pad['evidence']['mapping']}]"


def answer(topic, doc, readings, names, verdict, *, change_pads=None):
    """Select a view over a freshly computed report. Never interpret model-generated facts."""
    plan, old = doc["plan"], doc["baseline"]
    prior_name, current_name = revision_labels(doc)
    scope = "、".join(old["refs"]) if old and old["refs"] else "全板"
    lines = [f"{TOPICS[topic]} · {prior_name + ' → ' if old else ''}{current_name} · "
             f"{scope} · {verdict[doc['status']]}"]
    if topic == "changes":
        if not old:
            raise BoardError("没有基准，无法判断换版差异。请给出 --base 或 --lock")
        selected = None if change_pads is None else set(change_pads)
        evidence = doc["issues"]
        if selected is not None:
            # The verdict and plan still describe the original comparison.
            # An empty scoped result never falls back to the whole report.
            evidence = [item for item in evidence if item["key"] in selected]
            lines[0] = (f"{TOPICS[topic]} · {prior_name} → {current_name} · 本次匹配 {len(selected)} 个焊盘"
                        f" · 完整比较（{scope}）{verdict[doc['status']]}")
        if not evidence:
            lines.append("限定范围内没有符合筛选条件的焊盘。" if selected is not None and not selected
                         else "所选焊盘没有发现变化。" if selected is not None else "比较范围内没有发现变化。")
        for change in evidence:
            detail = ""
            if "mm" in change:
                detail = f" · 位移 {change['mm']} mm"
            if "partner" in change and (selected is None or change["partner"] in selected):
                detail = " · 互换脚 " + change["partner"]
            if change["kind"] == "peers":
                detail = " · 远端移除 " + "、".join(change["removed"]) + " 新增 " + "、".join(change["added"])
            lines.append(f"{change['key']} {names[change['kind']]}  {_source(old, change['old'])}"
                         f" → {_source(doc, change['new'])}{detail}")
        if selected is not None:
            lines.append("完整差异可用 --topic changes 查看。")
    elif topic == "probes":
        evidence = plan.get("diagnosis")
        if not evidence:
            raise BoardError("没有可用的双参照。核对基准、差异和可达范围，常规步骤请查看 check 报告")
        lines.append("仅限断电、未装元件、无外接线的独立裸板。以下为设计预期。")
        for key, pair in evidence.items():
            first, second = pair["anchors"]
            lines.append(f"固定 {key}，先碰 {first} 应通 ({pair['current']})，再碰 {second} 应断 ({pair['previous']})")
    elif topic == "log":
        if readings is None:
            raise BoardError("缺少测量记录，请用 --log 提供与计划配套的记录")
        evidence = readings
        lines.append(f"填报 {readings['tested']} 步，异常 {len(readings['failed'])} 步，"
                     f"待测 {len(readings['pending'])} 步。跳过仍属待测。")
        if not plan["steps"]:
            lines.append("没有可测点对，不能据此判定通过。")
        value = {"closed": "通", "open": "断"}
        for item in readings["mismatches"]:
            lines.append(f"{item['id']} {item['a']} ↔ {item['b']}  "
                         f"预期{value[item['expected']]}，填报{value[item['recorded']]}")
        if "conflicts" in readings:
            conflict = readings["conflicts"]
            lines.append(f"稳定导通假设下，{conflict['open'][0]} 填断，与填通的路径 "
                         + " → ".join(conflict["path"]) + " 矛盾。保留原记录，整组复测。")
    elif topic == "coverage":
        s = evidence = plan["summary"]
        lines.extend([f"选中 {len(s['selected'])}/{s['totalNets']} 网，可达 {s['accessible']} 点。"
                      f"全板未分配 {s['unassigned']} 点，所选范围排除或不可达 {len(s['hidden'])} 点，"
                      f"不足两点的网络 {len(s['singles'])} 个。",
                      f"同网逐对 {s['naive']} → 树检查 {s['joins']}，常规隔离 {s['isolate']}/{s['possible']} 网对，"
                      f"补测 {s.get('extra', 0)}，合计 {len(plan['steps'])} 步。计划次数不代表完成量。"])
    else:
        raise BoardError("没有对应的证据主题")
    lines.extend("提示  " + n for n in doc["notes"])
    lines.append(f"{plan['face']} · 计划 {plan['id'][:12]} · 仅供复核，不能证明实板质量")
    return dict(topic=topic, status=doc["status"], plan=plan["id"], board=doc["digest"],
                baseline=old, evidence=evidence, text="\n".join(lines))


def guide(topic, evidence):
    """Extra detail for natural questions. Keep the structured evidence unchanged."""
    if topic == "probes":
        return [f"{key} 本版 {pair['nets'][0]} · 旧版 {pair['nets'][1]}"
                for key, pair in evidence.items()]
    if topic == "log" and evidence["pending"]:
        pending = evidence["pending"]
        extra = " … 完整编号见 --json 的 evidence.pending" if len(pending) > 36 else ""
        return ["待测编号 " + "、".join(pending[:36]) + extra]
    if topic == "coverage":
        return ["计划步数不代表完成量。查看实测进度请用 --topic log 和同计划的 --log 文件。"]
    return []


def details(topic, evidence):
    """Supplement the summary with actual selected names and the scope exclusions."""
    lines = guide(topic, evidence)
    if topic == "coverage":
        for key, heading in (("selected", "计划网名"), ("singles", "不足两点"), ("hidden", "排除或不可达")):
            values = evidence[key]
            if values:
                tail = f" … 其余 {len(values)-20} 个见 --json 的 evidence.{key}" if len(values) > 20 else ""
                lines.append(heading + "  " + "、".join(values[:20]) + tail)
    if topic == "log":
        lines.insert(0, f"填报与预期一致 {evidence['tested'] - len(evidence['failed'])} 步。相符项也可能涉及矛盾读数。")
    return lines


def supplement(question, topic, result, readings, recorded, baseline, rows, pins):
    """Direct answers derived from the selected design evidence. No model-generated text."""
    extra, first = {}, []
    if topic == "coverage" or pins:
        data = lookup.workload(result, readings)
        first.extend(lookup.visit_text(data, p["key"]) for p in pins or ())
        if topic == "coverage":
            pair = lookup.named_pair(question, data) if question else None
            if pair:
                extra["netPair"] = pair
                first.insert(0, lookup.pair_text(pair))
            elif question:
                note = lookup.pair_issue(question, data)
                if note:
                    extra["pairWarning"] = note
                    first.insert(0, note)
            first.extend(lookup.workload_text(data))
            extra["workload"] = data
    if topic == "log":
        first.append(lookup.consistency(lookup.workload(result, readings)["measurements"]))
    if topic == "probes":
        if rows:
            keys = [p["key"] for card in rows for p in card["pins"]]
            facts = {p["key"]: p for p in lookup.points(result, baseline, keys)}
            prior_name, current_name = revision_labels(result)
            designs = lookup.comparisons(rows, facts, current_name, prior_name)
            extra["designs"] = designs
            first.append(lookup.DESIGN_NOTE)
            for design in designs:
                first.extend([design["prior"]["text"], design["current"]["text"]])
        pairs = lookup.reference_patterns(result["plan"], recorded, readings, rows)
        if pairs:
            extra["patterns"] = pairs
            first.append(lookup.REFERENCE_RULE)
            first.extend(item["text"] for item in pairs)
    if first:
        extra["summary"] = first
    return extra


def design_answer(result, baseline, ids, *, unplanned=False):
    prior_name, current_name = revision_labels(result)
    pair = lookup.compare_terminals(lookup.points(result, baseline, ids), current_name, prior_name)
    lines = [pair["prior"]["text"], pair["current"]["text"], lookup.DESIGN_LIMIT]
    if unplanned:
        lines.insert(0,lookup.NO_DIRECT)
    reply = dict(topic="probes" if unplanned else "design", status=result["status"],
                 plan=result["plan"]["id"], board=result["digest"],
                 baseline=result["baseline"], evidence=pair, text="\n".join(lines))
    if unplanned:
        reply["planned"] = False
    return reply


def explain_choice(args, reply, choice, raw):
    if args.explain and choice:
        reply["route"] = choice.explanation()
        if raw is not None:
            reply["route"]["modelHint"] = None if args.no_hint else HINTS[choice.topic]
            reply["route"]["modelPrompt"] = prompt(args.question, choice, no_hint=args.no_hint)


def coordinates(args, reply, result, baseline, ids):
    """Never expand an unbound question to other pads. The log has no measured XY."""
    if not args.xy and (args.json or not (args.pin or args.step or
            (args.question and re.search(
                r"坐标|位移|挪了|平移|偏移|多少毫米|几毫米|(?<![a-z])(?:xy|coordinates?|displacements?|mm|millimet(?:er|re)s?)(?![a-z])",
                intent.focus(args.question))))):
        return
    keys = list(dict.fromkeys(ids))
    if not keys:
        raise BoardError("请指定要对照坐标的焊盘或步骤，如 --pin J5.3 --xy 或 --step W001 --xy")
    rows = placement.positions(result, baseline, keys)
    if args.json:
        reply["positions"] = rows
        reply["positionNote"] = placement.NOTE
    else:
        lines = [placement.NOTE, *(p["text"] for p in rows)]
        if "guide" in reply:
            reply["guide"].extend(lines)
        else:
            reply["text"] += "\n" + "\n".join(lines)


def respond(args, result, readings, names, verdict, recorded=None, baseline=None):
    """Resolve the requested view. A failed external run cannot silently become a local win."""
    pins = args.pin
    exact = args.step
    if args.no_hint and not (args.question and args.runner and args.model):
        raise BoardError("--no-hint 需要同时指定 --question、--runner 和 --model")
    if args.trace_choice and not args.question:
        raise BoardError("--trace-choice 只用于 --question 选题，直接按编号查询无需选题")
    if args.design_pair:
        if args.runner or args.model:
            raise BoardError("--design-pair 直接按焊盘号查询，无需指定模型")
        reply = design_answer(result, baseline, args.design_pair)
        coordinates(args, reply, result, baseline, args.design_pair)
        print(json.dumps(reply,ensure_ascii=False) if args.json else reply["text"])
        return 0
    if args.net_pair:
        if args.xy:
            raise BoardError("--net-pair 没有唯一的焊盘位置，请使用 --step 或 --pin 查询坐标")
        if args.runner or args.model:
            raise BoardError("--net-pair 直接按网名查询，无需指定模型")
        data=lookup.workload(result,readings)
        pair=lookup.isolation_pair(data,*args.net_pair)
        text=lookup.pair_text(pair)
        print(json.dumps(dict(topic="isolation",status=result["status"],plan=result["plan"]["id"],
                              board=result["digest"],evidence=pair,text=text),ensure_ascii=False)
              if args.json else text)
        return 0
    if args.question and not args.model and not args.runner:
        raw = intent.validate(args.question)
        # A shortcut must never change how the complete physical statement
        # is handled. Let choose() report the reason before decoding targets.
        if not intent.bench.state(intent.normalize(raw), intent.powered):
            pool = set(result["pads"])
            if baseline:
                pool.update(baseline["pins"])
            pins = lookup.pin_expression(raw, pool, result["pads"])
            if not pins and lookup.STEP_WORD.fullmatch(intent.normalize(raw)):
                exact = lookup.steps_in(intent.normalize(raw), result["pads"], ())
    if pins:
        if args.runner or args.model:
            raise BoardError("--pin 直接按焊盘查询，无需指定模型")
        reply = lookup.by_pin(result, lookup.points(result, baseline, (k.strip() for k in pins)))
        if args.explain or not args.json:
            counts=lookup.workload(result,readings)
            reply["summary"]=[lookup.visit_text(counts,p["key"]) for p in reply["evidence"]]
            reply["text"]+="\n"+"\n".join(reply["summary"])
        coordinates(args, reply, result, baseline, (item["key"] for item in reply["evidence"]))
        print(json.dumps(reply, ensure_ascii=False) if args.json else reply["text"])
        return 0
    if exact:
        if args.runner or args.model:
            raise BoardError("--step 直接按当前计划查询，无需指定模型")
        rows = lookup.cards(result, (lookup.step_id(s) for s in exact), readings, recorded)
        reply = lookup.exact(result, rows)
        coordinates(args, reply, result, baseline, (p["key"] for row in rows for p in row["pins"]))
        print(json.dumps(reply, ensure_ascii=False) if args.json else reply["text"])
        return 0
    topic, raw, choice = choose(args.topic, args.question, args.runner, args.model, no_hint=args.no_hint)
    # Log the decision before resolving an identifier. Never copy the question,
    # board data, local paths or the log into this optional record.
    if args.trace_choice:
        trace = dict(schema="pinwitness/choice-1",index=choice.topic,reason=choice.reason,
                     raw=raw,hint=HINTS[choice.topic] if raw and not args.no_hint else None)
        print(json.dumps(trace,ensure_ascii=True,separators=(",",":")),file=sys.stderr,flush=True)
    conflict = choice is not None and choice.topic != topic
    blocked = conflict and choice.topic == "other"
    refused = topic == "other" or blocked
    if choice and topic=="probes" and not conflict:
        free = lookup.unplanned_design(args.question, result, baseline)
        if free:
            reply = design_answer(result, baseline, free, unplanned=True)
            coordinates(args, reply, result, baseline, free)
            if raw is not None:
                reply["raw"] = raw
            explain_choice(args, reply, choice, raw)
            print(json.dumps(reply,ensure_ascii=False) if args.json else reply["text"])
            return 0
    rows = []
    selected_log = None
    if not refused and choice and topic in ("log", "probes"):
        question = log_request(args.question) if topic == "log" else args.question
        ids = lookup.requested(question, result, prior=baseline)
        # Materialize and validate the requested operations *before* applying a
        # status filter. A misspelled step is not a valid empty selection.
        if ids:
            rows = lookup.cards(result, ids, readings, recorded)
        if topic == "log" and readings is not None and recorded is not None:
            kind = list_kind(question)
            if kind:
                if not ids:
                    keys = (readings["failed"] if kind=="mismatch" else readings["pending"]
                            if kind in ("skip","pending") else [s["id"] for s in result["plan"]["steps"]])
                    rows = lookup.cards(result, keys, readings, recorded)
                rows = [row for row in rows if log_accepts(kind, row)]
                selected_log = dict(state=kind, count=len(rows), label=LOG_LABELS[kind])
                if ids:
                    selected_log["within"] = list(ids)
    if refused:
        reply = dict(topic="other", evidence=None)
    elif rows and topic == "probes" and not result["plan"].get("diagnosis"):
        reply = dict(lookup.exact(result, rows), topic=topic)
    else:
        pads, candidate = None, False
        if choice and topic=="changes" and baseline is not None:
            try:
                pads = lookup.change_pads(args.question, result["pads"], baseline,
                                          result["name"], result["issues"])
            except lookup.DirectionRequest:
                pads = lookup.paired_labels(args.question, result["pads"], baseline, result["name"])
                if not pads:
                    raise
                candidate = True
        # The JSON evidence/text pair remains a verbatim --topic audit record.
        # The scoped answer lives in pins, including [] when the filter is empty.
        reply = answer(topic, result, readings, names, verdict, change_pads=None if args.json else pads)
        if rows:
            reply["detail"] = rows
        if choice and topic=="coverage":
            pads = lookup.mentioned(args.question, result["pads"], networks=True, prior=baseline,
                                    current=result["name"]) or None
        if pads is not None:
            reply["pins"] = lookup.points(result, baseline, pads)
        if candidate:
            reply["candidateNote"] = lookup.DIRECTION_LIMIT
    if raw is not None:
        reply["raw"] = raw
    if selected_log:
        reply["logFilter"] = selected_log
    if conflict:
        reply["disagreement"] = dict(index=choice.topic, model=topic)
    explain_choice(args, reply, choice, raw)
    if refused:
        if args.json:
            print(json.dumps(reply, ensure_ascii=False))
        reason = "本地选题与模型不一致" if conflict else "问题不在可查询范围内或意图不明确"
        if choice and choice.reason == "assembled":
            raise BoardError("仅支持断电、未装元件、无外接线的独立裸板，不提供装配后通断指引。")
        if choice and choice.reason == "powered":
            raise BoardError("涉及带电或外接情形，不能据此给出表笔指引。仅限断电、未装元件、无外接线的独立裸板。")
        if choice and choice.reason == "ambiguous" and not conflict:
            labels = [TOPICS.get(key, "范围外") for _, key in choice.scores[:2]]
            reason = "请区分" + "与".join(labels)
        raise BoardError(reason + "。可以直接指定 --topic changes / probes / log / coverage")
    if choice or args.explain:
        lines = [] if rows and "detail" not in reply else details(topic, reply["evidence"])
        if topic == "log" and recorded is not None:
            reply["progress"] = lookup.progress(readings,recorded)
            lines.insert(0,lookup.describe_progress(reply["progress"]))
        if topic == "coverage":
            reply["scope"] = lookup.coverage(result)
            lines.insert(0,lookup.describe_coverage(reply["scope"]))
            reply["accessGroups"] = lookup.access_groups(result)
            lines = lookup.describe_access(reply["accessGroups"]) + lines
        if "pins" in reply:
            lines = [*map(lookup.describe_point, reply["pins"]), *lines]
        if "candidateNote" in reply:
            lines.insert(0,reply["candidateNote"])
        if "detail" in reply:
            joint = lookup.shared_contact(rows) if topic == "probes" else None
            if joint:
                reply["joint"] = joint
                lines.insert(0,lookup.describe_shared(joint))
            lines = [lookup.LIMIT, *map(lookup.describe, rows), *lines]
        if selected_log:
            lines.insert(0, log_note(selected_log))
        if conflict:
            lines.insert(0, f"选题有分歧。模型选择 {topic}，内置分类器建议 {choice.topic}。请核对主题。")
        if args.explain and choice:
            sample = choice.neighbors[0][1]
            lines.append(f"内置模型建议 {choice.topic} · 相近例句「{sample}」")
            if raw is not None:
                hint = "未给外部模型类别提示" if args.no_hint else f"外部模型收到的证据提示「{HINTS[choice.topic]}」"
                lines.append(f"{hint} · 原始选择 {topic}")
        if lines:
            reply["guide"] = lines
    if args.explain or choice:
        reply.update(supplement(args.question, topic, result, readings, recorded, baseline,
                                rows, reply.get("pins")))
    selected = [p["key"] for p in reply.get("pins", ())]
    selected.extend(p["key"] for row in rows for p in row["pins"])
    coordinates(args, reply, result, baseline, selected)
    if args.json:
        print(json.dumps(reply, ensure_ascii=False))
    elif selected_log and not rows:
        # Keep the complete, independently verifiable log in structured
        # output. A zero-hit query must not list unrelated failures as hits.
        print(log_note(selected_log))
        if selected_log.get("within"):
            print("筛选范围　" + "、".join(selected_log["within"]))
        print("只核对这次筛选。结果为零不能证明其他步骤合格。")
        print(f"本次查询的步骤属于当前计划 {result['plan']['id'][:12]}。")
    else:
        for line in reply.get("summary",()):
            print(line)
        if "detail" in reply:
            print(*reply["guide"], sep="\n")
            print(f"本次查询的步骤属于当前计划 {result['plan']['id'][:12]}。")
        elif reply.get("pins"):
            print(*reply["guide"], sep="\n")
            print(reply["text"])
        else:
            print(reply["text"])
            for text in reply.get("guide", ()):
                print(text)
    return 0
