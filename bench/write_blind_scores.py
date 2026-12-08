"""Record the author's rubric scores for the blinded design artifacts.

svg_icons and sql_schema were scored on the anonymised A/B/C copies without
opening their mapping files. threejs_shrine was NOT blind: the labelled
screenshots had already been viewed before scoring, so its mapping was opened
to attach the judgements. This is stated in the video.

Scores are 1-5 per criterion, in the order of design_tasks' rubric lists.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import design_tasks as D  # noqa: E402

# letter -> (scores in rubric order, note)
JUDGEMENTS = {
    "svg_icons": {
        "A": ([4, 4, 4, 5], "线宽统一、图标可辨认；纸垂与满月的造型略简略"),
        "B": ([4, 4, 3, 5], "规范全部满足；赛钱箱用了十字、绘马用了心形，语义略偏"),
        "C": ([5, 5, 5, 5], "细节最足（鸟居双梁、投币口、灯笼骨架、月面环形山），光学重量一致"),
    },
    "sql_schema": {
        "A": ([4, 5, 5, 4, 4], "日期用 GLOB+strftime 往返校验真实日历日；一对一用唯一索引；带事务"),
        "B": ([4, 4, 4, 4, 4], "结构干净、内联 UNIQUE、外键带级联动作；日期只校验格式"),
        "C": ([4, 4, 4, 5, 4], "注释最详尽、种子数据量最大最真实；外键缺少级联动作"),
    },
    "threejs_shrine": {
        "A": ([4, 4, 4, 3, 3, 5], "底座石砌与木夹层最完整；灵梦偏小；动效幅度最小（13.4%）"),
        "B": ([4, 4, 4, 4, 4, 5], "构图均衡、要素齐全；动效中等（27.7%）"),
        "C": ([5, 5, 4, 4, 5, 5], "道具最密（更多灯笼、手水舍、告示牌、立体云）；动效最强（37.2%）"),
    },
    "dashboard": {
        "A": ([5, 5, 5, 5, 5], "控制条带全月/上旬/中旬/下旬快捷筛选，信息层级最完整"),
        "B": ([5, 5, 4, 5, 5], "5 张 KPI 卡片 + 重置按钮 + 数据来源脚注；交互略少"),
        "C": ([5, 5, 4, 5, 5], "折线按天气着色、散点标出相关系数 r=0.25；信息最丰富"),
    },
}

NOTES = {
    "threejs_shrine": "非盲评：评分前已看过带档位标签的截图，映射表为附加判断而打开",
    "svg_icons": "盲评：仅查看匿名目录中的渲染预览与文件，未打开映射表",
    "sql_schema": "盲评：仅查看匿名目录中的 DDL 与查询，未打开映射表",
    "dashboard": "盲评：仅查看匿名目录中的渲染截图，未打开映射表；<640 的单列布局未探测",
}


def main():
    blind_dir = sys.argv[1] if len(sys.argv) > 1 else os.path.join("bench", "blind_d2")
    out = {}
    for did, letters in JUDGEMENTS.items():
        rubric = D.DESIGN_BY_ID[did]["rubric"]
        out[did] = {}
        for letter, (vals, note) in letters.items():
            if len(vals) != len(rubric):
                raise SystemExit(f"{did}/{letter}: {len(vals)} scores for {len(rubric)} criteria")
            out[did][letter] = {
                "criteria": dict(zip(rubric, vals)),
                "note": note,
                "blind": did != "threejs_shrine",
            }
    dest = os.path.join(blind_dir, "scores.json")
    with open(dest, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print(f"wrote {dest}")
    for did, letters in out.items():
        for letter, v in letters.items():
            print(f"  {did:15} {letter} total={sum(v['criteria'].values())} blind={v['blind']}")


if __name__ == "__main__":
    main()
