# SCIA 供应链智能监控

Supply Chain Intelligence & Alert。这是建立在现有业务系统之上的供应链监控与异常处置层，不是 ERP、WMS 或采购系统。

数据链路：

```text
React → FastAPI → SQLite → Mock 数据
```

后续把采集结果换成真实文件或影刀回写，把 `AI_PROVIDER` 改成 `dify`，页面不用改。

## 环境要求

- Python 3.11 及以上
- Node.js 20 及以上

## 安装依赖

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

```bash
cd frontend
npm install
```

## 启动后端

```bash
cd backend
source .venv/bin/activate
uvicorn app.main:app --reload --port 8000
```

第一次启动会创建 `backend/data/scia.db`，写入演示数据，并建立运行目录。

- 接口文档：http://localhost:8000/docs
- 健康检查：http://localhost:8000/api/health

## 启动前端

```bash
cd frontend
npm run dev
```

浏览器打开 http://localhost:5173 。前端把 `/api` 代理到 `http://127.0.0.1:8000`。

## 初始化数据库和 Mock 数据

不需要单独执行初始化命令。后端启动时如果数据库是空的，会自动生成：

- 128 家供应商
- 1284 个物料、库存和价格记录
- 532 张采购订单
- 386 条物流记录
- 42 条异常
- 164 张处置工单

演示快照的数据日期固定为 `2026-11-02`，最后更新初始为 `2026-11-02 08:45:12`。顶部「刷新数据」只重新请求接口并更新最后更新时间。「重新生成演示数据」在系统设置里，会清空并重建这套数据。

也可以删除 `backend/data/scia.db` 后重启后端，效果相同。

重点演示对象：

- `RM-102` 铜芯材料：库存 120，安全库存 200，日均消耗 30，供应商 6 天到货，可用 4 天，高风险库存异常。该异常没有预置工单，第一次创建会得到 `WO-20261102-001`。
- `RM-205` 电子控制模组：上次采购价 100，当前 108.6，上涨 8.6%，供应商华南电子科技有限公司，中风险。
- `LOG-20261102-001`：物流最后更新早于快照 56 小时，物流停滞。

## 配置 Dify

在 `backend/.env`：

```text
AI_PROVIDER=mock
DIFY_BASE_URL=
DIFY_API_KEY=
```

默认 `AI_PROVIDER=mock`，分析由后端按异常类型生成，不访问外网。

改为下面两项并填写地址和密钥后，后端才会调用 Dify。应用由该密钥对应的已发布工作流决定：

```text
AI_PROVIDER=dify
DIFY_BASE_URL=http://localhost
DIFY_API_KEY=
```

密钥只存在后端。Dify 调用失败会返回错误，不会悄悄退回 Mock。

## 配置 RPA 目录

运行目录默认是 `backend/runtime/`：

```text
runtime/
├── trigger/     新建任务时写入 TASK-*.json
├── running/     执行中的触发文件
├── result/      影刀完成后写入结果 JSON，系统每 5 秒扫描
├── data/        导入用 CSV
│   ├── inventory/
│   ├── purchase_orders/
│   ├── suppliers/
│   └── logistics/
└── logs/
```

`MOCK_RPA=true` 时，RPA 任务中心的「模拟执行」会等待约 3 秒，生成 CSV 和 result JSON，导入 SQLite 并跑异常检测。关闭模拟执行后，系统只保留触发文件，等外部程序把结果 JSON 放到 `result/`。

社区版影刀不需要调用影刀 API，也不必把文件放进运行目录。抓取完成后可以直接传给本系统：

```text
POST /api/imports/file
表单字段 data_type、file

POST /api/imports
{ "data_type": "inventory", "records": [{ "物料编号": "RM-102", "当前库存": 80 }] }
```

`data_type` 可以是 `inventory`、`purchase_orders`、`suppliers`、`logistics`、`prices`。上传文件支持 `.csv`、`.xlsx`、`.xls`，读取第一个能识别表头的工作表。表头不必在第一行，中英文列名都可以。页面「数据源管理」里的「上传并导入」走的是同一个接口。已有编号会更新，文件里没有的编号会新增，然后按风险规则检测异常。

系统设置里的开关会覆盖环境变量，并记在数据库中。

## 运行系统

1. 启动后端，确认 http://localhost:8000/docs 可以打开。
2. 启动前端，打开 http://localhost:5173 。
3. 总览应看到 128 家供应商、1284 个物料、42 条异常、5 条高风险。
4. 价格波动监控第一条为 RM-205，涨幅 +8.6%，中风险。
5. 库存风险监控搜索 RM-102，可做 AI 分析并创建处置工单。
6. RPA 任务中心对「库存巡检」执行模拟，成功后异常中心会出现新的库存异常。
