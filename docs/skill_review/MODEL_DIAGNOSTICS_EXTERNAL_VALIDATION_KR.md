# 모델 진단 비주얼과 독립 외부검증 준비 경로

구조 예측을 실행하거나 저장 결과를 열면, 2D 구조보다 먼저 **모델 분류와 검증 수준** PNG가 보인다. 12개 영역 중 모델이 있는 간·심장·신장 3개만 표시하고, 나머지 9개는 미평가로 남긴다. 지원하지 않는 입력·모델 로딩 실패는 3개에서도 미평가가 된다.

비주얼은 모델 분류·점수, 내부 test n, FPR/FNR, AUROC, 적용범위 진단과 ‘외부검증 미확립·개별 신뢰도 미산출’을 같은 화면에 표시한다. FPR은 참조 음성 중 오탐 비율이며 FNR은 참조 양성 중 누락 비율이다. 후보물질의 손상 확률이나 신뢰도가 아니다. 기존 모델 가중치·임계값·계산 엔진은 변경하지 않았다.

`nora.model_diagnostics.build_model_diagnostics(report)`가 저장된 예측 report에서 읽기 전용 projection을 만든다. 화면 PNG, 12개 영역 표, 선택 가능한 PNG/JSON/CSV 다운로드는 동일 projection을 사용한다. PNG의 `ntr_model_diagnostics` 메타데이터와 JSON에는 정확한 수치·구간·모델 식별자·해시를 보존한다. 새 진단을 보여주어도 assertion, 전문가 검토, 실측 NAM 입력이나 R0–R5는 바뀌지 않는다.

## 실제 데이터가 필요한 부분

현재 패키지의 세 모델은 **내부 benchmark 수준**이다. 간/심장의 고정 임계값 0.5에서 FPR은 각각 93.6%/95.3%다. 신장 test는 59개이며 AUROC 구간이 넓다. 높은 민감도, sigmoid 보정, 유사도 범위 안에 있다는 사실만으로 신규 NME의 독성·안전성·개별 확률을 확인할 수 없다. 현재 holdout을 보고 임계값을 다시 맞추지 않았다.

독립 외부검증을 위한 실제 원자료는 아직 제공되지 않았다. 새 경로는 준비·중복 감사·재현 가능한 통계 보고를 지원한다. 어떤 출력도 `external_validation_complete=true`를 만들지 않는다. 자료의 독립성, 라벨 정의의 적합성, 기관·시간·연구의 독립성, 원자료 품질과 용도에 맞춘 수용 기준은 별도 독성학 검토가 필요하다.

## 앱에서 준비하는 방법

구조 결과 아래 **독립 외부검증 준비 → 검증 준비파일·실행 방법 보기**에서 모델별 계획 JSON 양식과 CSV 헤더를 받는다. 앱은 공개 서버에서 실제 기밀 외부자료를 분석하지 않는다. 아래 분석은 적절한 비공개 로컬 환경에서 실행한다.

CSV 열과 순서는 다음과 같으며, 모든 행에 모든 값이 필요하다.

```csv
sample_id,group_id,smiles,y_true,source_id
```

`y_true`는 정답 정의에 따른 문자 `0` 또는 `1`만 허용한다. 미공개·미확인·자료 없음은 `0`이 아니다. `sample_id`는 고유 식별자, `group_id`는 독립 단위/상관된 집단의 식별자, `source_id`는 원자료를 찾을 수 있는 검토용 식별자다. technical replicate를 독립 화합물로 넣지 않는다. 동일 정규화 구조/charge–tautomer parent family는 한 행으로 정리하고 그 집계 근거를 보관한다. 서로 상관된 화합물·시험·donor는 적절한 공통 `group_id`를 사용한다. 독립 단위 선택을 도구가 증명하지는 않는다.

입력은 최대 2MB·2,000행이다. 열 추가/중복, 누락, 비정상 라벨, 단일 참조 클래스, 중복 ID는 차단한다. 평가 점수 CSV를 임의로 받지 않고 동결된 패키지 모델로 SMILES를 계산한다.

## 라벨을 보기 전에 계획 동결

```bash
python scripts/model_external_validation.py template --endpoint liver --output external_protocol_spec.json
python scripts/model_external_validation.py freeze --spec external_protocol_spec.json --output frozen_protocol.json
python scripts/model_external_validation.py evaluate --protocol frozen_protocol.json --csv external_reference_data.csv --output-dir external_review
```

첫 단계는 양식만 만든다. `REQUIRED:` 필드와 두 확인값이 남아 있으면 동결할 수 없다. 계획에는 용도/화학공간, 자료 출처·버전, 참조 표준, 양성·음성 라벨 정의, 독립성 근거, 책임 검토자를 적는다. 실제 라벨을 보지 않은 시점에 `labels_blinded_at_freeze`, `threshold_not_selected_using_evaluation_labels`를 사실에 맞게 선언한다. 소프트웨어 기능 검사에는 `data_kind=synthetic_software_fixture`를 사용한다.

동결 단계는 평가 CSV를 읽지 않는다. 현재 모델의 checksum·정확한 RDKit/정규화 정책과 함께 threshold=0.5, bootstrap=500, seed를 고정한다. 기존 파일은 덮어쓰지 않는다. 해시는 변경 탐지 수단이다. 전자서명, 외부 사전등록, 라벨 비열람 사실의 증명이 아니므로 해당 사실은 검토자가 별도 보존해야 한다. 모델이나 정책이 바뀌면 기존 계획으로 평가할 수 없다.

## 감사·계산·출력

계산 전 전체 입력을 정규화해 exact 구조, parent family, 입력 내 중복, 모델의 **train/calibration/test 전체** benchmark 중복을 검사한다. 하나라도 중복하면 `blocked_overlap`으로 기록하고 통계 계산을 하지 않는다. 해석 불가/지원 범위 밖으로 점수가 없는 행이 있으면 `blocked_unassessed_rows`로 기록하며 행을 조용히 제외하지 않는다. 점수가 존재하지만 유사도/설명자 적용범위 밖인 경우 전체 분석에 남기고 개수와 행별 상태를 기록한다. 따라서 범위 밖 후보를 숨긴 선택적 성능으로 보이지 않는다.

기존 `classification_validation.evaluate_binary_predictions`를 재사용해 혼동행렬, 민감도/특이도, FPR/FNR, AUROC/AP, Brier/log loss/ECE, ROC/PR/calibration bins와 진단용 95% CI를 계산한다. 같은 group의 행은 group cluster bootstrap 단위로 다루고, 독립 행의 비율은 기존 Wilson 구간 정책을 유지한다. 훈련자료 양성비율을 일정하게 출력하는 고정 baseline도 같은 평가 자료·그룹·임계값으로 계산한다. baseline 대비 점추정치 차이는 통계적 우월성 검정이 아니다. 외부 라벨로 재학습·calibration fitting·임계값 선택은 하지 않는다.

`external_review`에는 다음 파일이 생긴다.

- `report.json`: 계획/모델/입력/코드 해시, 행별 감사, metrics·구간·곡선·baseline·한계
- `identity_audit.csv`: 구조/parent-family/참조 라벨/출처/그룹/중복·범위 상태의 검토 표
- `review.md`: 검토 상태와 핵심 통계의 짧은 보고서

중복·미평가 차단 시 CLI 종료코드는 2다. 정상 계산은 종료코드 0이지만 **검증 승인/과학적 합격을 뜻하지 않는다**. 실제 자료의 상태는 `candidate_external_evaluation_requires_review`, 합성 자료는 `synthetic_software_check_only`다. 일반적인 오류에는 완료 보고서를 만들지 않는다.

## 검증 범위

새 테스트는 실제 패키지의 보존 metric과 PNG/표/JSON 동등성, 외부검증 미확립, 가상 후보 데이터의 UI 전환/내보내기, strict CSV, 계획 변경·모델 변경 거부, 내부 benchmark/parent-family 중복 차단, 미평가 행 비제외, 기존 통계·baseline 재사용, 덮어쓰기 방지를 검사한다. 합성 라벨·모의 점수로 경로를 검사한 결과는 모델의 새로운 생물학적 검증 결과가 아니다. 실제 독립 자료를 확보한 뒤 원자료·라벨·노출·화학공간·수용 기준 검토를 계속해야 한다.

구현 시 `/private/tmp/ntr-priority-venv/bin/python` 호환 환경에서 아래 targeted 검증을 실행했다. 전체 통합 검증과 배포는 별도 단계다.

- `python -B -m unittest discover -s tests -p 'test_model_diagnostics*.py' -v`: **11개 통과**. 실제 패키지 모델의 acetaminophen benchmark 중복 차단도 포함한다.
- `python -B scripts/verify_structure_prediction_ui.py`: **기존 9개 통과**. 실제 구조 모델 계산·SDF·한영 PNG·저장·프로젝트/평가 불변 경계를 확인한다.
- 한영 진단 PNG를 직접 렌더링해 수치·한글·영문 배치를 확인했다. 시각 검수용 후보 점수는 명시적인 소프트웨어 fixture이며 생물학적 검증 자료가 아니다.
