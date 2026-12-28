"""Offline, read-only review of public passages. No project or assessment dependencies."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys
import unicodedata

RULE_VERSION = "ntr-public-icans-1.0.0"
MAX_BYTES = 2 * 1024 * 1024
MAX_RECORDS = 2000
MAX_TEXT = 20000

# Match on a normalized copy only. Locate sentences in the unmodified source first.
_SENTENCE = re.compile(r"\S.*?(?:[.!?。！？](?=\s|$)|(?=[\r\n])|$)", re.S)
_BREAK = re.compile(r";|\b(?:but|however|whereas|while|yet)\b|그러나|하지만|반면")
_DASH = str.maketrans("‐‑‒–—−", "------")
_FULL = {
    "icans": (r"immune[ -]+effector[ -]+cells?[ -]+associated[ -]+neurotoxicity[ -]+syndrome"
              r"|면역\s*효과\s*세포\s*관련\s*신경\s*독성\s*증후군"),
    "crs": r"cytokine[ -]+release[ -]+syndrome|사이토카인\s*방출\s*증후군",
}


def _alias(short, full):
    term = f"(?:{full})"
    return re.compile(
        rf"(?<![a-z0-9_])(?:{short}\s*\(\s*{term}\s*\)|"
        rf"{term}(?:\s*\(\s*{short}\s*\)|,\s*or\s+{short})?|{short})(?![a-z0-9_])"
    )


_ALIASES = [(key, _alias(key, phrase)) for key, phrase in _FULL.items()]
_EVENTS = re.compile(r"(?<![a-z0-9_])(?:icans|crs)(?![a-z0-9_])")
_WORDS = ("one", "two", "three", "four", "five")
_LEVEL = r"(?:[1-5]|one|two|three|four|five)"
_GRADE = rf"(?:\bgrade\s*[-:]?\s*({_LEVEL})(?![a-z0-9])|(?<!\d)([1-5])\s*등급)"
_BEFORE = re.compile(_GRADE + r"\s*(?:의\s*)?$")
_AFTER = re.compile(
    r"^\s*(?:events?\b|episodes?\b)?\s*(?:was|were|is|of|at|은|는|이|가)?\s*"
    r"(?:(?:previously\s+)?(?:noted|reported|observed)\b\s*(?:as\s+)?)?[(,:-]?\s*" + _GRADE
)
_QUALIFIED = re.compile(
    r"\b(?:high[- ]grade|severe|new|additional|further|other|since|subsequent|"
    r"higher|above|greater|worse|through day|after day)\b|[≥><]|이상|이후|추가|중증|고등급|새로운"
)
_NEGATIVE = re.compile(
    r"\b(?:no|neither|without|absence of)\b\s*"
    r"(?:(?:patients?|participants?) (?:experienced|developed|had)\s+)?"
    r"(?:(?:evidence of|signs? of|any|new|observed|reported|additional|other|further|cases? of|events? of|"
    r"documented|severe|high[- ]grade)\s+){0,6}"
    r"(?:crs\s*(?:,|or|and|nor)\s*)?"
    rf"(?:grade\s*[≥>=]*\s*{_LEVEL}(?:\s+or\s+(?:above|worse|higher|greater|more))?\s*)?$"
)
_NEGATIVE_AFTER = re.compile(
    r"^\s*(?:of any grade|of grade\s*[≥>]\s*[1-5]|[(]?grade\s*[≥>]\s*[1-5][)]?|"
    r"or (?:higher|above|greater|worse|more)[)]?|이상(?:은|의)?|이하(?:는|의)?)?"
    r"\s*(?:(?:events?|signs?)\s+)?(?:(?:(?:was|were|has been|have been|is)\s+)?"
    r"(?:absent|not (?:seen|observed|detected|present|noted))|did not (?:occur|develop)|"
    r"[은는이가]?\s*(?:관찰되지 않|발생하지 않|없었|없음|미발생))"
)
_MISSING = re.compile(
    r"\b(?:no (?:data|reports?|information)(?: on| of| for| about)?|not (?:reported|disclosed|provided|available|"
    r"documented|published)|never reported|did not report|unreported|unavailable|"
    r"(?:data|results?|information|details?) (?:(?:are|were|is|was) )?missing)\b"
    r"|미보고|보고되지 않|보고하지 않|(?:자료|정보|데이터|보고)\s*(?:가|는)?\s*없"
)
_MISSING_OBJECT = re.compile(r"^(?:data|results?|information|details?|statistics|reports?|reporting)\b")
_UNCERTAIN = re.compile(
    r"\b(?:possible|possibly|suspected|potential|unconfirmed|unknown|unclear|hypothetical|if|whether|"
    r"might|may|could|would|will|should|cannot|can not|risk of|risk for|monitor(?:ing)? for|"
    r"watch for|evaluate[ds]? for|history of|not (?:ruled out|assessed|confirmed|evaluated|established)|"
    r"criteria for|in case of|screening|eligibility|endpoint|assess(?:ment of)?|insufficient data)\b"
    r"|가능성|의심|예정|불분명|불명|확인되지|발생\s*(?:위험|여부)|평가하지|배제할 수|과거력|발생한다면"
)
_AGGREGATE = re.compile(r"\d\s*%|\b(?:incidence|rate|majority|minority|most patients|proportion)\b|대부분|과반수|발생률")
_PRIOR = re.compile(
    r"\b(?:previously (?:reported|presented|disclosed|described)|reported (?:earlier|previously)|as previously|prior report)\b"
    r"|기보고|(?:이전에?|앞서|기존에)\s*(?:보고|공개)"
)
_ACTUAL = re.compile(
    r"\b(?:experienced|developed|diagnosed with|had|suffered|occurred|presented with|reported|observed|"
    r"seen|noted|recorded|resolved|cases? of|affected|one episode|were transient)\b"
    r"|발생했|발생하였|발생한|발생함|관찰(?:됐|되었|됨)|보고(?:됐|되었|됨|했)|경험했|진단받"
)
_COURSE = re.compile(
    r"^\s*(?:events?\s+)?(?:(?:has|had|was|is|subsequently|later|fully|now)\s+){0,3}"
    r"(?:resolved|improved|subsided|recovered|ongoing|persisted|[은는이가]?\s*(?:호전|회복|소실|해소|지속))"
)
_DEVIATION = re.compile(
    r"\b(?:protocol (?:deviations?|violations?)|(?:was|were) not notified|failed to notify|failure to notify|"
    r"did not notify|notification (?:failure|omission))\b|(?:계획서|프로토콜)\s*(?:위반|일탈)|통보\s*누락|통보(?:하지|되지) 않"
)
_WRITTEN = re.compile(r"\b(?:(?:confirm|affirm|attest) in writing|written (?:confirmation|attestation))\b|서면\s*확인")
_PROPOSED = re.compile(
    r"\b(?:propos(?:e[ds]?|al)|recommend(?:s|ed|ation)?|should|would|suggest(?:ed|s)?|plan(?:s|ned)? to|"
    r"will require|intend(?:s|ed)? to)\b|제안|권고|예정|계획|해야"
)


def _process(clause):
    """Only explicit proposals. A confirmation already obtained is not a proposal."""
    for match in _DEVIATION.finditer(clause):
        before = clause[max(0, match.start()-55):match.start()]
        after = clause[match.end():match.end()+45]
        if re.search(r"\b(?:no|without|avoid|potential|if|absence of|prevent(?:ion of)?)\b[^,]{0,32}$|예방|가정", before):
            continue
        if re.match(r"\s*(?:(?:was|were) (?:not |never )|did not |[은는이가]?\s*(?:없|아니|아님|방지))", after):
            continue
        yield "process_review"
        break
    if (_WRITTEN.search(clause) and _PROPOSED.search(clause)
            and not re.search(r"\b(?:not proposed|no proposal|should not|not recommended|never proposed)\b|제안하지 않|권고하지 않", clause)):
        yield "follow_up_proposal"


def _grade(match):
    token = match[1] or match[2]
    return _WORDS.index(token) + 1 if token in _WORDS else int(token)


def _mention(left, right, shared_action):
    pre, post = _BEFORE.search(left), _AFTER.match(right)
    grades = {_grade(m) for m in (pre, post) if m}
    grade = next(iter(grades)) if len(grades) == 1 else None
    prefix = left[:pre.start()] if pre else left
    suffix = right[post.end():].lstrip(" )") if post else right
    context = left + " icans " + right
    prior = bool(_PRIOR.search(context))
    negated_before = _NEGATIVE.search(prefix.rstrip() + " ")
    negative = (negated_before or _NEGATIVE_AFTER.match(suffix)
                or re.search(r"\bdid not (?:develop|experience)\s*$", prefix))
    # A lower bound is not an exact grade, even when a numeric threshold is present.
    if post and re.match(r"or (?:higher|above|greater|worse|more)\b|이상|이하", suffix):
        grade = None
    if len(grades) > 1 or re.search(r"\bgrade\s*\d+\s*(?:/|to|-)\s*\d+", context):
        state, grade = "unclear", None
    # "No ICANS data were reported" negates the availability of information.
    elif _MISSING.search(context) or (negated_before and _MISSING_OBJECT.match(right.lstrip())):
        state = "not_reported"
    elif _UNCERTAIN.search(context):
        state = "unclear"
    elif _AGGREGATE.search(context):
        state = "aggregate"
    elif negative:
        state = "limited_absence" if grade or _QUALIFIED.search(context) else "absence"
    elif (re.search(r"\b(?:not|never|no|without|zero|0)\b", prefix[-80:])
          or re.search(r"\b(?:not|never)\s+(?:seen|observed|noted|present|detected)\b", suffix)):
        state = "unclear"
    elif _COURSE.match(suffix) and not grade and not _ACTUAL.search(prefix):
        state = "follow_up"
    elif prior or shared_action or _ACTUAL.search(context) or (post and re.match(r"(?:이었|이다)", suffix)):
        state = "reported"
    else:
        state = "unclear"
    return {"state": state, "grade": grade, "prior_wording": prior}


def _mentions(clause):
    events = list(_EVENTS.finditer(clause))
    for i, event in enumerate(events):
        if event[0] != "icans":
            continue
        start = events[i-1].end() if i else 0
        end = events[i+1].start() if i+1 < len(events) else len(clause)
        left, right = clause[start:event.start()], clause[event.end():end]
        shared = False
        # Keep coordinated negations ("no CRS or ICANS") but never inherit a CRS grade.
        if i and events[i-1][0] == "crs":
            previous = clause[max(0, events[i-1].start()-100):events[i-1].start()]
            if re.fullmatch(r"\s*(?:,|or|and|nor)\s*", left) and _NEGATIVE.search(previous.rstrip()+" "):
                left = previous + "crs" + left
            elif re.search(r"\b(?:and|with|then|plus)\b|및|와|과", left):
                shared = bool(_ACTUAL.search(previous) and not re.search(r"\b(?:no|not|without)\b", previous))
                if _UNCERTAIN.search(previous):
                    left = "possible " + left
        if end < len(clause):
            # Strip only the grade directly attached to the NEXT event before
            # splitting. "ICANS grade 2 and grade 4 CRS" keeps the first grade.
            next_grade = _BEFORE.search(right)
            if next_grade:
                right = right[:next_grade.start()]
            if (events[i+1][0] == "crs" and re.search(r"\band\s*$|및\s*$", right)
                    and re.match(r"\s*(?:\([^)]{0,40}\)\s*)?(?:were|are) (?:reported|observed|seen)\b",
                                 clause[events[i+1].end():])):
                shared = True
            right = re.split(r"\b(?:and|or|then|with|plus)\b|,(?!\s*grade)|및|와|과", right, maxsplit=1)[0]
        yield _mention(left, right, shared)


def classify(text: str) -> dict:
    """One passage, in source order. Spans are Python character offsets [start, end)."""
    mentions, operations, spans = [], set(), []
    for match in _SENTENCE.finditer(text):
        sentence = " ".join(unicodedata.normalize("NFKC", match[0]).translate(_DASH).lower().split())
        for short, aliases in _ALIASES:
            sentence = aliases.sub(short, sentence)
        start = len(mentions)
        process = set()
        for clause in _BREAK.split(sentence):
            process.update(_process(clause))
            mentions.extend(_mentions(clause))
        operations.update(process)
        spans.append(dict(start=match.start(), end=match.end(), mention_indices=list(range(start, len(mentions))),
                          process=sorted(process)))
    result = dict(rule_version=RULE_VERSION, mentions=mentions, process=sorted(operations))
    if len(spans) > 1:
        result["sentence_spans"] = spans
    return result


class SourceError(ValueError):
    """Safe error codes only. Never echo source text or metadata into logs."""


def review_source(source: dict) -> dict:
    """Validate a complete batch first. Preserve every distinct source ID and its exact text."""
    if not isinstance(source, dict) or source.get("schema") != "tg.source.v1":
        raise SourceError("schema")
    records = source.get("records")
    if not isinstance(records, list) or len(records) > MAX_RECORDS:
        raise SourceError("records")
    seen, total = set(), 0
    for row in records:
        if not isinstance(row, dict) or "metadata" not in row or not isinstance(row["metadata"], (dict, type(None))):
            raise SourceError("record")
        key, text = row.get("evidence_id"), row.get("text")
        if (not isinstance(key, str) or not key.strip() or key != key.strip() or len(key) > 256
                or any(unicodedata.category(c).startswith("C") for c in key)):
            raise SourceError("id")
        if key in seen:
            raise SourceError("duplicate")
        seen.add(key)
        if not isinstance(text, str) or not text.strip() or len(text) > MAX_TEXT or "\0" in text:
            raise SourceError("text")
        try:
            total += len(text.encode("utf-8")) + len(key.encode("utf-8"))
        except UnicodeError:
            raise SourceError("encoding") from None
        if total > MAX_BYTES:
            raise SourceError("size")
    return {"schema": "tg.ntr.v1", "records": [
        dict(evidence_id=r["evidence_id"], text=r["text"], **classify(r["text"])) for r in records
    ]}


def _unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise SourceError("json")
    return obj


def _invalid_constant(_):
    raise SourceError("json")


def review_json(data: bytes) -> dict:
    if len(data) > MAX_BYTES:
        raise SourceError("size")
    try:
        source = json.loads(data.decode("utf-8-sig"), object_pairs_hook=_unique, parse_constant=_invalid_constant)
    except (ValueError, RecursionError):
        raise SourceError("json") from None
    return review_source(source)


def export_json(result: dict) -> bytes:
    return (json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2) + "\n").encode("utf-8")


def main():
    parser = argparse.ArgumentParser(description="Review public tg.source.v1 passages offline")
    parser.add_argument("source", type=Path)
    parser.add_argument("output", nargs="?", type=Path, help="New JSON file. Omit for stdout.")
    args = parser.parse_args()
    try:
        with args.source.open("rb") as f:
            output = export_json(review_json(f.read(MAX_BYTES + 1)))
        if args.output:
            with args.output.open("xb") as f:
                f.write(output)
        else:
            sys.stdout.buffer.write(output)
    except (OSError, SourceError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
