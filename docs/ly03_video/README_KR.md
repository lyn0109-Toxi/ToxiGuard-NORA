# LY-03 영상 제작 준비물

작성일 2026-12-16. 범위는 스토리·가상 예시·앱 리허설·그래픽 설계다. 최종 영상·음성·음악은 아직 제작하지 않았다. 현재 실제 앱은 NTR v0.19.0이며, 요청에 적힌 BTR의 표기는 확인 전이므로 브랜드는 후반 작업의 `{앱명}` 변수로 남긴다. 운영 앱의 이름·기능·배포는 변경하지 않았다.

## 영상의 한 가지 이야기

**고객이 가져온 LY-03의 섞인 자료를 읽고, 간 신호를 먼저 확인할 이유와 다음 근거를 정하는 3분.**

새 후보 LY-03은 IND 준비 단계의 가상 경구 저분자다. 약리12 nM, 간 NAM 관찰3.0 µM, 명목 hERG 상한10 µM, rat28일 NOAEL10 mg/kg/day는 서로 다른 측정·조건이다. 임상은 미등록이고48명은 계획이다. 결과는 안전성 인증이 아니라 기존 원자료 감사·간 신호 보완·노출 연결이라는 다음 행동이다.

## 먼저 볼 파일

1. [10장면·180초 스토리보드와 60초 축약본](VIDEO_STORYBOARD_KR.md) — 내레이션, 자막, 실제 앱 조작, 애니메이션 방향.
2. [4장 그래픽 한눈에 보기](visuals/storyboard_contact_sheet.png) — 모두 가상자료가 표시된 **편집 설명 그래픽**. 실제 앱 캡처·최종 영상 프레임은 아니다. 제작 시 문구와 숫자를 장면별로 순차 노출한다.
3. [현재 앱 렌더러의 실제 출력 예시](fixture/NATIVE_APP_PREVIEW_FICTIONAL.pdf) — 가상 프로젝트로 생성한 네이티브4쪽. 앱의 현재 구현 범위를 확인한다.
4. [앱에 가져올 전체 가상 프로젝트](fixture/LY03_VIDEO_FICTIONAL.nora.json) — 왼쪽 프로젝트 관리 → 프로젝트 JSON 불러오기 → JSON 프로젝트 적용.
5. [촬영 경로와 구현 경계](APP_CAPTURE_PLAN_KR.md) — 앱 촬영(A), 편집 그래픽(B), 추가 시뮬레이션 구현(C)을 구분.

## 제작 파일

- [녹음용 내레이션 초안](LY03_NARRATION_KR.txt). 실제 녹음 후 호흡·숫자 발음·장면 길이를 다시 맞춘다.
- [편집용 타임라인 CSV](LY03_SHOT_LIST.csv), [10장면 데이터](LY03_SCENES.json). 연속0–180초, 빈 구간·겹침 없음.
- [과학적 해석과 수치 검수](SCIENTIFIC_CASE_REVIEW_KR.md), [과학 시나리오 JSON](LY03_SCIENTIFIC_PRODUCTION_CASE.json). 이 JSON은 앱 프로젝트 가져오기 형식이 아니다.
- [그래픽 데이터](LY03_VISUAL_DATA.json), [1920×1080 PNG4장](visuals/manifest.json), [그래픽 재생성](build_storyboards.py).
- [프로젝트·원문 재생성](build_ly03_fixture.py), [실제 진입점 AppTest 리허설](verify_ly03_fixture_ui.py).
- [자료형·수치 채택 보호·왕복 복원 결과](fixture/fixture_smoke.json), [앱 UI 리허설 결과](fixture/ui_rehearsal.json).

## 예시의 고정 조건

모든 물질·표적·시험·수치는 가상이다. 실제 CID·SMILES·NCT·기관·안전성 승인·전문가 승인을 만들지 않았다. 모든 원문 구간에 `SYNTHETIC DATA` 표식을 유지하며, 앱에서 가상 독성값을 보고된 실측값으로 강제 채택시키지 않는다.

현재 앱에서 가져오기·원문·관찰 요약·약리 참고·준비상태·조건부 NAM 계획·4종 내보내기·유한 APNG 설명을 보여줄 수 있다. 큰 고객 장기 패널 자체는 정적 PNG다. 가상 NOAEL·donor 그래프를 앱 안에서 직접 움직이는 수치 카드로 재생하려면 명시적인 시뮬레이션 표시와 별도 렌더링 경로가 다음 구현 단계에 필요하다. 이번 설명 그래픽을 이미 구현된 기능으로 합성하지 않는다.

사람 유리 Cmax뿐 아니라 적격 반응농도 지표도 미확정이다. 간3.0 µM은 시험 농도이며 BMC/IC50가 아니다. hERG10 µM은 명목 상한이고 유리 IC50가 아니다. 이 값으로 현재 앱의 농도비 계산을 실행하지 않는다. 전임상 원자료·TK·단백결합·실측 시험농도·예상 노출의 검토는 계속한다.

## 개념 검토에 참고한 공식 정의

- [ClinicalTrials.gov 데이터 정의](https://clinicaltrials.gov/policy/protocol-definitions): 계획된 모집 규모와 실제 등록 규모, 선정·제외 기준과 결과 항목의 구분에 참고했다. LY-03은 실제 등록자료를 사용하지 않는다.
- [FDA의 NOAEL·초기 사람 투여용량 검토 가이드](https://www.fda.gov/files/drugs/published/Estimating-the-Maximum-Safe-Starting-Dose-in-Initial-Clinical-Trials-for-Therapeutics-in-Adult-Healthy-Volunteers.pdf): NOAEL은 시험 조건과 종에 묶어 읽으며 사람 초기용량 검토에는 별도 근거가 필요하다는 개념에 참고했다. 이 문서는 영상의 가상 수치나 프로토콜 기준을 뒷받침하는 출처가 아니다.

가상값 검산·앱 리허설·그래픽 검수는 영상 준비를 위한 확인이며 생물학적 모델 검증·독성 확정·규제 수용을 뜻하지 않는다.
