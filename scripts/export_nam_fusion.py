"""Regenerate the Korean paired results and audit files from the shipped release."""
from hashlib import sha256
import json
from pathlib import Path
import sys
import zipfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from nora import nam_fusion as f
from nora.nam_visuals import comparison_png, ARMS, MODES, SCOPES, NAMES, pct


def summary():
    rows=f.cases()
    extra=f.selected(rows,"expanded")
    lines=["# NTR v0.24.0  |  SMILES와 NAMs 실측자료 결합 검증",
           "", "**기존 경보를 유지합니다.** 같은 기준으로 세포 시험값을 추가했을 때 내부 비교에서 오탐은 4건 줄었으나 미탐은 2건 늘었습니다. 고정 시험군과 간 외부 점검에서는 오탐이 줄지 않았습니다.",
           "", "![장기별 비교](oof_matched_fusion_half.png)", "",
           "## 무엇을 검증했나", "",
           "1,044개 구조 중 562개에서 FDA 장기별 분류와 실측값을 연결했습니다. 한 구조가 여러 장기에 포함될 수 있습니다. 실측값이 충분한 987건만 네 방식으로 비교했습니다. 787건은 별도 결측으로 유지했습니다.",
           "", "간은 사람 간세포 IC10이 연결된 98건을 포함합니다. 이 중 26건은 Tox21 관측이 8종 미만입니다. 심장과 신장에는 장기 특이 시험이 없어 Tox21 공통 세포 반응만 결합했습니다.",
           "", "## 판정 기준에 따른 차이", "",
           "| 집합 | 모델 | 건수 | 오탐 | 미탐 | 정확도 |","|---|---|---:|---:|---:|---:|"]
    for mode in f.MODES:
        stats=list(f.metrics(mode).values())
        n=sum(s["n"] for s in stats)
        for a in f.ARMS:
            fp,fn=[sum(s[a][k] for s in stats) for k in ("fp","fn")]
            lines.append(f"| {MODES[mode][0]} | {ARMS[a][0]} | {n} | {fp} | {fn} | {pct(1-(fp+fn)/n)} |")
    lines.extend(["","기존 점수의 기준만 조정해도 오탐이 줄어듭니다. 시험값 기여도는 같은 0.5 기준에서 비교하세요. 고정 시험군은 교차검증과 중복되므로 합산하지 않습니다. 간 외부 점검에서는 음성 5건 모두 오탐했습니다.",
                  "", "## 추가 검토군", "",
                  f"기존 범위 {sum(r['inside'] for r in rows)}건 중 실측값을 결합할 수 있는 경우는 {len(f.selected(rows,'inside'))}건입니다. 범위 밖에서 {len(set(r['smiles'] for r in extra))}개 구조의 {len(extra)}건을 추가 검토군으로 분류했습니다. 이 중 {sum(r['active_calls']==0 for r in extra)}건은 관측된 채널이 모두 비활성이어서 유사성이 과대평가될 수 있습니다. 검증된 적용 범위는 확대하지 않았습니다.",
                  "", "![추가 검토](oof_expanded_fusion_half.png)", "",
                  "## 장기별 상세 비교", "",
                  "표의 구간은 기존 0.5 대비 정확도 차이의 골격별 복원추출 95% 구간입니다. 단위는 %p입니다. 기준 조정은 보정군에서만 수행했습니다. 주 비교는 결합 + 기준 조정입니다."])
    for mode,scope in [("oof","matched"),("oof","inside"),("oof","expanded"),("frozen","matched"),("external","matched")]:
        lines.extend(["",f"### {MODES[mode][0]} · {SCOPES[scope][0]}","",
                      "| 장기 | 건수 | 방식 | 정확도 | 균형정확도 | 민감도 | 특이도 | 오탐 | 미탐 | AUROC | 차이 95% 구간 |",
                      "|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---|"])
        for k,s in f.metrics(mode,scope).items():
            for a in f.ARMS:
                m=s[a]
                ci=m["accuracy_delta_ci"]
                interval=" ~ ".join(f"{100*v:+.2f}" for v in ci) if ci and a!="baseline" else "—"
                fields=[NAMES[k][0],str(s["n"]),ARMS[a][0]]+[pct(m[x]) for x in (
                        "accuracy","balanced_accuracy","sensitivity","specificity")]
                fields.extend([str(m["fp"]),str(m["fn"]),f'{m["auroc"]:.3f}' if m["auroc"] is not None else "—",interval])
                lines.append("| "+" | ".join(fields)+" |")
    lines.extend(["","## 근거와 한계","","[자료 출처와 평가 계획](protocol.md) · [네 가지 판정 방식의 전체 수치](metrics.json) · [교차검증 원표](oof.csv) · [판정 불일치](disagreements.csv)",
                  "", "독립적인 심장·신장 데이터와 장기 특이 실측값이 필요합니다. 실측 표본의 선택 편향, 계열 간 차이와 활성 비율을 함께 고려하세요. 개인의 독성 위험, 안전 용량, 허가 가능성은 평가하지 않습니다."])
    return "\n".join(lines)+"\n"


def export(path):
    path.mkdir(parents=True,exist_ok=True)
    files={"report.md":summary().encode(), "protocol.md":(ROOT/"docs/NAM_FUSION_PROTOCOL_KR.md").read_bytes(),
           "NME_REPLAY_KR.md":(ROOT/"docs/NME_REPLAY_KR.md").read_bytes(),
           "LIVERTOX_PROTOCOL_KR.md":(ROOT/"docs/LIVERTOX_PROTOCOL_KR.md").read_bytes(),
           "nam_fusion.json":(f.ROOT/"nam_fusion.json").read_bytes(),
           "disagreements.csv":f.export([r for r in f.selected(f.cases(),"matched") if r["baseline"]!=r["fusion_half"]])}
    reports=[]
    for mode in f.MODES:
        files[mode+".csv"]=f.export(f.cases(mode))
        files[mode+"_matched.csv"]=f.export(f.selected(f.cases(mode),"matched"))
        for scope in f.SCOPES:
            reports.append(f.report(mode,scope))
            if not f.selected(f.cases(mode),scope):
                continue
            for arm in ("fusion_half","fusion"):
                files[f"{mode}_{scope}_{arm}.png"]=comparison_png(mode,scope,arm)
    files["metrics.json"]=json.dumps(reports,allow_nan=False,indent=2).encode()
    files["SHA256SUMS.txt"]="".join(sha256(b).hexdigest()+"  "+k+"\n" for k,b in files.items()).encode()
    with zipfile.ZipFile(path/"NTR_NAMs_v0.24.0.zip","w",compression=zipfile.ZIP_DEFLATED) as archive:
        for k,b in files.items():
            (path/k).write_bytes(b)
            archive.writestr(k,b)
    print(len(files),"files",path)


if __name__=="__main__":
    export(Path(sys.argv[1]))
