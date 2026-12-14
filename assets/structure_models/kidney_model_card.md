# 신장 모델 카드 · 탐색용

모델 ID: `nora-kidney-fda-concern-ecfp-random_forest`
버전: `1.0.0+af39cd2f4124`
JSON SHA-256: `a4014cb0868d753abd0c980f06bdeef89d82c1fd05216245a008d13ab41980df`

DIRIL 2024의 공개 임상 우려 라벨을 분류한다. 실제 장기 독성·손상 발생률·개인 안전성·FDA 적격성을 예측/인정하는 의미가 아니다.

라벨 정책: Final My Findings (Toxicity): Nephrotoxic = 1; Non-Nephrotoxic = 0

| partition | 구조 수 | 양성 | 음성 | scaffold 그룹 |
|---|---:|---:|---:|---:|
| train | 183 | 98 | 85 | 145 |
| calibration | 59 | 32 | 27 | 48 |
| test | 59 | 31 | 28 | 33 |

정규화 후 301개 구조. scaffold/charge–tautomer family overlap=0. 선택 알고리즘 `random_forest`, train-only CV AP=0.714; CV std=0.053(95% CI 아님). 가중치 선택 파라미터 `{"min_samples_leaf": 1}`.

| 지표 | sigmoid 보정 holdout | raw holdout | train-prior baseline |
|---|---:|---:|---:|
| roc_auc | 0.638 | 0.638 | 0.500 |
| average_precision | 0.646 | 0.646 | 0.525 |
| sensitivity | 61.3% | 54.8% | 100.0% |
| specificity | 57.1% | 57.1% | 0.0% |
| fpr | 42.9% | 42.9% | 100.0% |
| fnr | 38.7% | 45.2% | 0.0% |
| balanced_accuracy | 59.2% | 56.0% | 50.0% |
| brier_score | 0.242 | 0.241 | 0.249 |

AUROC 95% CI: 0.502–0.887; AP 95% CI: 0.477–0.950. 원시 혼동행렬 `{"fn": 12, "fp": 12, "tn": 16, "tp": 19}`. 고정 threshold=0.5.

상태: `internal_benchmark_only`.

신장 test 59개 구조의 AUROC 구간은 넓다. 결과는 불확실성이 큰 내부 benchmark이며 새로운 물질의 신뢰도나 실제 nephrotoxicity 발생확률을 보장하지 않는다.

최근접 유사도 공학 컷: 0.350. 유사도는 정확도/개인 신뢰확률이 아니다. 개별 예측 신뢰구간은 미산출한다.

주요 한계 코드:

- `clinical_label_concern_not_measured_organ_toxicity_or_incidence`
- `no_concern_label_not_proof_of_safety`
- `scaffold_holdout_is_internal_not_independent_institutional_external_validation`
- `mapped_approved_drug_dataset_not_unrestricted_novel_chemistry`
- `similarity_threshold_is_engineering_diagnostic_not_regulatory_applicability_qualification`
- `sigmoid_fit_does_not_establish_individual_probability_calibration`
- `individual_prediction_confidence_not_quantified`
- `threshold_0_5_is_prespecified_screening_choice`
- `no_noael_ld50_human_dose_or_evidence_role_inference`

출처:

- [DIRIL 2024 원자료](https://www.fda.gov/media/178824/download?attachment=)

Curated 데이터 SHA-256: `61a21134caf081dfd0d4266d2cf9aeb182392da5c3a06f31f80a4203c4cf7d82`. 상세 출처/identity 사실과 제외 근거는 [README](README.md), source_records.json 및 audit 파일을 함께 확인한다.
