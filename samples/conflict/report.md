# ToxiGuard NTR 한글 자문보고서

## 1. 평가 개요

- **프로젝트:** Conflicting Evidence NTR
- **후보물질:** Conflict-NME-01
- **제품 Modality:** 저분자 NME
- **평가 목적:** AI·NAM·기존 근거 통합
- **독성 질문:** AI 음성예측과 사람 간 organoid 양성결과가 상충할 때 초기 간독성 위험과 다음 시험을 어떻게 결정해야 하는가?
- **대상 Endpoint:** 초기 간독성
- **현재 Evidence Role:** **R2 — 초기 선별**
- **동물사용 관련 권고:** 축소보다 독성신호 확인 우선
- **근거 신뢰도:** 중간
- **독성 신호 방향:** 상충
- **개별 AI 예측 신뢰성:** 높음
- **개발 우려:** 중간–높음 — 상충 근거 해소 전 낮게 분류 불가
- **잔여 불확실성:** 높음
- **모델 위험:** 높음

> 후보 우선순위와 추가시험 선택에는 사용할 수 있으나, 동물시험 축소·대체를 지지하지 않습니다.

## 2. AI 독성 신뢰성 프로파일

- **데이터 신뢰성:** 4.0
- **Endpoint·Ground Truth 적절성:** 4.0
- **예측성능 적절성:** 3.8
- **Calibration 적절성:** 3.2
- **개별 예측 신뢰성:** 3.6
- **Lifecycle·Governance:** 3.0

> 모델 전체 성능과 현재 후보에 대한 개별 예측 신뢰성은 다릅니다. Data leakage, 부적절한 ground truth, out-of-domain 사용과 미보정 score는 높은 평균지표로 상쇄되지 않습니다.

## 3. 통합 평가축

- **방법 신뢰성:** 3.9
- **후보 적용성:** 3.5
- **사람 생물학적 관련성:** 3.6
- **노출 관련성:** 3.7
- **근거 일치성:** 0.9
- **잔여 불확실성:** 높음

## 4. Hard Gate

- **Endpoint·Ground Truth: 통과** — Endpoint 정의, reference standard, label 품질, missing-label 정책을 확인합니다. (낮으면 Evidence Role R2 이하)
- **데이터 독립성·Leakage: 통과** — 학습·시험자료 독립성과 전처리·feature leakage를 확인합니다. (Leakage 또는 비독립 검증은 R1 이하)
- **예측성능·불확실성: 통과** — Sensitivity, specificity, predictive values, threshold, AUPRC 및 confidence interval을 확인합니다. (낮으면 고영향 음성·양성 해석 제한)
- **확률 Calibration: 통과** — 표시된 퍼센트가 calibrated probability인지 확인합니다. (미통과 시 실제 위험확률 표현 금지)
- **개별 예측 신뢰성: 통과** — 현재 후보의 입력품질, domain fit, OOD 및 prediction uncertainty를 확인합니다. (낮으면 Reliable Negative/Positive 불인정)
- **AI Lifecycle·Governance: 통과** — Version, code, data hash, drift monitoring 및 change control을 확인합니다. (낮으면 R4/R5와 반복사용 제한)
- **독성 질문·COU: 통과** — 질문과 제품이 정의되어야 합니다. (미통과 시 R0)
- **방법 식별·버전: 통과** — 정확한 모델/시험법 버전이 필요합니다. (미통과 시 R0 또는 R1)
- **Endpoint 일치: 통과** — 방법 endpoint와 현재 검토 질문이 일치해야 합니다. (미통과 시 R0)
- **후보 적용범위: 통과** — AI domain status: In-domain (Out-of-domain 음성은 최대 R1)
- **NAM 실행 유효성: 통과** — 대조군·프로토콜과 실행상태가 유효해야 합니다. (무효 실행은 근거 제외)
- **사람 관련성: 통과** — 관련 세포·대사·면역기능을 확인합니다. (낮으면 R3 이상 제한)
- **노출 번역: 통과** — 실제 노출 및 사람노출 연결이 필요합니다. (낮으면 R3 이상 제한)
- **독립 근거: 통과** — 독립 근거 흐름 4개 (R4/R5에 최소 2개 필요)
- **근거 추적성: 통과** — 문서·페이지·표·원자료로 추적되어야 합니다. (미통과 시 최대 R2)
- **전문가 검토: 미통과** — R4/R5에는 독성전문가 승인이 필수입니다. (미검토 시 최대 R3)
- **defined_context: PASS** — 제품·질문·등록된 endpoint와 평가방법이 필요합니다. 역할은 선택한 endpoint와 COU에 한정됩니다. (현재 정책의 역할 상한 R5)
- **usable_primary_method: PASS** — 현재 후보의 해석 가능한 AI 출력 또는 유효한 NAM 실행이 필요합니다. 모델 카드만 있고 출력이 없는 상태는 사용할 수 있는 주 평가방법이 아닙니다. (현재 정책의 역할 상한 R5)
- **ai_output_availability: PASS** — 빈 값·미평가·미등록 AI 출력은 현재 후보의 예측 근거가 아닙니다. 등록된 경계·불확실 출력은 음성으로 바꾸지 않고 기존 조건부 상한으로 평가합니다. (현재 정책의 역할 상한 R5)
- **nam_run_validity: PASS** — NAM은 완결된 프로토콜, 유효한 양성·음성 대조군과 해석 가능한 실행이 필요합니다. (현재 정책의 역할 상한 R5)
- **ai_identity: PASS** — 사용하는 AI 모델의 정확한 이름과 버전을 고정해야 합니다. (현재 정책의 역할 상한 R5)
- **endpoint_match: PASS** — AI endpoint와 현재 독성질문이 일치해야 합니다. (현재 정책의 역할 상한 R5)
- **nam_endpoint_match: PASS** — NAM이 실제로 평가한 endpoint와 현재 COU가 일치해야 합니다. 장기 이름을 바꾸어 다른 시험의 근거를 이전할 수 없습니다. (현재 정책의 역할 상한 R5)
- **exposure_ai_quantitative_validation: NOT_APPLICABLE** — 현재 AI 카드는 독성 분류모델용이며 PK/TK 정량 예측오차 검증 스키마가 없습니다. 분류 정확도·FNR·calibration으로 정량 노출모델을 검증하지 않습니다. 고역할 노출 평가는 검증된 ADME/NAM과 독립 정량 근거 경로를 사용하십시오. (현재 정책의 역할 상한 R5)
- **endpoint_readout_relevance: PASS** — 간독성에 대응하는 측정 endpoint가 필요합니다. 다른 장기의 readout은 대신할 수 없습니다. (현재 정책의 역할 상한 R5)
- **endpoint_functional_readout: PASS** — 간독성의 R3 이상에는 해당 기능·손상에 특이적인 readout이 필요합니다. 생존율·일반 스트레스만으로 장기 기능 또는 유전손상 범위를 확인하지 않습니다. (현재 정책의 역할 상한 R5)
- **R2_screening_ceiling: PASS** — R2는 방법 신뢰성과 후보 적용성이 각각 선별 프로파일 기준을 충족해야 합니다. (현재 정책의 역할 상한 R5)
- **R3_supporting_ceiling: FAIL** — R3는 방법·적용성·사람 관련성·노출·일치성의 각 기준을 모두 충족해야 합니다. (현재 정책의 역할 상한 R2)
- **R4_reduction_ceiling: FAIL** — R4는 모든 고영향 진단 기준과 유효 실행을 충족해야 하며 다른 높은 점수로 실패를 상쇄하지 않습니다. (현재 정책의 역할 상한 R3)
- **R5_replacement_ceiling: FAIL** — R5는 명시적인 대체 목적과 더 높은 각 진단 기준이 필요합니다. AI 검증은 AI를 사용할 때에만 적용합니다. (현재 정책의 역할 상한 R4)
- **ai_applicability: PASS** — Out-of-domain 음성은 최대 R1이며 불명확·경계 적용범위는 통과로 취급하지 않습니다. (현재 정책의 역할 상한 R5)
- **ai_negative_characterization: PASS** — 고영향 음성예측에는 endpoint와 threshold에 맞는 false-negative 특성이 필요합니다. (현재 정책의 역할 상한 R5)
- **ai_numeric_integrity: PASS** — 모델 퍼센트는 유한한 0–100 값이어야 하며 입력된 확률은 임상 독성 발생확률을 뜻하지 않습니다. (현재 정책의 역할 상한 R5)
- **ai_no_confirmed_leakage: PASS** — 학습·시험 비독립 또는 누수 확인 시 보고 성능에 의한 승격을 제한합니다. (현재 정책의 역할 상한 R5)
- **ai_leakage_review: PASS** — 영향이 큰 모델의 누수 미평가는 독립 검증을 대신하지 않습니다. (현재 정책의 역할 상한 R5)
- **ai_ground_truth_performance: PASS** — 모델 성능과 endpoint·ground-truth 적절성을 각각 확인해야 합니다. (현재 정책의 역할 상한 R5)
- **ai_individual_prediction: PASS** — 모델 평균 성능과 현재 개별 예측 신뢰성은 별개입니다. (현재 정책의 역할 상한 R5)
- **ai_probability_interpretation: PASS** — 모델 점수·보정 확률은 FDA 수용 확률이나 개별 환자의 실제 독성 확률이 아닙니다. (현재 정책의 역할 상한 R5)
- **ai_lifecycle: PASS** — 고영향 재사용에는 모델 버전·변경관리·운영 거버넌스가 필요합니다. (현재 정책의 역할 상한 R5)
- **negative_actual_exposure: NOT_APPLICABLE** — 전신 장기독성 NAM의 음성에는 free·세포내 실제 노출 확인이 필요합니다. 특수독성의 시험농도·관찰창·접촉 조건은 해당 assay 프로파일에서 확인합니다. (현재 정책의 역할 상한 R5)
- **repeat_exposure_alignment: PASS** — 전신 장기독성의 반복·지속 개발노출에는 반복 노출의 확인이 필요합니다. 특수독성은 시험 목적·발생단계·장기위험·접촉 조건을 별도로 확인합니다. (현재 정책의 역할 상한 R5)
- **quantitative_exposure_translation: FAIL** — 전신 장기독성의 고영향 사용에는 사람노출 기준·QIVIVE/PBPK·정량 분포 연결이 필요합니다. 특수독성은 assay별 노출 맥락을 확인합니다. (현재 정책의 역할 상한 R3)
- **carrier_attribution: NOT_APPLICABLE** — 전달체 제형은 carrier-only와 active-only 대조군으로 기여를 분리해야 합니다. (현재 정책의 역할 상한 R5)
- **unresolved_conflict: FAIL** — 유효한 AI와 NAM이 상충하면 원인 규명 전 축소·대체를 지원하지 않습니다. (현재 정책의 역할 상한 R2)
- **determinate_result: PASS** — 경계·불확실 결과는 음성 근거가 아니며 확정적인 축소·대체 근거로 승격하지 않습니다. (현재 정책의 역할 상한 R5)
- **positive_signal_action: PASS** — 양성신호의 높은 신뢰성은 안전성 또는 시험 축소 근거가 아닙니다. (현재 정책의 역할 상한 R5)
- **version_lock: PASS** — 고영향 사용에는 방법·규칙 버전과 snapshot이 고정되어야 합니다. (현재 정책의 역할 상한 R5)
- **legacy_attestation_mode: PASS** — 호환 경로: 수동 확인값만 사용하며 원문·승인·독립성을 검증한 실행이 아닙니다. (현재 정책의 역할 상한 R5)
- **manual_provenance: PASS** — 호환 경로의 수동 추적성 확인이며 실제 원문 검증을 대체하지 않습니다. (현재 정책의 역할 상한 R5)
- **manual_evidence_streams: PASS** — 호환 경로의 흐름 수는 독립성을 입증한 집단 수가 아닙니다. (현재 정책의 역할 상한 R5)
- **manual_assertion_review: PASS** — 미검토 assertion은 고영향 역할에 사용할 수 없습니다. (현재 정책의 역할 상한 R5)
- **manual_expert_review: FAIL** — 호환 경로의 수동 전문가 확인이며 검토 snapshot의 일치는 검증하지 않습니다. (현재 정책의 역할 상한 R3)

### 온톨로지 검증과 역할 판정 추적

- **SHACL:** FAIL
- **Evidence ceiling:** R2
- **Conclusion state:** Conflicting
- **Snapshot:** legacy attestation

- **ET-R001 · defined_context · PASS** — 제품·질문·등록된 endpoint와 평가방법이 필요합니다. 역할은 선택한 endpoint와 COU에 한정됩니다. (maximum R5)
- **ET-R006 · usable_primary_method · PASS** — 현재 후보의 해석 가능한 AI 출력 또는 유효한 NAM 실행이 필요합니다. 모델 카드만 있고 출력이 없는 상태는 사용할 수 있는 주 평가방법이 아닙니다. (maximum R5)
- **ET-R006 · ai_output_availability · PASS** — 빈 값·미평가·미등록 AI 출력은 현재 후보의 예측 근거가 아닙니다. 등록된 경계·불확실 출력은 음성으로 바꾸지 않고 기존 조건부 상한으로 평가합니다. (maximum R5)
- **ET-R006 · nam_run_validity · PASS** — NAM은 완결된 프로토콜, 유효한 양성·음성 대조군과 해석 가능한 실행이 필요합니다. (maximum R5)
- **ET-R001 · ai_identity · PASS** — 사용하는 AI 모델의 정확한 이름과 버전을 고정해야 합니다. (maximum R5)
- **ET-R002 · endpoint_match · PASS** — AI endpoint와 현재 독성질문이 일치해야 합니다. (maximum R5)
- **ET-R002 · nam_endpoint_match · PASS** — NAM이 실제로 평가한 endpoint와 현재 COU가 일치해야 합니다. 장기 이름을 바꾸어 다른 시험의 근거를 이전할 수 없습니다. (maximum R5)
- **ET-R005 · exposure_ai_quantitative_validation · NOT_APPLICABLE** — 현재 AI 카드는 독성 분류모델용이며 PK/TK 정량 예측오차 검증 스키마가 없습니다. 분류 정확도·FNR·calibration으로 정량 노출모델을 검증하지 않습니다. 고역할 노출 평가는 검증된 ADME/NAM과 독립 정량 근거 경로를 사용하십시오. (maximum R5)
- **ET-R002 · endpoint_readout_relevance · PASS** — 간독성에 대응하는 측정 endpoint가 필요합니다. 다른 장기의 readout은 대신할 수 없습니다. (maximum R5)
- **ET-R002 · endpoint_functional_readout · PASS** — 간독성의 R3 이상에는 해당 기능·손상에 특이적인 readout이 필요합니다. 생존율·일반 스트레스만으로 장기 기능 또는 유전손상 범위를 확인하지 않습니다. (maximum R5)
- **ET-R001 · R2_screening_ceiling · PASS** — R2는 방법 신뢰성과 후보 적용성이 각각 선별 프로파일 기준을 충족해야 합니다. (maximum R5)
- **ET-R010 · R3_supporting_ceiling · FAIL** — R3는 방법·적용성·사람 관련성·노출·일치성의 각 기준을 모두 충족해야 합니다. (maximum R2)
- **ET-R015 · R4_reduction_ceiling · FAIL** — R4는 모든 고영향 진단 기준과 유효 실행을 충족해야 하며 다른 높은 점수로 실패를 상쇄하지 않습니다. (maximum R3)
- **ET-R015 · R5_replacement_ceiling · FAIL** — R5는 명시적인 대체 목적과 더 높은 각 진단 기준이 필요합니다. AI 검증은 AI를 사용할 때에만 적용합니다. (maximum R4)
- **ET-R003 · ai_applicability · PASS** — Out-of-domain 음성은 최대 R1이며 불명확·경계 적용범위는 통과로 취급하지 않습니다. (maximum R5)
- **ET-R005 · ai_negative_characterization · PASS** — 고영향 음성예측에는 endpoint와 threshold에 맞는 false-negative 특성이 필요합니다. (maximum R5)
- **ET-R005 · ai_numeric_integrity · PASS** — 모델 퍼센트는 유한한 0–100 값이어야 하며 입력된 확률은 임상 독성 발생확률을 뜻하지 않습니다. (maximum R5)
- **ET-R003 · ai_no_confirmed_leakage · PASS** — 학습·시험 비독립 또는 누수 확인 시 보고 성능에 의한 승격을 제한합니다. (maximum R5)
- **ET-R003 · ai_leakage_review · PASS** — 영향이 큰 모델의 누수 미평가는 독립 검증을 대신하지 않습니다. (maximum R5)
- **ET-R005 · ai_ground_truth_performance · PASS** — 모델 성능과 endpoint·ground-truth 적절성을 각각 확인해야 합니다. (maximum R5)
- **ET-R003 · ai_individual_prediction · PASS** — 모델 평균 성능과 현재 개별 예측 신뢰성은 별개입니다. (maximum R5)
- **ET-R005 · ai_probability_interpretation · PASS** — 모델 점수·보정 확률은 FDA 수용 확률이나 개별 환자의 실제 독성 확률이 아닙니다. (maximum R5)
- **ET-R014 · ai_lifecycle · PASS** — 고영향 재사용에는 모델 버전·변경관리·운영 거버넌스가 필요합니다. (maximum R5)
- **ET-R008 · negative_actual_exposure · NOT_APPLICABLE** — 전신 장기독성 NAM의 음성에는 free·세포내 실제 노출 확인이 필요합니다. 특수독성의 시험농도·관찰창·접촉 조건은 해당 assay 프로파일에서 확인합니다. (maximum R5)
- **ET-R009 · repeat_exposure_alignment · PASS** — 전신 장기독성의 반복·지속 개발노출에는 반복 노출의 확인이 필요합니다. 특수독성은 시험 목적·발생단계·장기위험·접촉 조건을 별도로 확인합니다. (maximum R5)
- **ET-R007 · quantitative_exposure_translation · FAIL** — 전신 장기독성의 고영향 사용에는 사람노출 기준·QIVIVE/PBPK·정량 분포 연결이 필요합니다. 특수독성은 assay별 노출 맥락을 확인합니다. (maximum R3)
- **ET-R010 · carrier_attribution · NOT_APPLICABLE** — 전달체 제형은 carrier-only와 active-only 대조군으로 기여를 분리해야 합니다. (maximum R5)
- **ET-R011 · unresolved_conflict · FAIL** — 유효한 AI와 NAM이 상충하면 원인 규명 전 축소·대체를 지원하지 않습니다. (maximum R2)
- **ET-R011 · determinate_result · PASS** — 경계·불확실 결과는 음성 근거가 아니며 확정적인 축소·대체 근거로 승격하지 않습니다. (maximum R5)
- **ET-R010 · positive_signal_action · PASS** — 양성신호의 높은 신뢰성은 안전성 또는 시험 축소 근거가 아닙니다. (maximum R5)
- **ET-R014 · version_lock · PASS** — 고영향 사용에는 방법·규칙 버전과 snapshot이 고정되어야 합니다. (maximum R5)
- **ET-R014 · legacy_attestation_mode · PASS** — 호환 경로: 수동 확인값만 사용하며 원문·승인·독립성을 검증한 실행이 아닙니다. (maximum R5)
- **ET-R014 · manual_provenance · PASS** — 호환 경로의 수동 추적성 확인이며 실제 원문 검증을 대체하지 않습니다. (maximum R5)
- **ET-R012 · manual_evidence_streams · PASS** — 호환 경로의 흐름 수는 독립성을 입증한 집단 수가 아닙니다. (maximum R5)
- **ET-R014 · manual_assertion_review · PASS** — 미검토 assertion은 고영향 역할에 사용할 수 없습니다. (maximum R5)
- **ET-R014 · manual_expert_review · FAIL** — 호환 경로의 수동 전문가 확인이며 검토 snapshot의 일치는 검증하지 않습니다. (maximum R3)

## 5. 설명 가능한 자문

### 관찰(Observation)
- 평가 대상은 Conflict-NME-01이며 제품 modality는 저분자 NME, 투여경로는 경구입니다.
- AI 모델 Hepato-ML v2.1은 음성 / 낮은 위험 예측 결과를 제시했습니다.
- 개별 AI 예측 신뢰성은 높음이며, 데이터·ground truth·성능·calibration·lifecycle을 분리해 평가했습니다.
- 간 Organoid NAM에서 양성 결과가 입력되었고 노출설계는 반복노출입니다.

### 해석(Interpretation)
- 모델 출력과 calibration은 해당 모델·검증집단의 속성입니다. 이 퍼센트를 개별 환자의 실제 독성 발생확률 또는 FDA 수용 확률로 해석하지 않습니다.
- AI와 NAM 근거가 상충하므로 어느 결과도 우선하지 않고 원인 규명과 독립적 확인이 필요합니다.

### 개발상 의미
- 현재 패키지의 Evidence Role은 R2 — 초기 선별입니다.
- Evidence Confidence는 중간, Toxicity Direction은 상충, Development Concern은 중간–높음 — 상충 근거 해소 전 낮게 분류 불가입니다.
- 현재 근거는 독성신호의 확인, 기전규명, 노출-반응 및 표적화된 후속시험을 우선하도록 지지합니다. 단순 동물시험 축소로 해석해서는 안 됩니다.
- 잔여 불확실성은 높음이며, 모델 위험은 높음입니다.

### 권고사항
- 상충 원인을 확인할 orthogonal assay와 독립적 전문가 검토를 수행하십시오.
- 해당 조건의 원문·검토기록과 적용범위를 보완한 뒤 새 snapshot으로 재평가하십시오.

## 6. 우선순위 Data Gap

- **ET-G023 · 근거 간 상충** — AI와 사람 관련 NAM 결과가 반대 방향을 나타냅니다. 원인 규명 전 동물시험 축소를 지지할 수 없습니다.  
  영향: Evidence Role 최대 R2 및 전문가 검토 필요  
  권고: 상충 원인을 확인할 orthogonal assay와 독립적 전문가 검토를 수행하십시오.
- **POL-R3_SUPPORTING_CEILING · R3_supporting_ceiling** — R3는 방법·적용성·사람 관련성·노출·일치성의 각 기준을 모두 충족해야 합니다.  
  영향: 현재 정책의 역할 상한 R2  
  권고: 해당 조건의 원문·검토기록과 적용범위를 보완한 뒤 새 snapshot으로 재평가하십시오.
- **POL-R4_REDUCTION_CEILING · R4_reduction_ceiling** — R4는 모든 고영향 진단 기준과 유효 실행을 충족해야 하며 다른 높은 점수로 실패를 상쇄하지 않습니다.  
  영향: 현재 정책의 역할 상한 R3  
  권고: 해당 조건의 원문·검토기록과 적용범위를 보완한 뒤 새 snapshot으로 재평가하십시오.
- **POL-R5_REPLACEMENT_CEILING · R5_replacement_ceiling** — R5는 명시적인 대체 목적과 더 높은 각 진단 기준이 필요합니다. AI 검증은 AI를 사용할 때에만 적용합니다.  
  영향: 현재 정책의 역할 상한 R4  
  권고: 해당 조건의 원문·검토기록과 적용범위를 보완한 뒤 새 snapshot으로 재평가하십시오.
- **POL-QUANTITATIVE_EXPOSURE_TRANSLATION · quantitative_exposure_translation** — 전신 장기독성의 고영향 사용에는 사람노출 기준·QIVIVE/PBPK·정량 분포 연결이 필요합니다. 특수독성은 assay별 노출 맥락을 확인합니다.  
  영향: 현재 정책의 역할 상한 R3  
  권고: 해당 조건의 원문·검토기록과 적용범위를 보완한 뒤 새 snapshot으로 재평가하십시오.
- **POL-UNRESOLVED_CONFLICT · unresolved_conflict** — 유효한 AI와 NAM이 상충하면 원인 규명 전 축소·대체를 지원하지 않습니다.  
  영향: 현재 정책의 역할 상한 R2  
  권고: 해당 조건의 원문·검토기록과 적용범위를 보완한 뒤 새 snapshot으로 재평가하십시오.
- **POL-MANUAL_EXPERT_REVIEW · manual_expert_review** — 호환 경로의 수동 전문가 확인이며 검토 snapshot의 일치는 검증하지 않습니다.  
  영향: 현재 정책의 역할 상한 R3  
  권고: 해당 조건의 원문·검토기록과 적용범위를 보완한 뒤 새 snapshot으로 재평가하십시오.

## 7. 승인된 Evidence Assertion

- 전문가가 승인한 Evidence Assertion 없음

## 8. 문서 인벤토리

- 업로드 문서 없음

## 9. 감사 추적

- **Assessment ID:** NORA-SAMPLE-CONFLICT
- **평가 시각(UTC):** 2026-08-26T00:00:00+00:00
- **Ontology:** TG-PTO-ET v0.9 + NTR 0.10.0-draft
- **Rule Set:** ET + AI Credibility + NTR Hard Gates 2.0.1
- **Input Hash:** a91f134906a59909
- **AI Domain Status:** In-domain
- **Evidence Traceability:** True
- **Assertion Review:** True
- **Expert Review:** False
- **Expert Note:** 없음

## 10. 사용 제한

본 결과는 초기 연구 및 의사결정 지원을 위한 규칙기반 prototype 평가입니다. 제품 안전성, 동물시험 면제, 특정 규제기관 수용, CTA/IND 승인 또는 전체 독성시험 대체를 보증하지 않습니다. R4 및 R5의 실제 사용에는 독성전문가 검토와 좁게 정의된 Context of Use가 필요합니다.
