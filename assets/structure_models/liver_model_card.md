# 간 모델 카드 · 탐색용

모델 ID: `nora-liver-fda-concern-ecfp-random_forest`
버전: `1.0.0+c28bf7fdfb96`
JSON SHA-256: `58ca720eb3aff4fdab34408186451ff3646374635ad36ca6b57a6031a2030995`

DILIrank 2.0의 공개 임상 우려 라벨을 분류한다. 실제 장기 독성·손상 발생률·개인 안전성·FDA 적격성을 예측/인정하는 의미가 아니다.

라벨 정책: Most + Less concern = 1; No concern = 0; ambiguous excluded

| partition | 구조 수 | 양성 | 음성 | scaffold 그룹 |
|---|---:|---:|---:|---:|
| train | 415 | 272 | 143 | 312 |
| calibration | 138 | 91 | 47 | 65 |
| test | 137 | 90 | 47 | 84 |

정규화 후 690개 구조. scaffold/charge–tautomer family overlap=0. 선택 알고리즘 `random_forest`, train-only CV AP=0.801; CV std=0.020(95% CI 아님). 가중치 선택 파라미터 `{"min_samples_leaf": 3}`.

| 지표 | sigmoid 보정 holdout | raw holdout | train-prior baseline |
|---|---:|---:|---:|
| roc_auc | 0.703 | 0.703 | 0.500 |
| average_precision | 0.808 | 0.808 | 0.657 |
| sensitivity | 98.9% | 98.9% | 100.0% |
| specificity | 6.4% | 6.4% | 0.0% |
| fpr | 93.6% | 93.6% | 100.0% |
| fnr | 1.1% | 1.1% | 0.0% |
| balanced_accuracy | 52.6% | 52.6% | 50.0% |
| brier_score | 0.204 | 0.203 | 0.225 |

AUROC 95% CI: 0.618–0.891; AP 95% CI: 0.657–0.973. 원시 혼동행렬 `{"fn": 1, "fp": 44, "tn": 3, "tp": 89}`. 고정 threshold=0.5.

상태: `limited_internal_benchmark`.

**특이도 6.4%, 오탐률 93.6%. 거의 모두 양성으로 분류하는 한계가 있으므로 낮은 FNR만으로 신뢰성을 주장하지 않는다.** 이 관찰로 threshold·모델·가중치를 다시 선택하지 않았다.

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
- `high_heldout_false_positive_rate_at_prespecified_threshold`

출처:

- [DILIrank 2.0 원자료](https://www.fda.gov/media/113052/download?attachment=)

Curated 데이터 SHA-256: `61a21134caf081dfd0d4266d2cf9aeb182392da5c3a06f31f80a4203c4cf7d82`. 상세 출처/identity 사실과 제외 근거는 [README](README.md), source_records.json 및 audit 파일을 함께 확인한다.
