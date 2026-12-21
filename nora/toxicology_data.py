"""Conservative extraction of explicitly labelled, source-backed toxicity values.

Values remain study-specific observations from the supplied source, not a new
toxicity prediction, a verified assay result, or a human safe-dose calculation.
No NOAEL is derived from LD50, NOEL, poisoning doses or an absence of findings.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass, replace
from decimal import Decimal, InvalidOperation
from hashlib import sha256
import json
import math
import re
from typing import Any
from .evidence_semantics import classify_passage, numeric_role as classify_numeric_role, NON_RESULT_KINDS


EXTRACTION_VERSION = "explicit-toxicology-values-1.3"
UNKNOWN = "미확인"
METRICS = ("NOAEL", "LOAEL", "LD50", "LC50", "IC50", "EC50", "BMDL")
# The explicit alternatives below intentionally exclude NOEL/LOEL and TDLo.
_METRIC = re.compile(r"(?<![A-Za-z0-9])(?:NOAEL|LOAEL|LD[ _]?\(?[5₅][0₀]\)?|LC[ _]?\(?[5₅][0₀]\)?|IC[ _]?\(?[5₅][0₀]\)?|EC[ _]?\(?[5₅][0₀]\)?|BMDL(?:\d+(?:\.\d+)?)?)(?![A-Za-z0-9])", re.I)
_NUMBER = r"(?:\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?|\.\d+)(?:[eE][+−-]?\d+)?"
_COMPARATOR = r"(?:>=|<=|≥|≤|>|<|~|≈|about\s+|approximately\s+|greater\s+than\s+or\s+equal\s+to\s+|less\s+than\s+or\s+equal\s+to\s+|greater\s+than\s+|more\s+than\s+|higher\s+than\s+|less\s+than\s+|lower\s+than\s+|at\s+least\s+|at\s+most\s+|up\s+to\s+|below\s+|above\s+|between\s+)?"
_RANGE = rf"{_NUMBER}(?:\s*(?:–|—|−|-|to|and)\s*{_NUMBER})?"
_MASS = r"(?:ng|[µμu]g|mcg|mg|g|IU|U|vg|vp)"
_WEIGHT = r"kg(?:\s*[- ]?\s*(?:bw|b\.?w\.?|body\s*weight))?"
_PERIOD = r"(?:day|days|d|h|hr|hours?)"
_UNIT = rf"(?:{_MASS}\s*/\s*{_WEIGHT}(?:\s*(?:/|per\s+)\s*{_PERIOD})?|{_MASS}\s+kg\s*(?:\(?[−-]1\)?)(?:\s+(?:day|d)\s*\(?[−-]1\)?)?|{_MASS}\s*/\s*(?:m[Ll]|[Ll]|m[³3]|cm[³3])|[µμu]M|nM|mM|mol\s*/\s*[Ll]|mmol\s*/\s*[Ll]|[µμu]mol\s*/\s*[Ll]|ppm|ppb|%)"
_VALUE_UNIT = re.compile(rf"(?<![\w.,−-])(?P<comparator>{_COMPARATOR})\s*(?P<number>{_RANGE})(?![\d.,])\s*(?P<unit>{_UNIT})(?![A-Za-z0-9])", re.I)
_NEGATED = re.compile(r"\b(?:not|cannot|no\s+(?:NOAEL|LOAEL|LD\s?50|LC\s?50)|unknown|undetermined|unavailable)\b", re.I)
_EXAMPLE = re.compile(r"\b(?:hypothetical|illustrative|examples?|synthetic\s+(?:study|data|example))\b|(?<!\w)e\.\s*g\.(?!\w)", re.I)
_PREDICTED = re.compile(r"\b(?:predict(?:ed|ion)?|estimated?|QSAR|in[ -]silico|modelled|modeled|model[ -]based|calculated)\b", re.I)
_METADATA_BOUND = re.compile(r"[<>≤≥≈~]|\b(?:below|above|(?:less|more|greater|higher|lower)\s+than|at\s+(?:least|most)|up\s+to|between|ca\.?|circa|about|approximately)\b", re.I)
_UNPARSED_QUALIFIER = re.compile(r"[<>≤≥≈~]|\b(?:no|more|below|above|under|over|ca\.?|circa|about|approx(?:imately)?\.?|greater|less|higher|lower|least|most|between|up\s+to|exceeds?|exceeded|maximum|minimum|max|min)\b", re.I)
_UNIT_CONTINUATION = re.compile(r"^\s*(?:/\s*[A-Za-zµμ]|per\b|[·*]|[-−]\s*(?:day|week|month|year|hour)|(?:days?|d|weeks?|wks?|months?|mos?|years?|yrs?|hours?|hrs?|h)\s*(?:\(?[−-]\s*1|\^\s*[−-]\s*1))", re.I)
_JOINT_LABELS = re.compile(rf"{_METRIC.pattern}(?:\s*(?:and|/|,)\s*{_METRIC.pattern})+", re.I)
_SPECIES = (
    ("rat", r"\b(?:rats?|rattus\s+norvegicus)\b"),
    ("mouse", r"\b(?:mice|mouse|mus\s+musculus)\b"),
    ("dog", r"\b(?:dogs?|canine|beagles?)\b"),
    ("rabbit", r"\b(?:rabbits?)\b"),
    ("monkey", r"\b(?:monkeys?|cynomolgus|macaques?|non[ -]human\s+primates?|NHPs?)\b"),
    ("guinea pig", r"\bguinea[ -]pigs?\b"),
    ("hamster", r"\bhamsters?\b"),
    ("cat", r"\b(?:cats?|feline)\b"),
    ("pig", r"\b(?:mini[ -]?pigs?|(?<!guinea )(?<!guinea-)pigs?|porcine|swine)\b"),
    ("human", r"(?<!non-)(?<!non )\b(?:humans?|healthy\s+volunteers?|human[ -]derived)\b"),
    ("fish", r"\b(?:fish|zebrafish|trout)\b"),
    ("Daphnia", r"\bdaphnia\b"),
)
_ROUTES = (
    ("oral", r"\b(?:oral(?:ly)?|per\s+os|p\.?\s*o\.?|gavage|diet(?:ary)?|feed|feeding)\b"),
    ("intravenous", r"\b(?:intravenous(?:ly)?|i\.?\s*v\.?)\b"),
    ("intraperitoneal", r"\b(?:intraperitoneal(?:ly)?|i\.?\s*p\.?)\b"),
    ("subcutaneous", r"\b(?:subcutaneous(?:ly)?|s\.?\s*c\.?)\b"),
    ("intramuscular", r"\b(?:intramuscular(?:ly)?|i\.?\s*m\.?)\b"),
    ("inhalation", r"\b(?:inhalation|inhaled|inhalatory)\b"),
    ("dermal", r"\b(?:dermal|topical(?:ly)?|cutaneous)\b"),
    ("intranasal", r"\bintranasal(?:ly)?\b"),
    ("ocular", r"\b(?:ocular|intraocular)\b"),
)
_DURATION = re.compile(rf"(?<![\w.−-])(?P<n>{_RANGE})\s*[- ]?\s*(?P<u>hours?|hrs?|h|days?|d|weeks?|wks?|months?|mos?|years?|yrs?)\b", re.I)
_SENTENCE_BOUNDARY = re.compile(r";|\n|(?<=[.!?])\s+(?=[A-Z/])")


@dataclass(frozen=True)
class ToxicityMeasurement:
    measurement_id: str
    metric: str
    value_text: str
    unit: str
    value: float | None = None
    value_low: float | None = None
    value_high: float | None = None
    comparator: str = "="
    unit_text: str = ""
    metric_label: str = ""
    species: str = UNKNOWN
    route: str = UNKNOWN
    duration: str = UNKNOWN
    evidence_kind: str = "reported"
    study_type: str = "unknown"
    endpoint_keys: tuple[str, ...] = ()
    source_finding_ids: tuple[str, ...] = ()
    source_name: str = ""
    source_url: str = ""
    pubchem_url: str = ""
    source_excerpt: str = ""
    source_context: str = ""
    heading: str = ""
    context_complete: bool = False
    test_substance: str = ""
    substance_scope: str = "unspecified"
    warnings: tuple[str, ...] = ()
    extraction_method: str = EXTRACTION_VERSION
    numeric_role: str = "unresolved"

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        for key in ("endpoint_keys", "source_finding_ids", "warnings"):
            payload[key] = list(payload[key])
        return payload

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ToxicityMeasurement":
        if not isinstance(payload, Mapping) or payload.get("metric") not in METRICS:
            raise ValueError("Invalid toxicity measurement.")
        allowed = cls.__dataclass_fields__
        values = {key: value for key, value in payload.items() if key in allowed}
        for key in ("endpoint_keys", "source_finding_ids", "warnings"):
            items = values.get(key, ())
            if not isinstance(items, (list, tuple)) or any(not isinstance(x, str) for x in items):
                raise ValueError(f"Invalid {key}.")
            values[key] = tuple(items)
        for key in ("value", "value_low", "value_high"):
            value = values.get(key)
            if value is not None and (type(value) not in {int, float} or not math.isfinite(value) or value < 0):
                raise ValueError(f"Invalid {key}.")
        if values.get("comparator", "=") not in {"=", ">", ">=", "<", "<=", "range", "approx"}:
            raise ValueError("Invalid comparator.")
        if values.get("evidence_kind", "reported") not in {"reported", "predicted"}:
            raise ValueError("Invalid evidence kind.")
        try:
            result = cls(**values)
        except TypeError as exc:
            raise ValueError("Incomplete toxicity measurement.") from exc
        if result.substance_scope not in {"unspecified", "source_form"}:
            raise ValueError("Invalid substance scope.")
        if result.numeric_role not in {"toxicity", "pharmacology", "unresolved"}:
            raise ValueError("Invalid numeric role.")
        for key in ("measurement_id", "metric", "value_text", "unit", "unit_text", "metric_label", "species", "route", "duration", "source_name", "source_url", "pubchem_url", "source_excerpt", "source_context", "heading", "study_type", "extraction_method", "test_substance", "substance_scope"):
            if not isinstance(getattr(result, key), str):
                raise ValueError(f"Invalid {key}.")
        return result


def _mapping(finding: Any) -> dict[str, Any] | None:
    value = finding.to_dict() if hasattr(finding, "to_dict") else finding
    return dict(value) if isinstance(value, Mapping) else None


def _normal_metric(label: str) -> tuple[str, str]:
    cleaned = re.sub(r"[\s_()]", "", label.translate(str.maketrans("₅₀", "50"))).upper()
    return ("BMDL" if cleaned.startswith("BMDL") else cleaned), cleaned


def _number(value: str) -> float | None:
    try:
        decimal = Decimal(value.replace(",", "").replace("−", "-"))
        number = float(decimal)
    except (InvalidOperation, ValueError, OverflowError):
        return None
    return number if decimal.is_finite() and math.isfinite(number) and number >= 0 else None


def _unit(value: str) -> str:
    text = value.replace("μ", "µ")
    text = re.sub(r"(?i)\b(?:mcg|ug)\b", "µg", text)
    text = re.sub(r"(?i)\b(?:b\.?\s*w\.?|body\s*weight)\b", "", text)
    text = text.replace("³", "3").replace("−", "-")
    text = re.sub(r"(?i)\s+kg\s*\(?-1\)?", "/kg", text)
    text = re.sub(r"(?i)\s+(?:day|d)\s*\(?-1\)?", "/day", text)
    text = re.sub(r"(?i)\s*per\s+", "/", text)
    text = re.sub(r"\s+", "", text).replace("kg-", "kg")
    text = re.sub(r"(?i)/(?:days?|d)$", "/day", text)
    text = re.sub(r"(?i)/(?:hours?|hrs?|h)$", "/hour", text)
    text = re.sub(r"^[uµμ]M$", "µM", text)
    text = re.sub(r"/l$", "/L", text, flags=re.I)
    text = re.sub(r"/ml$", "/mL", text, flags=re.I)
    # Keep molar case meaningful (mM and M differ by 1,000-fold).
    return text


def _clause(text: str, start: int) -> tuple[str, int, int]:
    boundaries = list(_SENTENCE_BOUNDARY.finditer(text))
    left = max((m.end() for m in boundaries if m.end() <= start), default=0)
    right = min((m.start() for m in boundaries if m.start() >= start), default=len(text))
    return text[left:right], left, right


def _context(text: str) -> tuple[str, str, str, str, tuple[str, ...]]:
    warnings = []
    species = [name for name, pattern in _SPECIES if re.search(pattern, text, re.I)]
    routes = [name for name, pattern in _ROUTES if re.search(pattern, text, re.I)]
    if len(species) != 1:
        warnings.append("multiple_species_in_context" if species else "species_not_stated")
    if len(routes) != 1:
        warnings.append("multiple_routes_in_context" if routes else "route_not_stated")
    species_text = species[0] if len(species) == 1 else UNKNOWN
    route = routes[0] if len(routes) == 1 else UNKNOWN
    if route == "oral":
        if re.search(r"\bgavage\b", text, re.I):
            route = "oral (gavage)"
        elif re.search(r"\b(?:diet(?:ary)?|feed|feeding)\b", text, re.I):
            route = "oral (diet)"
    durations = []
    for match in _DURATION.finditer(text):
        nearby = text[max(0, match.start()-12):match.end()+8]
        if re.search(r"\b(?:age[ds]?|old)\b", nearby, re.I):
            continue
        unit = match["u"].lower()
        normalized = ("hours" if unit.startswith("h") else "days" if unit.startswith("d") else "weeks" if unit.startswith("w") else "months" if unit.startswith("m") else "years")
        durations.append(f"{match['n']} {normalized}")
    if re.search(r"\bsingle[ -]dose\b", text, re.I):
        durations.append("single dose")
    durations = list(dict.fromkeys(durations))
    # A gestational exposure window is kept literally, not converted to a
    # derived total duration or confused with a lifetime exposure period.
    windows = re.findall(r"\bGD\s*\d+\s*(?:–|-|to)\s*\d+\b", text, re.I)
    durations.extend(window.strip() for window in windows if window.strip() not in durations)
    duration = durations[0] if len(durations) == 1 else UNKNOWN
    if len(durations) != 1:
        warnings.append("multiple_durations_in_context" if durations else "duration_not_stated")
    if species_text in {"fish", "Daphnia"}:
        warnings.append("non_mammalian_study_context")
    study_type = "in_vitro" if re.search(r"\bin[ -]vitro\b|\b(?:cell\s+line|hepatocytes?|HEK293|HepG2|iPSC)\b", text, re.I) else "in_vivo" if species_text != UNKNOWN and route != UNKNOWN else "unknown"
    return species_text, route, duration, study_type, tuple(warnings)


def _source_form_note(match: re.Match[str]) -> str:
    """Recognize a closed, terminal chemical hydrate annotation, not a unit.

    PubChem/HSDB uses '/Tacrolimus hydrate/' after a complete value. It is a
    source-form qualifier and must remain visibly separate from the CID form.
    """
    note = re.fullmatch(r"\s*/\s*([^/\n]{2,120})\s*/\s*[.;]?\s*", match.string[match.end():])
    if not note:
        return ""
    name = note.group(1).strip()
    if not re.search(r"\S+\s+(?:mono|di|hemi)?hydrate$", name, re.I):
        return ""
    if re.search(r"\b(?:day|week|month|year|hour|dose|kg|bw|per|body\s*weight)\b", name, re.I):
        return ""
    return name


def _parse_value(match: re.Match[str]) -> tuple[float | None, float | None, float | None, str] | None:
    suffix = match.string[match.end():]
    # A supported unit prefix is not a complete unsupported compound unit.
    # Concentration notation such as ppm/4 hr retains its exposure duration;
    # a dose such as mg/kg/7 days cannot be reduced to mg/kg.
    if not _source_form_note(match) and (_UNIT_CONTINUATION.search(suffix) or (re.search(r"\bkg\b", match["unit"], re.I) and re.match(r"^\s*/", suffix))):
        return None
    numbers = re.findall(_NUMBER, match["number"])
    if not 1 <= len(numbers) <= 2:
        return None
    values = [_number(number) for number in numbers]
    if any(value is None for value in values):
        return None
    raw_comparator = match["comparator"].strip().lower()
    comparator = {"≥": ">=", "≤": "<=", "~": "approx", "≈": "approx", "about": "approx", "approximately": "approx", "greater than": ">", "more than": ">", "higher than": ">", "above": ">", "less than": "<", "lower than": "<", "below": "<", "at least": ">=", "at most": "<=", "up to": "<=", "greater than or equal to": ">=", "less than or equal to": "<=", "between": "="}.get(re.sub(r"\s+", " ", raw_comparator), raw_comparator or "=")
    if len(values) == 2:
        if (comparator not in {"=", "approx"} or values[0] > values[1]
                or (re.search(r"\band\b", match["number"], re.I) and raw_comparator != "between")):
            return None
        return None, values[0], values[1], "range"
    return values[0], values[0], values[0], comparator


def _current_value_suffix(suffix: str, *, has_next_metric: bool) -> str:
    """Keep current value metadata without the next metric's prefix adjective."""
    depth = 0
    first_open = None
    cut = len(suffix)
    connectors = {match.start() for match in re.finditer(r"\b(?:and|but|while|whereas)\b", suffix, re.I)}
    for index, character in enumerate(suffix):
        if character in "([":
            if depth == 0:
                first_open = index
            depth += 1
        elif character in ")]":
            depth = max(0, depth - 1)
            if not depth:
                first_open = None
        elif not depth and has_next_metric and index in connectors:
            cut = index
            break
    if has_next_metric and depth and first_open is not None:
        cut = min(cut, first_open)
    local = suffix[:cut]
    if has_next_metric:
        # ', predicted NOAEL ...' attaches prediction to NOAEL; by contrast,
        # '(rat, oral, QSAR prediction)' belongs to the preceding LD50 value.
        next_prefix = re.search(r"(?:^|,)\s*(?:(?:predicted|estimated|QSAR|in[ -]silico|modelled|modeled|model[ -]based|calculated)\s*)+$", local, re.I)
        if next_prefix:
            local = local[:next_prefix.start()]
    return local


def _following_metric_prefix(fragment: str) -> str:
    """Exclude the preceding value's metadata at a top-level separator."""
    separators = {match.start(): match.end() for match in re.finditer(r",|\b(?:and|but|while|whereas)\b", fragment, re.I)}
    depth, start = 0, 0
    for index, character in enumerate(fragment):
        if character in "([":
            depth += 1
        elif character in ")]":
            depth = max(0, depth - 1)
        elif not depth and index in separators:
            start = separators[index]
    return fragment[start:]


def _ambiguous_parenthetical_metrics(text: str, markers: list[re.Match[str]]) -> set[int]:
    """Do not assign values across a parenthesis containing another metric."""
    blocked = set()
    for parenthesis in re.finditer(r"[\[(][^\])]*(?:[\])]|$)", text):
        inside = [index for index, marker in enumerate(markers)
                  if parenthesis.start() < marker.start() < parenthesis.end()]
        if len(inside) > 1:
            blocked.update(inside)
        if inside and inside[0] > 0:
            previous = inside[0] - 1
            marker = markers[previous]
            if marker.end() <= parenthesis.start():
                _, _, right = _clause(text, marker.start())
                between = text[marker.end():parenthesis.start()]
                if markers[inside[0]].start() < right and _VALUE_UNIT.search(between):
                    blocked.update((previous, *inside))
    return blocked


def _applicable_metric_metadata(metric: str, metric_label: str, parts: Iterable[str]) -> str:
    """Qualifiers apply to an unlabelled or matching metric, never another one."""
    applicable = []
    for part in parts:
        labels = {_normal_metric(marker.group()) for marker in _METRIC.finditer(part)}
        if not labels or (metric, metric_label) in labels:
            applicable.append(part)
    return "\n".join(applicable)


def extract_toxicity_measurements(findings: Iterable[Any]) -> list[ToxicityMeasurement]:
    """Extract only explicit metric/value/unit bindings, preserving each study.

    A label in ``value_name``/heading can bind a bare numeric annotation only if
    it is unambiguous. Context comes from its own clause and optional metadata
    from the same source Information record, never an adjacent study passage.
    """
    collected: dict[str, ToxicityMeasurement] = {}
    for raw_finding in findings:
        finding = _mapping(raw_finding)
        if finding is None or not isinstance(finding.get("text"), str):
            continue
        text = finding["text"]
        if finding.get("passage_kind") in NON_RESULT_KINDS or finding.get("provenance", {}).get("registry_protocol_only"):
            continue
        # Illustrative numbers are never study measurements. Checking the
        # original passage also catches 'e.g. NOAEL' across a sentence split.
        if _EXAMPLE.search(text):
            continue
        heading = finding.get("heading", "") if isinstance(finding.get("heading", ""), str) else ""
        source_context = finding.get("study_context", "") if isinstance(finding.get("study_context", ""), str) else ""
        # Sibling passages can describe a different metric/study. Preserve all
        # original context, but only metadata without another numeric endpoint
        # may supply study conditions to this passage.
        metadata_context = "\n".join(part for part in source_context.splitlines() if not _METRIC.search(part))
        context_discarded = metadata_context != source_context
        value_name = finding.get("value_name", "") if isinstance(finding.get("value_name", ""), str) else ""
        # Structured numbers may be illustrative even when their own value
        # string contains no prose. Source metadata must retain that caveat.
        if _EXAMPLE.search("\n".join((text, value_name, heading, source_context))):
            continue
        label_context = " ".join(part for part in (value_name, heading.rsplit(">", 1)[-1]) if _METRIC.search(part))
        markers = list(_METRIC.finditer(text))
        ambiguous_parentheticals = _ambiguous_parenthetical_metrics(text, markers)
        joint_spans = [m.span() for m in _JOINT_LABELS.finditer(text)]
        candidates: list[tuple[str, str, re.Match[str], str, str]] = []
        for index, marker in enumerate(markers):
            if index in ambiguous_parentheticals or any(a <= marker.start() < b for a, b in joint_spans):
                continue
            clause, left, right = _clause(text, marker.start())
            end = min(right, markers[index+1].start() if index+1 < len(markers) else len(text))
            tail = text[marker.end():end]
            values = list(_VALUE_UNIT.finditer(tail))
            # Alternatives and sex-specific rows need an explicit row model;
            # one label must not silently select the first of several values.
            if len(values) != 1 or values[0].start() > 120:
                continue
            match = values[0]
            gap = tail[:match.start()]
            # 'A NOAEL of 100 ... could not be established' qualifies the
            # candidate after its value. Fail closed on the whole clause.
            if _NEGATED.search(clause):
                continue
            if re.search(r"[−-]\s*$", gap):
                continue
            # Do not select the last dose from an unassigned list or a joint
            # multi-species statement. A treatment duration in the label gap is
            # allowed, but an earlier unbound numeric dose is not.
            gap_without_duration = _DURATION.sub("", gap)
            if (re.search(_NUMBER, gap_without_duration) or re.search(r"\bvalues\b", gap, re.I)
                    or _UNPARSED_QUALIFIER.search(gap)):
                continue
            metric, metric_label = _normal_metric(marker.group())
            previous_end = markers[index-1].end() if index else left
            prefix_text = text[max(left, previous_end):marker.start()]
            if index:
                prefix_text = _following_metric_prefix(prefix_text)
            prefix = prefix_text[-45:] + marker.group()
            suffix = tail[match.end():]
            # A prediction adjective attached to the next metric must not
            # reclassify a preceding source-reported value in the same clause.
            suffix_evidence = _current_value_suffix(suffix, has_next_metric=index+1 < len(markers) and end == markers[index+1].start())
            local_evidence = " ".join((prefix, gap, suffix_evidence))
            candidates.append((metric, metric_label, match, clause, local_evidence))
        if not markers:
            labels = list(_METRIC.finditer(" ".join((value_name, heading.rsplit(">", 1)[-1]))))
            unique = {_normal_metric(match.group()) for match in labels}
            # A multi-value paragraph with a heading label has no safe row bind.
            values = list(_VALUE_UNIT.finditer(text))
            negative_prefix = bool(values and re.search(r"[−-]\s*$", text[:values[0].start()]))
            unparsed_qualifier = bool(values and _UNPARSED_QUALIFIER.search(text[:values[0].start()]))
            unbound_prefix_number = bool(values and re.search(_NUMBER, _DURATION.sub("", text[:values[0].start()])))
            if (len(unique) == 1 and len(values) == 1 and not text.lstrip().startswith("[")
                    and not negative_prefix and not unparsed_qualifier and not unbound_prefix_number
                    and not _NEGATED.search(text)):
                metric, metric_label = next(iter(unique))
                candidates.append((metric, metric_label, values[0], text, text))
        for metric, metric_label, match, clause, local_evidence in candidates:
            if classify_passage(clause)["kind"] in NON_RESULT_KINDS:
                continue
            numeric_role = classify_numeric_role(metric, local_evidence)
            applicable_metadata = _applicable_metric_metadata(
                metric, metric_label, (value_name, *heading.split(">"), *source_context.splitlines()))
            # Metadata bounds cannot be silently discarded while the value
            # string is displayed as an exact scalar. Retain only the source.
            if _NEGATED.search(applicable_metadata) or _METADATA_BOUND.search(applicable_metadata):
                continue
            parsed = _parse_value(match)
            if parsed is None:
                continue
            value, low, high, comparator = parsed
            # A negative sign or an unparsed decimal comma immediately before
            # a candidate must not become a different, positive dose.
            unit = _unit(match["unit"])
            combined_context = "\n".join(part for part in (clause, metadata_context, label_context) if part)
            species, route, duration, study_type, warnings = _context(combined_context)
            if numeric_role == "pharmacology":
                warnings = (*warnings, "pharmacology_value_not_toxicity")
            elif numeric_role == "unresolved":
                warnings = (*warnings, "numeric_endpoint_role_requires_review")
            multi_metric_context = len(list(_METRIC.finditer(clause))) > 1
            if multi_metric_context:
                # One clause can juxtapose unrelated animal and cell studies.
                # Retain each explicitly bound number without transferring any
                # study conditions across metric labels.
                species = route = duration = UNKNOWN
                study_type = "unknown"
                warnings = (*warnings, "multi_metric_context_not_attributed")
            if context_discarded:
                warnings = (*warnings, "sibling_metric_context_not_attributed")
            evidence = "predicted" if _PREDICTED.search(local_evidence + "\n" + applicable_metadata) else "reported"
            if evidence == "predicted":
                study_type = "unknown" if multi_metric_context else "in_silico"
                warnings = (*warnings, "predicted_value_not_measured")
            form_note = _source_form_note(match)
            if form_note:
                warnings = (*warnings, "source_substance_form_requires_review")
            keys = finding.get("endpoint_keys", ())
            keys = tuple(str(key) for key in keys) if isinstance(keys, (tuple, list)) else ()
            if metric in {"LD50", "LC50"}:
                # A lethal dose/concentration is a whole-organism endpoint.
                # Other organ words in the same passage are discovery tags.
                keys = ("general_toxicity",)
            finding_id = finding.get("finding_id", "")
            identity = {
                "metric": metric, "metric_label": metric_label, "low": low, "high": high,
                "comparator": comparator, "unit": unit, "species": species, "route": route,
                "duration": duration, "evidence_kind": evidence, "heading": heading,
                "source_url": finding.get("source_url", ""), "pubchem_url": finding.get("pubchem_url", ""),
                "source_name": finding.get("source_name", ""), "excerpt": re.sub(r"\s+", " ", text).strip(),
                "source_context": re.sub(r"\s+", " ", source_context).strip(),
                "numeric_role": numeric_role,
            }
            digest = sha256(json.dumps(identity, ensure_ascii=False, sort_keys=True, allow_nan=False).encode()).hexdigest()[:24]
            item = ToxicityMeasurement(
                measurement_id=f"TOX-{digest}", metric=metric, metric_label=metric_label,
                value=value, value_low=low, value_high=high, value_text=match["number"], comparator=comparator,
                unit=unit, unit_text=match["unit"], species=species, route=route, duration=duration,
                evidence_kind=evidence, study_type=study_type, endpoint_keys=keys,
                source_finding_ids=(str(finding_id),) if finding_id else (),
                source_name=str(finding.get("source_name", "")), source_url=str(finding.get("source_url", "")),
                pubchem_url=str(finding.get("pubchem_url", "")), source_excerpt=text, source_context=source_context,
                heading=heading, context_complete=all(value != UNKNOWN for value in (species, route, duration)),
                test_substance=form_note, substance_scope="source_form" if form_note else "unspecified",
                warnings=warnings, numeric_role=numeric_role,
            )
            if digest in collected:
                old = collected[digest]
                collected[digest] = replace(old, source_finding_ids=tuple(dict.fromkeys((*old.source_finding_ids, *item.source_finding_ids))))
            else:
                collected[digest] = item
    return list(collected.values())


def measurement_display_value(record: ToxicityMeasurement | Mapping[str, Any]) -> str:
    value = record.to_dict() if hasattr(record, "to_dict") else record
    comparator = value.get("comparator", "=")
    prefix = "" if comparator in {"=", "range"} else "≈" if comparator == "approx" else comparator
    return f"{prefix}{value.get('value_text', '')} {value.get('unit', '')}".strip()


def measurement_groups(records: Iterable[ToxicityMeasurement | Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Group for display only. Records are never pooled or converted to a NOAEL."""
    groups: dict[str, dict[str, Any]] = {}
    for record in records:
        item = record.to_dict() if hasattr(record, "to_dict") else dict(record)
        context = {key: item.get(key) for key in ("metric", "metric_label", "unit", "species", "route", "duration", "study_type", "evidence_kind")}
        context["endpoint_keys"] = sorted(item.get("endpoint_keys", []))
        key = sha256(json.dumps(context, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]
        group = groups.setdefault(key, {"group_id": f"TOX-GROUP-{key}", **context, "records": []})
        group["records"].append(item)
    return list(groups.values())


def metric_summary(records: Iterable[ToxicityMeasurement | Mapping[str, Any]], metric: str) -> dict[str, Any]:
    """Expose all available studies rather than selecting a universal level."""
    if metric not in METRICS:
        raise ValueError("Unknown toxicity metric.")
    items = [record.to_dict() if hasattr(record, "to_dict") else dict(record) for record in records]
    items = [item for item in items if item.get("metric") == metric]
    reported = sum(item.get("evidence_kind") == "reported" for item in items)
    predicted = sum(item.get("evidence_kind") == "predicted" for item in items)
    groups = measurement_groups(items)
    status = "no_data" if not items else "predicted_only" if not reported else "mixed_evidence" if predicted else "multiple_contexts" if len(groups) > 1 else "multiple_results" if len(items) > 1 else "source_reported"
    return {"metric": metric, "status": status, "record_count": len(items), "reported_count": reported,
            "predicted_count": predicted, "records": items,
            "display_value": measurement_display_value(items[0]) if len(items) == 1 else ""}
