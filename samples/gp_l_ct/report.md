# ToxiGuard NTR 한글 자문보고서

## 1. 평가 개요

- **프로젝트:** GP-L-CT NTR
- **후보물질:** GP-L-CT
- **제품 Modality:** siRNA + 나노의약품
- **평가 목적:** 동물시험 범위 축소 가능성 평가
- **독성 질문:** 현재 AI와 사람 기반 NAM 근거가 GP-L-CT의 초기 간독성 위험을 평가하고 후속 동물시험 범위를 줄이는 데 충분한가?
- **대상 Endpoint:** 초기 간독성
- **현재 Evidence Role:** **R1 — 가설 생성**
- **동물사용 관련 권고:** 축소·대체 근거 불충분
- **근거 신뢰도:** 낮음
- **독성 신호 방향:** 음성 신호
- **개별 AI 예측 신뢰성:** 평가 불가
- **개발 우려:** 미정 — 음성결과만으로 낮게 분류할 수 없음
- **잔여 불확실성:** 매우 높음
- **모델 위험:** 중간

> 잠재 독성위험 또는 기전을 제안하는 수준입니다. 안전성 결론이나 동물시험 축소 근거로 사용할 수 없습니다.

## 2. AI 독성 신뢰성 프로파일

- **데이터 신뢰성:** 1.8
- **Endpoint·Ground Truth 적절성:** 1.5
- **예측성능 적절성:** 1.4
- **Calibration 적절성:** 0.0
- **개별 예측 신뢰성:** 0.5
- **Lifecycle·Governance:** 0.4

> 모델 전체 성능과 현재 후보에 대한 개별 예측 신뢰성은 다릅니다. Data leakage, 부적절한 ground truth, out-of-domain 사용과 미보정 score는 높은 평균지표로 상쇄되지 않습니다.

## 3. 통합 평가축

- **방법 신뢰성:** 2.8
- **후보 적용성:** 0.5
- **사람 생물학적 관련성:** 0.6
- **노출 관련성:** 0.2
- **근거 일치성:** 2.4
- **잔여 불확실성:** 매우 높음

## 4. Hard Gate

- **Endpoint·Ground Truth: 미통과** — Endpoint 정의, reference standard, label 품질, missing-label 정책을 확인합니다. (낮으면 Evidence Role R2 이하)
- **데이터 독립성·Leakage: 조건부** — 학습·시험자료 독립성과 전처리·feature leakage를 확인합니다. (Leakage 또는 비독립 검증은 R1 이하)
- **예측성능·불확실성: 미통과** — Sensitivity, specificity, predictive values, threshold, AUPRC 및 confidence interval을 확인합니다. (낮으면 고영향 음성·양성 해석 제한)
- **확률 Calibration: 미통과** — 표시된 퍼센트가 calibrated probability인지 확인합니다. (미통과 시 실제 위험확률 표현 금지)
- **개별 예측 신뢰성: 미통과** — 현재 후보의 입력품질, domain fit, OOD 및 prediction uncertainty를 확인합니다. (낮으면 Reliable Negative/Positive 불인정)
- **AI Lifecycle·Governance: 미통과** — Version, code, data hash, drift monitoring 및 change control을 확인합니다. (낮으면 R4/R5와 반복사용 제한)
- **독성 질문·COU: 통과** — 질문과 제품이 정의되어야 합니다. (미통과 시 R0)
- **방법 식별·버전: 통과** — 정확한 모델/시험법 버전이 필요합니다. (미통과 시 R0 또는 R1)
- **Endpoint 일치: 통과** — 방법 endpoint와 현재 검토 질문이 일치해야 합니다. (미통과 시 R0)
- **후보 적용범위: 미통과** — AI domain status: Out-of-domain (Out-of-domain 음성은 최대 R1)
- **NAM 실행 유효성: 미통과** — 대조군·프로토콜과 실행상태가 유효해야 합니다. (무효 실행은 근거 제외)
- **사람 관련성: 조건부** — 관련 세포·대사·면역기능을 확인합니다. (낮으면 R3 이상 제한)
- **노출 번역: 조건부** — 실제 노출 및 사람노출 연결이 필요합니다. (낮으면 R3 이상 제한)
- **독립 근거: 통과** — 독립 근거 흐름 3개 (R4/R5에 최소 2개 필요)
- **근거 추적성: 통과** — 문서·페이지·표·원자료로 추적되어야 합니다. (미통과 시 최대 R2)
- **전문가 검토: 미통과** — R4/R5에는 독성전문가 승인이 필수입니다. (미검토 시 최대 R3)
- **defined_context: PASS** — 제품·질문·등록된 endpoint와 평가방법이 필요합니다. 역할은 선택한 endpoint와 COU에 한정됩니다. (현재 정책의 역할 상한 R5)
- **usable_primary_method: PASS** — 현재 후보의 해석 가능한 AI 출력 또는 유효한 NAM 실행이 필요합니다. 모델 카드만 있고 출력이 없는 상태는 사용할 수 있는 주 평가방법이 아닙니다. (현재 정책의 역할 상한 R5)
- **ai_output_availability: PASS** — 빈 값·미평가·미등록 AI 출력은 현재 후보의 예측 근거가 아닙니다. 등록된 경계·불확실 출력은 음성으로 바꾸지 않고 기존 조건부 상한으로 평가합니다. (현재 정책의 역할 상한 R5)
- **nam_run_validity: FAIL** — NAM은 완결된 프로토콜, 유효한 양성·음성 대조군과 해석 가능한 실행이 필요합니다. (현재 정책의 역할 상한 R3)
- **ai_identity: PASS** — 사용하는 AI 모델의 정확한 이름과 버전을 고정해야 합니다. (현재 정책의 역할 상한 R5)
- **endpoint_match: PASS** — AI endpoint와 현재 독성질문이 일치해야 합니다. (현재 정책의 역할 상한 R5)
- **nam_endpoint_match: PASS** — NAM이 실제로 평가한 endpoint와 현재 COU가 일치해야 합니다. 장기 이름을 바꾸어 다른 시험의 근거를 이전할 수 없습니다. (현재 정책의 역할 상한 R5)
- **exposure_ai_quantitative_validation: NOT_APPLICABLE** — 현재 AI 카드는 독성 분류모델용이며 PK/TK 정량 예측오차 검증 스키마가 없습니다. 분류 정확도·FNR·calibration으로 정량 노출모델을 검증하지 않습니다. 고역할 노출 평가는 검증된 ADME/NAM과 독립 정량 근거 경로를 사용하십시오. (현재 정책의 역할 상한 R5)
- **endpoint_readout_relevance: PASS** — 간독성에 대응하는 측정 endpoint가 필요합니다. 다른 장기의 readout은 대신할 수 없습니다. (현재 정책의 역할 상한 R5)
- **endpoint_functional_readout: FAIL** — 간독성의 R3 이상에는 해당 기능·손상에 특이적인 readout이 필요합니다. 생존율·일반 스트레스만으로 장기 기능 또는 유전손상 범위를 확인하지 않습니다. (현재 정책의 역할 상한 R2)
- **R2_screening_ceiling: FAIL** — R2는 방법 신뢰성과 후보 적용성이 각각 선별 프로파일 기준을 충족해야 합니다. (현재 정책의 역할 상한 R1)
- **R3_supporting_ceiling: FAIL** — R3는 방법·적용성·사람 관련성·노출·일치성의 각 기준을 모두 충족해야 합니다. (현재 정책의 역할 상한 R2)
- **R4_reduction_ceiling: FAIL** — R4는 모든 고영향 진단 기준과 유효 실행을 충족해야 하며 다른 높은 점수로 실패를 상쇄하지 않습니다. (현재 정책의 역할 상한 R3)
- **R5_replacement_ceiling: FAIL** — R5는 명시적인 대체 목적과 더 높은 각 진단 기준이 필요합니다. AI 검증은 AI를 사용할 때에만 적용합니다. (현재 정책의 역할 상한 R4)
- **ai_applicability: FAIL** — Out-of-domain 음성은 최대 R1이며 불명확·경계 적용범위는 통과로 취급하지 않습니다. (현재 정책의 역할 상한 R1)
- **ai_negative_characterization: FAIL** — 고영향 음성예측에는 endpoint와 threshold에 맞는 false-negative 특성이 필요합니다. (현재 정책의 역할 상한 R2)
- **ai_numeric_integrity: PASS** — 모델 퍼센트는 유한한 0–100 값이어야 하며 입력된 확률은 임상 독성 발생확률을 뜻하지 않습니다. (현재 정책의 역할 상한 R5)
- **ai_no_confirmed_leakage: PASS** — 학습·시험 비독립 또는 누수 확인 시 보고 성능에 의한 승격을 제한합니다. (현재 정책의 역할 상한 R5)
- **ai_leakage_review: UNKNOWN** — 영향이 큰 모델의 누수 미평가는 독립 검증을 대신하지 않습니다. (현재 정책의 역할 상한 R2)
- **ai_ground_truth_performance: FAIL** — 모델 성능과 endpoint·ground-truth 적절성을 각각 확인해야 합니다. (현재 정책의 역할 상한 R2)
- **ai_individual_prediction: FAIL** — 모델 평균 성능과 현재 개별 예측 신뢰성은 별개입니다. (현재 정책의 역할 상한 R1)
- **ai_probability_interpretation: FAIL** — 모델 점수·보정 확률은 FDA 수용 확률이나 개별 환자의 실제 독성 확률이 아닙니다. (현재 정책의 역할 상한 R3)
- **ai_lifecycle: FAIL** — 고영향 재사용에는 모델 버전·변경관리·운영 거버넌스가 필요합니다. (현재 정책의 역할 상한 R3)
- **unresolved_conflict: PASS** — 유효한 AI와 NAM이 상충하면 원인 규명 전 축소·대체를 지원하지 않습니다. (현재 정책의 역할 상한 R5)
- **determinate_result: PASS** — 경계·불확실 결과는 음성 근거가 아니며 확정적인 축소·대체 근거로 승격하지 않습니다. (현재 정책의 역할 상한 R5)
- **positive_signal_action: PASS** — 양성신호의 높은 신뢰성은 안전성 또는 시험 축소 근거가 아닙니다. (현재 정책의 역할 상한 R5)
- **version_lock: PASS** — 고영향 사용에는 방법·규칙 버전과 snapshot이 고정되어야 합니다. (현재 정책의 역할 상한 R5)
- **legacy_attestation_mode: PASS** — 호환 경로: 수동 확인값만 사용하며 원문·승인·독립성을 검증한 실행이 아닙니다. (현재 정책의 역할 상한 R5)
- **manual_provenance: PASS** — 호환 경로의 수동 추적성 확인이며 실제 원문 검증을 대체하지 않습니다. (현재 정책의 역할 상한 R5)
- **manual_evidence_streams: PASS** — 호환 경로의 흐름 수는 독립성을 입증한 집단 수가 아닙니다. (현재 정책의 역할 상한 R5)
- **manual_assertion_review: FAIL** — 미검토 assertion은 고영향 역할에 사용할 수 없습니다. (현재 정책의 역할 상한 R3)
- **manual_expert_review: FAIL** — 호환 경로의 수동 전문가 확인이며 검토 snapshot의 일치는 검증하지 않습니다. (현재 정책의 역할 상한 R3)

### 온톨로지 검증과 역할 판정 추적

- **SHACL:** FAIL
- **Evidence ceiling:** R1
- **Conclusion state:** InsufficientEvidence
- **Snapshot:** legacy attestation

- **ET-R001 · defined_context · PASS** — 제품·질문·등록된 endpoint와 평가방법이 필요합니다. 역할은 선택한 endpoint와 COU에 한정됩니다. (maximum R5)
- **ET-R006 · usable_primary_method · PASS** — 현재 후보의 해석 가능한 AI 출력 또는 유효한 NAM 실행이 필요합니다. 모델 카드만 있고 출력이 없는 상태는 사용할 수 있는 주 평가방법이 아닙니다. (maximum R5)
- **ET-R006 · ai_output_availability · PASS** — 빈 값·미평가·미등록 AI 출력은 현재 후보의 예측 근거가 아닙니다. 등록된 경계·불확실 출력은 음성으로 바꾸지 않고 기존 조건부 상한으로 평가합니다. (maximum R5)
- **ET-R006 · nam_run_validity · FAIL** — NAM은 완결된 프로토콜, 유효한 양성·음성 대조군과 해석 가능한 실행이 필요합니다. (maximum R3)
- **ET-R001 · ai_identity · PASS** — 사용하는 AI 모델의 정확한 이름과 버전을 고정해야 합니다. (maximum R5)
- **ET-R002 · endpoint_match · PASS** — AI endpoint와 현재 독성질문이 일치해야 합니다. (maximum R5)
- **ET-R002 · nam_endpoint_match · PASS** — NAM이 실제로 평가한 endpoint와 현재 COU가 일치해야 합니다. 장기 이름을 바꾸어 다른 시험의 근거를 이전할 수 없습니다. (maximum R5)
- **ET-R005 · exposure_ai_quantitative_validation · NOT_APPLICABLE** — 현재 AI 카드는 독성 분류모델용이며 PK/TK 정량 예측오차 검증 스키마가 없습니다. 분류 정확도·FNR·calibration으로 정량 노출모델을 검증하지 않습니다. 고역할 노출 평가는 검증된 ADME/NAM과 독립 정량 근거 경로를 사용하십시오. (maximum R5)
- **ET-R002 · endpoint_readout_relevance · PASS** — 간독성에 대응하는 측정 endpoint가 필요합니다. 다른 장기의 readout은 대신할 수 없습니다. (maximum R5)
- **ET-R002 · endpoint_functional_readout · FAIL** — 간독성의 R3 이상에는 해당 기능·손상에 특이적인 readout이 필요합니다. 생존율·일반 스트레스만으로 장기 기능 또는 유전손상 범위를 확인하지 않습니다. (maximum R2)
- **ET-R001 · R2_screening_ceiling · FAIL** — R2는 방법 신뢰성과 후보 적용성이 각각 선별 프로파일 기준을 충족해야 합니다. (maximum R1)
- **ET-R010 · R3_supporting_ceiling · FAIL** — R3는 방법·적용성·사람 관련성·노출·일치성의 각 기준을 모두 충족해야 합니다. (maximum R2)
- **ET-R015 · R4_reduction_ceiling · FAIL** — R4는 모든 고영향 진단 기준과 유효 실행을 충족해야 하며 다른 높은 점수로 실패를 상쇄하지 않습니다. (maximum R3)
- **ET-R015 · R5_replacement_ceiling · FAIL** — R5는 명시적인 대체 목적과 더 높은 각 진단 기준이 필요합니다. AI 검증은 AI를 사용할 때에만 적용합니다. (maximum R4)
- **ET-R003 · ai_applicability · FAIL** — Out-of-domain 음성은 최대 R1이며 불명확·경계 적용범위는 통과로 취급하지 않습니다. (maximum R1)
- **ET-R005 · ai_negative_characterization · FAIL** — 고영향 음성예측에는 endpoint와 threshold에 맞는 false-negative 특성이 필요합니다. (maximum R2)
- **ET-R005 · ai_numeric_integrity · PASS** — 모델 퍼센트는 유한한 0–100 값이어야 하며 입력된 확률은 임상 독성 발생확률을 뜻하지 않습니다. (maximum R5)
- **ET-R003 · ai_no_confirmed_leakage · PASS** — 학습·시험 비독립 또는 누수 확인 시 보고 성능에 의한 승격을 제한합니다. (maximum R5)
- **ET-R003 · ai_leakage_review · UNKNOWN** — 영향이 큰 모델의 누수 미평가는 독립 검증을 대신하지 않습니다. (maximum R2)
- **ET-R005 · ai_ground_truth_performance · FAIL** — 모델 성능과 endpoint·ground-truth 적절성을 각각 확인해야 합니다. (maximum R2)
- **ET-R003 · ai_individual_prediction · FAIL** — 모델 평균 성능과 현재 개별 예측 신뢰성은 별개입니다. (maximum R1)
- **ET-R005 · ai_probability_interpretation · FAIL** — 모델 점수·보정 확률은 FDA 수용 확률이나 개별 환자의 실제 독성 확률이 아닙니다. (maximum R3)
- **ET-R014 · ai_lifecycle · FAIL** — 고영향 재사용에는 모델 버전·변경관리·운영 거버넌스가 필요합니다. (maximum R3)
- **ET-R011 · unresolved_conflict · PASS** — 유효한 AI와 NAM이 상충하면 원인 규명 전 축소·대체를 지원하지 않습니다. (maximum R5)
- **ET-R011 · determinate_result · PASS** — 경계·불확실 결과는 음성 근거가 아니며 확정적인 축소·대체 근거로 승격하지 않습니다. (maximum R5)
- **ET-R010 · positive_signal_action · PASS** — 양성신호의 높은 신뢰성은 안전성 또는 시험 축소 근거가 아닙니다. (maximum R5)
- **ET-R014 · version_lock · PASS** — 고영향 사용에는 방법·규칙 버전과 snapshot이 고정되어야 합니다. (maximum R5)
- **ET-R014 · legacy_attestation_mode · PASS** — 호환 경로: 수동 확인값만 사용하며 원문·승인·독립성을 검증한 실행이 아닙니다. (maximum R5)
- **ET-R014 · manual_provenance · PASS** — 호환 경로의 수동 추적성 확인이며 실제 원문 검증을 대체하지 않습니다. (maximum R5)
- **ET-R012 · manual_evidence_streams · PASS** — 호환 경로의 흐름 수는 독립성을 입증한 집단 수가 아닙니다. (maximum R5)
- **ET-R014 · manual_assertion_review · FAIL** — 미검토 assertion은 고영향 역할에 사용할 수 없습니다. (maximum R3)
- **ET-R014 · manual_expert_review · FAIL** — 호환 경로의 수동 전문가 확인이며 검토 snapshot의 일치는 검증하지 않습니다. (maximum R3)

## 5. 설명 가능한 자문

### 관찰(Observation)
- 평가 대상은 GP-L-CT이며 제품 modality는 siRNA + 나노의약품, 투여경로는 정맥투여입니다.
- AI 모델 Small-Molecule Hepato Classifier v3.0은 음성 / 낮은 위험 예측 결과를 제시했습니다.
- 개별 AI 예측 신뢰성은 평가 불가이며, 데이터·ground truth·성능·calibration·lifecycle을 분리해 평가했습니다.
- 2D 세포시험 NAM에서 음성 결과가 입력되었고 노출설계는 단회/급성 노출입니다.

### 해석(Interpretation)
- AI 모델의 일반적 성능과 별개로 현재 후보는 적용범위 밖이므로 음성예측을 낮은 독성우려로 해석할 수 없습니다.
- 표시된 퍼센트는 calibrated probability로 확인되지 않았으므로 실제 독성 발생확률로 표현할 수 없습니다.
- 모델 출력과 calibration은 해당 모델·검증집단의 속성입니다. 이 퍼센트를 개별 환자의 실제 독성 발생확률 또는 FDA 수용 확률로 해석하지 않습니다.
- 이번 NAM 실행은 대조군·프로토콜·결과 해석 요건을 충족하지 못하여 점수, 근거 일치성 및 독성 방향 집계에서 제외했습니다. 입력된 한계는 데이터 갭에 보존했습니다.
- 실제 free 또는 세포내 노출이 입증되지 않아 NAM 음성결과는 Reliable Negative가 아닙니다.
- 반복 또는 지속 투여계획을 급성 단회 NAM으로만 평가하여 누적·적응·지연독성의 불확실성이 남습니다.

### 개발상 의미
- 현재 패키지의 Evidence Role은 R1 — 가설 생성입니다.
- Evidence Confidence는 낮음, Toxicity Direction은 음성 신호, Development Concern은 미정 — 음성결과만으로 낮게 분류할 수 없음입니다.
- 추가 근거 확보 전 기존 독성평가를 축소해서는 안 됩니다.
- 잔여 불확실성은 매우 높음이며, 모델 위험은 중간입니다.

### 권고사항
- Carrier-only와 active-only 대조군으로 독성기여를 분리하십시오.
- AI 추출 assertion을 독성전문가가 승인·수정·거절하도록 하십시오.
- 현재 endpoint와 threshold에서 sensitivity, false-negative rate 및 신뢰구간을 확보하십시오.
- 현재 modality를 포함하는 모델 또는 독립적인 orthogonal NAM을 사용하십시오.
- Kupffer cell 공배양, cytokine 또는 보완적인 면역 적격 간 모델을 추가하십시오.
- 예상 사람 Cmax/AUC 또는 초기 PK 가정을 정의하십시오.
- 명목 농도와 별도로 free 또는 세포내 실제 노출을 측정하십시오.
- QIVIVE 또는 PBPK를 이용하여 NAM 농도를 사람노출로 연결하십시오.
- 반복노출 NAM 또는 과학적으로 타당한 acute-to-repeat bridge를 확보하십시오.
- 양성·음성 비율, prevalence 및 imbalance 처리방법을 보고하십시오.
- 화합물, 염, 이성질체, scaffold 및 출처 단위의 중복검사를 수행하십시오.
- 독립 pipeline 기준으로 데이터 누수검사를 수행하고 결과를 보고하십시오.
- 구조 정규화 후 exact duplicate와 scaffold-level overlap을 평가하십시오.
- Blinded expert review, adjudication 또는 label uncertainty 분석을 수행하십시오.
- Missingness taxonomy와 label assignment rule을 문서화하십시오.
- 학습 endpoint의 관찰기간과 현재 Context of Use의 투여기간을 명시하십시오.
- severity/adversity threshold와 판정자를 명시하십시오.
- 해당 endpoint, prevalence 및 threshold에서 FNR과 NPV를 보고하십시오.
- Sensitivity, specificity, PPV/NPV, AUROC/AUPRC에 신뢰구간을 보고하십시오.
- Threshold, 선정목적 및 false-positive/false-negative trade-off를 보고하십시오.
- 외부검증 집단과 현재 후보의 modality, chemical space, endpoint 및 exposure를 비교하십시오.
- 출력값의 정의를 명시하고, 비보정 score에는 확률 또는 confidence라는 표현을 사용하지 마십시오.
- Reliability curve, Brier score, calibration slope/intercept를 제시하십시오.
- Code commit, package/environment lock 및 dataset hash를 함께 기록하십시오.
- Drift trigger, change control, 재검증 기준 및 과거 평가 재실행 절차를 정의하십시오.
- 예측 입력의 identity, structure/sequence normalization 및 batch/formulation 정보를 확인하십시오.
- Nearest-neighbor distance, leverage, domain density 또는 별도 OOD detector를 보고하십시오.
- Prediction explanation을 알려진 독성기전 및 orthogonal NAM endpoint와 연결하십시오.
- 해당 조건의 원문·검토기록과 적용범위를 보완한 뒤 새 snapshot으로 재평가하십시오.

## 6. 우선순위 Data Gap

- **ET-G025 · Carrier-only 대조군 누락** — 전달체 자체의 독성기여를 분리할 수 없습니다.  
  영향: 제형 기여도 판단 불가  
  권고: Carrier-only와 active-only 대조군으로 독성기여를 분리하십시오.
- **ET-G028 · 구조화 근거 미검토** — AI가 추출한 Evidence Assertion을 전문가가 아직 승인하지 않았습니다.  
  영향: 고영향 결론 보류  
  권고: AI 추출 assertion을 독성전문가가 승인·수정·거절하도록 하십시오.
- **ET-G005 · False-negative 성능 미상** — 음성예측을 고영향 의사결정에 사용하려면 false-negative 특성이 필요합니다.  
  영향: 음성예측의 근거 역할을 R2 이하로 제한할 수 있음  
  권고: 현재 endpoint와 threshold에서 sensitivity, false-negative rate 및 신뢰구간을 확보하십시오.
- **ET-G006 · AI 적용범위 밖** — 현재 후보의 modality 또는 특성이 모델 학습·검증범위에 포함되지 않습니다.  
  영향: 음성예측을 Reliable Negative로 인정하지 않으며 최대 R1  
  권고: 현재 modality를 포함하는 모델 또는 독립적인 orthogonal NAM을 사용하십시오.
- **ET-G016 · 면역·Kupffer cell 반응 미평가** — 나노입자 또는 올리고뉴클레오타이드에서는 간 면역반응의 불확실성이 큽니다.  
  영향: 사람 관련성 및 면역기전 해석 제한  
  권고: Kupffer cell 공배양, cytokine 또는 보완적인 면역 적격 간 모델을 추가하십시오.
- **ET-G018 · 사람 예상노출 정보 부족** — Cmax 또는 AUC가 없어 시험노출과 사람노출을 직접 비교할 수 없습니다.  
  영향: 노출 관련성 제한  
  권고: 예상 사람 Cmax/AUC 또는 초기 PK 가정을 정의하십시오.
- **ET-G019 · 실제 Free/세포내 노출 미측정** — 명목 농도만으로는 세포 또는 표적조직의 실제 노출을 확인할 수 없습니다.  
  영향: 음성 NAM 결과를 Reliable Negative로 인정하지 않음  
  권고: 명목 농도와 별도로 free 또는 세포내 실제 노출을 측정하십시오.
- **ET-G020 · QIVIVE/PBPK 연결 없음** — NAM 결과가 계획된 사람노출로 정량 번역되지 않았습니다.  
  영향: 사람노출 번역 제한  
  권고: QIVIVE 또는 PBPK를 이용하여 NAM 농도를 사람노출로 연결하십시오.
- **ET-G021 · 단회·반복노출 불일치** — 계획된 반복 또는 지속 노출을 급성 단회시험만으로 지원하고 있습니다.  
  영향: 노출 관련성 및 Evidence Role을 R2 이하로 제한할 수 있음  
  권고: 반복노출 NAM 또는 과학적으로 타당한 acute-to-repeat bridge를 확보하십시오.
- **AI-G003 · Class balance 미확인** — 독성 양성 비율과 class imbalance가 보고되지 않았습니다.  
  영향: Accuracy와 AUROC의 해석 제한  
  권고: 양성·음성 비율, prevalence 및 imbalance 처리방법을 보고하십시오.
- **AI-G006 · 시험세트 독립성 불충분** — 학습·튜닝·시험 자료의 독립성과 유사체 중복 여부가 충분히 확인되지 않았습니다.  
  영향: 외부검증 신뢰성 제한  
  권고: 화합물, 염, 이성질체, scaffold 및 출처 단위의 중복검사를 수행하십시오.
- **AI-G008 · Data leakage 평가 불충분** — 전처리, feature selection, 유사체 중복 및 target-derived feature를 포함한 누수평가가 충분하지 않습니다.  
  영향: 모델 성능 과대평가 가능성  
  권고: 독립 pipeline 기준으로 데이터 누수검사를 수행하고 결과를 보고하십시오.
- **AI-G009 · 중복·유사체 평가 불충분** — 동일 화합물, 염, 이성질체 또는 근접 scaffold의 세트 간 중복을 배제하지 못했습니다.  
  영향: 검증성능의 독립성 제한  
  권고: 구조 정규화 후 exact duplicate와 scaffold-level overlap을 평가하십시오.
- **AI-G012 · Label 품질 제한** — 독성 label이 전문가 합의 또는 독립검토를 거쳤다는 근거가 부족합니다.  
  영향: Ground-truth 오류가 모델성능에 전파될 수 있음  
  권고: Blinded expert review, adjudication 또는 label uncertainty 분석을 수행하십시오.
- **AI-G014 · Missing-label 정책 불충분** — 미평가, 결측, 비보고와 실제 음성을 어떻게 구분했는지 충분히 확인되지 않았습니다.  
  영향: 음성 label 신뢰성 제한  
  권고: Missingness taxonomy와 label assignment rule을 문서화하십시오.
- **AI-G015 · 독성 관찰기간 미정의** — 급성, 반복, 지연성 또는 누적 독성 중 어떤 시간범위를 예측하는지 불명확합니다.  
  영향: 현재 투여기간과의 정합성 판단 제한  
  권고: 학습 endpoint의 관찰기간과 현재 Context of Use의 투여기간을 명시하십시오.
- **AI-G016 · 중증도 기준 미정의** — 경미한 변화와 adverse 또는 임상적으로 중대한 독성을 구분하는 기준이 없습니다.  
  영향: 양성예측의 개발상 의미 불명확  
  권고: severity/adversity threshold와 판정자를 명시하십시오.
- **AI-G018 · 음성예측 성능 불충분** — 현재 음성예측을 해석하는 데 필요한 false-negative rate 또는 NPV가 부족합니다.  
  영향: Prediction Reliability 최대 중간  
  권고: 해당 endpoint, prevalence 및 threshold에서 FNR과 NPV를 보고하십시오.
- **AI-G021 · 성능 신뢰구간 미보고** — Point estimate만으로는 모델성능의 통계적 불확실성을 판단할 수 없습니다.  
  영향: 성능추정 정밀도 불명  
  권고: Sensitivity, specificity, PPV/NPV, AUROC/AUPRC에 신뢰구간을 보고하십시오.
- **AI-G022 · Decision threshold 미보고** — 양성·음성을 구분한 threshold와 선택근거가 확인되지 않았습니다.  
  영향: 현재 예측 class의 재현성 제한  
  권고: Threshold, 선정목적 및 false-positive/false-negative trade-off를 보고하십시오.
- **AI-G023 · 외부검증 집단 대표성 불충분** — 외부검증 자료가 현재 modality, endpoint, 노출범위 또는 intended population을 대표하는지 불명확합니다.  
  영향: 현재 Context of Use로의 일반화 제한  
  권고: 외부검증 집단과 현재 후보의 modality, chemical space, endpoint 및 exposure를 비교하십시오.
- **AI-G026 · 출력확률의 의미 불명확** — 화면에 표시된 퍼센트가 calibrated probability인지 원시 score 또는 ensemble agreement인지 불명확합니다.  
  영향: 예측값을 실제 독성확률로 표현할 수 없음  
  권고: 출력값의 정의를 명시하고, 비보정 score에는 확률 또는 confidence라는 표현을 사용하지 마십시오.
- **AI-G027 · Calibration 불충분** — 모델 output과 실제 발생률의 일치가 검증되지 않았습니다.  
  영향: 출력확률을 실제 위험확률로 해석할 수 없음  
  권고: Reliability curve, Brier score, calibration slope/intercept를 제시하십시오.
- **AI-G028 · 재현성 메타데이터 불완전** — Code commit, software environment 또는 training-data hash 중 하나 이상이 없습니다.  
  영향: 동일 예측의 재생산과 변경영향 추적 제한  
  권고: Code commit, package/environment lock 및 dataset hash를 함께 기록하십시오.
- **AI-G029 · Lifecycle·Drift 관리 불충분** — 모델 성능저하, data/concept drift, threshold 변경 및 재검증을 관리하는 절차가 충분하지 않습니다.  
  영향: R4/R5와 장기 운영 적합성 제한  
  권고: Drift trigger, change control, 재검증 기준 및 과거 평가 재실행 절차를 정의하십시오.
- **AI-G030 · 개별 예측 입력 품질 미검증** — 구조, 염형, 이성질체, 서열, 제형 또는 입력 feature가 현재 후보를 정확히 표현하는지 확인되지 않았습니다.  
  영향: 개별 prediction reliability 최대 중간  
  권고: 예측 입력의 identity, structure/sequence normalization 및 batch/formulation 정보를 확인하십시오.
- **AI-G031 · OOD 탐지 근거 부족** — 개별 후보가 학습분포 밖에 있는지 탐지하는 정량적 근거가 부족합니다.  
  영향: Applicability 판단의 객관성 제한  
  권고: Nearest-neighbor distance, leverage, domain density 또는 별도 OOD detector를 보고하십시오.
- **AI-G032 · 생물학적 설명가능성 제한** — 모델이 강조한 feature가 알려진 독성기전, 제품 특성 및 관찰 가능한 endpoint와 충분히 연결되지 않았습니다.  
  영향: 기전적 해석과 후속시험 설계 제한  
  권고: Prediction explanation을 알려진 독성기전 및 orthogonal NAM endpoint와 연결하십시오.
- **POL-NAM_RUN_VALIDITY · nam_run_validity** — NAM은 완결된 프로토콜, 유효한 양성·음성 대조군과 해석 가능한 실행이 필요합니다.  
  영향: 현재 정책의 역할 상한 R3  
  권고: 해당 조건의 원문·검토기록과 적용범위를 보완한 뒤 새 snapshot으로 재평가하십시오.
- **POL-ENDPOINT_FUNCTIONAL_READOUT · endpoint_functional_readout** — 간독성의 R3 이상에는 해당 기능·손상에 특이적인 readout이 필요합니다. 생존율·일반 스트레스만으로 장기 기능 또는 유전손상 범위를 확인하지 않습니다.  
  영향: 현재 정책의 역할 상한 R2  
  권고: 해당 조건의 원문·검토기록과 적용범위를 보완한 뒤 새 snapshot으로 재평가하십시오.
- **POL-R2_SCREENING_CEILING · R2_screening_ceiling** — R2는 방법 신뢰성과 후보 적용성이 각각 선별 프로파일 기준을 충족해야 합니다.  
  영향: 현재 정책의 역할 상한 R1  
  권고: 해당 조건의 원문·검토기록과 적용범위를 보완한 뒤 새 snapshot으로 재평가하십시오.
- **POL-R3_SUPPORTING_CEILING · R3_supporting_ceiling** — R3는 방법·적용성·사람 관련성·노출·일치성의 각 기준을 모두 충족해야 합니다.  
  영향: 현재 정책의 역할 상한 R2  
  권고: 해당 조건의 원문·검토기록과 적용범위를 보완한 뒤 새 snapshot으로 재평가하십시오.
- **POL-R4_REDUCTION_CEILING · R4_reduction_ceiling** — R4는 모든 고영향 진단 기준과 유효 실행을 충족해야 하며 다른 높은 점수로 실패를 상쇄하지 않습니다.  
  영향: 현재 정책의 역할 상한 R3  
  권고: 해당 조건의 원문·검토기록과 적용범위를 보완한 뒤 새 snapshot으로 재평가하십시오.
- **POL-R5_REPLACEMENT_CEILING · R5_replacement_ceiling** — R5는 명시적인 대체 목적과 더 높은 각 진단 기준이 필요합니다. AI 검증은 AI를 사용할 때에만 적용합니다.  
  영향: 현재 정책의 역할 상한 R4  
  권고: 해당 조건의 원문·검토기록과 적용범위를 보완한 뒤 새 snapshot으로 재평가하십시오.
- **POL-AI_APPLICABILITY · ai_applicability** — Out-of-domain 음성은 최대 R1이며 불명확·경계 적용범위는 통과로 취급하지 않습니다.  
  영향: 현재 정책의 역할 상한 R1  
  권고: 해당 조건의 원문·검토기록과 적용범위를 보완한 뒤 새 snapshot으로 재평가하십시오.
- **POL-AI_NEGATIVE_CHARACTERIZATION · ai_negative_characterization** — 고영향 음성예측에는 endpoint와 threshold에 맞는 false-negative 특성이 필요합니다.  
  영향: 현재 정책의 역할 상한 R2  
  권고: 해당 조건의 원문·검토기록과 적용범위를 보완한 뒤 새 snapshot으로 재평가하십시오.
- **POL-AI_LEAKAGE_REVIEW · ai_leakage_review** — 영향이 큰 모델의 누수 미평가는 독립 검증을 대신하지 않습니다.  
  영향: 현재 정책의 역할 상한 R2  
  권고: 해당 조건의 원문·검토기록과 적용범위를 보완한 뒤 새 snapshot으로 재평가하십시오.
- **POL-AI_GROUND_TRUTH_PERFORMANCE · ai_ground_truth_performance** — 모델 성능과 endpoint·ground-truth 적절성을 각각 확인해야 합니다.  
  영향: 현재 정책의 역할 상한 R2  
  권고: 해당 조건의 원문·검토기록과 적용범위를 보완한 뒤 새 snapshot으로 재평가하십시오.
- **POL-AI_INDIVIDUAL_PREDICTION · ai_individual_prediction** — 모델 평균 성능과 현재 개별 예측 신뢰성은 별개입니다.  
  영향: 현재 정책의 역할 상한 R1  
  권고: 해당 조건의 원문·검토기록과 적용범위를 보완한 뒤 새 snapshot으로 재평가하십시오.
- **POL-AI_PROBABILITY_INTERPRETATION · ai_probability_interpretation** — 모델 점수·보정 확률은 FDA 수용 확률이나 개별 환자의 실제 독성 확률이 아닙니다.  
  영향: 현재 정책의 역할 상한 R3  
  권고: 해당 조건의 원문·검토기록과 적용범위를 보완한 뒤 새 snapshot으로 재평가하십시오.
- **POL-AI_LIFECYCLE · ai_lifecycle** — 고영향 재사용에는 모델 버전·변경관리·운영 거버넌스가 필요합니다.  
  영향: 현재 정책의 역할 상한 R3  
  권고: 해당 조건의 원문·검토기록과 적용범위를 보완한 뒤 새 snapshot으로 재평가하십시오.
- **POL-MANUAL_ASSERTION_REVIEW · manual_assertion_review** — 미검토 assertion은 고영향 역할에 사용할 수 없습니다.  
  영향: 현재 정책의 역할 상한 R3  
  권고: 해당 조건의 원문·검토기록과 적용범위를 보완한 뒤 새 snapshot으로 재평가하십시오.
- **POL-MANUAL_EXPERT_REVIEW · manual_expert_review** — 호환 경로의 수동 전문가 확인이며 검토 snapshot의 일치는 검증하지 않습니다.  
  영향: 현재 정책의 역할 상한 R3  
  권고: 해당 조건의 원문·검토기록과 적용범위를 보완한 뒤 새 snapshot으로 재평가하십시오.

## 7. 승인된 Evidence Assertion

- 전문가가 승인한 Evidence Assertion 없음

## 8. 문서 인벤토리

- 업로드 문서 없음

## 9. 감사 추적

- **Assessment ID:** NORA-SAMPLE-GP-L-CT
- **평가 시각(UTC):** 2026-08-26T00:00:00+00:00
- **Ontology:** TG-PTO-ET v0.9 + NTR 0.10.0-draft
- **Rule Set:** ET + AI Credibility + NTR Hard Gates 2.0.1
- **Input Hash:** c64ad367da550bf4
- **AI Domain Status:** Out-of-domain
- **Evidence Traceability:** True
- **Assertion Review:** False
- **Expert Review:** False
- **Expert Note:** 없음

## 10. 사용 제한

본 결과는 초기 연구 및 의사결정 지원을 위한 규칙기반 prototype 평가입니다. 제품 안전성, 동물시험 면제, 특정 규제기관 수용, CTA/IND 승인 또는 전체 독성시험 대체를 보증하지 않습니다. R4 및 R5의 실제 사용에는 독성전문가 검토와 좁게 정의된 Context of Use가 필요합니다.
