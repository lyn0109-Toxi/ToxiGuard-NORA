# 심장 모델 카드 · 탐색용

모델 ID: `nora-cardiac-fda-concern-ecfp-logistic`
버전: `1.0.0+158fcade9da0`
JSON SHA-256: `6e0e73e70353ae4cdfb1b1f5885f07e7cee9d38916406ddf456ab211745e1a03`

DICTrank 2023의 공개 임상 우려 라벨을 분류한다. 실제 장기 독성·손상 발생률·개인 안전성·FDA 적격성을 예측/인정하는 의미가 아니다.

라벨 정책: Most + Less concern = 1; No concern = 0; ambiguous excluded

| partition | 구조 수 | 양성 | 음성 | scaffold 그룹 |
|---|---:|---:|---:|---:|
| train | 469 | 338 | 131 | 335 |
| calibration | 158 | 113 | 45 | 82 |
| test | 156 | 113 | 43 | 86 |

정규화 후 783개 구조. scaffold/charge–tautomer family overlap=0. 선택 알고리즘 `logistic`, train-only CV AP=0.857; CV std=0.017(95% CI 아님). 가중치 선택 파라미터 `{"C": 0.1}`.

| 지표 | sigmoid 보정 holdout | raw holdout | train-prior baseline |
|---|---:|---:|---:|
| roc_auc | 0.705 | 0.705 | 0.500 |
| average_precision | 0.845 | 0.845 | 0.724 |
| sensitivity | 99.1% | 93.8% | 100.0% |
| specificity | 4.7% | 14.0% | 0.0% |
| fpr | 95.3% | 86.0% | 100.0% |
| fnr | 0.9% | 6.2% | 0.0% |
| balanced_accuracy | 51.9% | 53.9% | 50.0% |
| brier_score | 0.183 | 0.179 | 0.200 |

AUROC 95% CI: 0.626–0.825; AP 95% CI: 0.760–0.919. 원시 혼동행렬 `{"fn": 1, "fp": 41, "tn": 2, "tp": 112}`. 고정 threshold=0.5.

상태: `limited_internal_benchmark`.

**특이도 4.7%, 오탐률 95.3%. 거의 모두 양성으로 분류하는 한계가 있으므로 낮은 FNR만으로 신뢰성을 주장하지 않는다.** 이 관찰로 threshold·모델·가중치를 다시 선택하지 않았다.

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

- [DICTrank 2023 원자료](https://www.fda.gov/media/178811/download?attachment=)

Curated 데이터 SHA-256: `61a21134caf081dfd0d4266d2cf9aeb182392da5c3a06f31f80a4203c4cf7d82`. 상세 출처/identity 사실과 제외 근거는 [README](README.md), source_records.json 및 audit 파일을 함께 확인한다.
