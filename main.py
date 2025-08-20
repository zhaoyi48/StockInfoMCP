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
    """Get details for a specific THS concept (code or name) as JSON./获取单只股票代码所属概念"""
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
    """Get financial core indicators for a stock as JSON./获取股票财务核心指标"""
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
    """Get hot_concept_20_ths as JSON./获取股票财务核心指标热门概念板块TOP20"""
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
    """Get get_stock_individual_spot as JSON. /获取股票实时行情数据 证券代码，可以是 A 股个股代码，A 股场内基金代码，A 股指数"""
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

if __name__ == "__main__":
    # Initialize and run the server
    mcp.run(transport='stdio')