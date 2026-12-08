# MiniMax-M4 三档思考强度实测（high / xhigh / max）

同一个模型、同一份题面，只改思考档位。硬题 29 道 × 3 档 = 87 次运行，设计题 4 道 × 3 档 = 12 次运行，全部原始记录与评分脚本都在本仓库。

配套视频：见 B 站（链接见视频简介与评论区）。

## 结论

### 硬题（自动判分）

| 档位 | 正确率 | 平均输出 token | 平均耗时 |
|---|---|---|---|
| high | 27/29 | 3,702 | 30.0 秒 |
| xhigh | 29/29 | 5,004 | 39.3 秒 |
| max | 29/29 | 6,858 | 57.2 秒 |

出现分档差异的题目（均为 high 答错、xhigh 与 max 答对）：

- `crt_chain`：high 给出 30029，正确 29243
- `rev_add_long`：high 给出 10641102829372107431，正确 13481070511497107431

### 设计题（自动硬检查 + 制作者评审）

| 档位 | 自动硬检查 | 评审分 | 输出 token |
|---|---|---|---|
| high | 72/72 | 85/100 | 298,440 |
| xhigh | 72/72 | 87/100 | 266,694 |
| max | 72/72 | 93/100 | 463,547 |

### 其他实测发现

- **运行间方差**：同一道题、同一档位重复运行，输出 token 最多相差 2.0 倍（见 `bench/results/h2.jsonl` 与 `h1.jsonl` 对比）
- **网关中断**：high 因超长单次生成被中断 1 次，白白生成 22 秒
- **网关中断**：xhigh 因超长单次生成被中断 2 次，白白生成 512 秒
- **网关中断**：max 因超长单次生成被中断 2 次，白白生成 1472 秒

## 目录结构

```
PROMPTS.md                 全部 33 道题的题面（由题库自动导出）
bench/
  tasks.py                 硬题题库 + 真值计算 + 自动评分
  design_tasks.py          设计题题面 + 静态检查 + 评审标准
  run_bench.py             硬题编排（预热、档位轮转、可续跑）
  run_design.py            设计题编排（工具可用、三档并行）
  score_design.py          设计题评分（静态 + 运行时探针 + SQL 执行）
  cdp_probe.mjs            零依赖 CDP 探针：截图、拖拽/滚轮、悬停、报错采集
  aggregate.py             汇总为 summary.json
  blind.py / write_blind_scores.py   盲评工具与评分记录
  retry_stats.py           网关中断与重试统计
  selftest.py / selftest_design.py   评分器自测
  results/                 全部运行记录、评分、汇总
  prompts/                 设计题题面原文
  design_scores/d2/        设计题探针截图与报告
  blind_d2/                匿名化评审材料、映射表与评分
  artifacts/d2/            模型产出的原始文件（index.html / icons.svg / shrine_db.sql）
video/
  render.py                逐帧渲染 + 配音 + 字幕 + 合成
  build_storyboard.py      由数据生成解说词与分镜
  build_all.py             一键重建成片
  storyboard.json          成片分镜
  out/                     成片 mp4
```

## 复现

```bash
# 1) 准备三档隔离环境（不修改你的 config.toml，密钥只走环境变量）
python bench/setup_homes.py .bench_tmp high xhigh max

# 2) 跑硬题（自动判分）
python bench/run_bench.py --pass-id h1 --tasks factzeros horses code_inv sumpow constraint_cn constraint_num

# 3) 跑设计题（需要本地 three.js，见下）
python bench/run_design.py --pass-id d2 --designs threejs_shrine svg_icons sql_schema dashboard

# 4) 评分、汇总、重建成片
python bench/score_design.py --pass-id d2
python video/build_all.py
```

`bench/vendor/`（three.js 0.160.0）未纳入仓库，可这样获取：

```bash
npm pack three@0.160.0 && tar -xzf three-0.160.0.tgz
mkdir -p bench/vendor && cp package/build/three.module.js bench/vendor/
cp -r package/examples/jsm bench/vendor/addons
```

## 口径说明

- 每道题每档只跑 1 次，样本小，结论只代表这套题
- 设计题三档并行生成，耗时不可跨档比较，成本只看 token
- 设计题评审分为制作者自评，非独立评审；神社场景因评分前已看过带标签截图，不是盲评，其余三道为匿名盲评
- 设计题题面后附了一句“分步实现”说明，三档完全一致，用于规避网关对超长单次生成的中断
- 硬题在隔离的 CLI 环境中运行并禁止工具调用；设计题允许写文件与执行命令
- 运行记录中的 `run_dir` 指向测试时的临时目录（已清理），模型产物已归档到 `bench/artifacts/d2/`
