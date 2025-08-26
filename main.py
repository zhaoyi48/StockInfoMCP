from mcp.server.fastmcp import FastMCP
import adata
import pandas as pd  # For DataFrame handling, if needed
import sqlite3
import hashlib
import akshare as ak
from datetime import datetime
from typing import Optional
import json

# Initialize SQLite connection for caching (persistent, lightweight database)
conn = sqlite3.connect('cache.db', check_same_thread=False)
cur = conn.cursor()
cur.execute('''
    CREATE TABLE IF NOT EXISTS cache (
        key TEXT PRIMARY KEY,
        value TEXT,
        timestamp TEXT
    )
''')
cur.execute('''
    CREATE TABLE IF NOT EXISTS stocks (
        code TEXT PRIMARY KEY,
        name TEXT
    )
''')
cur.execute('''
    CREATE TABLE IF NOT EXISTS etf_info (
        code TEXT PRIMARY KEY,
        name TEXT
    )
''')
conn.commit()

def generate_cache_key(func_name: str, **kwargs) -> str:
    """Generate a unique cache key based on function name and arguments."""
    args_str = '_'.join(f"{k}:{v}" for k, v in sorted(kwargs.items()))
    hash_input = f"{func_name}_{args_str}".encode('utf-8')
    return hashlib.sha256(hash_input).hexdigest()

def get_from_cache(key: str, ttl: int) -> str | None:
    """Retrieve value from cache if it exists and is not expired."""
    cur.execute("SELECT value, timestamp FROM cache WHERE key = ?", (key,))
    result = cur.fetchone()
    if result:
        value, ts_str = result
        try:
            ts = datetime.fromisoformat(ts_str)
            if ttl is None:
                return value
            if (datetime.now() - ts).total_seconds() < ttl:
                return value
        except ValueError:
            pass  # Invalid timestamp, treat as expired
    return None

def set_to_cache(key: str, value: str):
    """Set value to cache with current timestamp."""
    ts = datetime.now().isoformat()
    cur.execute("INSERT OR REPLACE INTO cache (key, value, timestamp) VALUES (?, ?, ?)", (key, value, ts))
    conn.commit()

# Define TTLs for each function in seconds
CACHE_TTLS = {
    "get_ths_concept_constituents": 86400,  # 1 day
    "get_ths_concept_details": 86400,  # 1 day
    "get_recent_concept_fund_flows": 86400,  # 1 day
    "get_stock_financial_core": 2592000,  # 30 days
    "get_hot_concept_20_ths": 86400,  # 1 day
    "get_news": 0,
    "get_company_public_info": 1800,  # 30 minutes
    "get_company_report": None,
    "get_global_news": 1800,  # 30 minutes
    "get_stock_individual_spot": 1800,  # 30 minutes
    "get_current_time_and_weekday": 0,
    "get_all_stock_info": 86400,
    "get_stock_info_by_code": 86400,
    "search_stock_info": 0,
    "base_info": 2592000,# 30 days
    "get_stock_main_business": 2592000,# 30 days
    "etf_info": 2592000,# 30 days
    "search_etf_info": 0,
}

mcp = FastMCP(
    name="StockMCP"
)

@mcp.tool()
def get_ths_concept_constituents(concept_code: str) -> str:
    """Get constituents for a specific concept (code or name) as JSON./获取概念板块代码概念指数成分信息"""
    key = generate_cache_key("get_ths_concept_constituents", concept_code=concept_code)
    ttl = CACHE_TTLS["get_ths_concept_constituents"]
    cached = get_from_cache(key, ttl)
    if cached:
        return cached
    data = adata.stock.info.concept_constituent_ths(index_code=concept_code, wait_time=6000)
    df = pd.DataFrame(data)
    json_data = df.to_json(orient="records", force_ascii=False)
    set_to_cache(key, json_data)
    return json_data

@mcp.tool()
def get_ths_concept_details(stock_code: str) -> str:
    """Get details for a specific THS concept (code or name) as JSON./获取单只股票代码所属概念，输入为6位数字代码"""
    key = generate_cache_key("get_ths_concept_details", stock_code=stock_code)
    ttl = CACHE_TTLS["get_ths_concept_details"]
    cached = get_from_cache(key, ttl)
    if cached:
        return cached
    data = adata.stock.info.get_concept_ths(stock_code=stock_code)
    df = pd.DataFrame(data)
    json_data = df.to_json(orient="records", force_ascii=False)
    set_to_cache(key, json_data)
    return json_data

@mcp.tool()
def get_recent_concept_fund_flows(days: int = 5) -> str:
    """Get recent N days all concept fund flows as JSON./获取近N日所有概念流向"""
    key = generate_cache_key("get_recent_concept_fund_flows", days=days)
    ttl = CACHE_TTLS["get_recent_concept_fund_flows"]
    cached = get_from_cache(key, ttl)
    if cached:
        return cached
    data = adata.stock.market.all_capital_flow_east(days_type=days)
    df = pd.DataFrame(data)
    json_data = df.to_json(orient="records", force_ascii=False)
    set_to_cache(key, json_data)
    return json_data

@mcp.tool()
def get_stock_financial_core(stock_code: str) -> str:
    """Get financial core indicators for a stock as JSON./获取股票财务核心指标，输入为6位数字代码"""
    key = generate_cache_key("get_stock_financial_core", stock_code=stock_code)
    ttl = CACHE_TTLS["get_stock_financial_core"]
    cached = get_from_cache(key, ttl)
    if cached:
        return cached
    data = adata.stock.finance.get_core_index(stock_code=stock_code)
    df = pd.DataFrame(data)
    json_data = df.to_json(orient="records", force_ascii=False)
    set_to_cache(key, json_data)
    return json_data

@mcp.tool()
def get_hot_concept_20_ths() -> str:
    """Get hot_concept_20_ths as JSON./获取股票财务核心指标热门概念板块TOP20 返回字段名称:(rank 排名,concept_code 概念代码,concept_name 概念名称,change_pct 涨跌幅（%）,hot_value 热度值,hot_tag	热度标签)"""
    key = generate_cache_key("get_hot_concept_20_ths")
    ttl = CACHE_TTLS["get_hot_concept_20_ths"]
    cached = get_from_cache(key, ttl)
    if cached:
        return cached
    data = adata.sentiment.hot.hot_concept_20_ths()
    df = pd.DataFrame(data)
    json_data = df.to_json(orient="records", force_ascii=False)
    set_to_cache(key, json_data)
    return json_data

@mcp.tool()
def get_news(date: str) -> str:
    """Get get_news as JSON./获取新闻文字稿，日期参数YYYYMMDD"""
    key = generate_cache_key("get_news", date=date)
    ttl = CACHE_TTLS["get_news"]
    cached = get_from_cache(key, ttl)
    if cached:
        return cached
    data = ak.news_cctv(date=date)
    json_data = data.to_json(orient="records", force_ascii=False)
    set_to_cache(key, json_data)
    return json_data

@mcp.tool()
def get_global_news() -> str:
    """Get get_global_news as JSON./获取当日全球快讯"""
    key = generate_cache_key("get_global_news")
    ttl = CACHE_TTLS["get_global_news"]
    cached = get_from_cache(key, ttl)
    if cached:
        return cached
    data = ak.stock_info_global_sina()
    json_data = data.to_json(orient="records", force_ascii=False)
    set_to_cache(key, json_data)
    return json_data

@mcp.tool()
def get_company_public_info(date: str) -> str:
    """Get get_company_public_info as JSON./获取公司动态"""
    key = generate_cache_key("get_company_public_info", date=date)
    ttl = CACHE_TTLS["get_company_public_info"]
    cached = get_from_cache(key, ttl)
    if cached:
        return cached
    data = ak.stock_gsrl_gsdt_em(date=date)
    json_data = data.to_json(orient="records", force_ascii=False)
    set_to_cache(key, json_data)
    return json_data

@mcp.tool()
def get_company_report(date: str) -> str:
    """Get get_company_report as JSON. choice of {"XXXX0331", "XXXX0630", "XXXX0930", "XXXX1231"};/获取公司年报季报 日期例 {"XXXX0331", "XXXX0630", "XXXX0930", "XXXX1231"};"""
    key = generate_cache_key("get_company_report", date=date)
    ttl = CACHE_TTLS["get_company_report"]
    cached = get_from_cache(key, ttl)
    if cached:
        return cached
    data = ak.stock_yjbb_em(date=date)
    json_data = data.to_json(orient="records", force_ascii=False)
    set_to_cache(key, json_data)
    return json_data

@mcp.tool()
def get_stock_individual_spot(stock_id: str) -> str:
    """Get get_stock_individual_spot as JSON. /获取股票实时行情数据 证券代码，可以是 A 股个股代码（小写,不带点），A 股场内基金代码，A 股指数"""
    key = generate_cache_key("get_stock_individual_spot", stock=stock_id)
    ttl = CACHE_TTLS["get_stock_individual_spot"]
    cached = get_from_cache(key, ttl)
    if cached:
        return cached
    data = ak.stock_individual_spot_xq(symbol=stock_id)
    json_data = data.to_json(orient="records", force_ascii=False)
    set_to_cache(key, json_data)
    return json_data

@mcp.tool()
def get_current_time_and_weekday() -> str:
    """Get current time and weekday as JSON./获取当前时间和星期"""
    key = generate_cache_key("get_current_time_and_weekday")
    ttl = CACHE_TTLS["get_current_time_and_weekday"]
    cached = get_from_cache(key, ttl)
    if cached:
        return cached
    now = datetime.now()
    time_str = now.strftime("%Y-%m-%d %H:%M:%S")
    weekday = now.strftime("%A")
    json_data = json.dumps({"time": time_str, "weekday": weekday}, ensure_ascii=False)
    set_to_cache(key, json_data)
    return json_data

# @mcp.tool()
def get_all_stock_info() -> str:
    """Get get_all_stock_info as JSON./沪深京A股实时行情数据"""
    key = generate_cache_key("get_all_stock_info")
    ttl = CACHE_TTLS["get_all_stock_info"]
    cached = get_from_cache(key, ttl)
    if cached:
        return cached
    data = ak.stock_zh_a_spot_em()
    json_data = data.to_json(orient="records", force_ascii=False)
    set_to_cache(key, json_data)
    return json_data

def update_all_stock_info():
    """Update all stock info to database./更新基础信息表"""
    key_all = generate_cache_key("base_info")
    ttl_all = CACHE_TTLS["base_info"]
    cached_all = get_from_cache(key_all, ttl_all)
    if cached_all is None:
        data = ak.stock_zh_a_spot_em()
        json_all = data.to_json(orient="records", force_ascii=False)
        set_to_cache(key_all, json_all)
        # Update stocks table
        cur.execute("DELETE FROM stocks")
        conn.commit()
        for _, row in data.iterrows():
            code = row.get("代码")
            name = row.get("名称")
            if code and name:
                cur.execute("INSERT OR IGNORE INTO stocks (code, name) VALUES (?, ?)", (code, name))
        conn.commit()

@mcp.tool()
def search_stock_info(query: str) -> str:
    """
    Search for stock codes and names by fuzzy matching on code or name.
    按照股票代码或公司名称模糊搜索股票基础信息。   
    支持逗号分隔的多关键字查询，例如：300001,华为,601006   
    返回列表形式的 JSON，每条记录包含 `code` 与 `name`。
    """
    keywords = [kw.strip() for kw in query.split(',') if kw.strip()]
    if not keywords:
        return json.dumps([], ensure_ascii=False)
    # First, ensure the stock data is up to date
    key_all = generate_cache_key("base_info")
    ttl_all = CACHE_TTLS["base_info"]
    cached_all = get_from_cache(key_all, ttl_all)
    if cached_all is None:
        update_all_stock_info()
    # Now, check search cache
    key = generate_cache_key("search_stock_info", query=query)
    ttl = CACHE_TTLS["search_stock_info"]
    cached = get_from_cache(key, ttl)
    if cached:
        return cached
    # Query the table
    result_set = set()          # 用于去重
    for kw in keywords:
        cur.execute(
            "SELECT code, name FROM stocks WHERE code LIKE ? OR name LIKE ?",
            (f'%{kw}%', f'%{kw}%')
        )
        rows = cur.fetchall()
        for row in rows:
            if row:             # 保险防止空行
                result_set.add((row[0], row[1]))
    # 5. 构造返回值
    result_list = [{"code": code, "name": name} for code, name in result_set]
    json_data = json.dumps(result_list, ensure_ascii=False)
    set_to_cache(key, json_data)
    return json_data

@mcp.tool()
def get_stock_info_by_code(stock_code: str) -> str:
    """Get stock information by exact code as JSON./按照股票代码精确搜索股票当日行情数据，输入为6位数字代码"""
    key = generate_cache_key("get_stock_info_by_code", stock_code=stock_code)
    ttl = CACHE_TTLS["get_stock_info_by_code"]
    cached = get_from_cache(key, ttl)
    if cached:
        return cached
    # Ensure all stock info is up to date
    all_json = get_all_stock_info()  # this will fetch or from cache
    df = pd.read_json(all_json, orient="records")
    matching = df[df["代码"] == stock_code]
    if matching.empty:
        json_data = json.dumps({"error": "No matching stock found"}, ensure_ascii=False)
    else:
        json_data = matching.to_json(orient="records", force_ascii=False)
    set_to_cache(key, json_data)
    return json_data

@mcp.tool()
def get_stock_main_business(stock_code: str) -> str:
    """Get main business introduction for a stock as JSON./获取股票主营业务介绍，输入为6位数字代码"""
    key = generate_cache_key("get_stock_main_business", stock_code=stock_code)
    ttl = CACHE_TTLS["get_stock_main_business"]
    cached = get_from_cache(key, ttl)
    if cached:
        return cached
    data = ak.stock_zyjs_ths(symbol=stock_code)
    json_data = data.to_json(orient="records", force_ascii=False)
    set_to_cache(key, json_data)
    return json_data

def update_all_etf_info():
    """Update all stock info to database./更新基础信息表"""
    key_all = generate_cache_key("etf_info")
    ttl_all = CACHE_TTLS["etf_info"]
    cached_all = get_from_cache(key_all, ttl_all)
    if cached_all is None:
        data = pd.DataFrame(adata.fund.info.all_etf_exchange_traded_info())
        json_all = data.to_json(orient="records", force_ascii=False)
        set_to_cache(key_all, json_all)
        # Update stocks table
        cur.execute("DELETE FROM etf_info")
        conn.commit()
        for _, row in data.iterrows():
            code = row.get("fund_code")
            name = row.get("short_name")
            if code and name:
                cur.execute("INSERT OR IGNORE INTO etf_info (code, name) VALUES (?, ?)", (code, name))
        conn.commit()

@mcp.tool()
def search_etf_info(query: str) -> str:
    """
    Search for ETF codes and names by fuzzy matching on code or name.  
    支持逗号分隔（",") 的多关键字查询，例如：0050,科创,0054
    返回值为 JSON，列表中的每一项均包含 `code` 与 `name` 字段。"""
    # First, ensure the stock data is up to date
    keywords = [kw.strip() for kw in query.split(',') if kw.strip()]
    if not keywords:
        return json.dumps([], ensure_ascii=False)
    key_all = generate_cache_key("etf_info")
    ttl_all = CACHE_TTLS["etf_info"]
    cached_all = get_from_cache(key_all, ttl_all)
    if cached_all is None:
        update_all_etf_info()
    # Now, check search cache
    key = generate_cache_key("search_etf_info", query=query)
    ttl = CACHE_TTLS["search_etf_info"]
    cached = get_from_cache(key, ttl)
    if cached:
        return cached
    result_set = set()
    for kw in keywords:
        cur.execute(
            "SELECT code, name FROM etf_info WHERE code LIKE ? OR name LIKE ?",
            (f'%{kw}%', f'%{kw}%')
        )
        rows = cur.fetchall()
        for row in rows:
            if row:            # 保险防止空行
                result_set.add((row[0], row[1]))
    result_list = [{"code": code, "name": name} for code, name in result_set]
    # Query the table
    json_data = json.dumps(result_list, ensure_ascii=False)
    set_to_cache(key, json_data)
    return json_data

if __name__ == "__main__":
    # Initialize and run the server
    mcp.run(transport='stdio')