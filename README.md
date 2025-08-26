# StockInfoMCP –  股市信息查询MCP

> **StockInfoMCP** 是一个基于 **FastMCP** 的MCP插件，使用AkShare\Adata开发。

---

## 📦 目录

- [功能概览](#功能概览)
- [部署MCP服务器](#部署MCP服务器)
- [缓存机制](#缓存机制)

---

## 功能概览

| 类别 | 功能 | 说明 |
|------|------|------|
| 📊 概念相关 | `get_ths_concept_constituents` | 查询概念板块的成分股 |
| 📊 概念相关 | `get_ths_concept_details` | 查询某只股票所属的概念 |
| 📊 基金流向 | `get_recent_concept_fund_flows` | 近 N 日所有概念的基金流向 |
| 📊 财务 | `get_stock_financial_core` | 股票财务核心指标 |
| 📊 热度 | `get_hot_concept_20_ths` | 热门概念 TOP20 |
| 📰 新闻 | `get_news` | 新闻稿 |
| 🌎 全球资讯 | `get_global_news` | 全球快讯 |
| 📄 公告 | `get_company_public_info` | 公司公告 |
| 📄 报告 | `get_company_report` | 公司年报/季报 |
| 📈 实时行情 | `get_stock_individual_spot` | 所有 A 股、指数、基金实时行情 |
| 🔎 股票搜索 | `search_stock_info` | 按代码/名称模糊搜索股票 |
| 🔎 股票搜索 | `get_stock_info_by_code` | 按代码精确查询实时行情 |
| 🔎 ETF 搜索 | `search_etf_info` | 按代码/名称模糊搜索 ETF |
| 📅 其它 | `get_current_time_and_weekday` | 当前时间 & 星期 |

> 所有返回数据均以 **UTF‑8** 的 **JSON** 字符串形式返回

---

## 🚀 部署MCP服务器

1. Install [uv](https://docs.astral.sh/uv/getting-started/installation/)

2. Install dependencies:
```shell
uv sync
```
3. Add mcp config
```json
"mcpServers": {
    "stock-info-mcp": {
        "command": "uv",
        "args": [
            "--directory",
            "/path/to/StockInfoMCP",
            "run",
            "main.py"
        ]
    }
}
```

---

## 🗃️ 缓存机制

- **SQLite**：用于缓存 API 调用结果和基准数据（股票、ETF）。

> 缓存可降低对外部接口的请求频次，可自定义缓存时长。

---

> 如有任何问题或贡献想法，欢迎提交 Issue 或 Pull Request。