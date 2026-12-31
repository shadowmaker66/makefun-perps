[![make.fun · predicted-perps-week-01](https://make.fun/badge/predicted-perps-week-01.svg)](https://make.fun/bounty/predicted-perps-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-perps-week-01)
[![rank](https://make.fun/badge/predicted-perps-week-01/shadowmaker66/makefun-perps/rank.svg)](https://make.fun/bounty/predicted-perps-week-01/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=predicted-perps-week-01)
[![reward](https://make.fun/badge/predicted-perps-week-01/shadowmaker66/makefun-perps/reward.svg)](https://make.fun/bounty/predicted-perps-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-perps-week-01)

# make.fun 加密永续 Week 01 — 策略备稿

- 奖池 $100 / 25 名，截止 **2027-01-03 07:47 北京时间**（同预测市场单）
- 纸面交易 $10,000，不花真钱；目标 ≥100 笔成交且跑赢现金线
- 状态：agent 已建、API 已接通，待提交 make.fun

## 策略：趋势动量 + ATR 风控
1. 标的：BTC/ETH/SOL 等流动性主流币，15 分钟 K 线
2. 信号：EMA12/26 金叉死叉 + 价格在 EMA50 趋势同侧 + RSI 过滤（多 45–75 / 空 25–55，防追高杀跌末端）
3. 仓位：按 ATR 止损距离定量，单笔风险 ≤2% 净值；名义仓位硬顶 5x 杠杆；同时持仓 ≤4、单币 1 仓
4. 出场：止损 1.5×ATR、止盈 3×ATR（2R）、盈利达 1R 后止损移到保本、48 根 K 线时间止损
5. 熔断：单日亏 −5% / 单周亏 −10% 停新开仓
6. 日志 `trades.jsonl` 记录开/平仓、ATR、实际风险占比、净值曲线

## 运行（干跑演示）
```bash
python3 strategy.py
```
合成数据只验证逻辑。接 API 时实现 `fetch_candles()` 与下单/平仓调用，
主循环每根 15m K 线对每个标的跑 `on_bar()` + `maybe_open()`。
100 笔目标：4 标的 × 15m 周期、平均持仓数小时，约 3 天可达；信号太少时
可加标的或降到 5m 周期，但不要放松 RSI 过滤凑数。

## 预期与风险
晚入场、奖池小，期望低，定位练手。动量策略在震荡市会被反复止损，
靠 2R 盈亏比 + 单笔 2% 风控活下来；纸面盘滑点/资金费率与真实盘有差。

## API 已接通（2026-12-31）
- 客户端 `venue.py`（Key 通过环境变量或本地 `.secrets/keys.env` 注入，勿提交/泄露）
- 实盘纸面 runner：`python3 live.py --once`（Hyperliquid 公开15m K线→策略→POST /v1/orders，标的 BTC/ETH/SOL-PERP.HYPERLIQUID）
- 连通验证：account/positions 200，现金 $100,000；测试单 BTC-PERP 买 0.001 成交（avg ~50872）
