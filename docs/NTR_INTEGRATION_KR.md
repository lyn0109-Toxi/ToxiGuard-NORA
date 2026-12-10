# NTR 온톨로지 연동과 역할 계산

앱의 평가 실행은 `nora.assessment_service.assess_project`를 사용한다. 현재 제품·질문·원문·주장 검토를 RDF로 연결하고 로컬 SHACL로 검증한 뒤, `ntr-hard-gates-1.0.0` 내부 정책으로 R0–R5를 계산한다. 출력은 자료가 허용하는 상한, 최종 역할, 독성 방향, 결론 상태, 데이터 갭, 규칙 추적과 snapshot hash를 함께 보존한다.

## 적용 범위

Question of Interest는 선택한 전임상 영역에서 AI/NAM 근거를 선별·보조 판단·특정 동물시험 범위 축소·좁은 대체 후보 논의에 어디까지 사용할 수 있는가이다. COU에는 제품·제형 버전, 시험 배치, 대상 집단, endpoint, 예정 노출, 결정 목적과 대체 범위를 기록한다. 0.11부터 12개 영역에 독립 프로파일을 적용한다. [항목별 조건과 공식 근거](ENDPOINT_POLICY_KR.md)를 참고한다. 간독성 점수나 간세포·CYP 조건을 다른 영역에 일괄 복사하지 않는다.

영향받는 규칙은 ET-R001·R002·R003·R005·R006·R007·R008·R009·R010·R011·R012·R014·R015와 기존 AI Credibility 규칙이다. 수치 임계값과 독립 집단 최소 2개는 내부 정책이다. FDA의 법적 등급이나 수용 기준으로 표시하지 않는다.

FDA의 2026년 3월 NAMs 초안은 COU, 사람 생물학 관련성, 기술적 특성, 목적 적합성을 주요 검증 축으로 제시한다. 이 구현은 이를 앱의 근거 검토에 적용한 설계이며, SHACL 통과가 과학적 타당성이나 기관 수용을 입증하지는 않는다. [FDA 가이던스 페이지](https://www.fda.gov/regulatory-information/search-fda-guidance-documents/general-considerations-use-new-approach-methodologies-drug-development), [초안 원문](https://www.fda.gov/media/191589/download).

## 실행 경계

1. JSON import에서 문자열·boolean·숫자·목록·사전 형식을 검사한다. 숫자는 strict 엔진 입구에서 유한성·범위를 다시 검사한다.
2. 승인·수정 주장만 선택한다. 실제 프로젝트 문서 ID·hash·원문 위치·발췌와 검토자·일시가 연결되어야 한다. 상충하는 승인 scalar 값은 검토가 필요하다.
3. 선택 근거와 제품·COU·시험·관찰을 `ontology/ntr` 모델로 연결하고 SHACL을 실행한다. 원격 imports는 실행하지 않는다.
4. 각 역할의 필수 게이트를 모두 만족한 상한을 계산한다. 높은 점수로 다른 게이트 실패를 상쇄하지 않는다.
5. R4/R5는 주요 판정 입력의 원문 지원, 유효한 독립 과학근거 집단, 동일 snapshot에 대한 전문가 범위 검토까지 요구한다.
6. 판정과 함께 결론·갭·규칙 trace를 RDF로 내보내고 최종 구조를 다시 검증한다.

구조 오류, 채택 근거 부재 또는 원문·검토 연결 미확인은 R0이다. 명목 농도만 있는 음성 NAM, 단회·반복 노출 불일치 또는 유효한 상충 근거에는 해당 역할 상한을 적용한다. 자료가 부족하면 사용자에게 보완할 필드와 규칙 이유를 반환한다.

무효 NAM은 유효 근거의 점수·방향·일치성 집계에서 제외하고 실행 실패 기록을 남긴다. R5의 AI 검증 조건은 AI를 사용하는 경우에만 적용한다. NAM-only R5에는 NAM 외부검증·위음성 특성, 방법·프로토콜 버전, 명시된 특정 대체 범위가 필요하다.

## 원자료 집단과 검토 기록

`ReviewMetadata.independence_groups`는 문서 ID를 원자료 집단 ID에 연결한다. 같은 원자료 집단 또는 같은 문서 hash는 합친다. 실제 AI/NAM 결과나 활성 보조 과학근거를 지지하는 주장만 집단 계산에 기여한다. 제품명 같은 식별정보 전용 문서는 집단 수를 늘리지 않는다. 집단 이름의 과학적 독립성 자체는 검토자가 확인해야 한다.

전문가 검토는 제품·COU·입력·문서·주장·온톨로지·정책 버전으로 계산한 SHA-256 snapshot에 연결한다. 해당 내용이 바뀌면 기존 검토는 승격에 재사용되지 않는다. 전문가 검토는 자료 상한을 올리지 않는다. 이 기록은 계정 인증·전자서명이나 전문가 자격 검증을 구현한 것은 아니다.

주장 값을 수정하면 이전 값·상태·검토기록을 `review_history`에 보존한다. 재평가나 입력 변경 전의 최종 결과는 프로젝트의 `assessment_history`로 옮긴다. 원래 자동 결론을 삭제하는 수동 override 경로는 제공하지 않는다.

## 앱에서 사용하는 순서

1. 평가 입력에서 질문과 제품·노출을 저장한다.
2. 제품·시험 식별 패널에서 업체, 제형 버전, 시험 배치, 방법·프로토콜 버전, 실제 NAM 노출 조건을 기록한다.
3. 문서를 업로드하고 고객 근거와 외부 참고자료를 구분한다.
4. 추출 주장 또는 원문에서 직접 추가한 주장을 사람이 검토한다. 승인·수정 시 검토자 이름을 기록한다.
5. 문서의 원자료 집단을 지정한다. R4/R5에 필요한 입력이 수동 값만으로 남아 있으면 원문 지원이 부족한 필드가 표시된다.
6. 결과에서 평가를 실행하고 구조 오류·데이터 갭·규칙 이유를 확인한다. 고영향 사용 범위를 검토한 사람은 현재 자료에 대한 검토를 기록한 뒤 다시 실행한다.

화면의 R0–R5, JSON 결과, Markdown 보고서, JSON-LD·Turtle의 결론과 policy trace는 같은 계산 결과를 사용한다. JSON-LD는 부속 노드를 `@included`로 내보내 단일 RDF graph로 읽을 때 근거가 빠지는 문제를 방지한다.

## 호환성과 회귀 사례

프로젝트 schema는 `nora-project-1.0`이며, 기존 파일에서 새 검토 메타데이터가 없으면 빈 값으로 읽는다. 과거의 승인 boolean을 실제 원문 검증으로 승격하지 않는다. 기존 `evaluate(input)` 호출은 원문 없이 수동 확인값을 사용하는 호환 진단 API로 보존하고 audit에 legacy 모드를 표시한다. 실제 Streamlit의 평가 실행은 이 경로를 사용하지 않는다.

## 영역별 작업공간과 결과

`endpoint_workspaces`는 영역마다 입력·주장 검토·평가 결과·이력을 보존한다. 원문 문서는 프로젝트에서 공유한다. 새 영역에는 제품 정보만 복사하며 NAM 결과·세포·readout·전문가 승인은 복사하지 않는다. `NAMAssayCard.assessed_endpoint`와 COU가 다르면 R0이고, 해당 영역의 세포·측정 항목이 없으면 높은 역할로 진행하지 않는다.

새 영역의 R3/R4/R5 조건은 `review_metadata.endpoint_criteria`에 기록한다. 수동 선택과 별개로, 동일 조건 key를 실제 승인 원문의 list 주장에 연결해야 strict 경로에서 통과한다. RDF의 `declaredCriterion`과 `sourceVerifiedCriterion`도 구분된다. 보고서의 rule trace에 조건별 PASS/UNKNOWN과 역할 상한이 남는다.

그림 카드의 저장 역할은 입력·문서·주장·정책 snapshot이 일치할 때만 재계산해 표시한다. JSON에서 결과 숫자만 바꿔도 역할이 올라가지 않는다. 원문 분류·문서 내용·COU·기준이 바뀌면 기존 결과와 전문가 검토가 다시 필요하다. 항목별 프로파일은 소프트웨어 정책이며 실제 예측 성능·규제 수용·과학 전문가 승인을 입증하지 않는다.

기존 `gp_l_ct`, `concordant`, `conflict`는 기존 진단 회귀 사례로 유지한다. 신규 `build_demo_project`는 문서·검토자·결과가 모두 가상인 원문 연결 R4 사례다. 그 수치는 독성시험·성능 검증의 실제 근거가 아니다. 무효 QC, NAM-only R5, 같은 원자료 중복, 식별정보 전용 문서, 오래된 전문가 snapshot, 원문 지원 누락, 잘못된 JSON 형식, 내보낸 RDF의 재검증을 별도 테스트한다.

## 검증과 운영 반영

지원 Python에서 실행한다.

```bash
python -m pip install -r requirements-dev.txt
python scripts/generate_samples.py
python scripts/validate.py
python scripts/verify_evidence_review_ui.py
streamlit run streamlit_app.py
```

이 변경은 역할 상한·실행 유효성·SHACL 차단 조건에 영향을 주므로 [GOVERNANCE.md](../GOVERNANCE.md)의 과학 검토 대상이다. 최종 과학 검토자와 결정 책임자가 현재 정책의 범위·잔여 불확실성을 검토한 뒤 운영 반영한다. 실제 업체 데이터에서의 예측 타당성, 원자료 집단 독립성, endpoint별 위음성 허용 범위는 이 소프트웨어 회귀 테스트로 검증되지 않는다.
