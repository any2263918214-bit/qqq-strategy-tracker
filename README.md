# QQQ Strategy Tracker

个人 QQQ 日线策略监控、历史回测和交易复盘工具。行情来自 Yahoo Finance（yfinance），策略由 Python 引擎计算，前端使用 React + TypeScript。

## 数据与隐私
- GitHub Pages 和 `frontend/public/data/` 下的数据为公开内容。
- 不要提交 Telegram Token、私人交易备注或账户信息。
- 实际成交日志保存在当前浏览器 localStorage，不跨设备同步，也不会上传仓库。
- 本工具只发出条件提醒，不会自动下单，也不构成投资建议。

## 策略规则
1. 右侧趋势入场：T 收盘 > T 日 MA150；T-1 收盘 > T-1 日 MA150；T 日 MA150 > T-1 日 MA150，三项同时满足。
2. 左侧超跌入场：T 日 RSI(14) < 30，不考虑均线。
3. 统一离场：持有至少到入场后的第二个交易日收盘，并且连续两日收盘分别低于各自当日 MA150，同时 T 日 RSI(14) > 30。RSI <= 30 时继续持有。
4. 两种入场同日触发时只开一笔仓位，但记录两个入场原因。

## 本地运行
需要 Python 3.11+、Node.js 20+。

```bash
pip install -r requirements.txt
python backend/main.py
cd frontend
npm install
npm run dev
```

Python 会生成 `frontend/public/data/market.json` 和 `signals.json`。

## GitHub 部署
1. 在仓库 Settings → Pages → Build and deployment 中选择 GitHub Actions。
2. Actions → General 中允许 Actions 读写仓库内容（workflow 需要提交日线快照）。
3. 可选：在 Settings → Secrets and variables → Actions 添加 `TELEGRAM_BOT_TOKEN` 和 `TELEGRAM_CHAT_ID`。
4. `.github/workflows/daily-monitor.yml` 工作日定时拉取日线数据；GitHub cron 使用 UTC，可能延迟且夏令时不会自动调整。
5. 数据刷新提交后会触发 Pages 部署工作流。

## 局限
- yfinance 是非官方 Yahoo Finance 接口，可能限流或变更。
- 回测按信号日收盘价成交的简化假设，不含滑点、佣金、税费和部分成交；历史结果不代表未来表现。
- 仅日线收盘监控，不提供盘中提醒。
- 首次部署前应先验证 Actions 工作流和行情数据。
