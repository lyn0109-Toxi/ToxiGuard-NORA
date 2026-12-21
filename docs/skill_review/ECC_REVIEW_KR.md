# ECC를 이용한 NTR 개선 방향 점검

검토일: 2026-12-21 UTC. 대상: 로컬 NTR v0.19.0과 사용자가 지정한 ECC 저장소. **앱 코드·의존성·CI·배포 설정을 변경하지 않은 설계 검토**다. ECC 설치, 훅·설치 스크립트 실행, MCP 추가, 지속 메모리 활성화, 외부 변경을 하지 않았다. 이 문서의 개선 제안은 구현·검증 완료를 뜻하지 않는다.

ECC는 소프트웨어 개발·검증 절차를 개선하는 데 유용하다. 독성 판정의 과학적 타당성, NAM 적격성, 규제 수용성은 별도의 자료와 전문가 검토가 필요하다. NTR에는 **근거 의미 평가, 출력 수치 정합성, 검증 증거 보존, 실제 브라우저 시각 검증**을 우선 적용하는 편이 효과적이다.

## 1. 검토한 원문과 고정 버전

ECC main을 GitHub API의 git ref로 조회하고 **58749dcbb288910eafe63fe521fe4180beb05596**에 고정했다. 아래 SKILL.md는 해당 커밋의 전체 본문을 읽었다. 이름이 비슷한 다른 스킬이나 설치 스크립트는 실행하지 않았다.

| 적용 판단 | 읽은 SKILL.md 원문 |
|---|---|
| 우선 적용: 기존 기능·라이브러리 조사 후 변경 | [search-first](https://github.com/affaan-m/ECC/blob/58749dcbb288910eafe63fe521fe4180beb05596/skills/search-first/SKILL.md) |
| 우선 적용: 실행한 검증과 대상 환경 수용 구분 | [verification-loop](https://github.com/affaan-m/ECC/blob/58749dcbb288910eafe63fe521fe4180beb05596/skills/verification-loop/SKILL.md) |
| 우선 적용: 구현 전 성공 조건과 회귀 기준 정의 | [eval-harness](https://github.com/affaan-m/ECC/blob/58749dcbb288910eafe63fe521fe4180beb05596/skills/eval-harness/SKILL.md) |
| 우선 적용: 근거·방법·해석·한계의 전문가 루브릭 | [scientific-thinking-scholar-evaluation](https://github.com/affaan-m/ECC/blob/58749dcbb288910eafe63fe521fe4180beb05596/skills/scientific-thinking-scholar-evaluation/SKILL.md) |
| 선택 적용: 수치·단위·집계 범위의 일치 | [metric-reconciliation](https://github.com/affaan-m/ECC/blob/58749dcbb288910eafe63fe521fe4180beb05596/skills/metric-reconciliation/SKILL.md) |
| 선택 적용: 서비스 경계·명시적 타입·오류 처리 | [python-patterns](https://github.com/affaan-m/ECC/blob/58749dcbb288910eafe63fe521fe4180beb05596/skills/python-patterns/SKILL.md) |
| 선택 적용: 경계 사례·독립 fixture·행동 중심 테스트 | [python-testing](https://github.com/affaan-m/ECC/blob/58749dcbb288910eafe63fe521fe4180beb05596/skills/python-testing/SKILL.md) |
| 선택 적용: 브라우저 상호작용·시각 산출물 | [e2e-testing](https://github.com/affaan-m/ECC/blob/58749dcbb288910eafe63fe521fe4180beb05596/skills/e2e-testing/SKILL.md) |
| 범위를 좁혀 적용: 인증·업로드·비공개 자료 방어 | [security-review](https://github.com/affaan-m/ECC/blob/58749dcbb288910eafe63fe521fe4180beb05596/skills/security-review/SKILL.md) |
| 선택 적용: 작업 단계별 인수인계·중복 지침 억제 | [strategic-compact](https://github.com/affaan-m/ECC/blob/58749dcbb288910eafe63fe521fe4180beb05596/skills/strategic-compact/SKILL.md) |

추가로 [content-hash-cache-pattern](https://github.com/affaan-m/ECC/blob/58749dcbb288910eafe63fe521fe4180beb05596/skills/content-hash-cache-pattern/SKILL.md)과 [healthcare-eval-harness](https://github.com/affaan-m/ECC/blob/58749dcbb288910eafe63fe521fe4180beb05596/skills/healthcare-eval-harness/SKILL.md)를 전체 검토했다. 전자는 향후 문서 처리 캐시 최적화의 조건부 참고다. 후자는 환자 CDSS·EMR 배포가 대상이므로 NTR의 전임상 독성 검토에 그대로 채택하지 않는다. 출처 커밋·blob SHA·전체 읽기 여부는 [ECC_SOURCE_AUDIT.json](ECC_SOURCE_AUDIT.json)에 기록했다.

## 2. 이미 구현된 기반

새 스킬을 도입하기 전에 다음 기존 보호장치를 유지해야 한다.

| 현재 확인된 기능 | 로컬 근거 |
|---|---|
| 선정·제외 기준, 계획, 약리, 독성 관찰을 분리하며 모호한 IC50는 판단을 보류한다. 원문은 남기고 규칙 분류를 전문가 승인으로 취급하지 않는다. | [evidence_semantics.py:78](../../nora/evidence_semantics.py#L78), [evidence_semantics.py:96](../../nora/evidence_semantics.py#L96), [의미 회귀 테스트:49](../../tests/test_evidence_semantics_case.py#L49) |
| 화면·그림·보고서를 위한 공통 case summary가 있고 문서·구간·식별 연구·독립 연구를 구별한다. 원문 관찰이 안전성 확정이나 R0–R5 승격이 되지 않는다. | [case_summary.py:61](../../nora/case_summary.py#L61), [case_summary.py:158](../../nora/case_summary.py#L158), [공통 출력 회귀 테스트:142](../../tests/test_evidence_semantics_case.py#L142) |
| 샘플 재생성 전후 해시, 저장소·온톨로지 검증, unittest, 페이지 smoke 및 다중 Python CI가 있다. 가상 사례는 과학적 검증과 구분한다. | [validate.py:43](../../scripts/validate.py#L43), [ci.yml:8](../../.github/workflows/ci.yml#L8), [run_case_studies.py:27](../../scripts/run_case_studies.py#L27) |
| 한·영 AppTest로 승인 상태, 동일 파일명 선택, 미저장·저장 상태, 외부 참고자료의 적용 차단을 검사한다. | [verify_evidence_review_ui.py:27](../../scripts/verify_evidence_review_ui.py#L27) |
| 공개 데모는 세션별 저장 경로를 사용한다. 비공개 OIDC 설정·식별자가 불충분하면 공유 저장소로 우회하지 않으며, 주체가 바뀌면 세션을 비운다. | [access_control.py:58](../../nora/access_control.py#L58), [access_workbench.py:44](../../nora/access_workbench.py#L44) |
| 외부 등록 검색은 명시적 동작에 따라 성분명/NCT만 보내며, 응답 크기·구조를 제한한다. | [public_evidence_discovery.py:1](../../nora/public_evidence_discovery.py#L1), [public_evidence_discovery.py:66](../../nora/public_evidence_discovery.py#L66) |
| 구조 점수·유사도를 개인별 독성 확률이나 NOAEL로 바꾸지 않는다. LY-03의 가상 수치를 실제 측정치로 채택하지 않는 시나리오 경계도 명시돼 있다. | [구조 예측 문서:39](../STRUCTURE_PREDICTION_KR.md#L39), [LY-03 검수 문서:124](../ly03_video/SCIENTIFIC_CASE_REVIEW_KR.md#L124) |

## 3. 실제 차이와 개선 우선순위

### P0 — 코드와 설명의 불일치부터 해소

**관찰:** [구조 예측 문서:15](../STRUCTURE_PREDICTION_KR.md#L15)는 공개 데모가 프로젝트 저장소를 공유한다고 설명한다. 실제 [access_workbench.py:59](../../nora/access_workbench.py#L59)는 demo_sessions/세션 UUID 아래로 분리한다. [릴리스 체크리스트:6](../RELEASE_CHECKLIST_KR.md#L6)는 Python 3.11/3.12만 언급하지만 [CI:10](../../.github/workflows/ci.yml#L10)은 3.11–3.14다.

**조치:** 공개 데모·비공개 모드·저장 수명·내보내기·검증 환경의 설명을 한 곳에서 관리하고 관련 문서를 동기화한다. 공개 세션 분리를 비공개 기밀성 보장으로 표현하지 않는다.

**완료 조건:** 앱 안내, 구조 예측 문서, 릴리스 체크리스트가 실제 저장 정책과 지원 Python 범위를 동일하게 설명한다. 기존 세션 격리 테스트와 공개 데모를 유지한다.

### P0 — CI를 통과했다는 로그를 재검토 가능한 증거로 보존

**관찰:** [validate.py:68](../../scripts/validate.py#L68)는 보고서를 생성하지만 [gitignore:7](../../.gitignore#L7)에 의해 저장소에서 제외된다. [CI:16](../../.github/workflows/ci.yml#L16)은 검증 명령만 실행하며 결과 업로드 단계가 없다. 런타임 의존성은 대부분 버전 범위다([requirements.txt:2](../../requirements.txt#L2)). 동일 커밋의 후속 설치가 같은 의존성 해석 결과라는 보장은 없다.

**조치:** 공개·가상 fixture로 만든 검증 요약, 실패 목록, 샘플 일치 결과, 실행 환경의 확정 의존성 목록을 CI 산출물로 보존한다. 릴리스에 코드/규칙/온톨로지/모델/데이터/폰트 버전 및 산출물 해시를 연결한다. 실제 고객 문서·구조·로그는 포함하지 않는다.

**완료 조건:** 한 CI run에서 어떤 버전과 입력으로 무엇을 실행·실패·건너뛰었는지 확인할 수 있다. 실패 시에도 공개 검증 요약을 회수할 수 있다. 로컬 검증, CI 검증, 배포 앱 확인을 별도 상태로 기록한다. 이는 verification-loop의 [대상 환경 수용 구분](https://github.com/affaan-m/ECC/blob/58749dcbb288910eafe63fe521fe4180beb05596/skills/verification-loop/SKILL.md#target-acceptance)을 NTR에 적용한 것이다.

### P1 — 기존 회귀 테스트를 전문가 판정 평가 코퍼스로 확장

**관찰:** 의미 분류·숫자·연구 수·출처 변경에 대한 회귀 테스트가 이미 있다([의미 테스트:49](../../tests/test_evidence_semantics_case.py#L49), [출처 변경 테스트:185](../../tests/test_evidence_semantics_case.py#L185)). 가상 경계 사례의 통과 수는 소프트웨어 동작 확인이며 독성 예측 성능이나 NAM 적격성 평가가 아니다([사례 범위:27](../../scripts/run_case_studies.py#L27)).

**조치:** 기존 테스트를 출발점으로 공개 원문에서 선정한 한·영 평가 코퍼스를 만들고 독성 전문가가 의미·정량값·단위·한정어·해석 범위를 판정한다. 개발에 쓰는 사례와 최종 평가 사례를 분리한다. 문단 내 계획/관찰 혼합, 약리 IC50/세포독성 IC50, 최고 시험농도/적합 IC50, 무효과/미측정, mg/kg/day/µM, donor/기술 반복, 동명·유사명 물질을 포함한다.

**완료 조건:** 원문 위치·기준 라벨·판정 근거·전문가 변경 이력과 버전이 남는다. 판정불가를 허용하며 과도한 안전성 확정, 가상→실측 전환, 약리→독성 전환, 자동 R 승격 같은 정의된 금지 전환은 릴리스 회귀 조건으로 모두 검사한다. 실제 코퍼스에서 분류별 precision/recall·판단 보류율을 표본 수와 함께 보고한다. 전문가는 불일치를 재판정한다. LLM 평가 점수나 에이전트 pass@k를 독성 모델의 AUROC·민감도와 섞지 않는다.

이는 eval-harness의 성공 조건 선행 정의와 scholar-evaluation의 근거·방법·해석 루브릭을 결합한 방향이다. ECC의 일반적인 80% 커버리지, pass@3 목표를 NTR의 독성학 검증 기준으로 복사하지 않는다.

### P1 — 브라우저에서 보이는 결과와 수치 정합성을 함께 검증

**관찰:** 현재 CI의 UI 검사 경로는 Streamlit AppTest다. 이는 실제 브라우저에서의 겹침, PNG/PDF 한글 글꼴, 작은 화면, 애니메이션 완료 후 상태를 직접 확인하는 증거와 구분해야 한다([UI 스크립트:9](../../scripts/verify_evidence_review_ui.py#L9), [CI:18](../../.github/workflows/ci.yml#L18)). 공통 summary와 해시가 이미 있으므로 별도 요약 엔진을 만들 필요는 없다.

**조치:** 전용 로컬 fixture 서버에서 검색→자료 선택→장기 보기→원문 확인→수정→재계산→PNG/PDF/JSON/CSV 내보내기의 짧은 핵심 경로를 실제 브라우저로 확인한다. 일반 화면과 작은 화면, 한·영, reduced-motion을 포함한다. 안정된 위젯/접근성 이름을 사용하고 임의 시간 대기보다 관찰 가능한 상태를 기다린다.

**완료 조건:** 장기 버튼 클릭이 올바른 선택 상태를 만들고, 그래프·단위·한정어·출처가 겹치거나 잘리지 않는다. 동일 summary 해시의 화면/PNG/PDF/JSON/CSV가 문서 수·관찰 수·독성 수치·미평가 상태를 동일하게 표현한다. 차이가 나면 집계 대상·단위·조건·스냅샷을 대조해 원인을 기록한다. 단순 스크린샷 일치가 과학적 의미 일치를 대체하지 않는다. 시각 캡처에는 가상 데이터만 사용한다.

LY-03은 [현재 계획:139](../ly03_video/SCIENTIFIC_CASE_REVIEW_KR.md#L139)에 명시된 별도 시뮬레이션 렌더링 경로로 구현해야 한다. 화면·내보내기·영상에 가상 표시를 유지하고 실제 근거·전문가 승인·R0–R5 계산 경로와 분리한다. 가상 표시를 제거해 기존 숫자 추출기를 통과시키는 방식은 채택하지 않는다.

### P1 — 비공개 배포의 운영 검증을 별도 수행

**관찰:** 현재 코드는 인증 제공자 자체를 구현하거나 ID token을 직접 검증하는 모듈이 아니다. 신뢰된 Streamlit OIDC 세션을 전제로 하며 조직 권한·저장 암호화·보존은 별도 배포 작업이라고 명시한다([access_control.py:1](../../nora/access_control.py#L1)). 단위 테스트에는 만료·식별자·저장소 분리 경계가 있다([접근 제어 테스트:25](../../tests/test_access_control.py#L25)).

**조치:** 공개 데모는 유지하고 비공개 환경만 별도 설정한다는 사용자 선호를 따른다. 실제 인증 서비스가 구성된 승인된 시험 환경에서 로그인·로그아웃·만료·다른 계정 전환·내보내기 잔류·저장 정책을 확인한다. security-review는 업로드 내용 검증·권한·로그 비식별화에만 맞춰 적용한다. Next.js·Supabase·블록체인용 예제를 NTR에 가져오지 않는다.

**완료 조건:** 계정 A/B가 서로의 프로젝트나 캐시를 볼 수 없고, 인증 설정 오류·만료 시 기존 비공개 자료가 남지 않는다. 실제 제공자 미구성 상태를 검증 완료로 표기하지 않는다. 브라우저 trace·스크린샷·CI 로그에도 고객 구조·토큰·원문을 남기지 않는다.

### P2 — Python 품질 도구와 캐시는 변경 범위에 맞게 도입

현재 [pyproject.toml:38](../../pyproject.toml#L38)은 패키징 설정으로 끝나며, [CI:16](../../.github/workflows/ci.yml#L16)에 별도 lint/type 단계는 없다. 의존성 추가가 필요한 변경에서만 고정 버전 개발 도구를 평가한다. 우선 case summary·근거 import·원격 응답 정규화 같은 순수 서비스 경계에 명시적 타입과 구체적 오류를 적용하고, 기존 unittest를 통째로 pytest로 옮기거나 전체 파일을 일괄 재포맷하지 않는다.

문서 처리 지연이 실측으로 확인되면 content-hash-cache-pattern을 검토한다. 키에는 문서 해시 외에도 추출기/의미 규칙/옵션 버전과 작업공간 범위를 포함한다. 파일 내용만 같은 다른 고객의 결과를 전역 공유하는 캐시를 만들지 않는다. 원격 자료는 조회 시점·원문 스냅샷을 기록하고 캐시 적중을 최신성 확인으로 표현하지 않는다. 캐시는 승인 상태나 R0–R5를 변경하지 않는다.

## 4. Codex에서의 적용 범위

ECC의 [Codex 보충 지침](https://github.com/affaan-m/ECC/blob/58749dcbb288910eafe63fe521fe4180beb05596/.codex/AGENTS.md#key-differences-from-claude-code)도 Claude와 Codex의 훅 기능이 동등하지 않다고 설명한다. 스킬의 절차와 성공 조건은 이식할 수 있지만 Claude의 PreToolUse/PostToolUse, slash command, ~/.claude 메모리 경로를 현재 Codex 환경의 동작으로 가정해서는 안 된다.

고정본 내부에도 주의할 차이가 있다. [.codex/AGENTS.md:53](https://github.com/affaan-m/ECC/blob/58749dcbb288910eafe63fe521fe4180beb05596/.codex/AGENTS.md#L53)은 여러 MCP가 프로젝트 기본 설정에 활성화된다고 기술하지만 실제 [.codex/config.toml](https://github.com/affaan-m/ECC/blob/58749dcbb288910eafe63fe521fe4180beb05596/.codex/config.toml)은 역할·기능 설정이며 MCP server 블록은 없다. 그 설정 파일 자체도 지원 키와 적용 우선순위가 버전·상위 정책에 의존하며 권한을 보증하지 않는다고 명시한다. 저장소 설명만으로 로컬 설치·훅·MCP가 활성화됐다고 보고할 수 없다.

권장 시작점은 NTR 전용의 짧은 프로젝트 지침이다. 변경 유형에 따라 필요한 스킬만 읽고, 작업 인수인계에는 목표·변경 파일·검증 상태·남은 한계·기준 커밋만 기록한다. 고객 물질명·SMILES/SDF·업로드 문서·토큰·원시 결과를 전역 메모리·공용 learned skill·다른 프로젝트 컨텍스트로 옮기지 않는다. 자동 기억·지속 학습·광범위한 훅 설치는 이번 제안에 포함하지 않는다.

## 5. 권장 진행 순서와 검토의 한계

1. 저장 정책·Python 범위 문서 불일치를 수정하고 CI 증거 보존 명세를 확정한다.
2. 기존 의미 회귀 테스트에서 전문가 판정 코퍼스를 분리하고 금지 전환을 릴리스 조건으로 정의한다.
3. 가상 fixture의 실제 브라우저 핵심 경로와 출력 수치 정합성을 확인한다.
4. LY-03 전용 시뮬레이션 화면을 별도로 구현하고 영상의 숫자·단위·가상 표시를 함께 검증한다.
5. 별도 비공개 환경을 구성할 때 실제 인증 제공자와 운영 정책을 검증한다.

이 점검에서는 스킬 원문과 로컬 코드·CI·문서를 비교했으며 전체 테스트 재실행, 라이브 앱 조작, OIDC 제공자 시험, 독성 모델 재학습, 실제 NAM 외부 검증은 수행하지 않았다. 따라서 보안 감사 완료, 규제 제출 적합, 배포 승인 또는 예측 성능 향상을 주장하지 않는다.
