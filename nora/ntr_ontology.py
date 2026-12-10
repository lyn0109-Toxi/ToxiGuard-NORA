"""Local NTR ontology adapter and structural validation.

The graph records the entered cards and supplied evidence. It never manufactures
measurements, source documents, reviewer identities, or regulatory acceptance.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING, Any, Iterable

from rdflib import Graph, Literal, Namespace, RDF, RDFS, URIRef, XSD

from . import __ontology_version__, __rule_set_version__
from .models import AssessmentInput, AssessmentResult
from .role_policy import nam_run_is_valid
from .endpoint_profiles import DOMAIN_POLICY_VERSION, profile_for_endpoint

if TYPE_CHECKING:
    from .evidence import DocumentRecord, EvidenceAssertion

NTR = Namespace("https://toxiguard.ai/ontology/ntr#")
CORE = Namespace("https://toxiguard.ai/ontology/earlytox/core#")
DECISION = Namespace("https://toxiguard.ai/ontology/earlytox/decision#")
PRODUCT = Namespace("https://toxiguard.ai/ontology/earlytox/product#")
AI = Namespace("https://toxiguard.ai/ontology/earlytox/ai#")
EVIDENCE = Namespace("https://toxiguard.ai/ontology/earlytox/evidence#")
ASSESSMENT = Namespace("https://toxiguard.ai/ontology/earlytox/assessment#")
SKOS = Namespace("http://www.w3.org/2004/02/skos/core#")
SH = Namespace("http://www.w3.org/ns/shacl#")
ONTOLOGY_VERSION = __ontology_version__
ONTOLOGY_DIR = Path(__file__).resolve().parents[1] / "ontology" / "ntr"


def _digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()


def _text(graph: Graph, subject: URIRef, predicate: URIRef, value: Any, datatype: URIRef | None = None) -> None:
    """Missing metadata stays missing so that SHACL can report the actual gap."""
    if value is not None and str(value).strip():
        graph.add((subject, predicate, Literal(str(value).strip(), datatype=datatype, normalize=False)))


def _endpoint(graph: Graph, label: str) -> URIRef | None:
    if not label or not label.strip():
        return None
    profile = profile_for_endpoint(label)
    node = URIRef(f"{NTR}endpoint/{profile.key if profile else _digest(label.strip())[:24]}")
    graph.add((node, RDF.type, SKOS.Concept))
    graph.add((node, SKOS.prefLabel, Literal(profile.endpoint if profile else label.strip(), lang="ko")))
    if profile:
        graph.add((node, SKOS.prefLabel, Literal(profile.en, lang="en")))
        graph.add((node, SKOS.notation, Literal(profile.key)))
    return node


def _state(value: str) -> URIRef:
    # This is the entered result category, not an inference of toxicity absence.
    return {
        "양성": NTR.Detected,
        "양성 / 높은 위험 예측": NTR.Detected,
        "양성 / 위험 신호": NTR.Detected,
        "음성": NTR.NotDetected,
        "음성 / 낮은 위험 예측": NTR.NotDetected,
        "미측정": NTR.NotMeasured,
        "측정 안 됨": NTR.NotMeasured,
        "미보고": NTR.NotReported,
        "정량한계 미만": NTR.BelowQuantification,
        "정량 노출자료": NTR.QuantitativeExposureReported,
        "정량 노출예측": NTR.QuantitativeExposurePredicted,
        "": NTR.NotReported,
    }.get((value or "").strip(), NTR.Inconclusive)


def _score_state(value: Any) -> URIRef:
    if value in {"해당 없음", "not_applicable"}:
        return NTR.NotApplicable
    if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
        return NTR.Adequate if value >= 3 else NTR.Limited if value >= 2 else NTR.Inadequate
    return NTR.Unknown


def build_review_graph(
    inp: AssessmentInput,
    result: AssessmentResult | None = None,
    assertions: Iterable[EvidenceAssertion] = (),
    documents: Iterable[DocumentRecord] = (),
    project_id: str = "",
    project_name: str = "",
) -> Graph:
    assertions = list(assertions or ())
    documents = list(documents or ())
    assertions.sort(key=lambda item: (item.assertion_id, item.field_path, item.proposed_value, item.review_status))
    documents.sort(key=lambda item: (item.document_id, item.sha256, item.name))
    audit = result.audit if result else {}
    snapshot = str(audit.get("snapshot_hash") or _digest({
        "input": inp.to_dict(),
        "assertions": sorted((
            {key: getattr(item, key, "") for key in (
                "assertion_id", "field_path", "proposed_value", "source_document_id",
                "source_location", "review_status", "reviewed_by", "reviewed_at_utc",
            )} for item in assertions
        ), key=lambda item: (item["assertion_id"], item["field_path"])),
        "documents": sorted((
            {"id": item.document_id, "sha256": item.sha256} for item in documents
        ), key=lambda item: (item["id"], item["sha256"])),
    }))
    base = Namespace(f"urn:toxiguard:ntr:{_digest([project_id, snapshot])[:24]}:")
    graph = Graph()
    for prefix, namespace in [("ntr", NTR), ("core", CORE), ("decision", DECISION),
                              ("product", PRODUCT), ("ai", AI), ("evidence", EVIDENCE),
                              ("assessment", ASSESSMENT), ("skos", SKOS)]:
        graph.bind(prefix, namespace)
    case, program, product, question, context = (base[name] for name in ("case", "program", "product", "question", "context"))
    metadata, cou, article = inp.review_metadata, inp.context_of_use, inp.product
    for node, cls in [(case, NTR.ReviewCase), (program, CORE.DevelopmentProgram),
                      (product, NTR.ProductVersion), (question, DECISION.QuestionOfInterest),
                      (context, DECISION.ContextOfUse)]:
        graph.add((node, RDF.type, cls))
    for predicate, node in [(NTR.program, program), (NTR.evaluatesProduct, product),
                            (NTR.hasQuestion, question), (NTR.hasContext, context)]:
        graph.add((case, predicate, node))
    _text(graph, case, NTR.policyVersion, audit.get("rule_set_version", __rule_set_version__))
    _text(graph, case, NTR.dataSnapshot, snapshot)
    profile = profile_for_endpoint(cou.target_endpoint)
    if profile:
        graph.add((case, NTR.endpointProfile, _endpoint(graph, profile.endpoint)))
        _text(graph, case, NTR.domainPolicyVersion, DOMAIN_POLICY_VERSION)
        for criterion in profile.criteria:
            node = URIRef(f"{NTR}criterion/{criterion.key}")
            graph.add((node, RDF.type, SKOS.Concept))
            graph.add((node, SKOS.prefLabel, Literal(criterion.label_ko, lang="ko")))
            graph.add((node, SKOS.prefLabel, Literal(criterion.label_en, lang="en")))
            graph.add((node, NTR.requiredRole, NTR[f"R{criterion.required_role}"]))
            if criterion.key in metadata.endpoint_criteria:
                graph.add((context, NTR.declaredCriterion, node))
            # Declared form controls stay distinct from source-verified gates.
            if criterion.key in audit.get("verified_endpoint_criteria", []):
                graph.add((case, NTR.sourceVerifiedCriterion, node))
    _text(graph, program, NTR.identifier, project_id)
    _text(graph, program, RDFS.label, project_name)
    if metadata.sponsor_name.strip():
        graph.add((base.sponsor, RDF.type, NTR.Organization))
        graph.add((program, NTR.sponsor, base.sponsor))
        _text(graph, base.sponsor, RDFS.label, metadata.sponsor_name)
    _text(graph, product, NTR.identifier, article.product_name)
    _text(graph, product, NTR.version, metadata.product_version)
    for name, value in [("active", article.active_substance), ("carrier", article.carrier_formulation)]:
        if value.strip():
            component = base[f"component-{name}"]
            graph.add((component, RDF.type, NTR.ProductComponent))
            graph.add((product, NTR.hasComponent, component))
            _text(graph, component, RDFS.label, value)
    modalities = {
        "저분자 NME": [PRODUCT.ChemicalDrug], "올리고뉴클레오타이드": [PRODUCT.OligonucleotideTherapeutic],
        "siRNA 치료제": [PRODUCT.siRNAProduct], "나노의약품": [PRODUCT.Nanomedicine],
        "siRNA + 나노의약품": [PRODUCT.siRNAProduct, PRODUCT.Nanomedicine],
    }
    for cls in modalities.get(article.modality, []):
        graph.add((product, RDF.type, cls))
    _text(graph, question, NTR.statement, cou.question_of_interest)
    endpoint = _endpoint(graph, cou.target_endpoint)
    if endpoint:
        graph.add((question, NTR.endpoint, endpoint))
        graph.add((context, NTR.endpoint, endpoint))
    for predicate, value in [(NTR.targetDecision, cou.objective), (NTR.stage, cou.development_stage),
                             (NTR.scope, cou.question_of_interest), (NTR.population, metadata.population)]:
        _text(graph, context, predicate, value)

    intended = base["intended-exposure"]
    graph.add((context, NTR.intendedExposure, intended))
    graph.add((intended, RDF.type, NTR.ExposureScenario))
    for predicate, value in [(NTR.route, article.route), (NTR.duration, article.treatment_duration),
                             (NTR.schedule, article.frequency)]:
        _text(graph, intended, predicate, value)
    exposure_parts = [f"{label}: {value}" for label, value in (
        ("계획 용량", article.planned_dose), ("사람 Cmax", article.human_cmax), ("사람 AUC", article.human_auc),
    ) if value.strip()]
    _text(graph, intended, NTR.exposureBasis, "; ".join(exposure_parts))

    nam_observation: URIRef | None = None
    ai_observation: URIRef | None = None
    if inp.nam_assay.use_nam:
        nam = inp.nam_assay
        study, method, protocol, batch, model, experimental = (
            base[name] for name in ("nam-study", "nam-method", "nam-protocol", "test-article", "biological-model", "experimental-exposure")
        )
        for node, cls in [(study, NTR.StudyRun), (method, NTR.MethodVersion), (protocol, NTR.ProtocolVersion),
                          (batch, NTR.TestArticle), (model, NTR.BiologicalModel), (experimental, NTR.ExposureScenario)]:
            graph.add((node, RDF.type, cls))
        for predicate, node in [(NTR.method, method), (NTR.protocol, protocol), (NTR.testArticle, batch),
                                (NTR.biologicalModel, model), (NTR.studyExposure, experimental)]:
            graph.add((study, predicate, node))
        graph.add((batch, NTR.instanceOfProduct, product))
        for node, predicate, value in [
            (batch, NTR.batchIdentifier, metadata.test_article_batch),
            (method, NTR.identifier, metadata.nam_method_id), (method, NTR.version, metadata.nam_method_version),
            (method, RDFS.label, nam.nam_type), (protocol, NTR.identifier, metadata.nam_protocol_id),
            (protocol, NTR.version, metadata.nam_protocol_version),
            (model, RDFS.label, nam.system_origin),
            (model, NTR.scope, "; ".join(nam.cell_types)),
            (experimental, NTR.route, getattr(metadata, "nam_exposure_route", "")),
            (experimental, NTR.duration, getattr(metadata, "nam_exposure_duration", "")),
            (experimental, NTR.schedule, getattr(metadata, "nam_exposure_schedule", "")),
        ]:
            _text(graph, node, predicate, value)
        if nam.nominal_exposure.strip():
            _text(graph, experimental, NTR.exposureBasis, f"입력된 명목 노출: {nam.nominal_exposure}; 실제 노출 상태: {nam.measured_exposure}")
        controls = (nam.positive_control, nam.negative_control)
        validity = "fail" if nam.result == "시험 무효" or any(value in {"실패", "무효"} for value in controls) else "pass" if nam_run_is_valid(inp) else "unknown"
        _text(graph, study, NTR.validityStatus, validity)
        _text(graph, study, NTR.qcRationale, f"입력 카드: 양성대조군={nam.positive_control}; 음성대조군={nam.negative_control}; 프로토콜={nam.protocol_completeness}; 실행 결과={nam.result}")
        nam_observation = base["nam-overall-observation"]
        graph.add((study, NTR.hasObservation, nam_observation))
        graph.add((nam_observation, RDF.type, NTR.Observation))
        measured_endpoint = _endpoint(graph, nam.assessed_endpoint)
        if measured_endpoint:
            graph.add((nam_observation, NTR.endpoint, measured_endpoint))
        graph.add((nam_observation, NTR.observationState, _state(nam.result)))
        _text(graph, nam_observation, NTR.statement, f"NAM 카드 총괄 판정: {nam.result}; 입력된 시험 endpoint: {', '.join(nam.endpoints)}. 개별 endpoint의 실측값을 생성하지 않음.")

    if inp.ai_model.use_ai:
        ai = inp.ai_model
        prediction, method = base["ai-prediction"], base["ai-method"]
        graph.add((prediction, RDF.type, AI.PredictionResult))
        graph.add((method, RDF.type, NTR.MethodVersion))
        graph.add((prediction, NTR.predictionMethod, method))
        _text(graph, method, NTR.identifier, ai.model_name)
        _text(graph, method, NTR.version, ai.model_version)
        ai_observation = base["ai-output-observation"]
        graph.add((prediction, NTR.predictionObservation, ai_observation))
        graph.add((ai_observation, RDF.type, NTR.Observation))
        ai_endpoint = _endpoint(graph, ai.endpoint)
        if ai_endpoint:
            graph.add((ai_observation, NTR.endpoint, ai_endpoint))
        graph.add((ai_observation, NTR.observationState, _state(ai.result)))
        _text(graph, ai_observation, NTR.statement, f"AI 모델 출력(실험 측정값이 아님): {ai.result}")
        # A probability or model score is not a measured toxicity quantity.

    documents_by_id: dict[str, list[tuple[Any, URIRef]]] = {}
    for index, document in enumerate(documents):
        node = base[f"document-{_digest([document.document_id, document.sha256, index])[:24]}"]
        documents_by_id.setdefault(document.document_id, []).append((document, node))
        graph.add((node, RDF.type, EVIDENCE.EvidenceItem))
        _text(graph, node, NTR.identifier, document.document_id)
        _text(graph, node, RDFS.label, document.name)
        _text(graph, node, NTR.checksum, document.sha256)
    selected_links: list[URIRef] = []
    nam_source_linked = False
    for index, item in enumerate(assertions):
        token = _digest([item.assertion_id, index])[:24]
        claim = base[f"assertion-{token}"]
        graph.add((claim, RDF.type, EVIDENCE.EvidenceAssertion))
        _text(graph, claim, NTR.identifier, item.assertion_id)
        _text(graph, claim, NTR.statement, f"{item.field_path} = {item.proposed_value}")
        _text(graph, claim, EVIDENCE.hasReviewStatus, item.review_status)
        _text(graph, claim, EVIDENCE.hasSourceExcerpt, item.source_excerpt)
        _text(graph, claim, EVIDENCE.hasSourceLocation, item.source_location)
        _text(graph, claim, EVIDENCE.hasSourceDocumentId, item.source_document_id)
        accepted = item.review_status in {"승인", "수정"}
        if accepted and (item.source_document_id or item.source_location):
            locator = base[f"source-{token}"]
            graph.add((claim, NTR.sourceLocator, locator))
            graph.add((locator, RDF.type, NTR.SourceLocator))
            _text(graph, locator, NTR.locatorText, item.source_location)
            if item.source_document_id:
                matches = documents_by_id.get(item.source_document_id, [])
                document_node = matches[0][1] if len(matches) == 1 else base[f"unresolved-document-{token}"]
                graph.add((locator, NTR.sourceDocument, document_node))
        reviewer, reviewed_at = getattr(item, "reviewed_by", ""), getattr(item, "reviewed_at_utc", "")
        if accepted or (reviewer and reviewed_at):
            review = base[f"review-{token}"]
            graph.add((claim, NTR.hasReview, review))
            graph.add((review, RDF.type, NTR.AssertionReview))
            graph.add((review, NTR.reviewedAssertion, claim))
            graph.add((review, NTR.reviewStatus, {"승인": NTR.Approved, "수정": NTR.Corrected, "거절": NTR.Rejected}.get(item.review_status, NTR.Draft)))
            _text(graph, review, NTR.reviewedBy, reviewer)
            _text(graph, review, NTR.reviewedAt, reviewed_at, XSD.dateTime)
        if not accepted:
            continue
        link = base[f"link-{token}"]
        selected_links.append(link)
        graph.add((case, NTR.hasEvidenceLink, link))
        graph.add((link, RDF.type, NTR.EvidenceLink))
        graph.add((link, NTR.assertion, claim))
        graph.add((link, NTR.usesReview, base[f"review-{token}"]))
        graph.add((link, NTR.polarity, NTR.Contextualizes))
        graph.add((claim, NTR.assertedInContext, context))
        # Source observations exist only for the exact result field/value.
        if nam_observation and item.field_path == "nam_assay.result" and item.proposed_value == inp.nam_assay.result:
            graph.add((claim, NTR.derivedFromObservation, nam_observation))
            nam_source_linked = True
        if ai_observation and item.field_path == "ai_model.result" and item.proposed_value == inp.ai_model.result:
            graph.add((claim, NTR.derivedFromObservation, ai_observation))

    if nam_source_linked:
        comparison = base["exposure-comparison"]
        graph.add((case, NTR.exposureComparison, comparison))
        graph.add((comparison, RDF.type, NTR.ExposureComparison))
        graph.add((comparison, NTR.clinicalExposure, intended))
        graph.add((comparison, NTR.experimentalExposure, base["experimental-exposure"]))
        graph.add((comparison, NTR.comparisonState, NTR.NotComparable if inp.nam_assay.qivive_pbpk == "없음" else NTR.Unknown))
        _text(graph, comparison, NTR.rationale, f"입력 카드의 QIVIVE/PBPK 상태: {inp.nam_assay.qivive_pbpk}. 정량 노출의 동등성이나 안전역을 자동 산출하지 않는다.")

    if result:
        conclusion = base.conclusion
        graph.add((case, NTR.hasConclusion, conclusion))
        graph.add((conclusion, RDF.type, NTR.Conclusion))
        role = result.evidence_role_code if re.fullmatch(r"R[0-5]", result.evidence_role_code) else "R0"
        graph.add((conclusion, NTR.evidenceRole, NTR[role]))
        state_key = re.sub(r"(?<!^)(?=[A-Z])", "_", getattr(result, "conclusion_state", "") or "").lower().replace(" ", "_")
        state = {
            "supported": NTR.Supported, "supported_with_conditions": NTR.SupportedWithConditions,
            "conflicting": NTR.Conflicting, "insufficient_evidence": NTR.InsufficientEvidence,
            "not_applicable": NTR.NotApplicable, "not_reviewed": NTR.NotReviewed,
        }.get(state_key, NTR.NotReviewed)
        graph.add((conclusion, NTR.conclusionState, state))
        _text(graph, conclusion, NTR.rationale, result.evidence_role_description)
        graph.add((conclusion, NTR.candidateRole, NTR[f"R{result.candidate_role}"]))
        graph.add((conclusion, NTR.policyTrace, Literal(json.dumps(result.rule_trace, ensure_ascii=False, sort_keys=True), datatype=RDF.JSON)))
        expert_valid = (
            audit.get("expert_review_valid") is True
            and bool(audit.get("snapshot_hash"))
            and metadata.expert_review_snapshot == audit.get("snapshot_hash")
            and all(str(value).strip() for value in (
                metadata.expert_reviewer, metadata.expert_reviewed_at, metadata.expert_review_scope,
            ))
        )
        if expert_valid:
            _text(graph, conclusion, NTR.reviewedBy, metadata.expert_reviewer)
            _text(graph, conclusion, NTR.reviewedAt, metadata.expert_reviewed_at, XSD.dateTime)
            _text(graph, conclusion, NTR.scope, metadata.expert_review_scope)
        score_axes = [
            (NTR.MethodCredibility, "방법 신뢰성"), (NTR.Applicability, "후보 적용성"),
            (NTR.HumanRelevance, "사람 생물학적 관련성"), (NTR.ExposureTranslation, "노출 관련성"),
            (NTR.Concordance, "근거 일치성"),
        ]
        axis_states = [(axis, _score_state(result.scores.get(key)), f"{key}: {result.scores.get(key, '미기록')}") for axis, key in score_axes]
        nam_validity = str(next(iter(graph.objects(base["nam-study"], NTR.validityStatus)), ""))
        axis_states.append((NTR.RunValidity, {"pass": NTR.Adequate, "fail": NTR.Inadequate}.get(nam_validity, NTR.Unknown) if inp.nam_assay.use_nam else NTR.NotApplicable, f"NAM 카드 QC 상태: {nam_validity or '해당 없음'}"))
        traceable = audit.get("provenance_verified") is True
        axis_states.append((NTR.Traceability, NTR.Adequate if traceable else NTR.Unknown, "원문 식별·위치·검토 메타데이터의 구조적 추적성 진단"))
        if selected_links:
            for index, (axis, state, rationale) in enumerate(axis_states):
                assessment = base[f"dimension-{index}"]
                graph.add((case, NTR.hasDimensionAssessment, assessment))
                graph.add((assessment, RDF.type, NTR.DimensionAssessment))
                graph.add((assessment, NTR.dimension, axis))
                graph.add((assessment, NTR.assessmentState, state))
                for link in selected_links:
                    graph.add((assessment, NTR.assessesLink, link))
                _text(graph, assessment, NTR.rationale, f"패키지 수준 계산 진단값: {rationale}. 개별 시험의 과학적 인증이나 규제 수용 판정이 아니다.")
        for index, gap in enumerate(result.data_gaps):
            gap_node = base[f"gap-{index}-{_digest(gap.code)[:12]}"]
            graph.add((case, NTR.hasDataGap, gap_node))
            graph.add((gap_node, RDF.type, ASSESSMENT.DataGap))
            graph.add((gap_node, NTR.gapAbout, context))
            _text(graph, gap_node, NTR.identifier, gap.code)
            _text(graph, gap_node, NTR.statement, f"{gap.title}: {gap.description}")
    return graph


@lru_cache(maxsize=1)
def _validation_graphs() -> tuple[Graph, Graph]:
    schema, shapes = Graph(), Graph()
    for name in ("reference_core.ttl", "tg_ntr_extension.ttl", "vocab.ttl"):
        schema.parse(ONTOLOGY_DIR / name, format="turtle")
    shapes.parse(ONTOLOGY_DIR / "shapes.ttl", format="turtle")
    return schema, shapes


def validate_review_graph(graph: Graph) -> dict[str, Any]:
    """Return JSON-safe SHACL results, without fetching remote imports."""
    try:
        from pyshacl import validate

        schema, shapes = _validation_graphs()
        conforms, report_graph, report_text = validate(
            graph, shacl_graph=shapes, ont_graph=schema, inference="none",
            advanced=True, do_owl_imports=False, inplace=False,
        )
        if not isinstance(report_graph, Graph):
            raise RuntimeError(str(report_text))
        issues = []
        for node in report_graph.subjects(RDF.type, SH.ValidationResult):
            messages = list(report_graph.objects(node, SH.resultMessage))
            if not messages:
                component = report_graph.value(node, SH.sourceConstraintComponent)
                messages = [Literal(f"필수 구조 조건 불충족: {str(component).rsplit('#', 1)[-1]}")]
            issues.append({
                "focus_node": str(report_graph.value(node, SH.focusNode) or ""),
                "path": str(report_graph.value(node, SH.resultPath) or ""),
                "message": " / ".join(str(message) for message in messages),
                "severity": str(report_graph.value(node, SH.resultSeverity) or SH.Violation).rsplit("#", 1)[-1],
            })
        report_turtle = report_graph.serialize(format="turtle")
        return {
            "conforms": bool(conforms),
            "issues": sorted(issues, key=lambda item: (item["focus_node"], item["path"], item["message"])),
            "report_turtle": report_turtle.decode() if isinstance(report_turtle, bytes) else report_turtle,
            "ontology_version": ONTOLOGY_VERSION,
        }
    except Exception as exc:
        # Missing dependency, damaged schema or validation failure must not look
        # like a valid scientific graph. The caller can fail closed to R0.
        return {
            "conforms": False,
            "issues": [{"focus_node": "", "path": "", "message": f"온톨로지 구조 검증 실행 실패: {exc}", "severity": "Violation"}],
            "report_turtle": "",
            "ontology_version": ONTOLOGY_VERSION,
        }
