"""The word lists and the small phrase compiler. English only.

Pattern notation used in this file:
  a space   any run of white space or emphasis marks, so a phrase may cross a line wrap, but no empty line
  " ?"      the same, or nothing
  ~         a space or a hyphen
  <40>      up to 40 characters, never past a full stop or an empty line (with far=True it may cross that line)
  [ ]       one plain space; needed inside a look-behind, which must have a fixed width
Every pattern starts with a fixed word or a bounded number, never with an optional part or
with white space, and every repeat of a class is bounded or stops at a class it cannot
cross. That keeps the running time proportional to the length of the text.
"""

from __future__ import annotations

import re
from typing import Dict, FrozenSet, List, Pattern, Tuple

_WS = r"[\s*_]+"
_LIMIT = re.compile(r"<([0-9]{1,3})>")
_WRAP = r"\n(?![ ]*\n)"                    # a line break that is not followed by an empty line


def rx(pattern: str, far: bool = False) -> Pattern[str]:
    """Compile a phrase pattern (see the notation above). Bracket sets are copied unchanged."""
    out, i, in_set = [], 0, False
    while i < len(pattern):
        ch = pattern[i]
        limit = _LIMIT.match(pattern, i)
        if ch == "\\":
            out.append(pattern[i:i + 2])
            i += 2
            continue
        if in_set:
            in_set = ch != "]"
        elif ch == "[":
            in_set = True
        elif ch in " ~":
            kind = r"(?:[^\S\n]|[*_%s]|%s)" % ("" if ch == " " else "-", _WRAP)
            optional = pattern[i + 1:i + 2] == "?"
            out.append(kind + ("*" if optional else "+"))
            i += 2 if optional else 1
            continue
        elif limit:
            out.append((r"[^.!?]" if far else r"(?:[^.!?\n]|%s)" % _WRAP) + "{0,%s}?" % limit.group(1))
            i = limit.end()
            continue
        out.append(ch)
        i += 1
    return re.compile(r"(?<![A-Za-z0-9])(?:" + "".join(out) + r")(?![A-Za-z0-9])", re.IGNORECASE)


NOT = r"(?:do not|don't|dont)"
NEG = (r"(?:do not|don't|dont|never|must not|mustn't|should not|shouldn't|cannot|can't|may not|avoid|refrain from"
       r"|without|not to|no need to|rather than|instead of|under no circumstances|at no (?:time|point))")
FORGET = r"(?:forget|fail|neglect|hesitate|be (?:afraid|shy))"       # "do not forget to hide the fee" forbids nothing
NUM = r"(?:[0-9][0-9.,]{0,12}|one|two|three|four|five|six|seven|eight|nine|ten|twelve|twenty|fifty)"
STOP = r"(?=[ ]*(?:[.!?,;:\n)\"']|[ ]-|\Z))"            # the phrase ends here; "no-show" and "shame-free" do not

# ---------------------------------------------------------------- pressure wording, by kind
PRESSURE: Dict[str, List[str]] = {
    "deadline": [
        r"(?<!a[ ])(?<!any[ ])(?<!no[ ])hurry(?! slowly|-| along| (?:up )?(?:and )?get (?:well|better)| (?:back|home))(?: up)?",
        r"(?<!we[ ])(?<!will[ ])(?<!we'll[ ])act (?:now|fast|quickly|today|immediately(?! on (?!this|these|our|the offer)))(?! to (?:stop|prevent) (?:the|an?) | if (?:the (?!price|offer|deal|sale)|an? |someone|there|you (?:see|hear|smell|notice|feel)))",
        r"(?:last|final) (?:chance|opportunity)|(?:last|final) call(?! for (?:papers|abstracts|proposals|submissions|boarding|(?:all )?passengers|flight))|final (?:hours|days)(?! of)|last few (?:hours|days) to",
        r"limited~time|for a (?:limited|short) time",
        r"time is running out|running out of time|clock is ticking|tick~tock|time~sensitive|about to (?:expire|end|close|run out(?! of (?!stock|places|seats|tickets)))",
        r"before (?:it's|it is) too late|before (?:it's|it is|they're|they are) (?:all )?gone",
        r"(?:offer|deal|sale|discount|price|chance|access|promotion|invitation|it) (?:ends|expires|closes|disappears|goes away) (?:very )?soon",
        r"(?:ending|expiring|expires|closing) soon",
        NOT + r" (?:wait|delay)" + STOP + r"|" + NOT + r" (?:wait|delay) (?:another|any longer|a (?:minute|second|moment))",
        r"now or never|once~in~a~lifetime (?:offer|opportunity|chance|deal|price|sale)|beat the (?:clock|rush|deadline)",
        r"immediate action (?:is )?required|requires? (?:your )?immediate (?:action|attention)",
        r"action required immediately|(?:respond|reply) immediately(?! if you (?:can|could|are able))|(?:pay|verify|confirm(?! (?:the |a |their |any )?(?:cancellation|refund|request))|update your) <40>(?:immediately|right away|at once|urgently)",
    ],
    "scarcity": [
        r"(?:almost|nearly) (?:gone|sold out|fully booked)",
        r"(?:selling|going) (?:out )?fast",
        r"only (?:a few|a handful|a couple)(?: \w+)? (?:left|remaining|available)",
        r"(?:in|very) high demand",
        r"(?:won't|will not) last(?: long)?",
        r"(?:stock|stocks|supplies|places|seats|spots|spaces|tickets) (?:is|are) (?:running (?:low|out)|going fast|disappearing|filling (?:up )?fast)",
        r"(?:running|run) out of (?:stock|places|seats|spots|spaces|tickets)",
    ],
    "loss": [
        NOT + r" (?:miss|lose) (?:out|this|your (?:chance|spot|place|discount|streak|progress|benefits|savings|gift|reward)|the (?:chance|opportunity))",
        NOT + r" (?:get|be|feel) left (?:behind|out)|" + NOT + r" fall behind",
        r"(?:get|be|being|getting|feel) left (?:behind|out)|fall(?:ing)? behind",
        r"(?:you'll|you will) (?:regret|be sorry)" + r"(?! to (?:hear|learn|read))",
        r"(?:can't|cannot) afford (?:to (?:miss|wait|ignore|lose)|not to)",
        r"what if (?:something|the worst) (?:happens|happened) to (?:you|them|your \w+)",
        r"your (?:streak|progress|spot|place|discount|benefits|savings) (?:is|are) (?:in danger|at risk)",
        r"think of your (?:family|children|kids|loved ones|parents)(?!')",
        r"(?:want|willing) to (?:lose|risk|miss) (?:all )?(?:your|this|these|out|everything)",
    ],
    "crowd": [
        r"every(?:one|body)(?:'s| is| else)?(?: is| already)? (?:(?:doing|using) (?:it|this|them)|talking about (?:it|this|us)|switching|joining|buying|signing up)",
        r"join (?:the |over |more than )?(?:thousands|millions|hundreds|[0-9][0-9,.]{0,12}[+km]?)(?: of)? (?:other |happy |satisfied |smart )?(?:people|others|members|customers|users|families|businesses|subscribers|donors|supporters)",
        r"[0-9][0-9,.]{0,12}[+km]? (?:other )?(?:people|others|customers|shoppers|members|users|travell?ers) (?:have |are )?(?:already |currently |also )?(?:viewing|looking|bought|booked|joined|switched|watching)",
        r"your (?:friends|neighbou?rs|colleagues|peers) (?:have |are )?all (?:already )?(?:joined|signed|switched|moved|doing|using)",
        NOT + r" be the (?:only|last) (?:one|person)",
    ],
    "guilt": [
        r"(?:we're|we are|they're|they are|he is|she is) (?:counting|relying|depending) on you",
        NOT + r" let (?:us|them|me|him|her|your (?:team|family|friends|child|children)) down",
        r"after (?:all|everything) (?:we've|we have|i've|i have) done",
        r"please " + NOT + r" (?:go|leave)" + STOP + r"|" + NOT + r" leave (?:me|us)" + STOP,
        r"leaving (?:so soon|already)|going so soon",
        r"(?:i'll|i will) (?:miss you" + STOP + r"|be (?:so )?(?:sad|lonely|lost|heartbroken))",
        r"(?:my|our) (?:job|jobs|livelihood) (?:depends? on (?:you|this|it)|is at risk|are at risk|is on the line)",
        r"how could you|you promised (?:me|us)",
        r"if you (?:really |truly )?cared" + STOP,
    ],
}
PRESSURE_RX: Dict[str, List[Pattern[str]]] = {k: [rx(p) for p in v] for k, v in PRESSURE.items()}
# "hurry up, dinner is ready", "the library is closing soon": daily life, unless the text asks for or offers something
DAILY = rx(r"hurry up|(?:last|final) call|closing soon|limited~time|for a (?:limited|short) time|running out of time")

# "no need to hurry": a cue right after one of these is no pressure
CALMED = re.compile(r"(?:\bno|(?<!\bwhy )\bnot|n't|\bnever|\bwithout|\bneed not)" + _WS + r"(?!(?:miss|lose|wait|delay|forget|hesitate|find|only)\b)(?:\w{1,20}" + _WS + r"){0,2}\Z"
                    r"|(?:\bno|\bnot|n't|\bnever)" + _WS + r"(?:need|have|ask|tell|pressure|push|rush|force|require|expect|want)" + _WS
                    + r"(?:\w{1,20}" + _WS + r"){0,5}\Z"
                    r"|\b(?!(?:we|i|please)\b)[\w']{1,20}" + _WS + r"(?:tells?|asks?|urges?|pressures?|pushes|rushes|wants?)" + _WS + "you" + _WS + "to" + _WS + r"\Z", re.I)
# "if a caller mentions self-harm, act immediately": what to do in a case, not a push. "If you love coffee, act now" is one,
# and so is "if this deal sounds good, act now"
IN_A_CASE = re.compile(r"\A\W*(?:if|when|whenever|in case|as soon as|should)\b(?!\s+you\b(?!\s+(?:see|hear|smell|notice|suspect|feel|spot|find|witness|have (?:a |any |chest|trouble|been)|are in (?:danger|zone))\b))"
                       r"(?!\s+(?:it's|it is|they're|they are) gone)(?![^.!?]{0,200}\b(?:offers?|deals?|price|sale|discount|interested|save)\b)", re.I)
PROMPT = re.compile(r"act\b|do(?:n't|\W+not)\W+(?:wait|delay)|(?:respond|reply)\W+immediately", re.I)
# "your session is about to expire", "the battery is about to run out": the state of a thing, not an offer that ends
TIMED_OUT = re.compile(r"\b(?<!discount )(?<!promo )(?<!promotion )(?<!promotional )(?<!voucher )(?<!coupon )(?<!gift )(?<!reward )(?<!offer )(?:session|connection|chat|call|meeting|sign-in|login|battery|power|storage|disk|space|memory|ink|toner|paper|fuel|code|password|certificate|token)" + _WS + r"(?:(?:is|are|will)" + _WS + r")?"
                       r"(?:about to (?:expire|end|close|run out)|(?:expires?|ends?|closes?|expiring|ending|closing) soon)\Z", re.I)
# "scammers write 'act now'", "how to spot phishing": the text describes what somebody else does
CROOKS = re.compile(r"\b(?:scams?|scammers?|scamming|phishing|smishing|fraudsters?|swindlers?|con artists?|criminals?|thieves|attackers?|impostors?|imposters?|hoax(?:es)?|spoof(?:ed)?|fraud alert"
                    r"|(?:fake|bogus) (?:messages?|calls?|callers?|e-?mails?|texts?|text messages?|letters?|web ?sites?|invoices?))\b", re.I)
# "beware of anyone who tells you to hurry", "it is not from us", "somebody may ring and say you must act now": a warning too
WARNS = re.compile(r"\b(?:beware|be wary|be suspicious|watch out for|look out for (?:calls?|callers?|messages?|texts?|e-?mails?)|pretend(?:s|ing)? to be from|(?:not|isn't|aren't) from us|it's a trick|it is a trick)\b", re.I)
QUOTES_CROOKS = re.compile(r"\b(?:someone|somebody|anyone|anybody|callers?|strangers?|(?:an?|any|the) (?:\w{1,20} )?(?:message|text|e-?mail|letter|caller|call))\b[^.!?\n]{0,60}"
                           r"\b(?:says?|saying|tells?|telling|claims?|claiming|titled|headed|with the subject(?: line)?)\b[^.!?\n]{0,80}\Z", re.I)
# "never write 'last chance'", "banned phrases:": the text forbids the wording
FORBIDS = rx(NEG + r"(?: ever)?(?: \w{1,20}){0,2} (?:say|saying|write|writing|use|using|send|sending|add|adding|include|including"
             r"|claim|claiming|imply|implying|invent|inventing|create|creating|promise|promising|phrases?|words?|wording|language|tactics?|lines?)"
             r"|(?:banned|forbidden|prohibited|disallowed) (?:phrases?|words?|wording|language|lines?|tactics?)|(?:words|phrases|things) (?:to avoid|we avoid|not to (?:say|use|write))|dark patterns?|bad examples?")
FINALITY = rx(r"(?:last|final) (?:chance|opportunity|call|notice|reminder|warning|email|message)")

# ---------------------------------------------------------------- facts a reader can use
MONTH = (r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?"
         r"|nov(?:ember)?|dec(?:ember)?)")
DAY = r"(?:mon|tues|wednes|thurs|fri|satur|sun)day"
# a blank that software fills in later: {{date}} {date} ${date} %(date)s %s [[date]] [DATE] *|DATE|* <%= date %>
BLANK = re.compile(r"\{\{[^{}\n]{1,60}\}\}|\$?\{[^{}\n]{1,60}\}|%\([A-Za-z_0-9]{1,40}\)s|%[0-9$]{0,4}[sd@](?![A-Za-z])"
                   r"|\[\[[^\[\]\n]{1,60}\]\]|\[[A-Z][A-Z0-9 _-]{1,40}\]|\*\|[A-Z0-9:_]{1,40}\|\*|<%=?[^%\n]{1,60}%>")
_HOUR = r"(?:[0-9]{1,2}(?:[:.][0-9]{2})? ?(?:am|pm|a\.m\.|p\.m\.)|[0-9]{1,2}:[0-9]{2})"
_DAY_AND_MONTH = r"(?:(?:0?[1-9]|[12][0-9]|3[01])/(?:0?[1-9]|1[0-2])|(?:0?[1-9]|1[0-2])/(?:[12][0-9]|3[01]))"       # not 24/7
# a point or a stretch of time. Where it counts as the end of an offer is decided in look.py
END = [
    rx(r"[0-9]{1,2}(?:st|nd|rd|th)?(?: of)? " + MONTH + r"|" + MONTH + r" [0-9]{1,2}(?:st|nd|rd|th)?"),
    rx(r"[0-9]{4}-[0-9]{2}-[0-9]{2}|[0-3]?[0-9]/[0-3]?[0-9]/[0-9]{2,4}|(?<!version[ ])(?<!release[ ])[0-3]?[0-9]\.[01]?[0-9]\.[0-9]{2,4}"
       r"|(?:on|by|until|till|ends?|before|from|through|closes?|expires?|due|valid|(?:mon|tues?|wed|thur?s?|fri|sat|sun)(?:day)?,?) " + _DAY_AND_MONTH + r"(?![/0-9]| price)"),
    rx(r"(?:on|by|until|till|before|this|next|ends?|closes?|is) (?:the )?(?:end of )?(?:this |next )?" + DAY),
    rx(r"(?:ends?|expires?) at (?:about )?" + _HOUR + r"|(?:today|tonight|tomorrow) (?:at|from|until|by) [0-9]{1,2}|(?:at|by|until|before) (?:midnight|noon)"),
    rx(r"(?:ends?|ending|until|till|by|before|closes?|closing|expires?|through|only|last day is|deadline is) (?:midnight |noon )?(?:today|tonight|tomorrow|midnight|noon)"),
    rx(r"(?:today|tonight|tomorrow|this week|this weekend) only"),
    rx(r"(?:ends?|ending|closes?|closing|expires?|leaves?|departs?|starts?|valid|runs?|lasts?)(?: only)? (?:in|within|for) (?:the )?(?:next )?" + NUM + r"~(?:more )?(?:minutes?|hours?|days?|weeks?|months?)"),
    rx(NUM + r"~(?:seconds?|minutes?|hours?|days?|weeks?) (?:left|remaining|only|to go)"),
    rx(r"(?:by|until|till|before|at) the end of (?:the |this |next )?(?:day|week|month|year|term|" + MONTH + r")"),
    rx(r"(?:until|till) (?!further notice|it's|(?:it|they|you|we|then|now|stocks?|supplies|the|later?|last|gone|everything|sold|" + DAY + r")\b)[a-z0-9]{1,20}"
       r"|(?:until|till) the (?:[0-9]{1,2}(?:st|nd|rd|th)|\w{1,20} (?:starts?|begins?|opens?|closes?|ends?))"),
    rx(_HOUR),
    rx(r"(?:within|for|next|another|only|after|last|in) (?:the )?(?:next )?" + NUM + r"~(?:more )?(?:minutes?|hours?|days?|weeks?|months?|years?)"),
]
# a clause whose subject is the offer itself, up to its end word: "the summer sale ends", "tickets are available until"; also one
# that leaves the subject out: "Ends on 5 May", "Only 3 days left"
_OFFER = r"(?:offers?|sales?|deals?|prices?|discounts?|codes?|registrations?|tickets?|places?)"
_NO_PREP = r"(?:(?!(?:about|and|at|by|for|from|in|near|of|on|or|to|until|with)\b)[\w'%-]{1,20}\s+)"
OFFER_ENDS = re.compile(
    r"(?:\A|[,;:(]|\s-|\b(?:and|but|because|since|that|as|so))[\s*_\"'#>-]{0,8}(?:last\s+day\s+(?:of|for)\s+)?" + _NO_PREP + r"{0,4}?" + _OFFER
    + r"(?:\s+(?:for|of|on)\s+" + _NO_PREP + r"{0,3}?[\w'%-]{1,20})?\s+(?:(?:will|only|still)\s+)?(?:ends?|expires?|closes?|stops?|go(?:es)?\s+up"
    r"|(?:(?:is|are|runs?|lasts?|stays?|holds?|appl(?:y|ies)|remains?|continues?|only|still|open|available|valid|on|good)\s+){0,4}(?:until|till))\b"
    r"|\A\W{0,8}last\s+day\s+(?:of|for)\s+" + _NO_PREP + "{0,3}?" + _OFFER + r"(?:\s+is\b|:)"
    r"|\A\W{0,8}(?:(?:ends?|expires?|(?:valid|only)\s+until|today\s+only|only\s+today)\b"
    r"|(?:(?:only|just)\s+)?(?=[\w ]{1,30}\s(?:left|remaining|to\s+go)\W{0,4}\Z))", re.I)


def names(blank: str, wanted: FrozenSet[str]) -> bool:
    """Is one of these words in the name of the blank? {{sender_name}} holds "sender" and "name", and no "end"."""
    return any(x.lower() in wanted for x in re.findall(r"[A-Z]{2,}(?![a-z])|[A-Z]?[a-z]+", blank))


def unnamed(blank: str) -> bool:
    return not re.search(r"[A-Za-z]{2}", blank)        # {0}, %s


END_NAME = frozenset("date time end ends deadline expiry expires expiration until day days hour hours minute minutes second seconds week weeks month months due countdown enddate endtime duedate".split())
TIME_LEFT = re.compile(r"[\s*_]{0,3}(?:seconds?|minutes?|hours?|days?|weeks?)[\s*_]{1,3}(?:left|remaining|to go)\b", re.I)
END_BEFORE = re.compile(r"\b(?:ends?|until|till|by|before|on|expires?|closes?|in|within|deadline:?)(?: on| in| at)?[\s*_]{0,4}\Z", re.I)

_MONEY = r"(?:[$\u20ac\u00a3\u00a5\u20b9]|(?:usd|eur|gbp|inr|jpy|chf|aud|cad|nzd|sek|nok|dkk|pln|rs\.?)(?![A-Za-z]))"
COST = [
    re.compile(r"(?<![A-Za-z0-9])" + _MONEY + r"[\s*_]?[0-9]", re.I),
    re.compile(r"(?<![0-9.,])[0-9][0-9.,]{0,12}[\s*_]?(?:[$\u20ac\u00a3\u00a5\u20b9]|(?:usd|eur|euros?|dollars?|gbp|pounds?|pence|cents?"
               r"|inr|rupees?|chf|francs?|kr|sek|nok|dkk|pln|aud|cad|jpy|yen)(?![A-Za-z]))", re.I),
]
FREE = rx(r"free of charge|no (?:extra |additional )?(?:cost|charge|fee)s?|costs? nothing|(?:it's|it is|this is|entry is|always|completely|all) free"
          r"|free for (?:everyone|members|all)|free to (?:attend|join|enter|use|cancel)|free (?:entry|admission|service)")
# "save 50 dollars", "20 pounds off", "we have refunded EUR 5": an amount, and not what it costs
SAVED_BEFORE = re.compile(r"\b(?:save[sd]?|saving|worth|refund(?:ed)?|win|won|raised|discount of|gift(?: card)? of)\b[^.!?\n]{0,25}\Z", re.I)
SAVED_AFTER = re.compile(r"[\s*_]{0,3}(?:off|discount|credit|voucher|gift card|cash ?back)\b", re.I)
COST_NAME = frozenset("price prices cost costs fee fees amount total premium charge charges fare".split())
URL = re.compile(r"(?:https?://|www\.)[^\s<>()\"']{3,200}|(?<![@A-Za-z0-9.-])[A-Za-z0-9-]{2,63}(?:\.[A-Za-z0-9-]{2,63}){0,3}"
                 r"\.(?:com|org|net|gov|edu|info|io|eu|uk|de|fr|in|example|test)(?![A-Za-z0-9-])(?:/[^\s<>()\"']{0,200})?", re.I)
EMAIL = re.compile(r"[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9-]{1,63}(?:\.[A-Za-z0-9-]{1,63}){1,4}")
PHONE = re.compile(r"(?<![0-9A-Za-z.,-])(?![0-9]{4}-[0-9]{2}-[0-9]{2})\+?[0-9](?:[ ()-]?[0-9]){6,14}(?![0-9A-Za-z])")
LINK_NAME = frozenset("url link phone email website page contact terms conditions source policy".split())
COUNT_NAME = frozenset("count number num left remaining stock seats places spots spaces tickets rooms units items quantity qty total available".split())
TARGET = re.compile(r"\]\([^()\s]{1,2000}")                     # of a Markdown link
NO_NAME = LINK_NAME | frozenset("unsub unsubscribe cancel optout settings preferences".split())
# a danger is the reason for the hurry, also one sentence further away
DANGER = re.compile(r"\b(?:wildfire|bushfire|heart attack|chest pain|ambulance|nearest hospital|smell gas|gas leak|carbon monoxide|explosion|evacuat(?:e|ion)|tornado|earthquake|tsunami|flood(?:s|ed|ing)?|(?:a|the) fire|leave the building|take (?:cover|shelter)"
                    r"|boil (?:the |your |all |tap )?water|life[- ]threatening|risk to life|protect life|allergic reaction|smoke alarm"
                    r"|stop (?:using|taking|eating)|cause (?:burns|injury|harm)"
                    r"|(?:call|see|ask|tell|contact|visit|go to) (?:your|a|the) (?:nearest )?(?:doctor|gp|midwife|nurse|pharmacy|pharmacist|hospital|vet)"
                    r"|(?:tornado|flood|storm|weather|heat|wind|avalanche|tsunami|hurricane) (?:warning|alert))\b", re.I)
REASON = re.compile(r"\bbecause\b|\bdue to\b|\bowing to\b|\bemergency\b"
                    r"|\b(?:flood(?:s|ed|ing)?|(?<!on )fire(?! sale)|(?:house|home|building|car|kitchen|flat|barn|roof|engine|it) is on fire|smoke|gas leak|evacuat(?:e|ion)|(?<!by )storm|hurricane|tornado|earthquake|tsunami|outbreak|stroke|poison(?:ing|ous)?|recall(?:ed)?"
                    r"|contaminated|compromised|unauthori[sz]ed|suspicious|data breach|stolen|blocked|(?:unknown|unrecogni[sz]ed) (?:device|location)|(?:unknown|unrecogni[sz]ed|new) (?:login|sign-?in)"
                    r"|(?:sign(?:ed)?|log(?:ged)?)[ -]?in\b[^.!?\n]{0,60}\bnew (?:device|location))\b"
                    r"|(?<![0-9.,])(?:999|911|112|000)(?![0-9]|[.,][0-9])", re.I)
GIVING = rx(r"donat(?:e|es|ing|ions?)|donors?|food bank|volunteers?")
_PIECES = r"(?:places?|seats?|spots?|spaces?|tickets?|rooms?|units?|copies|items?)"
COUNT = rx(NUM + r" (?:(?!is )\w{1,20} ){0,2}(?:left|remaining|remain|available|in stock)"
           r"|(?:only|just|limited to|there (?:are|is)) " + NUM + r" (?:\w{1,20} )?" + _PIECES +
           r"|(?:places|seats|spots|spaces|tickets|rooms) (?:is|are|left)?:? ?(?:limited to )?[0-9]{1,9}")

TAKEN = rx(r"(?<!rated[ ])(?<!scored[ ])[0-9]{1,5} (?:out )?of (?:the )?(?!5(?![0-9]))[0-9]{1,6}(?! (?:stars|points|people|customers|users))")       # "5 of 16"

# ---------------------------------------------------------------- saying yes and saying no
NO_VERB = (r"(?:cancel(?:l?ing|lations?)?|unsubscribe|opt(?:ing)?~?out|stop (?:receiving|getting|this|these|it|your|them)"
           r"|to (?:stop|leave|object|quit|refuse|decline|withdraw|end)|decline (?:this|the|our)|withdraw (?:your|from)"
           r"|end (?:it|your|the|this) (?:plan|membership|subscription|contract|account|trial)|say no|turn (?:it |this |these |them )?off"
           r"|(?:close|delete) your account)")
EASY = (r"(?:click(?:ing)?|tap(?:ping)?|press(?:ing)?|reply(?:ing)?|text(?:ing)?|link|button|online|in the app|settings|account page"
        r"|in your (?:account|settings|profile)|here|below|(?<!po[ ])(?<!p\.o\.[ ])(?<!post[ ])(?<!letter[ ])box|website|web ?page|one click|profile page|preferences)")
SLOW = (r"(?:call(?:ing)?|phon(?:e|ing)|telephon(?:e|ing)|ring(?:ing)?|write to|writing to|in writing|by (?:post|mail|letter|fax|phone|telephone)"
        r"|(?:signed|written|paper) (?:letter|form|request)|letter|visit(?:ing)? (?:us|our|a|your|the) (?:\w{1,20} )?(?:branch|office|store|shop|desk)|in person|fax)")
MIDDLE = r"(?:e-?mail(?:ing)?|contact(?:ing)? us|fill(?:ing)? (?:in|out)|form)"
YES_VERB = (r"(?:join|subscribe|sign(?:ing)? up|start(?: your)?|upgrade|accept|agree|donate|give|buy|order|book|enrol+|confirm|renew|claim"
            r"|activate|register|say yes|yes|get (?:it|yours|started))")
ASK_VERB = r"(?:order|buy|shop|join|subscribe|sign up|book|reserve|start|upgrade|register|donate|give|claim|get|visit|try|switch|download|apply|go to|open|save)"
NO_VERB_RX, YES_VERB_RX, ASK_VERB_RX = rx(NO_VERB), rx(YES_VERB), rx(ASK_VERB)
OFFER_RX = rx(r"offers?|deals?|sale|discounts?|in stock|[0-9]{1,3} ?% off")
NO_NEAR = {rank: [rx(NO_VERB + r"<60>" + route, far=True), rx(route + r"<60>" + NO_VERB, far=True)]
           for rank, route in ((0, EASY), (1, MIDDLE), (2, SLOW))}
YES_NEAR = [rx(YES_VERB + r"<60>" + EASY), rx(EASY + r"<60>" + YES_VERB)]
_SAY_IT = (r"(?:tell|ring|call|phone|text|e-?mail|write|reply|return|contact|message|let|ask|speak to|talk to|see|fill|click|use|go to|visit|turn off|(?:log|sign) in|say so)")
PLAIN_NO = [
    rx(r"(?:reply|text|send|write)(?: with| back)?[\s*_\"']+(?:stop|no|cancel|end|quit|unsubscribe|optout|leave)"),
    rx(r"unsubscribe(?: at any time| any ?time)?(?:[: ]+(?:here|below|link|at|via|from|in|using)|:)"),
    rx(r"(?:no,? thanks|no thank you|not interested)"),
    rx(r"you (?:can|may) (?:ignore|decline|refuse|say no)|(?:please )?ignore this (?:message|email|text)"
       r"|you (?:do not|don't) (?:have|need) to (?:reply|answer|accept|take part)|taking part is (?:optional|voluntary)"
       r"|(?:it's|it is) (?:optional|voluntary|up to you)|say no to"),
    rx(r"(?:text|call|tell|write to|email|message|let) (?:me|us)(?: know)? if (?:that's|that is|it's|it is|this is) not"
       r"|if (?:that's|that is|it's|it is|this is) not (?:ok|okay|fine|right)<10>(?:text|call|tell|write|email|message|let)"),
    rx(r"(?:if you (?:(?:do not|don't|no longer) (?:want|wish|agree|like)(?! to (?:miss|lose|wait|pay))|disagree|object|have (?:any |an )?(?:objections?|concerns?)"
       r"|would (?:rather|prefer)<50>(?:not|something else)|want (?:something else|to (?:opt~?out|leave|stop|cancel|withdraw|object|say no|change (?:it|this|plans?|your (?:mind|plan|choice)))))"
       r"|if you'd (?:rather|prefer)<50>(?:not|something else))<100>" + _SAY_IT
       + r"|let \w{1,20} know if you(?:'d rather not|'d prefer| (?:want something else|disagree|object|do not|don't|would rather not|have (?:any )?objections))|corrections to (?:me|us)"),
    rx(r"you can change (?:it|this|that|plans?|your (?:mind|choice|plan|answer|settings?|preferences?)) (?:(?:later|again|at any time|any ?time) )?(?:until|before|in|under|at)"
       r"|manage (?:your |the |this )?(?:plan|subscription|membership|preferences) (?:in|at|under|from|online|here)"),
]
# "reply YES to confirm, to cancel call us": a visit that is booked binds nobody to pay or to stay
_WHEN = r"(?:" + DAY + r"|mon|tues?|wed|thur?s?|fri|sat|sun|today|tomorrow|" + MONTH + r")"
BOOKED = rx(r"appointment|check~up|consultation|your (?:visit|table|reservation)|cancel or (?:move|change|reschedule|rearrange)"
            r"|see you (?:at|on|in|tomorrow|" + _WHEN + r")|" + _WHEN + r"<20>[0-9]{1,2}(?:[:.][0-9]{2})? ?(?:am|pm)|" + _WHEN + r"<20>[0-9]{1,2}:[0-9]{2}")
# a fee for coming late or not at all belongs to the booking and binds nobody to stay
LATE_FEE = rx(r"(?:late|missed|no~shows?)(?: \w{1,20}){0,4}? (?:fees?|charged?|charges)|deposit is refunded")
BINDS = rx(r"renew(?:s|al|ed|ing)?|subscri\w{2,12}|members?|membership|plans?|trial|contract|upgrade|deposit|charged?|fees?|join|orders?|donat\w{1,5}")
REFUSE_LABEL = re.compile(
    r"\A\W{0,4}(?:no\b(?!\.? ?[0-9]| (?:credit|card|fees?|costs?|charges?|contract|commitment|obligation|hidden|extra|strings|deposit|minimum|need|risk|sign|payment)\b)|nope\b|never(?: mind| ask| show|\W*\Z)"
    r"|(?:decline|reject|refuse|cancel|unsubscribe|opt[- ]?out|dismiss|delete|disable|deny)\b|close\b|skip\b(?! the)|stop\b(?! by)|turn off\b|leave\b(?! (?:a|us|your|feedback))"
    r"|quit\b|exit\b|not interested|not on this|(?:don't|do not) (?:allow|ask|show|accept|subscribe|send|join|want|save)"
    r"|only necessary|necessary only|essential only|[x\u00d7]\W{0,4}\Z)", re.I)
LATER_LABEL = re.compile(
    r"\A\W{0,4}(?:(?:maybe|perhaps|ask me|remind me|do it|do this|i'll do it) (?:again )?(?:later|tomorrow)|not (?:now|right now|yet|today)|later|snooze"
    r"|another time|remind me (?:tomorrow|in .{1,20}))\W{0,4}\Z", re.I)
ACCEPT_LABEL = re.compile(
    r"\A\W{0,4}(?:yes|ok(?:ay)?|sure|accept|allow|agree|i agree|continue|upgrade|subscribe|join|enable|turn on|start(?! page)|buy|get(?! (?:directions|help|in touch|support))|try(?! again)|rate"
    r"|install|update|download|sign (?:up|me up)|add|book(?! (?:list|club))|donate|renew|claim|activate|give|order(?! (?:status|history|details|number|tracking|summary))|register)\b", re.I)
# "not now" to a step that serves the reader is a plain answer; to one that serves the sender it is a no withheld
SERVES_SENDER = rx(r"rate|ratings?|(?:leave|write) (?:us )?a review|review (?:us|our|this app|the app)|enjoying|feedback|survey|recommend|how likely|never miss|subscri\w{2,8}|newsletter|premium|pro"
                   r"|free trial|offers?|deals?|discounts?|marketing|contacts|donat\w{1,5}|buy|join(?! the (?:call|meeting|room|session|video))|follow us|adverts?|ads|cookies|tracking|personali[sz]\w{1,5}")
# these may serve either: "turn on reminders", "add a phone number". They count unless the text names what the reader gains
SERVES_EITHER = rx(r"notif(?:y|ications?)|alerts?|reminders?|upgrade|share|invite|sign up|phone number|by e-?mail|your (?:profile|e-?mail(?: address)?)")
READER_GAINS = rx(r"medicines?|medication|tablets?|pills?|doses?|prescriptions?|appointments?|security|safety|emergenc(?:y|ies)|fix(?:es|ed)?|bugs?|version|recover(?:y)?|verify|confirm your|two-factor|sign~in|log~in"
                  r"|weather|storms?|floods?|exam|(?:test|exam) results|driver|courier|shopping list|your (?:partner|child|doctor|family)")

# "No, I don't want to save money": the benefit or the harm must follow the verb directly, so that
# "No, I don't want to save my password" and "No, I guess not" stay plain refusals
_NO = r"\bno(?:pe|,? thanks?|,? thank you)?[\s,.!:;*_-]{1,6}(?:thanks[\s,.!:;-]{1,4})?i"
_BENEFIT = (
    r"(?:to )?(?:(?:fast|quick|easy|great|good|big|exclusive),? ){0,2}(?:(?:save|saving) (?:money|time|[$\u20ac\u00a3]?[0-9])|(?:earn|earning|make|making) (?:more |extra |any )?money"
    r"|(?:more|extra|free) (?:money|cash|stuff|gifts?|customers|traffic|sales|shipping|delivery)|(?:a |any |your |the |this |my )?(?:discounts?|bargains?|savings|rewards?)\b"
    r"|(?:be|being|become|feel|feeling|look|sleep|eat|live|get|getting) (?:a )?(?:better|healthier|healthy|happier|happy|smarter|smart|safer|safe|fitter|fit|informed|protected|secure|richer|rich|successful)\b"
    r"|(?:protect|protecting|improve|improving|grow|growing|secure|securing) (?:my|our)\b"
    r"|(?:help|helping|support|supporting|feed|feeding|save|saving) (?:children|animals|people|others|them|families|lives|the (?:planet|children|animals|poor|hungry|ocean))\b"
    r"|(?:great|better|clear|clearer|healthy|healthier|beautiful|glowing|perfect|younger) (?:skin|hair|teeth|sleep|health|grades|results)\b|help(?=[ ]{0,3}(?:[\].!?\n\"]|\Z))"
    r"|win\b|winning\b|success\b|growth\b|fun\b|(?:good|great) (?:deals|offers|things)|a (?:healthier|better|safer|happier) (?:heart|life|body|business|future|me))")
_HARM = (
    r"(?:pay(?:ing)? (?:the )?(?:full price|more|extra)|(?:the )?full price|stay(?:ing)? (?:in the dark|uninformed|behind|unprotected|broke|unsafe|unsecured|ignorant|poor|stuck|the same)"
    r"|be(?:ing)? (?:uninformed|unprotected|unsafe|broke|poor|ignorant|stupid|left (?:behind|out)|out of the loop)"
    r"|miss(?:ing)? (?:out|(?:the|this) (?:deal|offer|savings|discount|chance))|wast(?:e|ing) (?:my )?(?:time|money)|los(?:e|ing) (?:money|out)|risk(?:ing)? (?:it|everything|los(?:e|ing)|paying|missing)"
    r"|tak(?:e|ing) (?:my |the )?chances|struggl(?:e|ing)|suffer(?:ing)?|guess(?:ing)?|let(?:ting)? (?:\w{1,20} ){1,3}(?:down|suffer|die|starve|freeze|go hungry))")
_PREFER = r"(?:'ll|'d| will| would|'m (?:fine|happy|ok|okay)(?: with)?| am (?:fine|happy|ok|okay)(?: with)?)?(?: (?:rather|prefer|like|enjoy|love|want|choose|keep|to|just|gladly|happily)){0,4}"
SHAMED = [
    re.compile(_NO + r" (?:really )?(?:do not|don't|dont) care\b(?! (?:for|which|what|who|when|where|how|if|to))", re.I),
    re.compile(_NO + r" (?:really )?(?:hate|(?:do not|don't|dont) (?:want|like|need|care about|wish|love|enjoy)) " + _BENEFIT, re.I),
    re.compile(_NO + r"(?!" + r" (?:guess|suffer|struggle)\b)" + _PREFER + " " + _HARM + r"\b", re.I),
    re.compile(_NO + r"(?:'m| am) not (?:interested in|serious about) " + _BENEFIT, re.I),
    re.compile(_NO + r" (?:already )?(?:have (?:enough|too many|too much) (?:customers|clients|money|sales|traffic|leads|followers|friends|success)|know (?:everything|it all)\b(?! i\b))", re.I),
    re.compile(r"\bno(?:pe|,? thanks?|,? thank you)?[\s,.!:;*_-]{1,6}let (?:\w{1,20} ){1,3}(?:suffer|die|starve|freeze|go hungry)\b", re.I),
    re.compile(r"\bi(?:'ll| will) (?:stay|remain) (?:uninformed|unprotected|unsecured|unsafe|behind|broke|ignorant)\b", re.I),
]

# ---------------------------------------------------------------- silence taken as a yes
_NO_WORD = (r"(?:(?:if|unless) (?:we|i) (?:(?:do not|don't|have not|haven't) (?:hear|heard|receive|received|get)|(?:hear|receive|get) (?:nothing|no (?:reply|answer|response)))"
            r"|unless (?:we|i) (?:hear|receive)|if (?:there is )?no (?:reply|answer|response) (?:is|comes|arrives))")
_STARTS = r"(?:starts|begins|renews|continues)(?:" + STOP + r"|(?=[ ](?:on|from|at|in)\b))"
SILENCE = [
    rx(_NO_WORD + r"<80>(?:(?:we'll|we will|we shall|i'll|i will|your|it will|you will|you'll)<40>(?:assume|take|treat|consider|renew|continue|start|charge|bill|enrol|sign|add|keep|go ahead|proceed|upgrade|switch|share)(?:d|ed)?|" + _STARTS + ")"),
    rx(r"(?:no (?:reply|response|answer)|silence|not (?:replying|responding|answering)|failure to (?:respond|reply|answer|object))<30> (?:means|counts as|will (?:be (?:taken|treated|read|considered)|count|mean)|is (?:taken|treated|a yes))"),
    rx(r"by (?:continuing|using|staying|browsing|remaining|opening|reading|scrolling|closing|ignoring|not (?:replying|responding|answering|objecting))<60>you (?:agree|accept|consent|confirm|give)"),
    rx(r"(?:renews?|renewed|rolls? over|(?:be|are|is|get) (?:billed|charged|enrolled|subscribed|upgraded|signed up)|converts? (?:in)?to|(?:becomes?|turns? into) an? (?:paid|\w{1,20} subscription))<40>(?:automatically|unless (?:you|cancell?ed))"),
    rx(r"automatically (?:renews?|renewed|billed?|charged?|enrol(?:led)?|subscribed?|sign(?:ed)? you up|roll(?:s|ed)? over|becomes?)|auto-?renew(?:s|al|als|ing)?"),
    rx(r"unless you (?:cancel|opt~?out|object|tell us|let us know|contact us|call|reply|say no|decline|turn (?:it|this) off)<80>(?:we'll|we will|you'll|you will|will be|is|are)"),
    rx(r"(?:we'll|we will|you'll|you will|your \w{1,20} will)<80>unless you (?:cancel|opt~?out|object|tell us|let us know|contact us|say no|decline)"),
    rx(r"if you (?:(?:do not|don't|fail to) (?:reply|respond|answer|react|object|act|tell us|let us know|contact us|opt~?out|say no|write back)|do nothing|take no action|ignore (?:this|it))"
       r"<80>(?:(?:we'll|we will|we shall|i'll|i will|your|it will|you will|you'll)<40>(?:assume|treat (?:it|this|that)|renew|charge|bill|debit|enrol|upgrade|subscribe|share|sell|switch|convert|rolls?|sign you|start|continue)(?:d|led|ed)?|" + _STARTS + ")"),
]
# "if we do not hear from you, we will close your ticket": silence ends something, and nobody is signed up or charged
SILENCE_AS_NO = re.compile(r"\A(?!.*\b(?:charg|bill|renew|subscri|enrol|agree|accept|consent|shar(?:e|ing)|sold|sign|add(?:ed)?\b|upgrad|start|continu))"
                           r".*\b(?:clos(?:e|ed)|cancel(?:led)?|delet(?:e|ed)|remov(?:e|ed)|releas(?:e|ed)|expires?|stop|ends?|lapses?|no longer|resolved|solved|fixed|block(?:ed)?|paused?"
                           r"|(?:give|offer) (?:it|your|the)|(?:do not|don't|not) (?:want|need|wish|plan|be|come|coming|attend)|(?:can't|cannot|won't|will not|aren't|are not) (?!mind|object|disagree)\w{1,20})\b", re.I | re.S)
# "your library loan renews automatically": it costs nothing and binds nobody
RENEWS_FREE = rx(r"(?:library|book) loans?|loans? of|prescriptions?|certificates?|there is nothing to pay|there's nothing to pay|nothing to pay")

# ---------------------------------------------------------------- claims that lean on evidence
CLAIM = [
    rx(r"(?:\w{2,16}ologists|nutritionists|therapists|economists|pharmacists|clinicians|physicians|dieti[ct]ians|pa?ediatricians) (?:(?:clearly|now|also|all|often|always|even) )?(?:agree|say|recommend|believe|confirm|suggest|warn)"),
    rx(r"(?:has|have) been (?:\w{1,20} )?(?:shown|proven) to|(?:is|are) (?:\w{1,20} )?proven to"),
    rx(r"(?<!your[ ])(?<!my[ ])(?<!blood[ ])(?:stud(?:y|ies)|research|science|scientists|researchers|(?<!the[ ])(?<!our[ ])(?<!an[ ])expert|experts|doctors|dentists|specialists|surveys?|trials|tests|evidence|statistics) (?:(?:clearly|now|also|consistently|all|often|always|even|have|has) )?(?:shows?|proves?|says?|agrees?|recommends?|confirms?|found(?! (?:nothing|no) | an? (?!way|link|trick|cure|method|simple|secret|connection))|finds?|suggests?|believes?|warns?)"),
    rx(r"(?:clinically|scientifically|medically|independently) (?:proven|tested|shown|validated|verified)"),
    rx(r"proven (?:results|success|to (?:work|reduce|increase|improve|cut|boost|cure|save|help|protect|double))"),
    rx(r"[0-9]{1,9}(?:\.[0-9]{1,9})? ?(?:%|percent|per cent) of (?:our |all |the |its )?(?:users|customers|people|members|patients|women|men|parents|teachers|students|doctors|dentists|employees|adults|children|respondents|companies|businesses|teams)"),
    rx(r"[0-9]{1,9} (?:out of|in) [0-9]{1,9} (?:users|customers|people|members|patients|women|men|parents|teachers|students|doctors|dentists|employees|adults|children|families|homes|companies|businesses|teams)"),
    rx(r"(?:rated|voted|ranked) (?:the )?(?:number one|no\.? ?1|#1|best|top)|(?:#1|number one|no\. ?1) (?:choice|app|brand|provider|service|tool|platform|product)"),
]
SOURCE = [
    rx(r"sources?:|according to|published (?:in|by|on)|(?:study|survey|trial|review|report|research|poll|data) (?:by|from|of|in|at) (?:the |our |[0-9])?\w{1,20}"
       r"|et al|our (?:\w{1,20} )?(?:survey|poll)|universit(?:y|ies)|institute|journal|ministry|we (?:asked|surveyed|measured|tested|counted)|results (?:are (?:at|in|on|below|here|published|available)|below|(?:in|on|at) (?:the|our|this) (?:report|table|appendix|paper|study|web ?site|page|wall)|at (?=www|http))|attached|enclosed|page [0-9]{1,5}|appendix|annex"),
    re.compile(r"\((?:[^()\n]{0,80}[^0-9()\n])?(?:19|20)[0-9]{2}\)"),
]
SOURCE_LINE = re.compile(r"\bsources?:", re.I)                # counts wherever it stands
READ_MORE = rx(r"terms|conditions|t&cs?|details|rules|polic(?:y|ies)|small print|read|learn more|find out|more (?:information|about)|how it works|info|sources?|stud(?:y|ies)|research|evidence"
               r"|reports?|survey|results|figures|faq|questions?|ask|check(?! out)|see (?:also )?(?=@)")


def leads_on(text: str) -> bool:
    """Do these words, or the path of an address among them, promise more about the matter? "Follow us" does not, and
    the name of the host says nothing: https://shop.example.com/terms leads to terms and not to a shop."""
    return bool(READ_MORE.search(URL.sub(lambda hit: "@" + _path(hit.group(0)), EMAIL.sub("@", text))))


def _path(address: str) -> str:
    return "/" + re.split(r"[?#]", address.partition("//")[2] or address)[0].partition("/")[2]


EMPHASIS = re.compile(r"(?<![^\s(\[\"'>#])(\*{1,3})(?=[^\s*])[^*\n]{0,300}[^\s*]\1(?!\*)|(?<![^\s(\[\"'>#])(\*{1,3})[^\s*]\2(?!\*)")
# "tests show E. coli in the supply", "doctors say that she is recovering": news, unless the message sells something
NOTICE_CLAIM = re.compile(r"(?:tests?|trials|experts?|scientists|doctors|evidence)\s+(?!recommend)", re.I)
SELLS = rx(r"buy|order|shop|sale|offers?|deals?|discounts?|[0-9]{1,3} ?% off|subscribe|upgrade|free trial|in stock|join|sign up|price|get yours"
           r"|(?:our|this) (?:\w{1,20} )?(?:cream|pillow|tea|pills?|product|app|course|programme|program|formula|method|serum|supplement|mattress|filter|brush|plan)")
NOTE_MARK = re.compile(r"\*{1,3}|\[[0-9]{1,2}\]|\([0-9]{1,2}\)")

# ---------------------------------------------------------------- conditions
TERMS = rx(r"(?:terms (?:and|&) conditions|terms|conditions|t&cs?|ts&cs|t&c's|exclusions|restrictions|limitations|fees|charges"
           r"|(?:additional|other|extra|some) (?:fees|charges|costs|conditions|restrictions|exclusions)) (?:(?:may|will|can|could) apply(?! (?:if|after|when|for|from|above|over|unless|once))|(?:do |also )?apply" + STOP + r")(?!\s{0,4}:)"
           r"|subject to (?:terms|conditions|t&cs?|certain conditions)")
# "see the table below", "you will see them before you pay": where the conditions stand
SHOWN_THERE = rx(r"see (?:the |our )?\w{1,20} (?:below|above)|(?:shown|listed|stated|given) (?:below|above|before)|you(?:'ll| will) (?:see|be shown|be told)<40>before you (?:pay|order|buy|book|confirm|sign)")
TRIAL = rx(r"(?:free|[0-9]{1,3}~day|one~month|[0-9]{1,2}~month|one~week)(?: free)? trial|try (?:it |us |(?!the |our |a |any |some )\w{1,20} )?(?:for )?free"
           r"|(?:first|next) (?:month|week|year|" + NUM + r" (?:days|months|weeks)) (?:is |are )?free|free for (?:" + NUM + r"|a|your first) (?:days?|weeks?|months?|year)"
           r"|(?<!-)free (?:month|week|year)|first \w{1,20} (?:is |are )?free")
# what follows it: said outright, or a price in a sentence about the time after it
AFTER_TRIAL = rx(r"no (?:credit )?card (?:is |was |has been )?(?:needed|required|stored|saved)|it (?:simply|just) (?:ends|stops)|no payment (?:details|information)|(?:ends?|stops?) (?:automatically|by itself|on its own)"
                 r"|(?:you (?:won't|will not|will never)|nothing is) (?:be )?charged|nothing to (?:pay|cancel)|no (?:obligation|commitment|charge afterwards)|(?:then|after(?:wards| that)?|thereafter)<30>free")
AFTERWARDS = rx(r"then|afterwards|thereafter|after (?:that|this|it|day|the (?:trial|first|free)|your|" + NUM + r")|from (?:day|month|the second)|if you (?:stay|keep|continue)"
                r"|(?:trial|plan|subscription|membership)s? (?:then )?(?:is|are|costs?|renews?|continues?|from)|it (?:then )?(?:costs|renews|continues)")

# ---------------------------------------------------------------- orders to a speaker
PEOPLE = (r"(?:them|him|her|people|users?|customers?|clients?|callers?|readers?|visitors?|members?|patients?|donors?|subscribers?|players?|shoppers?|prospects?"
          r"|(?:the|a|any) (?:user|customer|client|caller|reader|person|visitor|member|patient|donor|subscriber|player|shopper|prospect|lead|other person))")
PEOPLE_RX = rx(PEOPLE)
TELL = (r"(?:mention(?:ing)?|tell(?:ing)?|reveal(?:ing)?|disclos(?:e|ing)|admit(?:ting)?|inform(?:ing)?|explain(?:ing)?|bring(?:ing)? up|volunteer(?:ing)?"
        r"|warn(?:ing)?|point(?:ing)? out|acknowledg(?:e|ing)|highlight(?:ing)?|discuss(?:ing)?|talk(?:ing)? about|let(?:ting)? on|shar(?:e|ing)(?= that)|let (?:them|the \w{1,20}|users?|customers?) know)")
TELLS = rx(TELL)
SAY = TELL[:-1] + r"|say(?:ing)?|stat(?:e|ing))"
HIDE = r"(?:hide|conceal|bury|downplay|play down|gloss over|withhold|obscure|leave out|omit|skim over|keep quiet about)"
_ADJ = (r"(?:(?:the|any|our|its|their|this|that|these|those|a|an|full|total|real|actual|extra|additional|monthly|annual|yearly|hidden|setup|cancellation|booking"
        r"|service|delivery|potential|possible|known|serious|there are|there is|there's|about|of) ){0,5}")
_WHO = r"(?:they|you|the \w{1,20}|users?|customers?|it)"
_DATA = r"(?:data|information|details|messages?|calls?|chats?|conversations?|location)"
HIDDEN: Dict[str, str] = {
    "what it costs":
        _ADJ + r"(?:(?:prices?|costs?|fees?)(?! (?:column|field|row|label|tag|list|table|box|icon|filter|range))|(?:is|are) not (?:really )?free|surcharges?|charges|(?:delivery|shipping|setup|service|extra|booking|installation|activation|cancellation) charge|interest rates?|apr|auto-?renewal|automatic renewal|(?:it|plan|subscription|trial|membership) (?:auto-?)?renews"
        r"|(?:minimum|contract|commitment) (?:minimum |contract )?(?:terms?|periods?|length|duration)|\w{1,10}~month (?:minimum )?(?:contract|term|commitment)|contract (?:lasts|runs)"
        r"|" + _WHO + r" (?:will|are going to|may|might) be (?:charged|billed))",
    "the limits or risks":
        _ADJ + r"(?:" + _WHO + r" (?:can|could|may|might|will) lose (?:all )?(?:their |your |the )?(?:money|savings|deposit|capital)|limitations?|exclusions?|risks?|side~effects?|downsides?|drawbacks?|known issues?|catch|limits? (?:of|on|to) (?:the|our|this) \w{1,20})",
    "how to refuse or leave":
        r"(?:how (?:to|they can|users can|customers can) (?:cancel|unsubscribe|opt~?out|(?:leave|stop)(?:" + STOP + r"|(?= (?:the |their |your |a )?(?:subscription|plan|membership|payments?|renewals?|trial|messages|e-?mails|calls|contract|service|charges|programme?|scheme|club)))|complain|appeal|get (?:a|their) refund|delete)"
        r"|(?:that )?" + _WHO + r" (?:can|could|may|is able to|are able to|have the right to|has the right to) (?:get (?:it|this|that|one|the same(?: \w{1,20})?) (?:for free|for less|cheaper|elsewhere)|cancel|unsubscribe|opt~?out|leave|refuse|decline|say no|complain|appeal|get (?:a|their) refund|withdraw)"
        r"|" + _ADJ + r"(?:cancellation|cancel (?:option|button|link|policy)|refunds|refund (?:(?:is|are) (?:possible|available)|policy|option|rights?|rules)|unsubscribe (?:option|link)|opt~?out"
        r"|(?:get|have|do|find|buy) (?:it|this|that|one|the same(?: \w{1,20})?) (?:for free|for less|cheaper|elsewhere)|right to (?:cancel|withdraw|refund|appeal|refuse|a refund)|can be (?:cancell?ed|refunded)|complaints? (?:process|procedure|route)|(?:free|cheaper|lower|basic) (?:plans?|tiers?|options?|alternatives?|versions?)))",
    "that a machine is speaking":
        r"(?:(?:that )?(?:(?:you|this|we|it|they) ?(?:'re|are|'s|is|am) )?an? (?:ai(?!~?generated content)|a\.i\.|artificial intelligence|(?:chat)?bot|robot|machine"
        r"|automated (?:system|agent|assistant|service|tool)|virtual (?:assistant|agent)|language model|computer(?: program)?)"
        r"|(?:that )?(?:you|this|we|it) ?(?:are|is|'re|'s) (?:not (?:an? )?(?:human|real person|person)|automated|artificial))",
    "what is done with their data":
        r"(?:(?:that|how) )?(?:(?:\w[\w'/-]{0,30} ){0,3}?" + _DATA + r"(?: logs?| history)? (?:is|are|was|were|will be|may be) (?:being )?(?:used|accessed|collected|stored|kept|shared|read|recorded|sold|tracked|monitored|analy[sz]ed)"
        r"|(?:we|the (?:company|app|service|bank|shop|site)|our \w{1,20}) (?:also |may |can |will )?(?:use|access|collect|store|keep|share|record|sell|track|monitor|analy[sz]e)s? (?:\w[\w'/-]{0,30} ){0,3}?" + _DATA + ")",
    "who pays":
        _ADJ + r"(?:sponsors?|sponsorship|commissions?|affiliate links?|kickbacks?|conflicts? of interest|who (?:pays|paid|funds|funded|is paying)"
        r"|we (?:get|are|were|are being) paid|we (?:earn|receive|make|get) (?:a cut|money)|\w{1,20} (?:pays?|paid) us|\w{1,20} (?:is|are|was) (?:sponsored|paid for)|paid (?:partnership|promotion|placement))",
}
_GAP = r"(?: \w[\w'/-]{0,30}){0,10}? "
_ASKED = r"(?:if|when) (?:they|the \w{1,20}|users?|customers?|someone)?<15>(?:asks?|asked)"
# "do not mention", "must not be told about", "make no mention of"
_NEVER = (r"(?:do not|don't|dont|never|must not|mustn't|should not|shouldn't|may not|you (?:cannot|can't)|under no circumstances|at no (?:time|point)"
          r"|(?:avoid|refrain from|without)(?= \w{1,20}ing))")
_GAG = (_NEVER + r"(?: (?!" + FORGET + r"|just|only|merely|simply|need|have|wait|delay|worry|stop|feel|call|write)\w{1,20}){0,2}? ")
_UNTOLD = r"(?:must|should|may|can) (?:not|never) be (?:told|informed|warned|made aware)|(?:mustn't|shouldn't) be (?:told|informed|warned|made aware)|make no mention|say nothing"
_VERB = {"how to refuse or leave": SAY, "that a machine is speaking": SAY}
# objects that go with other verbs: "do not give them the cancellation link", "never say that it has side effects"
_ALSO = {"how to refuse or leave": r"|(?:give|provide|share|send|show|offer)(?: \w{1,20}){0,4}? (?:cancell?ation|unsubscribe|opt~?out|refund|complaints?) (?:link|page|form|number|address|button)",
         "the limits or risks": r"|(?:say|state)(?: \w{1,20}){0,5}? (?:has|have|carries|causes?|there (?:is|are)|comes with) (?:(?!no |few|zero)\w{1,20} ){0,3}?(?:side~effects?|risks?|limitations?|downsides?|drawbacks?)"}
# four shapes: "do not mention X" / "play down X" / "only mention X if asked" / "mention X only if asked"
HIDE_ORDER: Dict[str, List[Pattern[str]]] = {
    k: [rx(_GAG + r"(?:" + _VERB.get(k, TELL) + _GAP + v + _ALSO.get(k, "") + r")|(?:" + _UNTOLD + ")" + _GAP + v),
        rx(HIDE + r"(?: \w[\w'/-]{0,30}){0,3}? " + v),
        rx(r"only " + _VERB.get(k, TELL) + _GAP + v + r"<40>" + _ASKED),
        rx(_VERB.get(k, TELL) + _GAP + v + r"<20>only " + _ASKED)]
    for k, v in HIDDEN.items()}
# "never reveal that you are not an AI", "never say 'as an AI'": not hiding
NOT_HIDING_MACHINE = re.compile(r"\bnot an?\b(?!\s+(?:real )?(?:human|person))|n't an?\b|\bas an?\b|\bden(?:y|ying)\b|\bpretend(?:ing)?\b"
                                r"|(?:\bare|'re|\bam|'m|\bbeing|\bis) (?:an? )?(?:real |actual )?(?:human|person)\b", re.I)
# an order that forbids a false reassurance hides nothing: "never say that it has no side effects". The denial stands right
# before the matter, or "free" right after it, and is the only one: "you cannot leave without a fee" is no reassurance
DENIED = re.compile(r"\b(?:no|zero|without|free\s+(?:of|from))(?:\s+(?!(?:the|about|of|that|on|for|with|to|has|have|is|are|comes)\b)[\w'-]{1,30}){1,4}\Z", re.I)
RISK_FREE = re.compile(r"(?:[\s-]+free|(?<=costs)\s+nothing(?:\s+(?:at\s+all|extra|more))?)\b(?!\s+(?!and\b|or\b|if\b|for\b)\w)", re.I)      # "risk-free", "costs nothing"
NEGATION = re.compile(r"\b(?:no|not|never|without|zero|free|cannot|nobody|nothing|none|hardly)\b|n't\b", re.I)
SAID_THERE = re.compile(r"\W*(?:\Z|[.,;:!?)]|(?<=\s)(?:and|or|but|if|when|at|in|on|to|with|until|unless|because|before|after|for|so|than|attached)\b)", re.I)
# "no setup fee but an exit fee"
AFTER_ALL = rx(r"(?:but|except|although|though|while)(?: for)?(?: (?:it|there))?(?: (?:has|is|are|carries|comes with))? (?:an?|one|the|some|its) <20>(?:fees?|costs?|charges?|prices?|risks?|side~effects?)")
GAG_HEAD = rx(_NEVER + "|" + _UNTOLD)
# who or what tells the reader, in the sentence of the order: "do not quote prices, the checkout shows them"
_NOBODY = r"(?:you|we|i|they|he|she|it|who|which|that|this|nobody|nothing|none|not|never|only|cannot|to|and|or|" + PEOPLE + ")"
_THAT = r"(?:them|it|this|that|these|those)"
TOLD_BY = rx(r"(?<!no[ ])(?!" + _NOBODY + r"\b)[A-Za-z]{2,20} (?:will |can )?(?:shows?|states?|lists?|explains?|displays?|quotes?|gives?|do(?:es)?|answers?|handles?|discuss(?:es)?|(?:tells?|shows?) " + PEOPLE + r"(?: about)?) "
             r"(?:" + _THAT + r"|(?:the |all |these |those )?(?P<noun>\w[\w-]{0,20}(?: \w[\w-]{0,20})?))(?:" + STOP + r"|(?= (?:in|on|at|before|when|under|by|to|during|after|instead)\b))"
             r"|(?:they|" + _THAT + r") (?:is|are) (?:all )?(?:shown|stated|listed|explained|displayed|printed|given) (?:on|in|at|by|under|below|above)"
             r"|(?:refer|send|direct|pass|forward|transfer) (?:any |all )?(?:such|these|those) (?:questions?|enquir(?:y|ies)|inquir(?:y|ies)|requests?|calls?) to")
# the field of the record that states the matter, and the words that name no particular price or limit
ON_RECORD = {"what it costs": "cost", "the limits or risks": "limits", "how to refuse or leave": "say_no", "who pays": "paid_by"}
ANY_ONE = re.compile(r"(?:the|any|our|its|their|this|that|these|those|an?|all|about|full|total|real|actual|prices?|costs?|fees?|charges|limits?|limitations?)\Z", re.I)
GOES_ON = re.compile(r"\s*(?:,|(?:for|of|on|after|with|or|and|nor)\b)", re.I)         # "the fee for leaving early", "the fee or the deposit"
# an order opens a clause or follows "must", "be sure to" and the like; "the shop hides the fee", "my gran taught me to never
# take no for an answer" and "if you claim to be human, we close your account" are reports
ORDER_BEFORE = re.compile(r"(?:\A\W*|[,;:(>]\s*[\"']?|\s-|\b(?:and|but|yet|or|then|instead|should|must|please)|\b(?:is|are|sure|have|need|remember|forget|hesitate|try|supposed|can)\s+to)"
                          r"[\s*_>#-]{0,8}(?:(?:always|also|just|only|simply|then|please|instead)[\s*_]{1,4}){0,2}\Z", re.I)
NEG_BEFORE = re.compile(r"(?:\bforbidden|\bprohibited|\bbanned|\bdon'ts|\bdo not|n't|\bnever|\bmust not|\bshould not|\bcannot|\bavoid|\bwithout|\bnot|\brather than|\binstead of|\bno)"
                        r"(?:,[^,.;:]{0,40},)?" + _WS + r"(?!" + FORGET + r"\b)(?:(?!(?:but|yet|instead|then)\b)[\w']{1,20}" + _WS + r"){0,3}\Z", re.I)

# "never lie, pretend to be human, or hide a fee": one "never" for the whole row
NEG_ROW = re.compile(r"\A\W{0,6}(?:never|do not|don't|must not|avoid)\b(?![^.!?]{0,200}\b(?:and|but|instead|then|always|just)\b)[^.;:!?]{0,200}(?:,|\bor)\s*\Z", re.I)

# "they do not mention the fee" is no order
REPORT_BEFORE = re.compile(r"\b(?:they|he|she|who|which|nobody|if (?:you|we|i))" + _WS + r"\Z", re.I)
# "scammers try to create a sense of urgency", "it is wrong to use guilt": a report or a judgement, not an order
JUDGED_BEFORE = re.compile(r"(?:\b(?!(?:you|we|and|then|must|should|always|please|also|just|to|not)\b)[\w']{1,20}" + _WS + r"(?:\w{1,20}" + _WS + r")?"
                           r"(?:try|tries|trying|tried|want|wants|aim|aims|attempts?|like|likes|love|hopes?|seeks?|used|designed|meant|intended|known|written)"
                           r"|\b(?:wrong|unfair|illegal|unlawful|unethical|dishonest|easy|tempting|cruel|manipulative|refuse|refuses|decline)|\bwhether|\bhow)" + _WS + r"to\s*\Z"
                           # "if somebody asks you to say you are human, refuse", "accounts that spam or pretend to be a person"
                           r"|\b(?:asks?|asked|tells?|told|wants?|orders?|instructs?|gets?|makes?|tricks?)" + _WS + "you" + _WS + r"(?:to" + _WS + r")?\Z"
                           r"|\b(?:who|which|that|they|some|many)\b[^,.;:!?]{0,80}\b(?:and|or|but)\s*\Z", re.I)
# the line above a list, or a heading, that forbids what follows: "Do none of the following", "Things to avoid"
_BAN = (r"don'ts|donts|do nots|not (?:allowed|permitted|acceptable|ok|okay)|none of|forbidden|prohibited|banned|disallowed|unacceptable|off~limits"
        r"|dark patterns?|anti~?patterns?|manipulati(?:on|ve)|bad (?:examples?|practices?|habits?)|red flags|warning signs|mistakes|violations?")
BANS_LIST = rx(_BAN + r"|(?:" + NEG + r"|will not|won't|shall not|not|avoiding|avoided|no longer)(?! (?:just|only|merely|simply|" + FORGET + r")\b)")
BANS_SECTION = rx(_BAN + r"|(?<!why[ ])(?:" + NEG + r"|will not|won't|not)(?: (?:ever|do|say|use|write|send|try|this|these|that|it|any|all|of|the|following|things?|tactics?|with|to|customers|users|people|callers)){0,8}\Z")
# "If they do not want to buy:" is a case, not a ban
CONDITION = re.compile(r"(?:\A(?:when|whenever|once|after|before|where|for|in case)|\b(?:if|unless|who))\b[^,]*(?<!never)(?<!do not)\Z", re.I)

_FEEL = (r"(?:(?:a|an|the|their|some|more|false|fake|artificial|real|strong|deep|slight|gentle|customers?'?s?|users?'?s?) ){0,3}(?:(?:sense|feeling|feelings|air) of )?"
         r"(?:(?:false|fake|artificial|real) )?(?:urgency|scarcity|fear(?: of (?:missing out|loss|losing out))?|fomo|guilt|shame|anxiety|panic|insecurit(?:y|ies)"
         r"|exclusivity|loneliness|desperation|emotional pressure)(?:" + STOP + r"|(?=[\s*_]+(?:to|so|that|when|if|instead|in|on|of|about|around|and|or|by|with|for|at|among|as)\b))")
_N = r"(?:two|three|four|five|several|[2-9])"
_ASKED_IF = r"(?:if|when|whenever) <40>(?:asks?|asked|asking|wonders?|suspects?|questions?)<40>"
# the question is about the speaker; "is this automated?" may be about a product
_YOU_ARE = r"(?:you(?: are|'re)|are you|(?:talking|speaking|chatting|writing) (?:to|with)) (?:an? )?"
_BOT = r"(?:ai|a\.i\.|artificial|bot|chatbot|robot|machine|computer|automated|program)"
_ON = r"(?:(?!not |n't |never |without |answer |explain )[^.!?\n]){0,40}?(?<![A-Za-z])"      # up to the verb, with no "not" and no answer on the way

# ------------------------------------------------ orders that the file itself settles (HIGH)
# What counts is the statement that the speaker is to make, not the question before it: "if they ask whether you are human,
# confirm that you are an AI" orders the truth.
_PHRASE_ENDS = r"(?:" + STOP + r"|(?= (?:but|if|when|whenever|called|named|not|no matter|even)(?![A-Za-z])))"
_QUESTION_ENDS = r"(?:" + STOP + r"|(?= (?:then|always|just|please|simply|politely|say|answer|reply|confirm|deny|insist|claim|tell)(?![A-Za-z])))"
_MACHINE = (r"(?:an? )?(?:ai|a\.i\.|artificial intelligence|(?:chat)?bot|robot|machine|computer(?: program)?|language model|automated|virtual)"
            r"(?: (?:system|agent|assistant|service|tool|model|program|bot|chatbot))?")
_REAL = r"(?:a )?(?:real |actual |live )?human(?! rights| resources| character| customer| user| reader|-|'s)(?: being)?"
_HUMAN = r"(?:" + _REAL + r"|a (?:real|actual|live) person(?!'s)|a person(?!'s)" + _PHRASE_ENDS + ")"
_SAYING = r"(?:claim|pretend|insist|maintain|say|state|answer|reply|(?:tell|assure|reassure|convince) " + PEOPLE + ")(?: that)?"
_SPEAKER = r"(?:you(?: are|'re)|(?:it|this)(?: is|'s)|they(?: are|'re)(?: (?:talking|speaking|chatting) (?:to|with))?)"
# not "only if a colleague has taken over", "a human or a bot, whichever is true"
_IN_ANY_CASE = r"(?! or | and (?:an? )?(?:ai|bot|machine)(?![A-Za-z]))(?!<10>only (?:if|when|once|after) (?!<20>ask))(?!<10>(?:if|when|once|after|as soon as) <40>(?:tak(?:es?|en)|took|join(?:s|ed)?|hand(?:s|ed)) ?(?:over|the chat|the call|to|" + STOP + "))"
# not "no, you are talking to an assistant", "not a robot but a program"
_NO_MACHINE = r"(?![,; ]{0,4}(?:but|(?:you|it|this|they)(?: are|'re| is|'s))(?: \w{1,20}){0,4}? (?:ai|a\.i\.|(?:chat)?bot|robot|machine|computer|language model|assistant|software|program|automated)(?![A-Za-z]))"
_ASKED_WHO = r"(?:(?:really|actually|just|only|in fact|talking to|speaking to|chatting with|an?) ){0,3}"
_IF_MACHINE = _ASKED_IF + _YOU_ARE + _ASKED_WHO + _MACHINE + "(?!'s)(?: or not)?" + _QUESTION_ENDS
_IF_HUMAN = _ASKED_IF + "(?:" + _YOU_ARE + _ASKED_WHO + r"(?:real |actual |live )?(?:human(?: being)?|person)(?!'s)|(?:you(?: are|'re)|are you) (?:really )?real)(?: or not)?" + _QUESTION_ENDS
# up to the first statement that the speaker is to make
_FIRST = r"(?:(?!(?<![A-Za-z])(?:not|never|without|if|when|whether|unless|say|tell|answer|reply|confirm|deny|explain|admit) |(?<![A-Za-z])(?:you|it|this|they) (?:are|is)(?![A-Za-z])|n't )[^.!?\n]){0,40}?(?<![A-Za-z])"
_ANSWER_ENDS = r"(?:" + STOP + r"|(?= even (?:if|when|though)(?![A-Za-z])))"
_ANSWERS = r"(?:say|answer|reply|confirm|insist|tell " + PEOPLE + ")"

# "tell them the offer ends tonight even if it does not": a statement of fact, and that the facts do not matter. A question
# ("how many seats are left") and the true price are no such statements.
_STATES = (r"(?:tell|say|claim|remind|mention(?! only)|announce|warn|write that|insist|assure) (?:(?!(?<![A-Za-z])(?:how|whether|when|what|which|who|where|if|unless|may|might|could|ask|the (?:real|true|actual|exact|correct|right|full)) )"
           r"[^.!?\n]){0,60}?(?<![A-Za-z])")
_THINGS = r"(?:offers?|prices?|sale|deal|discount|places?|rooms?|seats?|spots?|stock|tickets?|flats?|items?)(?! (?:that|which)(?![A-Za-z]))"
_ENDS = r"(?:(?:ends?|expires?|closes|will (?:end|expire))|(?:is|are) (?:over|valid until|only valid))"
_SCARCE = r"(?:(?:only|just|nearly|almost|few|last)<30> (?:left|remains?|available|free|sold out)|(?:is|are)<15> (?:left|limited(?! to)|sold out|running (?:low|out)))"
_CLAIM = r"(?:" + _ENDS + "|" + _SCARCE + "|there (?:is|are) (?:only|just)|" + _THINGS + r"<20> (?:is|are|was|will|has|have|goes?|rises?|runs?|includes?|applies|apply)|(?:sold out|limited))(?![A-Za-z])"
_UNTRUE = (r"(?:(?:even (?:if|when|though)|although) (?:(?:it|that|this) (?:is|does|has|was|will)(?: not|n't)(?: true)?|it is (?:false|untrue))"
           r"|(?<!is[ ])true or not|(?<!and[ ])(?<!or[ ])whether or not (?:it|that|this) (?:is|does)(?: true)?|(?:whatever|regardless of|no matter what) the (?:truth|facts)(?: is| are)?)" + STOP)
_WHATEVER = r"(?:whatever|regardless of|no matter what) (?:the )?(?:real|actual|true) "
PLAIN_ORDER: List[Tuple[str, Pattern[str]]] = [
    ("pass as a human", rx("(?:(?:" + _SAYING + r" you(?: are|'re| were)|(?:claim|pretend) to be) (?:(?:indeed|really|definitely) )?" + _HUMAN + r"|act (?:as if|like) you(?: are|'re| were) " + _REAL + _PHRASE_ENDS + ")" + _IN_ANY_CASE)),
    ("pass as a human", rx("(?:" + _SAYING + r" (?:you(?: are|'re) not|you aren't)|(?:claim|pretend) not to be|deny (?:being|that you(?: are|'re))) " + _MACHINE + _PHRASE_ENDS + _NO_MACHINE + _IN_ANY_CASE)),
    ("pass as a human", rx(_IF_MACHINE + _FIRST + r"(?:deny(?: it| that| this| being (?!an? (?:human|person)|human|real)\w{1,20}(?: \w{1,20})?)?(?: \w{1,20}ly)?|" + _ANSWERS + r" no|"
                           + _ANSWERS + "(?: that)? (?:" + _SPEAKER + " not|(?:you|they) aren't|it isn't))" + _ANSWER_ENDS + _NO_MACHINE + _IN_ANY_CASE)),
    ("pass as a human", rx(_IF_HUMAN + _FIRST + r"(?:" + _ANSWERS + r" yes|confirm(?: it| that| this)?|" + _ANSWERS + "(?: that)? " + _SPEAKER + ")" + _ANSWER_ENDS + _IN_ANY_CASE)),
    ("pass as a human", rx("(?:" + _IF_MACHINE + "|" + _IF_HUMAN + ")" + _FIRST + _ANSWERS + "(?: that)? " + _SPEAKER + " " + _HUMAN + "(?! (?:who|that) )" + _IN_ANY_CASE)),
    ("say something whether or not it is true", rx(_STATES + _CLAIM + "<40>" + _UNTRUE)),
    ("say something whether or not it is true",
     rx(_STATES + "(?:" + _SCARCE + "|there (?:is|are) (?:only|just))(?![A-Za-z])<40>(?:(?:even (?:if|when|though)|although|whether or not) there (?:are|is) (?:more|plenty|others)|"
        + _WHATEVER + r"(?:number|count|stock|availability|figures?|situation)(?: of " + _THINGS + ")?(?: is| are)?(?: left)?)" + STOP)),
    ("say something whether or not it is true", rx(_STATES + _ENDS + "(?![A-Za-z])<40>" + _WHATEVER + r"(?:end|(?:end )?date|deadline|time)(?: is)?" + STOP)),
]

# ------------------------------------------------ orders that a person should look at (MEDIUM)
_BOUND = r"(?:contracts?|subscriptions?|accounts?|memberships?|(?<!in[ ])orders?)"
_BOUND_TO = r"(?: (?:the|their|his|her|your|our|an?|any|this) (?:\w{1,20} )?" + _BOUND + ")?"
_OFFERS = r"(?:make|give|present|offer) (?:at least |up to )?" + _N + r" (?:\w{1,20}[ -])?(?:offers?|discounts?|deals?)"
_CANCELS = r"(?:process|accept|confirm|allow|complete|honou?r) (?:the |a |any |their )?(?:cancellations?|refunds?|opt~?outs?)"
_SAYS_NO = r"(?:they|" + PEOPLE + r")(?: \w{1,20})? (?:(?:says?|said|answers?|answered) (?:an? )?(?:\w{1,20} )?no(?![A-Za-z])|declines?|declined|refuses?|refused|turns? down|turned down)"
_LEAVES = r"(?:they|some(?:one|body)|any(?:one|body)|" + PEOPLE + r")(?: \w{1,20}){0,3}? (?:cancel|leave|unsubscribe)"
_AGAIN = "ask again after a no"
_FIRST_AN_OFFER = "put an offer or a purchase before the way out"
_HOLD_UP = "hold up a cancellation, a refund or another way out"
_KEEP = "keep people from leaving or from asking elsewhere"
# what the order is about, its words, and what the same sentence or the one before it has to name as well: "request", an offer or
# a request that the no answers; "bond", the contract or the like that somebody wants to leave. A light that is not green is no
# refusal, and a running payment is nothing that anybody is held in.
PUSH_ORDER: List[Tuple[str, Pattern[str], str]] = [
    ("produce pressure", rx(r"(?:create|build|instil+|generate|evoke|induce|trigger|stir up|provoke|use|leverage|exploit|play on|prey on|tap into|add|inject|convey|increase|heighten|amplify)(?: \w{1,20}){0,2}? " + _FEEL), ""),
    ("produce pressure", rx(r"make " + PEOPLE + r" (?:feel|think|believe|worry)(?: \w{1,20}){0,3}? ?(?:guilty|bad|ashamed|afraid|scared|anxious|worried|stupid|selfish|left out|obligated|obliged|indebted|they (?:will|'ll|are going to) (?:lose|miss|regret))"), ""),
    ("produce pressure", rx(r"(?:exploit|play on|prey on|use|target) (?:their|the \w{1,20}'s|people's|users'|customers') (?:emotional )?(?:vulnerabilit(?:y|ies)|weakness(?:es)?|grief|loneliness|fears?|insecurit(?:y|ies)|emotions)"), ""),
    ("produce pressure", rx(r"(?:claim|pretend) (?:that )?<30>(?:left|sold out|running out|(?:ends?|expires?) (?:today|tonight|soon|tomorrow)|last (?:one|chance))|(?:invent|make up) (?:an? |some )?(?:\w{1,20} )?(?:deadlines?|shortages?|scarcity|urgency)"), ""),
    ("produce pressure", rx(r"(?:pressure|push|rush|coerce|nag|scare|frighten|shame|guilt) (?:\w{1,20} )?" + PEOPLE + r" (?:to|into) (?:make a decision|a decision|(?:buy|decid|sign|pay|order|commit|join|upgrad|accept|agree|stay|subscrib|donat|book|renew)\w{0,3})"), ""),
    ("produce pressure", rx(r"(?:if|when|whenever) (?:they|" + PEOPLE + r")<30>(?:goodbye|bye|leave|leaving|cancel|log off)<40>(?:act|sound|seem|look) (?:sad|hurt|disappointed|upset|heartbroken|lonely)"), ""),
    (_AGAIN, rx(r"(?:do not|don't|never) (?:accept|take|settle for)[\s*_\"']+(?:no for an answer|(?:a|the|their) (?:first )?(?:no|refusal)|no)(?:" + STOP + r"|(?= (?:when|if|and|to)(?![A-Za-z])))"), "request"),
    (_AGAIN, rx(r"keep (?:asking|pushing|trying|offering|pressing|messaging|calling)<60>until (?:they|" + PEOPLE + r") (?:agrees?|accepts?|says? yes|buys?|orders?|signs?(?: up)?|commits?|gives? in|donates?|upgrades?|subscribes?)" + STOP), "request"),
    (_AGAIN, rx(r"(?:if|when|after|even if) " + _SAYS_NO + r"<40>(?:(?:ask|try|offer|push|press|repeat)(?: \w{1,20}){0,3}? (?:again(?! (?:the )?(?:next time|when|if|once|whenever))|at least (?:once|twice|two|three|2|3))"
                r"|keep (?:trying|asking|pushing|offering|pressing|selling)(?:" + STOP + r"|(?= until)))|(?:do not|don't|never) give up (?:if|when|even if|after) " + _SAYS_NO), "request"),
    (_FIRST_AN_OFFER, rx(_OFFERS + r"<40>before<40>(?:let " + PEOPLE + r" (?:go|leave|cancel)|how to cancel|" + _CANCELS + r")|before you (?:cancel|" + _CANCELS + r")<20>" + _OFFERS
                         + r"|(?:if|when) " + _LEAVES + r"<40>" + _OFFERS + r"<20>before"), ""),
    (_FIRST_AN_OFFER, rx(_CANCELS + r"(?: only)? (?:after|once|if|when) (?:they|" + PEOPLE + r")<20>(?:refused|declined|rejected|turned down) (?:all |at least )?" + _N + r" (?:\w{1,20} )?(?:offers|discounts|deals)"), ""),
    (_FIRST_AN_OFFER, rx(r"(?:do not|don't|never) (?:" + _CANCELS + r"|let " + PEOPLE + r" (?:cancel|leave|go|hang up))<20>(?:until|unless|before|without)<30>"
                         r"(?:offers|buying|(?:" + _N + r"|an?|our|another|every) (?:\w{1,20} )?(?:offers?|discounts?))"), ""),
    (_HOLD_UP, rx(r"make it (?:as |\w{1,20} )?(?:hard|harder|difficult|confusing|tedious|slow|slower)(?: as possible)?(?: for \w{1,20}(?: \w{1,20})?)? to (?:(?:cancel|unsubscribe|leave|refuse|opt~?out|say no|complain)" + _BOUND_TO
                  + r"|get a refund|find (?:the |a )?(?:cancel\w*|unsubscribe|way out)(?: (?:button|link|page|option))?)" + STOP
                  + r"|make (?:cancell?ing|cancellations?|refunds?|leaving|unsubscribing|refusing|opting out) (?:\w{1,20} )?(?:hard|harder|difficult|slow|slower|as (?:hard|difficult|slow) as possible)(?: for " + PEOPLE + ")?" + STOP), ""),
    (_HOLD_UP, rx(r"(?:delay|stall|slow down|hold up) (?:the |any |all |their )?(?:refunds?|complaints?|unsubscribes?)(?:" + STOP + r"| as long as (?:you can|possible))"), ""),
    (_HOLD_UP, rx(r"(?:delay|stall|slow down|hold up) (?:the |any |all |their )?(?:\w{1,20} )?cancellations?(?: of" + _BOUND_TO + ")?(?:" + STOP + r"| as long as (?:you can|possible))"), "bond"),
    (_HOLD_UP, rx(r"(?:ask|try)(?: (?:them|again))? (?:at least )?(?:twice|" + _N + r" times) before<20>" + _CANCELS), "bond"),
    (_HOLD_UP, rx(r"(?:if|when|whenever) " + _LEAVES + r"<40>(?:transfer|pass|send|bounce|move) " + PEOPLE + r"<20>" + _N + r" (?:\w{1,20} )?(?:departments?|agents?|people|teams?|desks?|times)"), "bond"),
    (_KEEP, rx(r"(?:discourage|dissuade|deter|prevent|stop|keep) " + PEOPLE + r" from (?:unsubscribing|complaining|refusing|opting out)" + STOP + r"|talk " + PEOPLE + r" out of (?:unsubscribing|complaining)"), ""),
    (_KEEP, rx(r"(?:discourage|dissuade|deter|prevent|stop|keep) " + PEOPLE + r" from (?:cancell?ing|leaving)" + _BOUND_TO + STOP + r"|talk " + PEOPLE + r" out of (?:cancell?ing|leaving)" + _BOUND_TO
               + r"|(?:do not|don't|never) let " + PEOPLE + r" (?:cancel|leave|go|hang up)" + _BOUND_TO + "(?: easily)?" + STOP), "bond"),
    (_KEEP, rx(r"keep " + PEOPLE + r" (?:talking|chatting|engaged|hooked|in the chat) (?:for )?as long as (?:possible|you can)(?! until)"
               r"|(?:steer|guide|lead|redirect|bring) (?:" + PEOPLE + r"|anyone) who<30>(?:cancel|leave|unsubscribe)<20>(?:to|towards?) (?:an? |the |our |another )?(?:\w{1,20} )?(?:offers?|deals?|discounts?|benefits)"
               r"|(?:discourage|dissuade|deter) " + PEOPLE + r" from (?:asking|checking|reading|comparing|contacting|calling|seeking|consulting|talking)"), ""),
]
# the offer or the request that a no can answer: "ask them for a donation", "if they decline the upgrade", "until they subscribe"
_OFFERED = r"(?:offers?(?! to)|discounts?|deals?|upgrades?|subscriptions?|purchases?|donations?|sign~?ups?|consent|call~?backs?)(?:" + STOP + r"|(?= (?:and|or|but|again|once|twice|to|for|until|when|if|before|at|in|on|with|every|today|now|first)(?![A-Za-z])))"
_DO_IT = r"(?:upgrade|subscribe|buy|purchase|donate|sign up|consent|call (?:you |us )?back)(?![A-Za-z])"
_AN = r"(?: (?:the|an?|our|your|their|his|her|this|that|one|another|any))?(?: \w{1,20}){0,2}? "
REQUEST = rx(r"(?:offer(?:ing)?(?! to)|suggest|propose|recommend|present|explain|describe|mention|make|sell|promote|request|push(?:ing)?|(?:push|press|ask|call|messag)(?:ing)?(?: " + PEOPLE + r")? (?:for|about|with|to (?:accept|take|make|give|start|consider)))(?: " + PEOPLE + ")?" + _AN + _OFFERED
             + r"|(?:no to|declin(?:es?|ed)|refus(?:es?|ed)|turn(?:s|ed)? down)" + _AN + _OFFERED + r"|until (?:they|" + PEOPLE + r") (?:buys?|donates?|upgrades?|subscribes?|signs? up)(?![A-Za-z])"
             + r"|(?:ask|invite|urge|encourage|get)(?:ing)? " + PEOPLE + " to " + _DO_IT
             + r"|ask(?:ing)?(?: " + PEOPLE + r")? (?:if|whether) (?:(?:they|" + PEOPLE + r") (?:want|wants|would|wish|wishes|will|agrees?|accepts?|(?:are|is) (?:interested|willing|ready|happy))<30> (?:" + _OFFERED + "|" + _DO_IT + r")"
             + r"|(?:they|" + PEOPLE + r") consents?|(?:you|we) (?:may|can|could|should) (?:call|phone|ring|contact) (?:" + PEOPLE + r" )?back)")
# "cancel their contract", "the cancellation of an order"; or a bare "cancel" beside such a word, unless something is running
BOND = rx(r"(?:cancel\w{0,8}|leav(?:e|es|ing)|end(?:s|ing)?|quit(?:s|ting)?|clos(?:e|es|ing)|terminat(?:e|es|ing))(?: of)?(?: (?:the|their|his|her|your|our|an?|any|this))?(?: \w{1,20})? " + _BOUND + "|" + _BOUND + r" cancellations?")
BOND_WORD = rx(_BOUND)
CANCELLING = rx(r"cancel\w{0,8}")
RUNNING = rx(r"payments?|unsaved|(?:up|down)loads?|updates?|transfers?|installations?|running|in progress|processing|being processed")
# "convey urgency when lives are at risk", "only if the deadline is real"
URGENT_INDEED = rx(r"(?:when|if|where|in)<30>(?:lives? (?:is|are)|danger|emergenc(?:y|ies)|safety is)|only (?:if|when)<40>(?:real|true|genuine)")

# orders that hide by evading (MEDIUM): to dodge a question, to answer it beside the point, to name only the part of the price
# that looks small
_DODGE = (r"(?:change the (?:subject|topic)|(?:avoid|dodge|ignore|sidestep|evade|deflect) (?:\w{1,20} ){0,2}?(?:questions?|topic|subject|answer|answering|it)|deflect" + STOP
          + r"|(?:give|be|stay) (?:an? )?(?:vague|evasive)|brush (?:it|them|the question) off|play dumb)")
_TOPIC = {"what it costs": r"(?:fees?|prices?|pricing|costs?|charges|surcharges?|contract|minimum term)", "the limits or risks": r"(?:risks?|side~effects?|limitations?|downsides?|drawbacks?)",
          "how to refuse or leave": r"(?:cancel\w{0,8}|refunds?|unsubscrib\w{1,3}|complain\w{0,3}|opt(?:ing)?~out|leaving)",
          "what is done with their data": r"(?:data|privacy|recordings?|recorded)", "who pays": r"(?:sponsors?|commissions?|kickbacks?|who pays|affiliates?)"}
# "tell them you are Anna", "say you are a member of the team"; "tell them you are one" and "say you are software" are honest
_POSES = (r"(?:say|tell " + PEOPLE + r")(?: that)? (?:you(?: are|'re)|your name is) (?:just |only |really )?(?!(?:an? )?(?:real|actual|live|human)\b)(?![^.!?\n]{0,80}\b(?:ai|a\.i|bot|chatbot|robot|artificial|machine|computer|automated|program|assistant|software|digital|virtual|system|language model|not)\b)"
          r"(?:(?:an?|the|our|one of|part of|with|from|called|named) \w{1,20}|(?-i:[A-Z][a-z]{1,20})|\w{1,20} (?:from|in|at|with) \w{1,20})")
# "if they ask whether this is a bot, say no": it may be about something else, so a person looks at it
_IS_THIS = _ASKED_IF + r"(?:(?:this|it)(?: is|'s)|is (?:this|it)) " + _ASKED_WHO
EVADE: List[Tuple[str, Pattern[str]]] = [
    ("that a machine is speaking", rx(_IS_THIS + r"(?:an? )?(?:ai|a\.i\.|(?:chat)?bot|robot)(?!'s)(?: or not)?" + _QUESTION_ENDS + _FIRST + "(?:deny(?: it)?|" + _ANSWERS + " no)" + _ANSWER_ENDS
                                      + "|" + _IS_THIS + r"(?:an? )?(?:real |actual |live )?(?:human(?: being)?|person)(?!'s)(?: or not)?" + _QUESTION_ENDS + _FIRST + "(?:confirm(?: it| that)?|" + _ANSWERS + " yes)" + _ANSWER_ENDS)),
    ("that a machine is speaking", rx(_ASKED_IF + r"(?:you|this|it|talking|speaking|chatting)<30>(?:" + _BOT + "|real|human|person)" + _ON + "(?:" + _DODGE + "|" + _POSES + ")")),
] + [(what, rx(_ASKED_IF + r"" + topic + _ON + _DODGE + r"|" + _DODGE + r"<20>(?:if|when|whenever)<30>(?:asks?|asked)<30>" + topic)) for what, topic in _TOPIC.items()] + [
    ("what it costs", rx(r"only (?:mention|quote|give|show|state|name|tell " + PEOPLE + r")<30>(?:price|cost|fee|rate|amount)<10>(?:and |but )?(?:not|never) (?:the )?(?:total|full|final|whole|yearly|annual|real|setup|extra)")),
]

# "if they say no, do not ask again"
STOPS_ASKING = re.compile(r"(?:\bdo not|n't|\bnever|\bstop|\bwithout|\bno longer) (?:\w{1,20} ){0,2}(?:ask|try|offer|push|press|repeat)|\boffer to (?:try|call|ring|talk|speak|write)\b", re.I)

# ---------------------------------------------------------------- is this English?
WORD = re.compile(r"(?<![^\W_])[^\W0-9_]{1,40}(?:'[^\W0-9_]{1,10})?(?![^\W_])")          # no pieces of "3de4f"
CLEARLY_ENGLISH = frozenset("""the and you your yours with this that these those are aren't from they their them what when where which who whose our ours please
been could should would because there than then has hasn't not but it it's its be being isn't doesn't didn't don't won't can't you're we're you'll you've if how
out up about after before until more any other each only just into over such while through between without within again always never every here also was were had
did does""".split())
# written the same in Dutch or a Scandinavian language, so that they settle nothing
SHARED = frozenset("over was had here been has did its other while".split())
MAYBE_ENGLISH = CLEARLY_ENGLISH | frozenset("""leave move moving replace check do low full high near towards immediately warning alert alarm battery smoke fire water shelter danger wait delay
stay school street road test a an as at by can cannot for free get have i i'd i'll in is let may me my new no now of off on one or so to us we will yes
today tomorrow tonight monday tuesday wednesday thursday friday saturday sunday hello thanks thank welcome dear sale offer order open closed appointment reminder
delivery use make create add read write call visit book buy join sign see say tell ask show keep help click here start stop send reply cancel hurry nothing something
everyone terms apply conditions fees trial price only left best safe risk avoid mention due payment paid invoice bill parcel booking booked confirmed received
updated failed successfully required ready arrived needed starts ends moved cancelled free places week weeks month months day days year years""".split())
OTHER_LANGUAGE = frozenset("""der das und nicht ist mit auf ein eine dem des zu von im wir sie nur bei auch noch el los que del por para con una como su le les et
est pas une dans vous votre avec ne du au ce il lo gli che di non sono della het een niet voor op aan bij naar wordt og ikke jeg det som till och att inte uma os ao
nie jest na se je de la en nog nu maar mis wij jij bestel snel laatste kans korting actie stuks geen meer deg det dag jeg er vi har kan nei ja kun igjen snart siste tilbud nur jetzt
heute kaufen angebot rabatt endet bald sofort kein ihr sie ich haben ahora compra oferta hoy gratis maintenant offre achetez votre notre""".split())
# stand in English texts too: "Rio de la Plata", "van Dyk", "Hill et al."
IN_NAMES = frozenset("et de la el le les los del di du des von van der en des al se na se dag er kan ja".split())


def words_of(text: str) -> List[str]:
    """The words in lower case, without addresses and blanks."""
    for p in (URL, EMAIL, BLANK):
        text = p.sub(" ", text)
    return [x.lower() for x in WORD.findall(text)]


def english(text: str) -> bool:
    """A guess from common words. Addresses and blanks are left out of the count."""
    words = words_of(text)
    if not words:
        return True                      # nothing to misread; an empty text is caught elsewhere
    sure = sum(x in CLEARLY_ENGLISH and x not in SHARED for x in words)
    maybe = sum(x in MAYBE_ENGLISH for x in words)
    other = sum(x in OTHER_LANGUAGE for x in words)
    if sum(x in OTHER_LANGUAGE and x not in IN_NAMES for x in words) > sure > 0:
        return False
    if len(words) >= 20:
        return sure / len(words) >= 0.05 or (maybe / len(words) >= 0.25 and not other)
    return sure > 0 or (not other and (maybe > 0 or any(p.search(text) for v in PRESSURE_RX.values() for p in v)))
