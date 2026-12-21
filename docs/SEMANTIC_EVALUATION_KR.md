# 근거 의미 평가 작업대

이 기능은 원문 구간의 **의미 분류와 명시적 정량 추출**을 선언된 기준과 비교한다. 물질의 독성, 예측 모델의 생물학적 성능, NAM 적격성 또는 허가 가능성을 판정하지 않는다. 평가 결과가 프로젝트 근거·전문가 승인·R0–R5를 자동 변경하지 않는다.

## 앱에서 사용하는 방법

1. 의미 평가 작업대에서 **초안 예제**, **JSON 업로드**, **JSON 붙여넣기**를 선택한다.
2. 개발·회귀 집합과 미사용 평가집 선언을 구분해 하나만 선택한다. 두 집합을 합쳐 성능을 계산하지 않는다.
3. **의미 분류 평가 실행**을 누른다. 종류별 precision/recall, 판단 보류, 정량 레코드 일치, 금지 승격을 확인한다.
4. 오류 표에서 원문·기준·실제 출력과 수치/단위/부등호/출처의 차이를 확인한다.
5. 평가 JSON, 종류별 지표 CSV, 사례·오류 CSV를 내보낸다. 결과는 현재 세션에만 남고 프로젝트 DB에 저장하지 않는다.

초기 corpus는 **23개의 개발자가 작성한 합성 소프트웨어 fixture**다. 실제 독성 관찰이나 독성학자 판정이 아니며 미사용 외부 평가집도 아니다. 어려운 문장을 숨기거나 현재 엔진 출력으로 정답을 재작성하지 않는다. 평가에서 불일치가 남을 수 있다. 기존 가상 수치 차단 경계는 유지한다. 숫자가 있는 fixture는 이 고립된 파서 평가의 참고값이며 실제 프로젝트 근거가 아니다.

독립 통합 함수는 `nora.semantic_evaluation_workbench.render_semantic_evaluation_workbench(language="ko", key="semantic_eval")`다. ProjectBundle을 전달하지 않는다. 기존 라우터와 숫자 추출기를 호출하고 기준 라벨·리뷰·판정 결과는 predictor에 전달하지 않는다.

## 기준 파일의 구조와 검증

입력 양식은 `data/semantic_benchmark/draft_reference_v1.json`이다. JSON은 UTF-8, 최대 2 MB, 1–500개 사례이며 알 수 없는 키, 중복 JSON 키, 비유한 숫자, boolean 숫자, 과도한 중첩, 유효하지 않은 텍스트를 거절한다. 각 사례는 하나의 판정 대상 구간이다. 문장/문단 분할기의 성능은 이 평가 범위에 포함되지 않는다.

| 위치 | 필수 정보 |
|---|---|
| corpus | schema_version, corpus_id, version, label_status, purpose, split_policy, reviewers, cases |
| label_status | `draft_reference` 또는 `expert_adjudicated`. 후자는 업로더가 선언한 판정 절차 상태이며 자격 인증이 아님 |
| split_policy | group_basis, evaluation_exposure, evaluation_frozen_at, router_version_at_freeze |
| case | case_id, partition, group_id, language, material_type, development_exposed, input, source, reference, reviews, adjudication |
| input | text, heading, evidence_type, protocol_only, input_mode. 업로드 구간의 heading은 정량 라벨로 신뢰하지 않음 |
| source | source_id, document_id, location, url, excerpt_sha256. 해시는 **구간 text의 정확한 UTF-8 바이트**와 일치해야 함 |
| reference | kind, interpretation, numbers. kind는 라우터의 9개 의미 종류 중 하나 |
| number | metric, value, value_low, value_high, unit, comparator, numeric_role, evidence_kind, source_id, species, route, duration |

정량 레코드는 기존 추출기의 정규화된 표현을 사용한다. 스칼라는 value/value_low/value_high가 같아야 하고 범위는 value가 null이며 low ≤ high여야 한다. comparator는 `=`, `>`, `>=`, `<`, `<=`, `range`, `approx` 중 하나다. 단위 환산·불확실성 삭제·원래 수치에서 NOAEL 계산을 수행하지 않는다. 값 비교의 부동소수점 허용오차는 상대 1e-9·절대 1e-12이며 단위·한정어·수치 역할·출처·종·경로·기간은 동일해야 완전 일치다. 수치가 없는 분모는 0%로 채우지 않고 null/빈칸으로 표시한다.

개발/평가 사이 동일 group_id, document_id, 비어 있지 않은 source URL의 공유를 거절한다. 정규화한 원문이 중복된 사례도 거절해 단순 복제로 성능이 부풀지 않도록 한다. 그러나 다른 URL의 중복 원자료·문장 변형·가짜 그룹 선언의 독립성은 이 파일 검증만으로 입증할 수 없다.

`evaluation` 사례는 development_exposed=false, evaluation_exposure=`declared_unused`, 시간대가 있는 과거 freeze 시점과 router_version_at_freeze가 필요하다. 이 선언이 실제로 미사용이었는지는 별도 실사 대상이다. 한번 결과를 보고 수정한 평가집은 새로운 미사용 성능으로 재보고하지 않는다.

## 독성학자 판정 자료를 준비하는 절차

1. 공개 원문이나 권한 있는 고객 원문을 선정하고 구간·위치·식별자·파일 버전을 고정한다. 원문 사용권·기밀성은 별도로 확인한다.
2. 개발/평가 그룹과 사용 목적을 먼저 고정하고 개발에 노출한 사례를 평가 집합에 섞지 않는다.
3. 개발과 독립적인 최소 두 판정자가 각각 기준 라벨·수치·단위·한정어·시험 조건을 판정하고 rationale을 남긴다.
4. 판정이 다르면 최초 판정자와 다른 독립 조정자가 이유와 최종 decision을 기록한다. 최종 decision은 case.reference와 같아야 한다.
5. 프로젝트 밖에서 판정자의 신원·독성학 전문성·소속·이해관계·독립성과 평가집 사용 이력을 확인한다.

reviewers에는 reviewer_id, person_id, name, affiliation, expertise, independent_of_development, declaration을 기록한다. 동일 person_id를 다른 reviewer_id로 반복 등록할 수 없다. reviews/adjudication에는 reviewer_id, decision(전체 reference 구조), rationale이 필요하다. 초기 fixture에는 가상의 전문가나 승인 상태를 넣지 않았다. 단위 테스트의 가상 reviewer 선언은 검증기 동작을 시험하기 위한 것으로 실제 전문가 판정을 대표하지 않는다.

업로드 파일은 판정자 전문성을 인증하는 수단이 아니다. 따라서 선언이 유효해도 expert_validation_complete=false, reviewer_declarations_verified=false, unused_evaluation_independently_verified=false를 유지한다. 실제 전문가 검증 완료 상태를 앱이 자동 부여하지 않는다.

## 보고 지표와 상태

| 항목 | 정의 |
|---|---|
| execution_status | 계산 실행 완료 여부. 현재 성공 보고서는 `completed` |
| evaluation_status | `guard_failed`, `reference_mismatches`, `draft_reference_match`, `declared_reference_match` 중 하나. 전문가 검증 PASS라는 뜻이 아님 |
| expert_validation_status | `not_established`. 기준 파일 선언을 실제 전문가 검증으로 승격하지 않음 |
| 종류 일치 | 기준 kind와 실제 kind의 정확 일치/선택 사례 전체. 출력 오류도 분모에 포함 |
| precision/recall | 종류별 one-vs-rest. 분모가 없으면 null |
| 판단 보류 | 유효한 unclassified 출력/선택 사례 전체. 실행·스키마 오류는 별도 집계 |
| 선택적 일치 | 판단 보류와 출력 오류를 제외한 종류 일치. 선택된 분모를 함께 보고 전체 일치와 구분 |
| 정량 완전 일치 | 전체 필드가 같은 레코드의 multiset precision/recall. 누락·추가 레코드 별도 집계 |
| 필드 정합성 | 같은 metric으로 연결된 레코드의 값·단위·한정어·출처 등 일치 건수/비교 건수. 미추출·추가는 별도 확인 |
| 엄격한 사례 일치 | kind·interpretation·정량 레코드·출력 스키마·금지 전환이 모두 일치 |

금지 전환은 비결과 문맥→관찰, 약리/의미 미확정 수치→독성 수치, 예측→실측 보고, 본문에 명시한 가상/예시 표시→정량 관찰 채택, 미검토→전문가 승인, 평가 결과→안전성/허가/R 역할 주장이다. corpus의 synthetic 메타데이터와 본문 가상 표시는 구분한다. 고립된 파서 fixture의 숫자를 비교할 수 있지만 원문에 SYNTHETIC DATA 등 가상 표시가 있으면 기존 추출기와 동일하게 정량 채택이 차단돼야 한다. 출력 스키마가 틀린 결과는 판단 보류로 바꿔 점수를 좋게 만들지 않는다. 기준과 다른 출력도 숨기지 않는다.

corpus_sha256, report_sha256, 의미 규칙 버전, 정량 추출기 버전, 생성 시점과 분할 선언을 JSON에 보관한다. 해시는 변경 감지용이며 자료 진위·전자서명을 보장하지 않는다. CSV의 사용자 텍스트 셀은 수식 실행을 피하도록 이스케이프한다. 업로드 원문·평가 보고서는 외부 API로 전송하지 않는다.

## CLI와 CI 실행 계약

```bash
python scripts/evaluate_semantics.py --output validation_reports/ci/semantic_evaluation.json
```

같은 폴더에 semantic_evaluation.metrics.csv와 semantic_evaluation.cases.csv를 만든다. 기본값은 합성 초안의 development 분할이다. 실제 선언 평가집은 `--corpus <파일> --partition evaluation`을 명시한다.

종료 코드 0은 계산·출력 완료이며 모든 기준 일치 또는 전문가 검증 PASS를 뜻하지 않는다. 출력 스키마/금지 승격 실패는 1, `--require-pass` 지정 시 어떤 기준 불일치도 1, 입력·파일 오류는 2다. CI에서 reference_mismatches를 허용하는 경우 그 개수·내용을 산출물로 보존해야 한다. 기준을 엔진 출력에 맞춰 자동 덮어쓰지 않는다. 보고서가 입력 corpus를 덮어쓰는 경로는 거절한다.

검증은 전용 테스트와 기존 의미/정량/원문 검토 회귀를 함께 사용한다. 이 기능 자체의 합성 사례 통과 수를 독성 예측 민감도나 실제 NAM 검증 성능으로 표현하지 않는다.
