# 로컬 구조 기반 임상 우려 분류 모델

이 파일들은 FDA 공개 임상 우려 라벨과 검증된 화학 구조를 사용해 학습한 **탐색용 모델**이다. FDA가 개발하거나 적격성을 인정한 모델이라는 의미가 아니다. 새 물질의 실제 독성·발생률·NOAEL·인체 안전용량을 측정하지 않는다.

**고정 임계값 0.5에서 간과 심장의 특이도는 각각 6.4%, 4.7%에 불과하다. 오탐률은 93.6%, 95.3%다.** 낮은 위음성률만 보고 정확하거나 안전한 판정이라고 해석해서는 안 된다. 두 모델은 화면과 산출물에서 `limited_internal_benchmark`로 표시한다. 모델이나 임계값을 test 결과에 맞춰 다시 선택하지 않았다.

## 고정된 내부 holdout 결과

아래는 개발·보정 자료와 scaffold/charge–tautomer family가 겹치지 않는 **내부 benchmark holdout** 결과다. 별도 기관·별도 연구의 외부 검증 완료가 아니다. 95% 구간은 전체 scaffold 그룹 bootstrap 500회로 계산하며 개별 후보의 신뢰확률을 뜻하지 않는다.

| 영역 | 선택 모델 | train / cal / test | AUROC [95% CI] | 민감도 | 특이도 | FPR | AP | Brier / train-prior baseline |
|---|---|---|---|---|---|---|---|---|
| 간 | random_forest | 415 / 138 / 137 | 0.703 [0.618–0.891] | 98.9% | 6.4% | 93.6% | 0.808 | 0.204 / 0.225 |
| 심장 | logistic | 469 / 158 / 156 | 0.705 [0.626–0.825] | 99.1% | 4.7% | 95.3% | 0.845 | 0.183 / 0.200 |
| 신장 | random_forest | 183 / 59 / 59 | 0.638 [0.502–0.887] | 61.3% | 57.1% | 42.9% | 0.646 | 0.242 / 0.249 |

간·심장은 높은 양성 라벨 비율과 약한 분리 때문에 대부분 양성으로 분류된다. 신장 역시 test 59개 구조의 구간이 넓다. 0과 1은 해당 공개 데이터셋의 우려 분류이며 임상 손상 발생확률이 아니다. AP는 클래스 비율에 영향을 받으며 사다리꼴 PR-AUC와 다르다. raw·sigmoid 보정·train 양성비율 baseline 전체 지표와 원시 혼동행렬은 각 JSON에 보존했다.

## 자료와 모델 선택

- FDA DILIrank 2.0: Most + Less = 1, No = 0; ambiguous 제외.
- FDA DICTrank 2023: Most + Less = 1, No = 0; ambiguous 제외. 웹 설명과 workbook의 less/ambiguous 1건 차이는 원 workbook 라벨을 보존했다.
- FDA DIRIL 2024: 최종 `My Findings (Toxicity)`의 Nephrotoxic = 1, Non-Nephrotoxic = 0. 다른 참고 연구 열을 정답으로 대체하지 않았다.
- 원 FDA 2,971행에서 정답/분자 범위/엄격한 identity mapping을 만족한 1,949행을 확보했다. 구조 정규화·중복·family 라벨 충돌 제외 후 간 690, 심장 783, 신장 301개 구조를 사용했다. 숫자는 독립 실험 수가 아니다.
- 입력 특징은 RDKit 2026.09.3의 Morgan radius 2, 2048 binary bits, chirality 포함이다. 특징에는 ChargeParent 중화·tautomer 병합·stereo 제거를 적용하지 않는다. Cleanup/parent 변환은 입력 canonical 구조와 구분해 보존한다.
- 분할에만 ChargeParent → 제한된 canonical tautomer → stereo 제거 → Bemis–Murcko scaffold를 사용한다. 중화되지 않는 전하는 유지하고 모든 acyclic 구조를 같은 그룹으로 묶는다. charge/tautomer family의 서로 다른 라벨은 모두 제외했다.
- 5-way StratifiedGroupKFold의 고정 fold 0을 test, fold 1을 calibration, 나머지를 train으로 삼았다. train 내부 3-fold scaffold CV의 AP로 Logistic C={0.1,1,10}와 RF 200 trees/min_leaf={1,3}만 비교했다. 동률은 먼저 정의한 Logistic을 선택한다. 별도 calibration에는 고정 sigmoid를 적합하고 test는 선택에 사용하지 않았다.
- inference는 고정 JSON의 Logistic 계수 또는 RF 트리 배열을 로컬에서 재생한다. untrusted pickle·외부 독성 예측 API를 사용하지 않는다. JSON replay와 scikit-learn 확률의 최대 절대 오차는 모든 모델에서 1e-12 미만이다.

## 신뢰도·적용범위의 의미

`score`는 데이터셋의 concern class에 대한 모델 점수다. `reference_match`의 실제 공개 라벨과 구분하며 기존 train/cal/test 구조를 새 검증 사례로 세지 않는다. 표준화 parent가 같아도 제품·염·제형의 독성을 입증하지 않는다.

Tanimoto 최고 유사도는 **예측 정확도 %가 아니다**. `inside/outside`는 train Morgan 유사도와 변수별 MW/logP/TPSA/heavy-atom 범위 진단뿐이다. 유사도 컷은 max(0.35, calibration의 최근접 train 유사도 10백분위)라는 사전 공학 정책이며 완전한 화학적 AD나 FDA 합격 기준이 아니다. 개별 예측 신뢰구간·coverage 보장은 제공하지 않고 `individual_confidence=not_quantified`를 남긴다.

MW>1200 또는 heavy atoms>150, 지원되지 않는 원소·radical은 모델 미평가다. 서로 다른 유기 성분의 혼합물·유기 counterion은 임의로 큰 조각을 골라 예측하지 않고 거부한다. 명시한 단순 무기 counterion만 parent 처리하며 변환 경고를 남긴다. 간·심장·신장 외 9개 영역은 학습된 모델이 없어 `not_assessed`다. 기존 R0–R5 근거 역할은 자동 변경하지 않는다.

`high_heldout_false_positive_rate_at_prespecified_threshold`는 specificity<0.5일 때 표시하는 제품 진단 경고다. FDA 판정 기준이나 test 기반 임계값 재조정 규칙이 아니다. 이 경고 추가 전후 학습 가중치·CV 선택·분할·raw/calibrated/baseline 모든 수치는 동일하다.

## 파일과 재현

- `manifest.json`: 모델 파일별 SHA-256, 버전, 분할 요약, 원자료·처리 audit 해시.
- `liver.json`, `cardiac.json`, `kidney.json`: 고정 가중치, raw/calibrated/baseline holdout, 모델 선택 기록, 실제 참조 구조와 source record ID.
- `source_records.json`: 사용된 FDA 라벨·구조·CID·identity mapping·원문 행/버전/해시의 최소 사실. DrugBank 설명·제품 prose와 원 XLSX는 포함하지 않는다.
- `source_data_manifest.json`, `data_processing_audit.json`: mapping 범위·제외 이유·표준화·중복·family 충돌·분할 근거.
- 각 `*_model_card.md`: 해당 모델의 원시 건수와 한계.

재학습에는 source manifest와 SHA가 일치하는 완결된 curated CSV가 필요하다. 기본 builder는 mapping 미완료 또는 CSV/manifest 불일치를 거부한다.

```bash
python scripts/build_structure_models.py --input validation_reports/structure_prediction_20261214/curated/fda_structure_training.csv --data-manifest validation_reports/structure_prediction_20261214/data_manifest.json
```

seed는 20261214다. `--allow-partial`은 별도 개발 산출물의 디버깅용이며 현재 패키지는 `mapping_phase=complete`다. 재학습 없이 새 후보를 실행하면 외부 예측 서비스에 구조를 보내지 않지만, 웹 앱 입력은 앱 서버에 전달된다.
