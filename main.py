from mcp.server.fastmcp import FastMCP
import adata
import pandas as pd
import sqlite3
import hashlib
import akshare as ak
from datetime import datetime
import json
import time
from functools import wraps

# ==============================
# 数据库缓存初始化
# ==============================

conn = sqlite3.connect('cache.db', check_same_thread=False)
cur = conn.cursor()

cur.execute("""
CREATE TABLE IF NOT EXISTS cache (
    key TEXT PRIMARY KEY,
    value TEXT,
    timestamp TEXT
)
""")

cur.execute("""
CREATE TABLE IF NOT EXISTS stocks (
    code TEXT PRIMARY KEY,
    name TEXT
)
""")

cur.execute("""
CREATE TABLE IF NOT EXISTS etf_info (
    code TEXT PRIMARY KEY,
    name TEXT
)
""")

conn.commit()

# ==============================
# MCP 初始化
# ==============================

mcp = FastMCP(name="StockMCP")

# ==============================
# 工具函数
# ==============================

def safe_json(obj):
    if isinstance(obj, dict):
        return {k: safe_json(v) for k, v in obj.items()}
    elif isinstance(obj, list):
        return [safe_json(i) for i in obj]
    elif hasattr(obj, "item"):
        return obj.item()
    else:
        return obj


def generate_cache_key(func_name: str, **kwargs) -> str:
    args_str = '_'.join(f"{k}:{v}" for k, v in sorted(kwargs.items()))
    raw = f"{func_name}_{args_str}".encode("utf-8")
    return hashlib.sha256(raw).hexdigest()

def get_from_cache(key: str, ttl: int | None):
    cur.execute("SELECT value, timestamp FROM cache WHERE key = ?", (key,))
    row = cur.fetchone()
    if not row:
        return None

    value, ts = row
    if ttl is None:
        return value

    if ttl == 0:
        return None

    try:
        ts = datetime.fromisoformat(ts)
        if (datetime.now() - ts).total_seconds() < ttl:
            return value
    except:
        return None

    return None

def set_to_cache(key: str, value: str):
    ts = datetime.now().isoformat()
    cur.execute(
        "INSERT OR REPLACE INTO cache (key,value,timestamp) VALUES (?,?,?)",
        (key, value, ts)
    )
    conn.commit()

def df_to_json(data) -> str:
    if isinstance(data, pd.DataFrame):
        return data.to_json(orient="records", force_ascii=False)
    return pd.DataFrame(data).to_json(orient="records", force_ascii=False)

def get_kline(stock_code: str, period: str = "daily", count: int = 200):
    """
    获取股票K线数据
    period: daily / weekly / monthly
    """
    if period == "daily":
        df = ak.stock_zh_a_hist(symbol=stock_code, adjust="qfq")
    elif period == "weekly":
        df = ak.stock_zh_a_hist(symbol=stock_code, period="weekly", adjust="qfq")
    elif period == "monthly":
        df = ak.stock_zh_a_hist(symbol=stock_code, period="monthly", adjust="qfq")
    else:
        raise ValueError("period must be daily/weekly/monthly")

    df = df.rename(columns={
        "日期": "date",
        "开盘": "open",
        "收盘": "close",
        "最高": "high",
        "最低": "low",
        "成交量": "volume"
    })

    return df.tail(count).reset_index(drop=True)

def add_technical_indicators(df: pd.DataFrame) -> pd.DataFrame:
    close = df["close"]

    # MA
    df["ma5"] = close.rolling(5).mean()
    df["ma10"] = close.rolling(10).mean()
    df["ma20"] = close.rolling(20).mean()

    # EMA
    df["ema12"] = close.ewm(span=12).mean()
    df["ema26"] = close.ewm(span=26).mean()

    # MACD
    df["dif"] = df["ema12"] - df["ema26"]
    df["dea"] = df["dif"].ewm(span=9).mean()
    df["macd"] = (df["dif"] - df["dea"]) * 2

    # RSI
    delta = close.diff()
    gain = delta.where(delta > 0, 0).rolling(14).mean()
    loss = -delta.where(delta < 0, 0).rolling(14).mean()
    rs = gain / loss
    df["rsi"] = 100 - (100 / (1 + rs))

    # KDJ
    low_n = df["low"].rolling(9).min()
    high_n = df["high"].rolling(9).max()
    rsv = (close - low_n) / (high_n - low_n) * 100
    df["k"] = rsv.ewm(com=2).mean()
    df["d"] = df["k"].ewm(com=2).mean()
    df["j"] = 3 * df["k"] - 2 * df["d"]

    # BOLL
    mid = close.rolling(20).mean()
    std = close.rolling(20).std()
    df["boll_mid"] = mid
    df["boll_up"] = mid + 2 * std
    df["boll_low"] = mid - 2 * std

    return df

def analyze_trade_signal(df: pd.DataFrame):
    latest = df.iloc[-1]
    prev = df.iloc[-2]

    close = latest["close"]
    high = latest["high"]
    low = latest["low"]

    ma5 = latest["ma5"]
    ma10 = latest["ma10"]
    ma20 = latest["ma20"]

    dif = latest["dif"]
    dea = latest["dea"]
    macd = latest["macd"]

    rsi = latest["rsi"]

    boll_up = latest["boll_up"]
    boll_mid = latest["boll_mid"]
    boll_low = latest["boll_low"]

    # 趋势判断
    is_bull = ma5 > ma10 > ma20 and dif > dea and macd > 0 and 40 < rsi < 70

    # ===== 买入价模型 =====

    # 回调买
    pullback_buy = min(ma10, boll_mid)

    # 确保回调买在当前价下方
    if pullback_buy >= close:
        pullback_buy = close * 0.97

    # 突破买
    breakout_buy = round(high * 1.01, 2)

    # 震荡低吸
    range_buy = round(boll_low * 1.02, 2)

    # 根据趋势选择模型
    if is_bull:
        buy_price = round(pullback_buy, 2)
        model = "回调买"
    else:
        buy_price = range_buy
        model = "震荡低吸"

    # ===== 止损 =====
    stop_loss = round(min(low * 0.98, ma20 * 0.98), 2)

    # ===== 止盈 =====
    risk = buy_price - stop_loss
    take_profit = round(buy_price + risk * 2, 2)

    # ===== 信号判断 =====
    if is_bull and close <= buy_price * 1.03:
        signal = "买入"
    elif dif < dea and macd < 0:
        signal = "卖出"
    else:
        signal = "观望"

    return {
        "signal": signal,
        "model": model,
        "current_price": round(close, 2),
        "buy_price": buy_price,
        "stop_loss": stop_loss,
        "take_profit": take_profit,
        "trend": "多头趋势" if is_bull else "震荡/空头",
        "rsi": round(rsi, 2),
        "macd": round(macd, 2)
    }

def get_kline_df(stock_code: str, period="daily", count=200) -> pd.DataFrame:
    json_data = get_kline_data(stock_code, period, count)
    return pd.read_json(json_data)


def add_weekly_indicators(df: pd.DataFrame) -> pd.DataFrame:
    close = df["close"]

    df["ma5"] = close.rolling(5).mean()
    df["ma10"] = close.rolling(10).mean()

    df["ema12"] = close.ewm(span=12).mean()
    df["ema26"] = close.ewm(span=26).mean()

    df["dif"] = df["ema12"] - df["ema26"]
    df["dea"] = df["dif"].ewm(span=9).mean()
    df["macd"] = (df["dif"] - df["dea"]) * 2

    return df


def volume_confirm(df: pd.DataFrame):
    vol = df["volume"]
    vol_ma5 = vol.rolling(5).mean()
    vol_ma10 = vol.rolling(10).mean()

    latest = df.iloc[-1]
    latest_vol = latest["volume"]

    is_volume_up = latest_vol > vol_ma5.iloc[-1] and latest_vol > vol_ma10.iloc[-1]
    return is_volume_up, round(latest_vol, 0), round(vol_ma5.iloc[-1], 0)


def analyze_multi_timeframe_trade(stock_code: str):
    # ===== 日线 =====
    daily_df = get_kline_df(stock_code, "daily", 200)
    daily_df = add_technical_indicators(daily_df)

    daily_latest = daily_df.iloc[-1]

    # ===== 周线 =====
    weekly_df = get_kline_df(stock_code, "weekly", 120)
    weekly_df = add_weekly_indicators(weekly_df)

    weekly_latest = weekly_df.iloc[-1]

    # ===== 成交量确认 =====
    is_volume_up, vol, vol_ma = volume_confirm(daily_df)

    # ===== 日线趋势 =====
    daily_bull = (
        daily_latest["ma5"] > daily_latest["ma10"] > daily_latest["ma20"]
        and daily_latest["dif"] > daily_latest["dea"]
        and daily_latest["macd"] > 0
        and 40 < daily_latest["rsi"] < 70
    )

    # ===== 周线趋势 =====
    weekly_bull = (
        weekly_latest["ma5"] > weekly_latest["ma10"]
        and weekly_latest["dif"] > weekly_latest["dea"]
        and weekly_latest["macd"] > 0
    )

    # ===== 共振判断 =====
    is_resonance = daily_bull and weekly_bull

    close = daily_latest["close"]
    high = daily_latest["high"]
    low = daily_latest["low"]

    ma10 = daily_latest["ma10"]
    ma20 = daily_latest["ma20"]

    boll_mid = daily_latest["boll_mid"]
    boll_low = daily_latest["boll_low"]

    # ===== 买入模型 =====
    pullback_buy = min(ma10, boll_mid)
    if pullback_buy >= close:
        pullback_buy = close * 0.97

    range_buy = boll_low * 1.02

    if is_resonance:
        buy_price = round(pullback_buy, 2)
        model = "多周期共振回调买"
    else:
        buy_price = round(range_buy, 2)
        model = "震荡低吸"

    # ===== 风控模型 =====
    stop_loss = round(min(low * 0.98, ma20 * 0.98), 2)
    risk = buy_price - stop_loss
    take_profit = round(buy_price + risk * 2, 2)

    # ===== 信号 =====
    if is_resonance and is_volume_up and close <= buy_price * 1.03:
        signal = "强烈买入"
    elif not weekly_bull:
        signal = "不建议参与"
    elif daily_latest["dif"] < daily_latest["dea"]:
        signal = "卖出"
    else:
        signal = "观望"

    return {
        "signal": signal,
        "model": model,
        "trend_daily": "多头" if daily_bull else "震荡/空头",
        "trend_weekly": "多头" if weekly_bull else "震荡/空头",
        "resonance": "是" if is_resonance else "否",
        "volume_confirm": "是" if is_volume_up else "否",
        "current_price": round(close, 2),
        "buy_price": buy_price,
        "stop_loss": stop_loss,
        "take_profit": take_profit,
        "volume": vol,
        "volume_ma5": vol_ma,
        "rsi": round(daily_latest["rsi"], 2),
        "macd": round(daily_latest["macd"], 2)
    }

def analyze_t_suitability(df: pd.DataFrame, window=20):
    """
    用历史日线预测未来是否适合做T
    """

    high = df["high"]
    low = df["low"]
    close = df["close"]
    volume = df["volume"]

    # ===== 波动能力 =====
    tr = pd.concat([
        high - low,
        (high - close.shift()).abs(),
        (low - close.shift()).abs()
    ], axis=1).max(axis=1)

    atr = tr.rolling(window).mean()

    # ===== 振幅 =====
    amplitude = (high - low) / close.shift() * 100
    avg_amplitude = amplitude.rolling(window).mean()

    # ===== 布林带宽度 =====
    ma20 = close.rolling(20).mean()
    std20 = close.rolling(20).std()

    boll_width = (std20 * 4) / ma20 * 100  # 上下轨距离

    # ===== 均线回归能力 =====
    deviation = (close - ma20) / ma20 * 100
    deviation_std = deviation.rolling(window).std()

    # ===== 流动性 =====
    vol_ma20 = volume.rolling(20).mean()

    latest = df.iloc[-1]

    score = 0

    # 波动评分
    if atr.iloc[-1] / close.iloc[-1] * 100 > 2:
        score += 25

    # 振幅评分
    if avg_amplitude.iloc[-1] > 3:
        score += 25

    # 波动稳定评分
    if boll_width.iloc[-1] > 8:
        score += 20

    # 均值回归评分
    if deviation_std.iloc[-1] > 1.5:
        score += 20

    # 流动性评分
    if vol_ma20.iloc[-1] > df["volume"].median():
        score += 10

    suitability = "非常适合做T" if score >= 80 else \
                  "适合做T" if score >= 60 else \
                  "一般" if score >= 40 else \
                  "不适合做T"

    # ===== 未来做T区间预测 =====
    expected_range = atr.iloc[-1] * 1.2
    expected_low = round(close.iloc[-1] - expected_range, 2)
    expected_high = round(close.iloc[-1] + expected_range, 2)

    return {
        "t_suitability": suitability,
        "score": score,
        "avg_amplitude_pct": round(avg_amplitude.iloc[-1], 2),
        "atr": round(atr.iloc[-1], 2),
        "boll_width_pct": round(boll_width.iloc[-1], 2),
        "mean_reversion_strength": round(deviation_std.iloc[-1], 2),
        "liquidity_volume_ma20": int(vol_ma20.iloc[-1]),
        "expected_t_buy_zone": expected_low,
        "expected_t_sell_zone": expected_high
    }

def calc_a_share_fee(buy_price, sell_price, shares, is_shanghai=True, commission_rate=0.00025):
    buy_amount = buy_price * shares
    sell_amount = sell_price * shares

    # 佣金
    buy_commission = max(buy_amount * commission_rate, 5)
    sell_commission = max(sell_amount * commission_rate, 5)

    # 印花税（仅卖出）
    stamp_tax = sell_amount * 0.001

    # 过户费（仅沪市）
    transfer_fee = (buy_amount + sell_amount) * 0.00001 if is_shanghai else 0

    total_fee = buy_commission + sell_commission + stamp_tax + transfer_fee

    return {
        "buy_commission": round(buy_commission, 2),
        "sell_commission": round(sell_commission, 2),
        "stamp_tax": round(stamp_tax, 2),
        "transfer_fee": round(transfer_fee, 2),
        "total_fee": round(total_fee, 2)
    }

def calc_break_even_price(buy_price, shares, is_shanghai=True, commission_rate=0.00025):
    buy_amount = buy_price * shares
    buy_commission = max(buy_amount * commission_rate, 5)
    transfer_fee = buy_amount * 0.00001 if is_shanghai else 0

    cost = buy_amount + buy_commission + transfer_fee

    # 反推卖出价使得盈亏=0
    # sell_price * shares - sell_commission - stamp_tax - transfer_fee = cost
    # 近似解：
    fee_rate = commission_rate + 0.001 + (0.00001 if is_shanghai else 0)
    break_even_price = cost / (shares * (1 - fee_rate))

    return round(break_even_price, 3)

def calc_t_profit(buy_price, sell_price, shares, is_shanghai=True):
    fee = calc_a_share_fee(buy_price, sell_price, shares, is_shanghai)

    buy_amount = buy_price * shares
    sell_amount = sell_price * shares

    profit = sell_amount - buy_amount - fee["total_fee"]

    return {
        "gross_profit": round(sell_amount - buy_amount, 2),
        "total_fee": fee["total_fee"],
        "net_profit": round(profit, 2),
        "profit_rate": round(profit / buy_amount * 100, 2)
    }


def analyze_t_suitability_with_fee(df: pd.DataFrame, shares=100, is_shanghai=True):
    high = df["high"]
    low = df["low"]
    close = df["close"]

    tr = pd.concat([
        high - low,
        (high - close.shift()).abs(),
        (low - close.shift()).abs()
    ], axis=1).max(axis=1)

    atr = tr.rolling(20).mean().iloc[-1]
    current_price = close.iloc[-1]

    # 预测做T区间
    expected_buy = round(current_price - atr * 0.6, 2)
    expected_sell = round(current_price + atr * 0.6, 2)

    # 计算收益
    profit_info = calc_t_profit(expected_buy, expected_sell, shares, is_shanghai)

    # 保本价
    break_even = calc_break_even_price(expected_buy, shares, is_shanghai)

    # 是否值得做T
    if profit_info["net_profit"] > 0 and profit_info["profit_rate"] > 0.3:
        t_advice = "可以做T"
    else:
        t_advice = "不建议做T（手续费吞噬利润）"

    return {
        "t_advice": t_advice,
        "current_price": round(current_price, 2),
        "expected_buy_price": expected_buy,
        "expected_sell_price": expected_sell,
        "break_even_price": break_even,
        "net_profit": profit_info["net_profit"],
        "profit_rate_pct": profit_info["profit_rate"],
        "fee": profit_info["total_fee"]
    }



# ==============================
# 缓存 TTL 策略（秒）
# None = 永久缓存
# 0 = 不缓存
# ==============================

CACHE_TTLS = {
    "get_hot_concept_20_ths": 86400,
    "get_ths_concept_constituents": 86400,
    "get_ths_concept_details": 86400,
    "get_recent_concept_fund_flows": 86400,
    "get_stock_financial_core": 2592000,
    "get_stock_financial_core_info": 2592000,
    "get_news": 2592000,
    "get_global_news": 1800,
    "get_company_public_info": 1800,
    "get_stock_individual_spot": 1800,
    "get_current_time_and_weekday": 0,
    "search_stock_info": 86400,
    "search_etf_info": 86400,
    "base_info": 2592000,
    "etf_info": 2592000,
    "get_stock_technical_indicators": 1800,   # 30分钟
    "get_stock_trade_advice": 1800,
    "get_kline_data": 1800,   # 行情缓存60秒
    "get_stock_t_suitability": 18000,
    "get_stock_t_suitability_with_fee": 18000
}

# ==============================
# 缓存装饰器
# ==============================

CACHE = {}

def make_cache_key(func_name, args, kwargs):
    raw = json.dumps({
        "func": func_name,
        "args": args,
        "kwargs": kwargs
    }, sort_keys=True, default=str)

    return hashlib.md5(raw.encode("utf-8")).hexdigest()


def cached_tool(name):
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            ttl = CACHE_TTLS.get(name, 60)   # 默认 60 秒
            key = make_cache_key(name, args, kwargs)
            now = time.time()

            if key in CACHE:
                data, ts = CACHE[key]
                if now - ts < ttl:
                    return data

            result = func(*args, **kwargs)
            CACHE[key] = (result, now)
            return result

        return wrapper
    return decorator

# ==============================
# 数据同步
# ==============================

def update_all_stock_info():
    key = generate_cache_key("base_info")
    ttl = CACHE_TTLS["base_info"]

    cached = get_from_cache(key, ttl)
    if cached:
        # 缓存有效，不需要更新
        return

    print("Updating stock base info from akshare...")

    data = ak.stock_zh_a_spot_em()
    json_all = data.to_json(orient="records", force_ascii=False)

    # 更新缓存标记
    set_to_cache(key, json_all)

    # 更新数据库表
    cur.execute("DELETE FROM stocks")
    for _, row in data.iterrows():
        code = row.get("代码")
        name = row.get("名称")
        if code and name:
            cur.execute("INSERT OR IGNORE INTO stocks VALUES (?,?)", (code, name))
    conn.commit()

def update_all_etf_info():
    key = generate_cache_key("etf_info")
    ttl = CACHE_TTLS["etf_info"]

    cached = get_from_cache(key, ttl)
    if cached:
        # 缓存有效，不更新
        return

    print("Updating ETF base info from adata...")

    data = pd.DataFrame(adata.fund.info.all_etf_exchange_traded_info())
    json_all = data.to_json(orient="records", force_ascii=False)

    # 更新缓存标记
    set_to_cache(key, json_all)

    # 更新数据库表
    cur.execute("DELETE FROM etf_info")
    for _, row in data.iterrows():
        code = row.get("fund_code")
        name = row.get("short_name")
        if code and name:
            cur.execute("INSERT OR IGNORE INTO etf_info VALUES (?,?)", (code, name))
    conn.commit()

@cached_tool("get_kline_data")
def get_kline_data(stock_code: str, period: str = "daily", count: int = 200):
    if period == "daily":
        df = ak.stock_zh_a_hist(symbol=stock_code, adjust="qfq")
    elif period == "weekly":
        df = ak.stock_zh_a_hist(symbol=stock_code, period="weekly", adjust="qfq")
    elif period == "monthly":
        df = ak.stock_zh_a_hist(symbol=stock_code, period="monthly", adjust="qfq")
    else:
        raise ValueError("period must be daily/weekly/monthly")

    df = df.rename(columns={
        "日期": "date",
        "开盘": "open",
        "收盘": "close",
        "最高": "high",
        "最低": "low",
        "成交量": "volume"
    })

    return df.tail(count).to_json(orient="records", force_ascii=False)


# ==============================
# MCP 工具定义
# ==============================

@mcp.tool()
@cached_tool("get_hot_concept_20_ths")
def get_hot_concept_20_ths() -> str:
    """
    获取同花顺热门概念板块 TOP20，用于分析当前市场最热门题材方向。
    返回字段：排名、概念代码、概念名称、涨跌幅、热度值、热度标签
    """
    data = adata.sentiment.hot.hot_concept_20_ths()
    return df_to_json(data)

@mcp.tool()
@cached_tool("get_ths_concept_constituents")
def get_ths_concept_constituents(concept_code: str) -> str:
    """获取指定概念板块的成分股列表"""
    data = adata.stock.info.concept_constituent_ths(index_code=concept_code, wait_time=6000)
    return df_to_json(data)

@mcp.tool()
@cached_tool("get_ths_concept_details")
def get_ths_concept_details(stock_code: str) -> str:
    """获取指定股票所属的概念板块"""
    data = adata.stock.info.get_concept_ths(stock_code=stock_code)
    return df_to_json(data)

@mcp.tool()
@cached_tool("get_recent_concept_fund_flows")
def get_recent_concept_fund_flows(days: int = 5) -> str:
    """获取最近 N 日概念资金流向"""
    data = adata.stock.market.all_capital_flow_east(days_type=days)
    return df_to_json(data)

@mcp.tool()
@cached_tool("get_stock_financial_core")
def get_stock_financial_core(stock_code: str) -> str:
    """获取股票核心财务指标"""
    data = adata.stock.finance.get_core_index(stock_code=stock_code)
    return df_to_json(data)

@mcp.tool()
@cached_tool("get_stock_financial_core_info")
def get_stock_financial_core_info(stock_code: str, year: str) -> str:
    """获取指定股票某一年的财务指标"""
    all_json = get_stock_financial_core(stock_code)
    df = pd.read_json(all_json)
    df["year"] = pd.to_datetime(df["report_date"], errors="coerce").dt.year
    result = df[df["year"] == int(year)]

    if result.empty:
        return json.dumps({"error": "No financial data found"}, ensure_ascii=False)

    return result.to_json(orient="records", force_ascii=False)

@mcp.tool()
@cached_tool("get_news")
def get_news(date: str) -> str:
    """获取 CCTV 新闻文字稿 YYYYMMDD"""
    data = ak.news_cctv(date=date)
    return df_to_json(data)

@mcp.tool()
@cached_tool("get_global_news")
def get_global_news() -> str:
    """获取当日全球快讯"""
    data = ak.stock_info_global_sina()
    return df_to_json(data)

@mcp.tool()
@cached_tool("get_company_public_info")
def get_company_public_info(date: str) -> str:
    """获取上市公司公告 YYYYMMDD"""
    data = ak.stock_gsrl_gsdt_em(date=date)
    return df_to_json(data)

@mcp.tool()
@cached_tool("get_stock_individual_spot")
def get_stock_individual_spot(stock_id: str) -> str:
    """获取股票实时行情"""
    data = ak.stock_individual_spot_xq(symbol=stock_id)
    return df_to_json(data)

@mcp.tool()
def get_current_time_and_weekday() -> str:
    now = datetime.now()
    return json.dumps({
        "time": now.strftime("%Y-%m-%d %H:%M:%S"),
        "weekday": now.strftime("%A")
    }, ensure_ascii=False)

@mcp.tool()
def search_stock_info(query: str) -> str:
    """模糊搜索股票代码或名称"""
    keywords = [kw.strip() for kw in query.split(',') if kw.strip()]
    if not keywords:
        return json.dumps([], ensure_ascii=False)

    update_all_stock_info()

    result = set()
    for kw in keywords:
        cur.execute("SELECT code,name FROM stocks WHERE code LIKE ? OR name LIKE ?",
                    (f"%{kw}%", f"%{kw}%"))
        for row in cur.fetchall():
            result.add(row)

    return json.dumps([{"code": c, "name": n} for c, n in result], ensure_ascii=False)

@mcp.tool()
def search_etf_info(query: str) -> str:
    """模糊搜索 ETF 代码或名称"""
    keywords = [kw.strip() for kw in query.split(',') if kw.strip()]
    if not keywords:
        return json.dumps([], ensure_ascii=False)

    update_all_etf_info()

    result = set()
    for kw in keywords:
        cur.execute("SELECT code,name FROM etf_info WHERE code LIKE ? OR name LIKE ?",
                    (f"%{kw}%", f"%{kw}%"))
        for row in cur.fetchall():
            result.add(row)

    return json.dumps([{"code": c, "name": n} for c, n in result], ensure_ascii=False)

@mcp.tool()
@cached_tool("get_stock_technical_indicators")
def get_stock_technical_indicators(
    stock_code: str,
    period: str = "daily",
    count: int = 200
) -> str:
    """
    【功能说明】
    获取股票K线数据并自动计算技术指标

    【支持指标】
    MA5, MA10, MA20
    EMA12, EMA26
    MACD(DIF, DEA, MACD)
    RSI(14)
    KDJ(9,3,3)
    布林带(BOLL)

    【参数说明】
    stock_code: 股票代码，如 600519
    period: daily / weekly / monthly
    count: K线数量，默认200

    【返回格式】
    JSON 数组，每一行包含 K线 + 技术指标
    """

    df = get_kline_data(stock_code, period, count)
    df = add_technical_indicators(df)

    return df.to_json(orient="records", force_ascii=False)

@mcp.tool()
@cached_tool("get_stock_trade_advice")
def get_stock_trade_advice(stock_code: str) -> str:
    """
    【功能说明】
    自动分析指定股票的买入价、止损价、止盈价，并给出操作建议。

    【分析模型】
    - 均线趋势系统
    - MACD 趋势系统
    - RSI 强弱过滤
    - 布林带支撑压力

    【返回字段】
    - signal: 买入 / 卖出 / 观望
    - current_price: 当前价
    - buy_price: 推荐买入价
    - stop_loss: 止损价
    - take_profit: 止盈价
    - trend: 趋势判断
    - rsi: RSI 值
    - macd: MACD 值

    【适用场景】
    短中线波段交易参考
    """

    df = get_kline(stock_code, period="daily", count=200)
    df = add_technical_indicators(df)

    result = analyze_trade_signal(df)

    return json.dumps(safe_json(result), ensure_ascii=False)

@mcp.tool()
@cached_tool("get_stock_trade_advice_pro")
def get_stock_trade_advice_pro(stock_code: str) -> str:
    """
    多周期共振交易决策引擎（日线 + 周线 + 成交量）

    返回：
    - 操作信号
    - 推荐买入价
    - 止损价
    - 止盈价
    - 趋势判断
    - 成交量确认
    """

    result = analyze_multi_timeframe_trade(stock_code)
    return json.dumps(safe_json(result), ensure_ascii=False)

@mcp.tool()
@cached_tool("get_stock_t_suitability")
def get_stock_t_suitability(stock_code: str) -> str:
    """
    基于历史日线数据预测未来是否适合做T

    返回：
    - 做T适配度等级
    - 综合评分（0~100）
    - 日均振幅
    - ATR 波动空间
    - 布林带宽度
    - 均值回归强度
    - 预期未来做T区间
    """

    # 复用你已有的行情缓存接口
    df = get_kline_df(stock_code, "daily", 120)

    result = analyze_t_suitability(df)

    return json.dumps(safe_json(result), ensure_ascii=False)

@mcp.tool()
@cached_tool("get_stock_t_suitability_with_fee")
def get_stock_t_suitability_with_fee(stock_code: str, shares: int = 100) -> str:
    """
    基于历史日线数据预测未来是否适合做T(包含手续费)

    返回：
    - 做T适配度等级
    - 综合评分（0~100）
    - 日均振幅
    - ATR 波动空间
    - 布林带宽度
    - 均值回归强度
    - 预期未来做T区间
    """

    # 判断是否沪市
    is_shanghai = stock_code.startswith("6")

    # 复用你已有的行情缓存接口
    df = get_kline_df(stock_code, "daily", 120)

    result = analyze_t_suitability_with_fee(df, shares, is_shanghai)

    return json.dumps(safe_json(result), ensure_ascii=False)





# ==============================
# MCP 启动
# ==============================

if __name__ == "__main__":
    mcp.run(transport="stdio")
