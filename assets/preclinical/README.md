# 전임상 검토 PNG

12개 주요 검토 영역을 설명하는 투명 배경 PNG이다. 앱의 전임상 지도, 평가 입력, 결과 화면에서 사용한다. 각 파일은 1254 × 1254 RGBA이며 built-in image_gen으로 생성했다. 색·형태는 독성 결과나 안전성 등급을 표시하지 않는다.

| PNG | 검토 영역 |
| --- | --- |
| liver.png | 간독성 |
| kidney.png | 신독성 |
| cardiac.png | 심장·혈관 |
| neural.png | 신경계 |
| respiratory.png | 호흡기 |
| immune.png | 면역독성 |
| genetic.png | 유전독성 |
| reproductive.png | 생식·발생 |
| carcinogenic.png | 발암·장기위험 |
| local_tolerance.png | 국소내약성 |
| general_toxicity.png | 일반·반복투여 독성 |
| exposure.png | PK·TK와 노출 번역 |

스타일은 navy·teal·coral의 무광 3D 과학 일러스트이며 문자·숫자·로고·판정 기호는 포함하지 않았다. 장기·세포·NAM 모티프는 영역을 식별하는 개념도다. 실제 실험의 구성·치수·조건을 나타내는 기술 도면은 아니다.

최종 프롬프트는 각 PNG와 동명의 `.prompt.txt`에 보관했다. 원본은 생성 후 편집하지 않고 복사했다. `manifest.json`은 파일명·크기·alpha·SHA-256을 기록한다.

화면에서 그림을 탐색하는 동작은 저장된 평가 입력을 변경하지 않는다. ‘이 영역 평가’를 누르면 해당 영역의 독립 입력·주장·평가 결과를 연다. 12개 영역의 실제 R0–R5·독성 방향·개발 우려·근거 상태는 각각의 프로젝트 근거와 영역별 프로파일에서 계산한다. PK/TK는 노출 근거를 평가하며 독성 음성·양성을 추론하지 않는다.
