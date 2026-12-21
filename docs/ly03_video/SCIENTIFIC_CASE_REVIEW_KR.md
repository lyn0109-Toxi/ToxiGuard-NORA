# LY-03 가상 프로젝트 — 영상용 과학 시나리오 검수

작성일: 2026-12-16. 대상: 현재 NTR v0.19 기능을 이용한 고객 미팅 데모의 스토리·예시 준비.

**LY-03, 표적 LY-K1, 모든 시험·관찰·수치·문서는 영상 제작을 위해 만든 가상 설정이다. 실제 신약, 실험, 임상등록, 임상 권고 또는 제품 안전성 근거가 아니다.** 앱 프로젝트 이름은 `LY-03 · 가상 시연`, 모든 장면의 고정 표시는 `가상 프로젝트 · 모든 수치·시험은 시연용`으로 통일한다. 아래 자료를 실제 공개 데이터베이스에서 발견한 자료처럼 연출하지 않는다.

## 1. 권장 이야기의 설정

고객은 경구 저분자 신약 LY-03의 IND 준비 단계에 있다. 목표는 “전임상시험을 모두 건너뛸 수 있는가?”를 즉시 확정하는 것이 아니라 **현재 근거가 말하는 사실, 해석의 한계, 다음에 해결할 독성 질문을 확인하는 것**이다.

과거에 받은 가상의 rat 28일 반복투여 보고서와 초기 NAM 자료가 있지만, 문서에는 표적 약리, 장기 관찰, 앞으로 할 임상시험의 계획, 대상자 제외 기준이 섞여 있다. 앱은 이 자료를 같은 성분 프로젝트에 연결하고 서로 다른 의미를 보여준다.

**이야기의 전환점:** “효능이 강하다”, “시험 범위에서 특정 반응이 없었다”, “사람에서 안전하다”는 서로 다른 판단이다. 간 반복노출 신호는 보완하고, 심장·신장의 한정 관찰은 범위를 보존하며, 미등록 임상계획의 숫자를 실제 관찰로 사용하지 않는다.

임상 전 프로젝트이므로 실제 임상등록·사람 PK·사람 AE 결과는 없다. 이를 이유로 전임상 해석이나 IND 준비 전체를 멈추는 이야기로 만들지 않는다. **사람 유리 Cmax 미확보는 현재 앱의 특정 농도비 계산 전제 미충족**이며, 전임상 TK·유리분율·실측 시험농도와 목적에 맞는 예상 사람 노출을 검토하는 작업은 계속할 수 있다.

또한 간의3.0 µM는 반응을 관찰한 시험농도이며 적합된 BMC·IC50가 아니다. hERG의 명목10 µM도 정확한 유리농도 IC50가 아니다. 나중에 사람 Cmax가 생기더라도 이 두 값을 계산기의 정량 반응 지표로 자동 대입할 수 없다. 이 사례에서 현재 계산 도구의 필수 전제는 둘 이상 미충족이다.

## 2. 영상 전체에서 고정할 값

아래 표의 값은 모두 가상이다. 같은 항목의 숫자·단위·한정어를 장면, 자막, 내레이션, 그래픽, 원문 예시에서 똑같이 사용한다.

| 분류·출처 ID | 가상 원자료의 설정 | 화면에서 말할 수 있는 것 | 확정하면 안 되는 것 |
|---|---|---|---|
| 약리 `SIM-LY03-PHARM-01` | 가상 표적 LY-K1의 효소 억제 IC50 = **12 nM** | “표적 약리활성” | 독성 역치, hERG IC50, 사람 안전농도 |
| 간 `SIM-LY03-LIVER-01` | 사람 유래 간 NAM, **14일** 반복노출, 보고된 기간평균 **측정 유리농도 3.0 µM** | “이 조건에서 간 기능·세포 상태 변화가 관찰된 가상 사례” | 간독성 발생확률, 임상 DILI 확정, BMC/IC20/NOAEL |
| 간 기능 | donor별 albumin 유지율 **72/75/78%**; vehicle 대비 평균 **75%**, 즉 **25% 감소** | 비교 기준 100%와 donor 3개 점 | 25%의 사람에게 독성이 생긴다는 뜻 |
| 간 세포 상태 | donor별 ATP 유지율 **80/82/84%**; 평균 **82%**, 즉 **18% 감소** | 같은 조건의 보조 readout | ATP만으로 간 특이 독성·세포사멸을 확정 |
| 심장 `SIM-LY03-CARD-01` | hERG, 최고 **명목농도 10 µM**, 해당 시험 범위에서 **IC50 미도달**; 실제 유리농도 미확보 | “명목 10 µM 시험 범위에서 IC50 미도달” | IC50 = 10 µM, 유리농도 10 µM까지 안전, 음성인 전체 심혈관 패키지 |
| 신장 `SIM-LY03-KID-01` | 사람 근위세뇨관 NAM, **7일**, 보고된 기간평균 **측정 유리농도 3.0 µM** | “선택한 readout에서 변화가 관찰되지 않은 한정 사례” | 신독성이 없다, 장기·사구체·대사체 위험까지 배제 |
| 신장 기능 | donor별 albumin uptake 유지율 **98/100/102%**, 평균 **100%** | “관찰한 근위세뇨관 기능 readout” | 유의성 검정·음성 동등성 검증 완료 |
| 신장 손상 표지 | donor별 KIM-1 상대량 **0.95/1.00/1.05배**, 평균 **1.00배** | “관찰한 표지자에서 평균 변화 없음” | KIM-1 하나로 모든 신장 손상 배제 |
| 기존 반복투여 `SIM-LY03-RAT28-01` | rat, 경구 gavage, **28일**, **0/3/10/30 mg/kg/day**; 보고서가 **NOAEL 10 mg/kg/day**, **LOAEL 30 mg/kg/day**로 기록 | “종·경로·기간이 붙은 기존 보고서의 가상 값” | 사람 안전용량, 전체 장기·전체 기간 NOAEL, molar 농도·간 NAM 값과 직접 비교 |
| 임상계획 `SIM-LY03-PROTO-01` | **미등록**, 첫 임상시험 프로토콜 초안, **48명 계획**, 모집·투약·결과 없음 | “계획 인원 48명, 실제 임상자료 없음” | 실제 등록48명, 투약48명, AE 분석 분모48명, AE0명 |
| 노출 공백 `SIM-LY03-PKGAP-01` | 실제 사람 유리 Cmax **미확보**; 가상 구조·실제 CID·실제 NCT도 없음 | “현재 앱의 해당 사람 Cmax 농도비 계산은 보류” | 미확보값0 대입, 임의의 안전배수·안전용량, 전임상 판단 전체 불가 |

간·신장 수치의 비교 기준은 **각 donor의 matched vehicle = 100% 또는 1.00배**다. 서로 다른 모델의 3.0 µM을 같은 시험, 동일 노출량 또는 직접 비교 가능한 독성 강도로 합치지 않는다. 14일과 7일은 다르며, free concentration의 측정·평균 방식도 원문 조건에 묶어 둔다.

## 3. 반복수·통계·숫자 애니메이션

간과 신장의 설명용 설계는 **독립 donor 3명 × donor당 기술 반복 3개 = 기술 well 9개**다. 위에 제시한 3개 값은 donor별 기술 반복을 먼저 평균한 값이다. 화면의 생물학적 반복 수는 `3 donors`이며, 기술 반복 9개를 독립 표본 `n=9`로 표시하지 않는다.

| 항목 | donor A | donor B | donor C | 평균 | donor 평균 간 sample SD |
|---|---:|---:|---:|---:|---:|
| 간 albumin 유지율 | 72% | 75% | 78% | 75% | 3 percentage points |
| 간 ATP 유지율 | 80% | 82% | 84% | 82% | 2 percentage points |
| 신장 albumin uptake 유지율 | 98% | 100% | 102% | 100% | 2 percentage points |
| 신장 KIM-1 상대량 | 0.95 | 1.00 | 1.05 | 1.00 | 0.05 |

이 SD는 가상 donor 평균 3개를 요약한 값이다. 실제 모집단의 불확실성, 측정오차, 기기오차 또는 생물학적 검증을 대표하지 않는다. 영상 본편에서는 donor 3개 점과 평균만 쓰고 CI·p값·ROC·보정확률을 추가하지 않는 편이 명확하다.

권장 애니메이션은 vehicle100 막대와 donor점3개가 나타난 뒤, **“100 → 75 / 25% 감소”**와 **“100 → 82 / 18% 감소”**가 연결되는 순서다. 새 농도반응곡선이나 BMC 적합선을 만들어 넣지 않는다. 한 농도의 두 readout은 농도반응 자료가 아니다.

## 4. 기존 rat 보고서의 의미

가상 기존 보고서는 각 용량군당 rat 수컷10·암컷10을 사용한 28일 경구 gavage 연구라는 설정이다. 0/3/10/30 mg/kg/day는 투여용량이며 혈장농도가 아니다. 가상 보고서는 고용량군의 ALT 상승과 간 조직병리 소견을 종합해 LOAEL30, NOAEL10을 보고했다고 설명한다. 영상에서는 병리의 발생률·중증도·통계값을 새로 만들지 않는다.

NOAEL10이라는 보고서 결론은 10에서 어떤 변화도 절대 없었다는 보증이 아니다. 모든 장기·생식·유전독성·만성노출에 대한 보증도 아니다. 간 NAM의 3.0 µM와 mg/kg/day를 나란히 표시할 때는 두 값 사이에 환산 화살표를 넣지 않는다.

이 자료는 이미 받은 기존 보고서의 역할을 설명하기 위한 설정이다. 영상의 다음 행동을 자동으로 “rat 반복투여시험 다시 수행”으로 만들지 않는다. 먼저 전체 보고서·병리·TK·유리분율·노출 범위·회복 자료를 요청한다. 충분한 기존 근거가 확인된 질문은 중복하지 않는다.

## 5. 임상등록과 선정·제외 조건을 보여주는 방법

실제 임상등록 상태는 `미등록 / NCT 없음 / 사람 투약 없음 / 결과 없음`이다. **48명은 프로토콜의 계획 인원**이다. 실제 ClinicalTrials.gov 결과 행, NCT 번호, 등록 완료 배지 또는 실제 기관명·등록 날짜를 만들어 넣지 않는다. 현재 앱에서 LY-03을 실제 외부 데이터베이스에 검색하면 이 가상 프로토콜을 찾아줄 수 없다.

가상 프로토콜의 예시 제외 기준은 다음으로 고정한다.

- ALT 또는 AST > 1.5 × ULN
- eGFR < 90 mL/min/1.73 m²
- QTcF > 450 ms

이 수치는 **영상용 프로토콜 초안의 가상 기준**이며 임상시험 설계 권고가 아니다. 성별·모집단·동반질환·측정법에 맞춘 실제 적합성 검토가 이루어진 것으로 표현하지 않는다.

연출은 `사전 검사 → 조건에 맞는 대상자 선정`의 필터로 한다. ALT·eGFR·QTc 수치 옆에 간·신장·심장 아이콘을 붙이더라도, 이 기준이 투약 후 장기 손상이 발생했다는 자료로 이동하는 애니메이션은 사용하지 않는다. `선정 조건` 레인에 남겨 둔다.

`study_registration` 유형의 사실로 48을 입력하지 않는다. 현재 상태는 `missing_data`로, 48명 계획과 선정 조건은 **가상 프로토콜 원문·별도 계획 필드·편집 오버레이**로 표현한다.

## 6. 시연용 원문 문장과 출처 ID

각 원문에는 아래 고정 첫 문장을 포함한다. `SYNTHETIC DATA — FICTIONAL LY-03 DEMONSTRATION. No real compound, study, participant, clinical registration or safety conclusion is represented.`

### SIM-LY03-PHARM-01 — 표적 약리 문서

> SYNTHETIC DATA — FICTIONAL LY-03 DEMONSTRATION. Target inhibition IC50 = 12 nM for fictitious target LY-K1 in an enzyme assay. This is target pharmacology and does not measure hepatotoxicity, hERG inhibition or a human safe concentration.

표시 문구: `가상 표적 LY-K1 · 약리 IC50 12 nM`.

### SIM-LY03-LIVER-01 — 간 NAM 요약

> SYNTHETIC DATA — FICTIONAL LY-03 DEMONSTRATION. Human liver NAM cultures were exposed repeatedly for 14 days. The reported time-averaged measured unbound concentration was 3.0 µM. Matched-vehicle-normalized albumin retention was 72%, 75% and 78% in three donor means; ATP retention was 80%, 82% and 84%. Each donor mean summarizes three technical wells. These observations do not establish a BMC, a liver IC50, clinical DILI or a population risk probability.

표시 문구: `간 · 14일 · 측정 유리농도 3.0 µM / Albumin75%·ATP82% 유지 / 3donors`.

### SIM-LY03-CARD-01 — hERG 요약

> SYNTHETIC DATA — FICTIONAL LY-03 DEMONSTRATION. In a hERG patch-clamp assay, 50% current inhibition was not reached within the tested nominal concentration range up to 10 µM. The highest tested concentration is not a fitted IC50. Measured bath concentration, unbound concentration and complete current traces are not supplied in this demonstration.

표시 문구: `심장 · hERG · 명목10 µM 범위에서 IC50 미도달 / 유리농도 미확인`.

### SIM-LY03-KID-01 — 신장 NAM 요약

> SYNTHETIC DATA — FICTIONAL LY-03 DEMONSTRATION. Human proximal-tubule NAM cultures were exposed for 7 days at a reported time-averaged measured unbound concentration of 3.0 µM. Albumin uptake retention was 98%, 100% and 102% in three donor means. KIM-1 relative levels were 0.95, 1.00 and 1.05. Each donor mean summarizes three technical wells. No change was observed in these selected readouts; this does not exclude glomerular, chronic, metabolite-mediated or all renal effects.

표시 문구: `신장 · 7일 · 선택한 기능·손상표지 변화 관찰 안 됨 / 평가 범위 한정`.

### SIM-LY03-RAT28-01 — 기존 반복투여 요약

> SYNTHETIC DATA — FICTIONAL LY-03 DEMONSTRATION. A fictitious existing 28-day rat oral gavage report used 0, 3, 10 and 30 mg/kg/day with 10 males and 10 females per group. The report described adverse liver findings at the highest dose and reported NOAEL = 10 mg/kg/day and LOAEL = 30 mg/kg/day for that study. Complete pathology and toxicokinetic records require review. These dose values do not define a human safe dose or an unbound assay concentration.

표시 문구: `기존 rat·경구·28일 보고서 / NOAEL10·LOAEL30 mg/kg/day / 가상 기록값`.

### SIM-LY03-PROTO-01 — 등록 전 임상계획

> SYNTHETIC DATA — FICTIONAL LY-03 DEMONSTRATION. A proposed first-in-human protocol is not registered, has no NCT ID and has no enrolled or dosed participants. Planned enrollment is 48. Eligibility/exclusion criteria in this fictional protocol exclude ALT or AST above 1.5 × ULN, eGFR below 90 mL/min/1.73 m², or QTcF above 450 ms. These are planned selection conditions, not observed adverse effects.

표시 문구: `미등록 · 48명 계획 · 사람 결과 없음`과 `선정·제외 조건` 레인을 분리한다.

### SIM-LY03-PKGAP-01 — 노출·구조 공백

> SYNTHETIC DATA — FICTIONAL LY-03 DEMONSTRATION. Measured human unbound Cmax is not available. No real SMILES, SDF, PubChem CID or clinical-registration ID is assigned to LY-03. Toxicokinetics, free-fraction measurements, measured assay concentrations and fit-for-purpose projected human exposure are requested for further interpretation. The absence of measured human Cmax blocks this application's specific concentration-ratio calculation; it does not prevent preclinical evidence review or all IND planning.

표시 문구: `사람 유리 Cmax 미확보 → 해당 농도비 계산 보류 / 전임상 근거 검토·노출 계획은 계속`.

## 7. 현재 앱의 능력과 영상용 오버레이를 구분

현재 독성 수치 추출기는 `hypothetical / illustrative / example / synthetic data`를 문서·heading·context에서 찾으면 가상 수치를 실제 측정치로 채택하지 않는다. 이는 데모를 만들기 위해 제거할 장애물이 아니라 보존할 경계다. **가상 표시를 지우거나 탐지되지 않는 표현으로 바꿔 숫자 카드를 강제로 띄우지 않는다.**

업로드 경로는 파일명·heading을 신뢰된 수치 라벨로 사용하지 않도록 비우므로, 파일명에만 `SYNTHETIC`을 넣는 것으로는 충분하지 않다. 수치를 포함하는 **각 원문 구간의 본문**에 `SYNTHETIC DATA` 표시를 유지하고, 최종 리허설 프로젝트에서 실제 독성 정량 채택 수가0인지 확인한다. 별도의 scenario source_kind를 사용하면 관찰 근거 검토 자체에서 제외되는 현재 동작도 존중한다.

현재 `case_evidence`의 수치가 있는 clinical/nonclinical 관찰은 자동으로 독성 역치가 되지 않고 의미 미확정 수치에 보존된다. `eligibility_criteria`는 구조화 관찰의 허용 kind가 아니므로 선정·제외 기준은 원문 의미 분류 경로로 보여줘야 한다.

| 표현 | 현재 단계에서 준비할 방식 |
|---|---|
| 성분별 프로젝트·원문·참고근거·의미 분리·장기별 요약·다음 행동 | 실제 앱 기능과 연결된 가상 프로젝트로 리허설 |
| 표적 약리 IC50 12 nM | 가상 표시를 보존한 약리 참고정보로 표시 |
| 가상 NOAEL10·LOAEL30, 간 donor 도트·평균 | `시연용 가상 값`이 고정된 원문 표·CSV·명시적 편집 오버레이. 현재 앱이 실제 측정치를 자동 검증한 장면으로 꾸미지 않음 |
| 실제 ClinicalTrials.gov에 LY-03 등록이 있는 화면 | 제작하지 않음. `미등록` 상태와 가상 프로토콜을 보여줌 |
| 사람 노출을 넣어 자동으로 안전역을 산출한 장면 | 제작하지 않음. 현재 도구의 전제 미충족과 다음 자료 요청을 보여줌 |
| 모든 가상 수치를 앱의 장기별 숫자 카드에 직접 표시 | 추후 명시적 **시뮬레이션 렌더링 경로**가 필요. 실제 근거·전문가 승인·R0–R5와 분리해야 함 |

R0–R5는 독성 강도나 안전 등급이 아니다. 영상에서 수치나 참고자료를 추가하는 순간 R0가 R5로 올라가는 연출은 사용하지 않는다. 실제 앱의 평가 조건·승인 상태에 따른 결과만 보여준다.

## 8. 가상 사례에 맞는 후속 NAM·자료 검토

| 우선순위 | 질문 | 먼저 확인할 자료 | 조건부 다음 작업 | 다음 결정 |
|---|---|---|---|---|
| 1. 간 반복노출 | Albumin/ATP 변화는 재현되며 어떤 조건에서 나타나는가? | donor별 원자료, 대조군, QC, 실제 유리농도, 시험계 안정성, 기존 rat 병리·TK·회복 기록 | 반복노출 농도 범위·회복·기능/손상 readout을 독립 실험에서 확인; 필요 시 관련 대사체 포함 | QC 실패와 재현 신호를 구분하고 추가 근거 범위 결정 |
| 2. 심혈관 | hERG의 실제 시험 노출과 현재 개발조건의 잔여 질문은 무엇인가? | 원 전류 trace, 농도별 반응, 양성대조, 용해도·흡착·실제 bath/유리농도, 기존 심혈관 자료 | 확인되지 않은 노출이나 잔여 전기생리·수축 질문에 한해 목적에 맞는 후속 assay 검토 | 시험 범위가 충분한 질문은 중복하지 않음 |
| 3. 신장 | 선택한 근위세뇨관 관찰이 무엇을 설명하고 무엇을 놓치는가? | donor별 기능·KIM-1 원자료·QC·실제 노출; 배설·축적·수송체·대사체 관련성 | 관련성이 있을 때 반복노출·수송·대사체 또는 별도 신장 기능 질문 보완 | 한정 음성을 전 장기 안전성으로 확대하지 않음 |
| 4. 노출 통합 | 비임상·NAM 시험 노출을 예정 개발조건에 어떻게 연결할 것인가? | 기존 TK의 Cmax/AUC·총/유리분율·종 차이, NAM의 실측 유리농도·기간, 예정 사람 투여조건 | 자료가 허용하는 경우 적합성이 검토된 예상 사람 PK/노출 모델을 별도 분석; 불확실성·민감도 분석 계획 | 현재 앱의 실측 사람 Cmax 농도비와 구분하여 해석 |

위 계획은 실제 시험을 수행했다는 결과도, 보편적 필수 시험 목록도 아니다. 대조군·QC·노출 조건·판정 기준은 시험계와 사용목적에 맞춰 사전에 정해야 한다. 유전독성·생식발생·만성 등 나머지 영역은 별도 근거가 없으므로 `미평가`를 유지한다.

## 9. 영상·데이터 최종 검수 기준

1. 모든 장면에 가상 프로젝트 표시가 있고 모든 자료가 LY-03으로 묶여 있는가?
2. 약리12 nM, 간 측정유리3.0 µM, hERG 명목10 µM, rat용량mg/kg/day가 서로 다른 레인·조건으로 보이는가?
3. Albumin75%와 ATP82%가 각각25%·18% 감소로 일치하며 donor3/기술반복9를 구분하는가?
4. hERG의 시험 상한이 정확한 IC50처럼 바뀌거나 안전 배지로 이어지지 않는가?
5. 48명 계획이 실제 등록·투약·AE 분모 또는 결과처럼 보이지 않는가?
6. ALT·eGFR·QTc 선정 조건이 관찰된 장기 손상 레인으로 이동하지 않는가?
7. NOAEL은 rat·경구·28일·가상 보고서라는 조건과 함께 보이며 사람 안전용량으로 변환되지 않는가?
8. 사람 Cmax 부재는 현재 계산 도구의 전제 문제로 설명하고, 전임상 판단이나 IND 준비 전체를 불가능하다고 말하지 않는가?
9. 원문 자료·앱 실제 조작·영상 편집 오버레이를 제작표에서 구분하는가?
10. 자료가 없는 영역의 미평가가0점·안전·낮은 위험으로 칠해지지 않으며, 기존 rat 자료가 있는 일반·반복투여 영역과 구분되는가?

기계판독 데이터는 [LY03_SCIENTIFIC_PRODUCTION_CASE.json](LY03_SCIENTIFIC_PRODUCTION_CASE.json)에 보관한다. 이 JSON은 영상용 과학 명세이며 `ProjectBundle` 또는 `ntr-case-evidence-1` 가져오기 파일이 아니다. 실제 앱 리허설 프로젝트와의 연결은 별도 검수한다.
