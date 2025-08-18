from mcp.server.fastmcp import FastMCP
import adata
import pandas as pd  # For DataFrame handling, if needed
import sqlite3
import hashlib
from datetime import datetime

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
    "get_recent_concept_fund_flows": 86400,  # 1 hour
    "get_stock_financial_core": 2592000,  # 30 days
    "get_hot_concept_20_ths": 86400,  # 1 day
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

if __name__ == "__main__":
    # Initialize and run the server
    mcp.run(transport='stdio')