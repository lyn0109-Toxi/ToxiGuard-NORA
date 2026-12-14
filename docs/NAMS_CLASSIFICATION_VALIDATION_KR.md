# NAMs 이진 분류·QSAR ML 검증 워크벤치

이 문서는 **정답이 있는 CSV 자료의 검증**을 설명한다. 정답이 없는 신약 후보의 SMILES·SDF 추론은 별도 [구조 기반 독성 예측](STRUCTURE_PREDICTION_KR.md) 기능을 사용한다.

근거 상태 확인일: **2026-12-14**

앱 Python 지원 범위는 3.11–3.14이며, CI에서 네 버전을 함께 검증한다. 실행 결과에는 실제 Python·과학 라이브러리·앱 버전과 분석 코드 지문을 남긴다.

이 워크벤치는 사용자가 제공한 이진 정답과 확률을 평가하거나, 수치 설명자로 분류 모델을 비교하는 분석 도구다. 실제 NAM 시험의 생물학적 타당성, 인체 안전성, 규제 수용성을 자동으로 입증하지 않는다. 공개 독성 문헌의 검색 결과와 키워드 태그는 학습용 정답 자료가 아니다.

## 1. 범위와 기존 평가의 관계

- **예측 검증:** 이미 생성된 양성 확률을 독립 정답과 대조한다.
- **ML 모델 비교:** 사용자가 지정한 `x_*` 수치 설명자로 Logistic Regression, Random Forest, Gradient Boosting과 Dummy 기준모델을 비교한다.
- 이진 양성은 해당 endpoint의 독성/유해성 등 **사용자가 미리 정의한 사건**이다. `1`의 의미와 정답 생성 방법을 기록해야 한다.
- 구조에서 설명자를 만들거나, PubChem 자료를 정답으로 자동 변환하거나, 현재 검토 중인 후보 물질의 독성을 예측하지 않는다. 연속형 회귀, 용량·농도 반응 및 BMD/BMC 적합도 이번 범위에 포함되지 않는다.
- 분석 결과는 프로젝트와 endpoint에 연결해 추적한다. 기존 ModelCard의 검증 플래그를 자동 변경하지 않으며 R0–R5를 자동 승급하지 않는다. FDA qualification 또는 전체 전임상 시험 대체를 판정하지 않는다.

## 2. 화면 사용 흐름

1. 평가할 프로젝트와 endpoint를 선택한다.
2. **평가 입력 → 통계·ML 검증 / Statistics & ML validation**을 연다. 별도 최상위 메뉴를 추가하지 않는다.
3. 예측 검증 또는 ML 모델 비교를 선택하고 CSV 파일을 업로드하거나 CSV 텍스트를 붙여 넣는다. 가상 예제를 선택하면 실제 시험 결과가 아닌 합성 자료임을 확인한다.
4. 자료 버전, 정답 근거, COU(사용 목적), 그룹 기준을 기록한다. 실제 자료는 필수 출처 정보가 있어야 분석한다.
5. 분류 임계값과 분석 조건을 확정하고 **분류 성능 계산 / Evaluate classification** 또는 **ML 모델 비교 / Compare ML models**를 실행한다.
6. QC 오류·제외/경고, 독립 표본과 그룹 수, 위음성·신뢰구간, 모델 선택 근거, 확률 신뢰도, 적용 범위 진단을 검토한다.
7. 실행 결과를 JSON, 지표·예측 CSV, 시각화 PNG로 내려받는다. 원자료·실험기록과 함께 별도 보관한다.

실행 기록은 업로드한 데이터와 당시 조건에 관한 것이다. 이후 프로젝트 또는 endpoint를 바꾸었을 때 과거 결과를 현재 선택의 결과로 오인하지 않아야 한다.

## 3. CSV 스키마 A: 이미 생성한 예측 평가

UTF-8 CSV의 첫 행에 아래 열 이름을 사용한다. 입력은 최대 2 MB, 1–2,000행이며 모든 행의 열 수가 헤더와 같아야 한다. 중복/빈 열 이름과 잘못된 인용부호 등 잘못된 CSV는 거부한다. 빈 데이터 행은 건너뛴다. 정답 또는 확률이 빠진 행을 조용히 제외하지 않는다.

| 열 | 필수 | 의미·제약 |
|---|---|---|
| `sample_id` | 예 | 비어 있지 않은 고유 표본 ID. 같은 CSV에서 중복 불가 |
| `group_id` | 예 | 서로 종속될 수 있는 행을 묶는 ID. 빈 값 불가 |
| `y_true` | 예 | 사전에 정의한 정답. 정수 `0` 또는 `1` |
| `probability` | 예 | `y_true=1`일 확률. 유한한 수치, `0` 이상 `1` 이하 |

```csv
sample_id,group_id,y_true,probability
P001,compound_A,1,0.88
P002,compound_B,0,0.12
P003,compound_C,1,0.41
P004,compound_D,0,0.67
P005,compound_E,1,0.73
P006,compound_F,0,0.25
```

위 값은 열 형식 설명을 위한 **가상 예시**이며 실제 화합물이나 독성 자료가 아니다. 소수 행에서 얻은 수치는 성능의 신뢰성 근거가 될 수 없다. 외부 모델의 개발/튜닝에 이 자료가 사용되지 않았는지는 업로드만으로 확인할 수 없으므로 사용자가 독립성 근거를 제공해야 한다. `probability`는 양성 확률이어야 하며, 단순한 서열 점수나 음성 확률을 그대로 넣으면 Brier score와 reliability 결과를 해석할 수 없다.

## 4. CSV 스키마 B: 수치 설명자로 ML 모델 비교

| 열 | 필수 | 의미·제약 |
|---|---|---|
| `sample_id` | 예 | 비어 있지 않은 고유 ID. 전체 자료에서 중복 불가 |
| `group_id` | 예 | 사용자가 정한 독립성 단위. 한 그룹은 train 또는 test 한쪽에만 존재 |
| `y_true` | 예 | 정수 `0` 또는 `1` |
| `partition` | 예 | 사전에 지정한 `train` 또는 `test` |
| `x_*` | 하나 이상 | 사용자가 준비한 수치 설명자. 예: `x_mw`, `x_logp`. 빈 값은 결측으로 허용; 문자값·무한대는 불가 |

```csv
sample_id,group_id,y_true,partition,x_descriptor_a,x_descriptor_b
S001,scaffold_A,0,train,0.10,0.22
S002,scaffold_A,1,train,0.81,0.79
S003,scaffold_B,0,train,0.19,0.18
S004,scaffold_B,1,train,0.74,0.85
S005,scaffold_C,0,train,0.25,0.31
S006,scaffold_C,1,train,0.91,0.72
S007,scaffold_D,0,test,0.17,0.29
S008,scaffold_D,1,test,0.78,0.77
S009,scaffold_E,0,test,0.28,0.14
S010,scaffold_E,1,test,0.87,0.83
```

이 역시 **가상 형식 예시**다. `scaffold_A` 등은 사용자가 부여한 문자열이며 앱이 화학구조나 골격을 계산해 검증한 값이 아니다. 시험계가 다른 assay 값·종·노출시간·정답 정의를 같은 endpoint라는 이유만으로 합치지 않는다.

현재 작업 범위는 최대 **2,000행, 64개 설명자**다. train에는 두 클래스가 필요하고 각 클래스가 최소 3개의 개발 그룹에 걸쳐 있어야 한다. 모델 선택에는 train 내 **3-fold StratifiedGroupKFold**를 사용하며 각 학습/검증 fold에 두 클래스가 필요하다. 자료의 그룹·클래스 구성으로 이를 만들 수 없으면 분석을 중단하고 표본 설계를 검토한다. test 또는 예측 검증 CSV가 한 클래스뿐이면 기술통계는 표시하되 AUROC/AP 등 분별 지표는 계산 불가 사유와 함께 남긴다. 같은 `group_id`가 train/test에 걸치거나 train에서 전부 결측인 설명자가 있으면 거부한다. 설명자 값이 완전히 같은 행의 train/test 중첩은 건수와 경고를 제공한다. 거친 설명자에서의 우연한 동일값도 있으므로 이 경고만으로 동일 화합물이라고 단정하지 않는다.

## 5. 그룹, 누출 방지, 모델 선택

그룹 기준은 compound, scaffold, study, donor 중 실제 COU에 맞게 선언한다. 동일 화합물의 여러 well·반복 측정이 서로 독립인 것처럼 분할되지 않도록 한다. 그룹 ID가 다르더라도 실제 동일 화합물·구조·연구에서 파생된 자료라면 누출이 있을 수 있다. 앱은 이를 외부 자료와 대조해 증명하지 않는다.

ML 비교는 다음 순서를 지킨다.

1. 사용자가 지정한 test partition을 모델 선택에서 분리한다.
2. train의 그룹 교차검증 안에서만 중앙값 결측치 대치, 필요한 스케일링, 하이퍼파라미터 비교를 수행한다. 검증/test의 분포로 대치값이나 스케일을 계산하지 않는다. 특정 fold의 학습 부분에서만 완전히 결측인 설명자는 열을 유지하면서 0으로 대치한다.
3. 각 후보와 설정의 **교차검증 Average Precision(AP)**으로 최적 모델을 정한다. Dummy 기준모델도 함께 표시한다.
4. 선택을 마친 뒤 train으로 재학습하고 고정된 test에서 각 모델의 진단 결과를 표시한다. test 성능을 보고 승자를 다시 고르는 절차가 아니다.

AP는 정밀도-재현율 곡선의 계단형 정의를 사용하는 **Average Precision**이다. PR 곡선의 사다리꼴 적분값과 같은 지표라고 표시하지 않는다. CV 평균 AP가 같으면 Dummy를 우선하고 이후 요청한 모델 순서로 결정한다. CV 표준편차는 95% 신뢰구간이 아니다. 여러 알고리즘을 실행했다는 사실 자체는 생물학적 타당성이나 높은 검증 수준의 증거가 아니다.

## 6. 지표와 그림 해석

| 결과 | 해석·주의점 |
|---|---|
| 혼동행렬 TP/TN/FP/FN | `probability >= threshold`를 양성으로 분류한 원시 건수. 양성 정의와 분모를 함께 확인 |
| 민감도·위음성률(FNR) 및 신뢰구간 | 유해한 양성을 놓치는 정도. 위음성이 관측되지 않아도 위험이 0이라고 결론 내릴 수 없음 |
| 특이도·PPV·NPV | 클래스 비율과 평가 집단에 의존. 실제 사용환경의 유병률/양성 비율로 보장되지 않음 |
| Wilson 구간 | 행이 독립인 비율 추정에 사용. 같은 그룹의 반복행을 독립 표본으로 오인하지 않기 |
| 그룹 bootstrap 구간 | 반복행이 있으면 그룹 전체를 재표본화해 의존성을 반영. 그룹이 적거나 클래스가 부족한 재표본에서는 구간이 불안정하거나 계산 불가할 수 있음 |
| AUROC·AP | 순위 분별력. AP는 양성 비율과 함께 확인. 한 클래스만으로 두 지표의 적합성을 주장하지 않기 |
| Brier score·log loss·ECE·reliability plot | 확률과 관측 양성률의 일치 정도. ECE/reliability는 동일 폭의 10개 bin을 사용. 낮은 표본수·bin 선택에 민감하며 그림이 좋다는 이유만으로 보정 검증 완료로 간주하지 않음 |
| train 범위 OOD 진단 | test 설명자가 train의 변수별 최소–최대 범위를 벗어나는지 확인. 다변량 분포·화학 유사성·기전·생물학적 적용영역을 증명하지 않음 |

`predict_proba`의 출력이 있다는 사실은 calibration이 입증됐다는 뜻이 아니다. 이 워크벤치는 보정된 확률을 자동 보장하지 않는다. train 최소–최대 범위 안에 있더라도 부적합한 화학구조나 시험계일 수 있으므로 **화학적 applicability domain 판정**이라고 부르지 않는다.

동일 그룹 반복행의 지표는 행 수준의 성능을 요약할 수 있지만 그룹 수와 독립성 수준을 함께 보고해야 한다. 계산 불가를 0점이나 100%로 치환하지 않는다. 과도한 해석을 막기 위해 오류·경고·누락 지표를 보고서에 남긴다.

현재 구간은 **95% 진단용 신뢰구간**이다. bootstrap 재표본 수는 100–1,000회(기본 200), seed는 0–4,294,967,295 범위의 정수다. 구간 산출에는 요청 재표본의 80% 이상이면서 최소 20개의 유효 값이 필요하다. 구간 양 끝이 같은 퇴화 bootstrap 구간은 보고하지 않고 사유를 남긴다. 단일 그룹만 있으면 bootstrap 구간을 추정할 수 없다. 독립 그룹 10개 미만 또는 각 클래스 5행 미만의 경고는 **제품의 희소자료 진단 규칙**이며 FDA 합격/불합격 기준이 아니다.

## 7. 자료·실행 메타데이터와 내보내기

실제 자료에는 최소한 다음 기록이 필요하다.

- 프로젝트 ID와 endpoint, 데이터셋 버전, 정답 근거의 문헌/데이터/시험기록 식별자.
- COU: 어떤 물질군·시험계·노출조건·의사결정을 위해 모델을 쓰는지, `1`과 `0`이 무엇을 뜻하는지.
- grouping 단위와 그 근거, train/test를 정한 방법 및 개발자료와 독립인 이유. 외부 예측이면 모델 버전과 생성 절차.
- 설명자의 의미·단위·계산 소프트웨어·버전·시점. label 또는 test 결과를 통해 만든 설명자는 제외.
- 실험의 세포/기증자·시설·배치·노출시간·대조군·반복 관계와 reference label의 종/시험법. 서로 다른 근거 수준은 구분.
- 실행 모드, 임계값, seed, 모델과 설정, 교차검증 방식, 선택 지표, 데이터 지문, 패키지 버전, 실행 시각, 경고 및 분석 한계.

UI가 요구하는 필수 메타데이터와 보고서에 함께 보관할 연구 상세기록을 구분한다. 입력한 출처나 그룹 선언의 진위가 앱에서 자동 검증되는 것은 아니다. 합성 예제의 결과에는 합성 자료 표기를 유지한다.

프로젝트에는 분석 기록을 최대 20개 보관한다. 한도에 도달하면 새 분석을 거부하며 과거 기록을 자동 삭제하지 않는다. 프로젝트 JSON을 내보내고 새 검토 프로젝트에서 추가 분석한다. 결과에는 분석 코드 지문과 소프트웨어 버전을 함께 남긴다. log loss 계산의 0/1 확률은 수치 안정성을 위해 기계 정밀도 경계로 제한하며, 원래 예측값은 변경하지 않는다.

내보내기 파일은 `validation_<run_id>.json`(설정·출처·결과·한계), `metrics_<run_id>_<model_id>.csv`, `predictions_<run_id>_<model_id>.csv`, `validation_<run_id>_<model_id>.png`다. 모델 비교 화면에서는 선택한 모델의 CSV/PNG를 내려받으며 JSON에는 전체 실행 결과가 포함된다. PNG는 Pillow로 작성하며 Matplotlib을 요구하지 않는다. PNG만 따로 배포하면 출처와 분석 조건이 빠질 수 있으므로 JSON/CSV와 함께 검토한다. 내보낸 자료는 별도 분석 산출물이며 기존 ModelCard의 검증 승인이나 R0–R5 변경 근거로 자동 등록되지 않는다.

## 8. FDA/OECD 근거와 공학적 구현의 구분

아래 상태는 2026-12-14 공식 페이지 기준이다. 가이던스와 OECD 권고는 특정 법령이 인용된 경우를 제외하면 모든 분석법을 일률적으로 요구하는 법적 의무가 아니다.

| 출처·상태 | 문서가 제시한 방향 | 이 워크벤치의 적용·한계 |
|---|---|---|
| [FDA General Considerations for the Use of NAMs in Drug Development](https://www.fda.gov/regulatory-information/search-fda-guidance-documents/general-considerations-use-new-approach-methodologies-drug-development), 2026-03, **Draft / Not for implementation** | COU, 인체 생물학 관련성, 기술특성, fit-for-purpose. 통계 판정기준·민감도/특이도·배치/기증자 변동·대조물질과 한계 설명 | 데이터와 분류 성능 검토를 돕는다. 인체 관련성·실험의 재현성 전체를 분류 지표로 대체하지 않음 |
| [FDA AI in Regulatory Decision-Making for Drug and Biological Products](https://www.fda.gov/regulatory-information/search-fda-guidance-documents/considerations-use-artificial-intelligence-support-regulatory-decision-making-drug-and-biological), 2025-01, **Draft / Not for implementation** | COU·모델 영향과 오판 결과에 비례한 신뢰성 계획. 독립 test, 성능/CI, calibration 설명, 버전·변경관리 | 그룹 분할·train-only 처리·CI·출처 기록은 구현 선택. 모든 ML 기법의 사용을 FDA가 요구한다는 의미가 아님 |
| [OECD (Q)SAR Assessment Framework 제2판](https://www.oecd.org/en/publications/q-sar-assessment-framework-guidance-for-the-regulatory-assessment-of-quantitative-structure-activity-relationship-models-and-predictions-second-edition_bbdac345-en.html), 2024-11-15, 발행된 Report No.405 | 모델 검증과 개별 예측의 적합성을 구분. 입력 정확성·적용영역·신뢰성·목적 적합성. 보편적인 합격 수치 미제시 | 변수별 범위 진단은 적용영역 평가의 일부 진단에 불과함. 모델·예측의 규제 적합성을 자동 인증하지 않음 |
| [OECD GIVIMP 제2판](https://www.oecd.org/en/publications/guidance-document-on-good-in-vitro-method-practices-givimp-second-edition_5ba6777b-en.html), 2025-12-15, 발행된 Report No.421 | 시험계·SOP·대조군·독립실험·검정력·시설 내/시설 간 재현성·자료 추적성 | 행 수를 생물학적 독립 반복수로 간주하지 않음. 원자료·실험 QC가 필요하며 ML 비교만으로 GIVIMP 준수를 선언하지 않음 |
| [FDA Qualification Process for Drug Development Tools](https://www.fda.gov/regulatory-information/search-fda-guidance-documents/qualification-process-drug-development-tools-guidance-industry-and-fda-staff), 2020-11, **Final Level 1 Guidance** | 도구와 특정 COU에 대한 공식 qualification 절차 | 자체 validation 결과와 FDA qualification은 별도. 공식 결정 없이 FDA 적격성 인정 표기 불가 |

3-fold 그룹 CV, 중앙값 대치, Logistic/RF/Gradient Boosting의 선택, CV AP를 이용한 모델 선택, Wilson/그룹 bootstrap, ECE 및 최소–최대 범위 진단은 이 제품이 선택한 **공학적 방법**이다. 이 목록이나 고정 성능 임계값을 FDA의 보편적 필수 요건이라고 설명하지 않는다. 실험계와 endpoint에 맞는 외부 검증·전문가 검토·해당 규제 경로의 판단이 추가로 필요하다.

## 9. 의존성과 재현 가능한 실행 환경

직접 의존성은 `numpy>=1.26,<3`, `scipy>=1.11,<2`, `scikit-learn>=1.5,<2`다. Python 3.11–3.14에서 각 Python 버전과 호환되는 조합을 resolver가 선택하며, 이 범위는 모든 버전의 임의 조합을 보장하는 잠금 파일이 아니다. Streamlit 범위는 유지한다. 실제 실행 환경의 패키지 버전을 분석 결과에 보관한다.

- [NumPy 1.26 공식 릴리스 설명](https://numpy.org/doc/1.26/release/1.26.0-notes.html)은 Python 3.9–3.12 지원과 3.12 지원 추가를 명시한다.
- [SciPy 공식 toolchain 표](https://docs.scipy.org/doc/scipy/dev/toolchain.html)는 1.11 계열의 최신 patch가 Python `>=3.9,<3.13`을 지원함을 설명한다. [1.11.2 릴리스 설명](https://docs.scipy.org/doc/scipy/release/1.11.2-notes.html)부터 Python 3.12 wheel을 제공한다. 초기 patch가 동일 범위를 모두 지원한다고 가정하지 않는다. NumPy 2 계열과 조합할 때는 호환되는 더 최신 SciPy가 필요하다.
- [scikit-learn 공식 설치 설명](https://scikit-learn.org/stable/install)은 1.4/1.5의 Python 3.9–3.12 지원을 정리한다. [1.5 설치 설명](https://scikit-learn.org/1.5/install.html)은 NumPy/SciPy 런타임 의존성을 제시한다. 이 기능은 scikit-learn의 Matplotlib 기반 Display API를 사용하지 않고 Pillow PNG를 작성한다.

패키지 버전만 기록해도 실험 재현성이 입증되는 것은 아니다. 원자료, 분할, 전처리, 설정, seed와 근거 기록을 함께 유지한다.
