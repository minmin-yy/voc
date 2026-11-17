# 演示数据

一键重置并灌入约 1000 条小熊电器多渠道原声，以及预计算的 AI 打标缓存（现场可不连大模型）。

在 `backend` 目录下执行（端口按本机 PostgreSQL 实际端口设置，本机 box 环境为 55433）：

```bash
DB_PORT=55433 .venv/bin/python -m seed.load_demo
```

会自动生成（若不存在）并导入：

- `catalog_demo.csv` 商品目录
- `voc_demo.csv` 赛题 A–J 列格式原声
- `voc_demo_analysis.json` 预打标与洞察缓存

后端：

```bash
DB_PORT=55433 .venv/bin/python -m flask --app run run --host=127.0.0.1 --port=5000
```

前端：

```bash
cd ../frontend && npm run dev
```

打开 http://127.0.0.1:5173/legacy.html
