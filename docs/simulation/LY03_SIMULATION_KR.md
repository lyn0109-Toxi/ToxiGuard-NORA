# LY-03 앱 내 가상 시연

LY-03의 고정 가상 자료를 실제 근거 검토와 분리해 보여주는 전용 화면이다. 성분 검색, 구조 예측, 프로젝트 저장, 주장 승인, R0–R5 계산 엔진을 호출하지 않는다.

## 통합 interface

```python
from nora.simulation_workbench import render_simulation_workbench

render_simulation_workbench(language="ko", key="ly03_simulation")
```

keyword-only 함수이며 `ProjectBundle`을 받지 않는다. 호스트 앱의 기존 접근 제어를 통과한 위치에서 호출하고, 기존 네비게이션으로 열기·닫기를 제공한다. 전용 세션 키는 장면·표시 방식·동작 줄이기·PDF 준비 상태에만 사용된다. 반환값은 현재 장면·표시 방식·canonical snapshot digest이며 과학 평가 결과가 아니다.

## 데이터 계약

- 런타임 입력은 `data/simulations/LY03_SCIENTIFIC_PRODUCTION_CASE.json`과 `LY03_VISUAL_DATA.json` 두 개다. 원본 제작 문서의 검토된 내용을 바이트 단위로 고정 복사했으며, `docs/` 파일이 없어도 런타임 동작에 영향을 주지 않는다.
- 과학 시나리오 SHA256: `760e566d842f4b6d70a903f098d41d9f108c124cc8b42c5318a820fcc661643d`.
- 비주얼 시나리오 SHA256: `4afcae7553054db9e832a5a320e8531d0a98b84c6b96b766377f51b24842d63f`.
- 시나리오 버전: `ly03-scientific-script-1.0-20261216`. renderer 버전: `ly03-simulation-1`.
- `nora.simulation.load_simulation_snapshot()`은 원본 hash·가상 상태·실제 식별자 부재·두 문서의 주요 수치 일치를 확인하고 매번 독립된 snapshot을 반환한다.
- 외부·수정된 snapshot은 renderer에서 거절한다. 사용자 업로드나 프로젝트 필드를 HTML·JavaScript로 실행하지 않는다.
- 공통 snapshot 스키마는 `ntr-simulation-1`이다. 실제 프로젝트 가져오기 파일이나 `ntr-case-evidence-1` 참고근거 파일이 아니다.

초기 canonical snapshot SHA256은 `4e299302a3218233e1182c1ecf8dcefc1c72ab0866157e46f769f24089a7fd6d`다. source·scenario version·renderer version·과학 자료가 변경되면 snapshot digest도 달라진다. 고정 입력을 바꾸려면 검토한 자료·버전·source hash·기대값을 함께 갱신한다.

## 화면과 과학적 범위

장면은 간, 심장, 신장, 표적 약리, 기존 rat 보고서, 가상 프로토콜, 노출 공백의 7개다. 모든 장면에 `가상 시연 / SYNTHETIC DATA`, 출처 ID, 원본 시나리오 경로, 버전, snapshot digest가 보인다.

- 간: donor 평균 albumin72/75/78%, ATP80/82/84%; 평균75%·82%. 독립 donor3명과 donor당 technical well3개, 조건당 총9 wells를 구분한다. 단일 노출 예시로 BMC·IC50·DILI 확률·모집단 신뢰구간을 생성하지 않는다.
- 심장: 명목 시험 상한10 uM과 IC50 미도달을 별도 카드로 표시한다. 정확한 IC50·실측 유리농도·안전배수는 없다.
- 신장: 선택한 uptake·KIM-1 결과를 보여주며, 전 신장 안전성이나 통계적 동등성으로 확대하지 않는다.
- 약리: 가상 표적 LY-K1 IC50 12 nM를 장기 독성값과 구분한다.
- rat: 경구28일 보고서의 가상 NOAEL10·LOAEL30 mg/kg/day를 표시한다. 실제 근거 채택이나 사람 안전용량 변환은 없다.
- 프로토콜: 미등록·계획48명·선정 조건을 표시한다. 실제 등록/투여/AE 분모는 null이며, 선정 조건을 관찰된 독성으로 표현하지 않는다.
- 노출: 사람 유리 Cmax와 적격 정량 반응 지표가 미확보이므로 농도비를 산출하지 않는다. 기존 TK·유리분율·실측 노출·예상 사람 노출 검토는 계속할 수 있다.

기존 `toxicology_data`의 합성 자료 채택 방지 규칙은 변경하지 않았다. 이 시연은 합성 숫자를 실측 추출기로 우회 입력하는 기능이 아니다.

## 재생 방식

애니메이션은 숫자 자체를 변화시키지 않는다. 고정 PNG에서 **시험 조건→관찰 수치→해석 범위→다음 확인**으로 강조 테두리가 이동한다. 재생·일시정지·이전·다음·재재생·동작 줄이기·정적 보기를 제공한다. 자동 재생하지 않으며, 브라우저의 `prefers-reduced-motion`에도 정적 표시를 우선한다. 핵심 사실은 항상 전체 그림에 남는다.

HTML은 자체 포함된 PNG·CSS·JavaScript만 사용한다. 외부 CDN·네트워크·사용자 HTML·사용자 JavaScript가 없다. Streamlit의 동작 줄이기 또는 정적 보기 선택은 일반 `st.image`를 사용한다.

## 내보내기

`nora.simulation_visuals.build_simulation_png/pdf`와 `nora.simulation.build_simulation_json/csv`는 같은 canonical snapshot만 받는다.

| 형식 | 보존 정보 |
|---|---|
| PNG | 현재 장면, 가상 표식·출처·버전·digest, 동일 snapshot 전체 JSON을 PNG metadata로 포함 |
| PDF | 7장면7쪽, 모든 페이지의 가상 표식·출처·버전·digest, 문서 metadata와 동일 snapshot JSON 첨부 |
| JSON | 전체 정규화 과학 자료·명시적 null·invariant·원본 hash·snapshot digest |
| CSV | JSON Pointer 경로별 전체 leaf value, JSON 표기의 null·비교기호·단위 보존, 각 행에 가상 표식·source scenario/hash·버전·digest |

다운로드 파일명에는 `LY03_SYNTHETIC_DATA`가 고정 포함된다. 보고서용 Nanum 폰트의 저장소 포함 파일과 hash를 사용하며 OS의 한글 폰트 설치에 의존하지 않는다.

## 수행한 검증

`/private/tmp/ntr-priority-venv/bin/python -m unittest tests.test_simulation tests.test_simulation_ui -v`에서 8개 targeted 시험이 통과했다. 과학 값·null·기원·수정 snapshot 거절·7개 PNG metadata·PDF7쪽/정확한 JSON 첨부·CSV·offline HTML 계약과 실제 Streamlit AppTest의 장면 전환·정적/움직임 감소·4종 다운로드·실제 프로젝트 불변성을 확인했다. source hash 고정과 명료한 ALT 또는 AST 표시를 추가한 뒤 core 시험을 다시 확인했다.

추가로 실제 생성 JavaScript의 Node 문법 검사를 통과했고, DOM 대체 환경에서 재생·정지·이전·다음·재재생·정적·OS 동작 감소 전환 제어를 확인했다. 간·심장·프로토콜·노출 PNG를 직접 보아 한글·숫자·단위·범위 표시를 확인했다. 이는 실제 브라우저에서의 애니메이션 재생·다운로드 검증이나 생물학적·규제 검증을 대신하지 않는다. 전체 앱 통합·전체 CI·배포 확인은 호스트 앱 통합 단계의 별도 검증이다.
