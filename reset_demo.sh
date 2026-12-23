#!/bin/sh
# 把演示数据恢复到初始状态（原声/分析/行动卡全部重置）
cd /opt/lingji-voc/backend && sudo -u lingjivoc .venv/bin/python -m seed.load_demo
# 重新生成「销售与活动复盘」演示销售数据（演示数据，锚定 2020 官方战报 3.18 亿元量级）
cd /opt/lingji-voc/backend && sudo -u lingjivoc .venv/bin/python -m seed.seed_sales_demo
