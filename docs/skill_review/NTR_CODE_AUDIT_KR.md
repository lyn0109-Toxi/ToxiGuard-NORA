# NTR v0.19.0 코드 감사 — 스킬 적용을 위한 실제 개선 범위

로컬 소스의 `VERSION=0.19.0`, `pyproject.toml` 및 아래 모듈을 읽어 확인했다. 이번 작업은 코드·보존 산출물의 읽기 검토다. 전체 테스트, 모델 재학습, 실제 브라우저·배포 앱 재검증, 로그인 제공자 연결은 실행하지 않았다. 따라서 과거 CI의 테스트 통과 수를 이번 실행 결과로 재사용하지 않으며, 소프트웨어 통과를 독성학적 타당성으로 해석하지 않는다.

**판단:** NTR에는 이미 상당한 근거 추적·검토 경계가 있다. 우선순위는 이를 다시 만드는 것이 아니라, 고객이 이해하는 시연 흐름과 과학적 검증 수준을 연결하고 그 경계를 회귀 테스트로 지키는 것이다. 첫 수직 기능으로는 **LY-03 전용 SIMULATION 미팅 모드**가 적합하다. 다만 실제 신약의 안전성이나 임상 진입을 확인해 주는 기능으로 제시할 수는 없다.

## 이미 구현된 것과 남은 것

| 영역 | 현재 확인한 구현 | 남은 일 또는 해석 한계 | 코드 근거 |
|---|---|---|---|
| 근거 의미 분리 | 선정·제외 조건, 계획, 미확보, 규제 참고, 약리, 보고된 관찰을 분리한다. 원문과 규칙 버전을 보존한다. | 정규식 기반 라우팅이다. 독성학자의 인과·유해성 판단은 아니다. 혼합 문장, 부정·조건·인용, 한영 표현의 독립적인 전문가 평가가 필요하다. | [evidence_semantics.py:96](../../nora/evidence_semantics.py#L96), [evidence_semantics.py:130](../../nora/evidence_semantics.py#L130) |
| 구조화 참고근거 | 정확한 스키마, 물질명/별칭 경계, 최대 32출처·128관찰·1MB, 유한 수치·단위·출처 ID, HTTPS를 검사한다. 가져오기는 승인이나 R역할 승격을 하지 않는다. | 같은 이름이 화학적 동일성을 입증하지 않는다. 정성적 참고관찰의 수치가 바로 독성 역치로 채택되는 경로도 의도적으로 없다. | [case_evidence_service.py:45](../../nora/case_evidence_service.py#L45), [case_evidence_service.py:136](../../nora/case_evidence_service.py#L136) |
| 공통 사례 데이터 | 화면·고객 보고서가 같은 `CaseSummary`를 사용한다. 출처·요약 해시, 등록 정보/관찰/약리/미확정 수치, 실제 문서 수·연구 ID 수를 구분한다. | 구조화 출처에는 원문 파일 해시가 비어 있다. 요약 해시는 데이터 변경 탐지이며 출처 진실성, 전자서명, 전문가 승인을 입증하지 않는다. | [case_summary.py:83](../../nora/case_summary.py#L83), [case_summary.py:122](../../nora/case_summary.py#L122), [case_summary.py:157](../../nora/case_summary.py#L157) |
| 정량 독성 추출 | 명시적인 metric–value–unit 결합과 시험 맥락을 추출한다. 프로토콜·예시/가상 수치를 실측값으로 채택하지 않는다. 약리 IC50와 독성 IC50를 구분한다. | NOAEL을 LD50나 무소견 서술로 계산하지 않는다. 사람 안전용량도 만들지 않는다. 이 제한을 완화해 숫자 카드를 채워서는 안 된다. | [toxicology_data.py:336](../../nora/toxicology_data.py#L336), [evidence_semantics.py:78](../../nora/evidence_semantics.py#L78) |
| 검토/평가 경계 | 근거 변경을 snapshot에 포함하고 전문가 검토의 현재성·출처·SHACL 검증을 확인한다. 화면도 이전 결과의 snapshot 불일치를 숨긴다. | 검토자 이름을 기록하는 기능 자체가 독립 전문가 검토의 수행·자격이나 규제 수용을 보장하지 않는다. | [assessment_service.py:42](../../nora/assessment_service.py#L42), [assessment_service.py:239](../../nora/assessment_service.py#L239), [streamlit_app.py:367](../../streamlit_app.py#L367) |
| 고객 보고서 | 장기·관찰/수치·계획·준비상태/출처의 4쪽 PNG/PDF와 JSON/CSV가 있다. 변경 시 준비한 PDF를 무효화하고 글꼴 오류 시 JSON/CSV로 복구한다. | 고객용 주 화면은 정적 PNG다. 긴 문장은 줄 수 제한으로 줄인다. 화면에서 잘린 핵심 조건·한계가 전체 JSON에만 남는지 실제 시각 검수가 필요하다. | [customer_case_workbench.py:26](../../nora/customer_case_workbench.py#L26), [customer_case_workbench.py:139](../../nora/customer_case_workbench.py#L139), [customer_case_reports.py:249](../../nora/customer_case_reports.py#L249) |
| 애니메이션 | 장기 대시보드에는 APNG 재생과 reduced-motion 정적 대체가 있다. APNG는 4프레임의 유한한 설명이며 모든 프레임에 값을 남긴다. | ‘애니메이션 미구현’은 부정확하다. 미완료 범위는 LY-03의 가상 수치·의사결정 장면을 일관된 고객 미팅 화면에서 제어·재생하는 기능이다. | [toxicology_dashboard.py:184](../../nora/toxicology_dashboard.py#L184), [toxicology_visuals.py:498](../../nora/toxicology_visuals.py#L498), [toxicology_visuals.py:523](../../nora/toxicology_visuals.py#L523) |
| 공개/비공개 | 공개 데모는 익명 세션별 DB를 사용한다. 비공개 OIDC는 설정·issuer·subject·토큰 시간 실패 시 접근을 차단하고 공유 모드로 후퇴하지 않는다. | 사용자의 ‘공개 데모 유지, 비공개 로그인 별도 설정’과 부합한다. 실제 IDP handshake, 조직 RBAC, 암호화·보존·백업은 별도 배포 검증 범위다. 이 감사에서 기밀 고객자료 투입 준비 완료를 확인하지 않았다. | [access_workbench.py:14](../../nora/access_workbench.py#L14), [access_workbench.py:59](../../nora/access_workbench.py#L59), [access_control.py:58](../../nora/access_control.py#L58) |

## 구조 기반 예측: 현재 숫자가 허용하는 주장

12개 전임상 검토 영역 중 구조 예측 모델이 있는 것은 **간·심장·신장 3개**다. 나머지는 `not_assessed`다. 현재 계산 경계는 지원 원소를 사용하는 탄소 포함 소분자, 분자량 1,200 이하·heavy atom 150 이하이며 라디칼/지원 범위 밖 구조 등에는 추론하지 않는다. 예측이 없다는 표시는 독성 0을 뜻하지 않는다. [structure_prediction.py:29](../../nora/structure_prediction.py#L29), [structure_prediction.py:353](../../nora/structure_prediction.py#L353)

다음은 **현재 패키지에 보존된 내부 holdout 값**이다. 이번 감사에서 재계산한 성능이 아니다. 임계값은 모두 0.5이고, 신뢰구간은 scaffold 그룹을 단위로 한 진단용 95% bootstrap 구간이다.

| 모델/학습 라벨 | 내부 test 구조 수 | AUROC (95% CI) | 민감도 | 특이도 | FPR | Brier | 상태 |
|---|---:|---:|---:|---:|---:|---:|---|
| 간 / DILIrank 2.0 임상 concern | 137 | 0.703 (0.618–0.891) | 98.9% | 6.4% | 93.6% | 0.204 | limited_internal_benchmark |
| 심장 / DICTrank 2023 임상 concern | 156 | 0.705 (0.626–0.825) | 99.1% | 4.7% | 95.3% | 0.183 | limited_internal_benchmark |
| 신장 / DIRIL 2024 참조 라벨 | 59 | 0.638 (0.502–0.887) | 61.3% | 57.1% | 42.9% | 0.242 | internal_benchmark_only |

수치 근거: [liver_model_card.md:11](../../assets/structure_models/liver_model_card.md#L11), [cardiac_model_card.md:11](../../assets/structure_models/cardiac_model_card.md#L11), [kidney_model_card.md:11](../../assets/structure_models/kidney_model_card.md#L11). 모델 JSON의 `holdout_metrics`도 대조했다.

간·심장은 대부분을 양성으로 분류하므로 높은 민감도만으로 ‘독성을 잘 맞힌다’고 주장하기 어렵다. 신장은 작은 test와 넓은 구간이 문제다. 이 수치를 본 뒤 같은 holdout에 맞춰 임계값을 조정하면 그 집합은 더 이상 미사용 최종 검증 집합이 아니다.

이미 train/calibration/test의 scaffold·parent-family 분리, train-only 모델 선택, 별도 calibration partition의 sigmoid 보정, raw·보정·train-prior baseline 비교가 있다. 따라서 ‘교차검증과 calibration을 새로 넣자’는 진단은 부정확하다. 남은 것은 독립 외부 검증, 새로운 화학공간·노출·시험계에서의 전이성 검토, 사용 목적에 맞춘 사전 판정 기준이다. sigmoid 보정과 작은 ECE가 개별 신약의 확률 calibration을 확립하지는 않는다. 코드는 `individual_confidence=not_quantified`, `probability_interval=None`을 명시한다. [build_structure_models.py:99](../../scripts/build_structure_models.py#L99), [build_structure_models.py:140](../../scripts/build_structure_models.py#L140), [structure_prediction.py:372](../../nora/structure_prediction.py#L372)

UI 상세정보에도 이런 제한은 있으나, 숫자를 JSON으로 펼치는 방식이 많다. 오탐률·미평가·외부검증 미완료·개별 신뢰도 미산출을 첫 비주얼에 직접 표시하는 개선이 필요하다. 정확도처럼 보이는 ‘신뢰도 90%’를 구조 유사도나 분류 점수로 대체 생성해서는 안 된다. [structure_prediction_workbench.py:106](../../nora/structure_prediction_workbench.py#L106)

## 우선순위 5개

### 1. LY-03 SIMULATION 미팅 모드 — 첫 사용자 수직 기능

**사용자 상황:** 고객 미팅에서 ‘물질 → 장기별 관찰 → 가상 NOAEL의 시험 범위 → 노출 공백 → 추가 NAM 질문 → 검토 가능한/불가능한 결론’을 앱 안에서 순서대로 보여주고 촬영한다.

**현재 근거:** 가상 프로젝트·7개 문서·장면·예시 수치·UI rehearsal은 이미 있다. 현재 명세는 가상 독성값 추출을 0으로 기대하고, 숫자 카드는 별도 simulation renderer가 필요하다고 정확히 기록한다. 이 제한을 우회하려고 SYNTHETIC 헤더를 지워서는 안 된다. [LY03_SCIENTIFIC_PRODUCTION_CASE.json:328](../ly03_video/LY03_SCIENTIFIC_PRODUCTION_CASE.json#L328), [build_ly03_fixture.py:184](../ly03_video/build_ly03_fixture.py#L184), [verify_ly03_fixture_ui.py:35](../ly03_video/verify_ly03_fixture_ui.py#L35)

**변경:** 실제 근거 projection과 별개인 명시적 simulation 데이터 타입·장면 컨트롤러·미팅 뷰를 만든다. `재생/정지/이전/다음`, 장기별 간단한 수치 그래프, 항상 보이는 ‘가상 데이터’ 표시, 원문/조건 드릴다운, 정적 내보내기를 제공한다. 필요한 상태/뷰 모듈 분리도 이 한 기능에서 시작한다.

**수용 기준:** 모든 프레임·정적 대체·PNG/PDF/JSON에 simulation 표시가 남는다. 가상 NOAEL은 ‘rat/oral/28일/해당 시험’ 범위를 항상 붙인다. donor 3과 기술 well 9를 독립 n으로 혼동하지 않는다. 사람 유리 Cmax 미확보 시 비율·사람 안전용량을 만들지 않는다. 재생/전환/내보내기 전후 실제 assertion 승인·전문가 검토·R역할·저장된 평가 결과가 바뀌지 않는다. CKD-508 실제 공개 사례를 연달아 열었을 때 가상 상태가 남지 않는다. 실제 브라우저에서 정지·reduced-motion·작은 화면·촬영 장면을 확인한다.

**과학 한계:** 이야기 전달과 제품 동작의 검증이다. 가상 데이터는 모델·시험법의 생물학적 검증 자료가 아니다. 임상 등록번호나 ‘안전/진입 승인’을 만들어서는 안 된다.

### 2. Streamlit 상태 전이를 모듈 계약으로 고정

**사용자 상황:** 물질 검색 → 근거 수정 → 장기 전환 → 저장 프로젝트 열기 → 결과/보고서 내보내기에서 이전 물질의 위젯·결과가 남거나 탐색이 멈추는 문제를 예방한다.

**현재 근거:** 엔트리포인트가 2,790줄이다. `_assessment_form`은 1,666–2,158줄이며 UI, 입력 검증, 저장, 무효화가 한 파일에서 맞물린다. 현재도 세대별 캐시, 저장소 경계, 위젯 정리, pending navigation, snapshot 무효화는 구현되어 있다. [streamlit_app.py:305](../../streamlit_app.py#L305), [streamlit_app.py:353](../../streamlit_app.py#L353), [streamlit_app.py:403](../../streamlit_app.py#L403), [streamlit_app.py:1666](../../streamlit_app.py#L1666)

**변경:** 페이지 분할만 하지 말고 `프로젝트 열기`, `근거 변경`, `영역 전환`, `평가 실행`, `보고서 준비`의 명시적 command와 결과/무효화 계약을 먼저 정의한다. 순수 서비스가 다음 프로젝트 상태와 오류를 반환하고 Streamlit adapter가 이를 반영하게 한다. 전면 재작성 대신 LY-03/고객 미팅 흐름부터 이동한다.

**수용 기준:** 같은 사용자 시퀀스의 기존/분리 후 프로젝트 JSON과 평가 snapshot이 같다. 다른 물질·장기의 입력이 전이되지 않는다. 근거를 한 글자 바꾸면 이전 평가/준비 PDF는 재사용되지 않는다. 실패한 검색은 기존 근거를 지우지 않는다. 테스트는 내부 함수 호출 횟수보다 사용자에게 보이는 상태/산출물과 부작용을 검사한다.

**과학 한계:** 모듈 분리는 유지보수 개선이며 계산 규칙의 과학적 정당성을 높였다는 증거가 아니다. R0–R5 정책·가중치는 별도 변경 근거 없이 조정하지 않는다.

### 3. 독성학자 판정 코퍼스로 근거 의미·정량 문맥을 검증

**사용자 상황:** 문서 안 ‘간질환이면 제외’, ‘향후 hERG 측정’, ‘효능 IC50’, ‘보고된 무소견’, ‘실제 독성 관찰’이 섞여도 잘못된 장기 카드나 독성 수치로 요약되지 않아야 한다.

**현재 근거:** 회귀 테스트는 선정조건/미래계획/약리 IC50/원문 NOAEL/등록 문서/출처 집계 등의 좋은 예시를 포함한다. 다만 현재 라우터는 우선순위 정규식과 문장 분할이며 최대 160개 의미 단위를 처리한다. 한 단위에 선정조건과 실제 결과가 섞인 경우처럼 우선순위가 결과를 가릴 위험을 별도 평가해야 한다. 원문은 보존된다. [test_evidence_semantics_case.py:49](../../tests/test_evidence_semantics_case.py#L49), [test_evidence_semantics_case.py:94](../../tests/test_evidence_semantics_case.py#L94), [evidence_semantics.py:98](../../nora/evidence_semantics.py#L98), [evidence_semantics.py:133](../../nora/evidence_semantics.py#L133)

**변경:** 한영 원문·표·혼합 문장·부정/인용·종/경로/기간·단위·비교기호·반복 출처를 포함한 버전 고정 코퍼스를 만들고, 독성학자 2인의 독립 라벨과 불일치 adjudication을 보존한다. 검토용 개발 코퍼스와 미사용 평가 코퍼스를 분리한다. 오류가 규칙 수정으로 해결되지 않는 구간은 명시적으로 보류한다. LLM을 추가하더라도 출처 없는 자동 승인 경로로 사용하지 않는다.

**수용 기준:** 문장 종류별 precision/recall, 잘못된 독성 수치 채택률, 값/단위/종/경로/기간별 정확도, 출처 귀속 오류율, 보류율을 보고한다. 문서·구간을 독립 연구로 더하지 않는 기존 사례, 약리값/등록 인원/가상 수치의 독성값 승격 금지 회귀는 유지한다. 파싱이 제한에 걸렸다면 UI/보고서에 검토되지 않은 범위를 표시한다.

**과학 한계:** 텍스트 라벨 일치는 실험 품질, 인과관계, 유해성, 시험 대체의 적합성을 입증하지 않는다. 실제 NOAEL은 해당 시험의 유해성 판단과 용량군·노출·병리 등 원자료 검토가 필요하다.

### 4. 모델 성능과 후보물질 불확실성을 첫 비주얼에서 분리

**사용자 상황:** 신약 SMILES/SDF 입력 후 고객이 색깔·백분율을 ‘이 물질이 안전/독성이라는 확률’로 오해하지 않고 다음 근거 수집 결정을 한다.

**변경:** 장기 카드에 `모델 있음/없음`, `내부검증 수준`, `적용범위 진단`, `해당 모델의 FPR/FNR`, `개별 신뢰도 미산출`을 짧게 표시한다. 양성/음성은 ‘모델 분류’로 명명한다. 별도 과학 작업으로 사용 맥락·대상 화학공간·참조 기준·사전 최소 성능·보류 기준을 정하고 독립 외부 자료로 검증한다. 새 알고리즘 확대와 임계값 최적화는 별도 개발 자료에서 수행한다.

**수용 기준:** 간/심장의 높은 FPR와 신장 불확실성이 상세 JSON을 열지 않아도 보인다. 12개 영역을 모두 예측한 것처럼 보이지 않는다. 학습 구조·charge/tautomer family 재입력을 신규 외부 사례로 집계하지 않는다. 외부검증 보고서는 원자료 버전·분할/중복 감사·참조 라벨·표본 수·혼동행렬·구간·baseline·calibration을 포함한다. 점수에서 NOAEL·사람 용량·R역할이 생성되지 않는다.

**과학 한계:** 외부 자료 확보 전에는 ‘검증 완료 신약 독성 예측’이라는 주장을 추가할 수 없다. 성능 비교는 용도·양성 기준·독립 단위가 일치해야 한다. 데이터가 없으면 confidence를 디자인으로 채우지 않는다.

### 5. CI를 변경 위험과 사용자 산출물에 맞춘 검증 증거로 정리

**사용자 상황:** UI/폰트/의존성/데이터 규칙 수정 후 고객용 보고서가 깨지거나 CI는 통과했는데 실제 브라우저 동작·배포 버전이 다른 경우를 줄인다.

**현재 근거:** Python 3.11–3.14 matrix에서 컴파일, 샘플 재현, repository guard, 사이트 검증, unittest, stub smoke 및 별도 사례/비주얼 검증을 실행한다. 고객 컴포넌트 AppTest는 수치 변경→PDF 무효화, 한영 전환, 지원하지 않는 문자에 대한 fallback, 승인/R역할 비변경을 이미 확인하도록 작성되어 있다. [ci.yml:1](../../.github/workflows/ci.yml#L1), [validate.py:50](../../scripts/validate.py#L50), [verify_customer_case_ui.py:31](../../scripts/verify_customer_case_ui.py#L31)

**남은 범위:** 현재 workflow에는 중복 실행 취소·캐시·명시적 timeout·실패 산출물 업로드가 없다. 주 검증 스크립트는 Markdown 요약을 만든다. AppTest는 실제 브라우저의 레이아웃·폰트 raster·APNG 정지/재생·다운로드 파일 내용을 모두 입증하지 않는다. LY-03 rehearsal 역시 스스로 ‘실험 검증이나 browser recording 검증 아님’이라고 범위를 적었다. [validate.py:68](../../scripts/validate.py#L68), [verify_ly03_fixture_ui.py:59](../ly03_video/verify_ly03_fixture_ui.py#L59)

**변경:** 빠른 변경 검증과 전체 호환성 검증을 구분하되 출처/모델/평가 경계의 필수 검증은 우회하지 않는다. 커밋·앱/규칙/온톨로지/모델/자료/환경 해시를 넣은 JSON 검증 manifest와 JUnit·실패 로그·대표 PNG/PDF를 artifact로 보존한다. 실제 브라우저의 대표 고객 흐름을 소수 선정하고 정적/모션·한영·긴 물질명·작은 화면을 시각 검수한다. 공개 세션 격리·비공개 설정 누락 차단도 릴리스 수용 항목으로 유지한다.

**수용 기준:** 같은 커밋의 재실행 증거를 기계적으로 비교할 수 있고 실패 테스트/브라우저 단계/보고서 파일을 바로 찾는다. PNG/PDF/JSON/CSV의 물질·단위·조건·출처·요약 digest가 동일하다. 보고서의 핵심 조건과 한계가 잘리지 않는지 실제 렌더링에서 확인한다. 배포 후에는 공개 비기밀 fixture로 버전·탐색·대표 보고서만 확인한다.

**과학 한계:** ‘478 tests PASS’ 같은 소프트웨어 결과와 ‘독성학 검증 통과’는 별도 상태로 표시한다. 합성 fixture·UI replay·모델 수치 재현은 새로운 물질의 독성 확인, NAM 시험법 검증, 규제기관 수용을 대체하지 않는다.

## 적용 순서와 완료의 정의

첫 변경은 **LY-03 장면 하나를 입력→표시→정지/재생→정적 내보내기→경계 회귀까지 완주**하도록 한다. 이 과정에서 필요한 상태 전이와 renderer 계약만 분리한다. 이후 의미 코퍼스와 모델 외부검증은 데이터·전문가가 필요한 독립 작업으로 진행한다. 대규모 코드 이동, 스킬 전체 설치, 알고리즘 수 추가를 먼저 완료 기준으로 삼지 않는다.

완료는 고객이 ‘무엇을 관찰했고, 어떤 조건의 숫자이며, 무엇을 모르고, 어떤 질문을 다음 시험으로 확인할지’를 비주얼에서 이해하면서도 실제 자료와 가상 자료·모델 점수·전문가 검토·R0–R5가 섞이지 않는 상태다.
