from mcp.server.fastmcp import FastMCP
import adata
import pandas as pd  # For DataFrame handling, if needed

mcp = FastMCP(
    name="StockMCP"
)

@mcp.tool()
def get_ths_concept_constituents(concept_code: str) -> str:
    """Get constituents for a specific concept (code or name) as JSON./获取概念板块代码概念指数成分信息"""
    data = adata.stock.info.concept_constituent_ths(index_code=concept_code,wait_time=6000)
    df = pd.DataFrame(data)
    return df.to_json(orient="records", force_ascii=False)

@mcp.tool()
def get_ths_concept_details(stock_code: str) -> str:
    """Get details for a specific THS concept (code or name) as JSON./获取单只股票代码所属概念"""
    data = adata.stock.info.get_concept_ths(stock_code=stock_code)
    df = pd.DataFrame(data)
    return df.to_json(orient="records", force_ascii=False)

@mcp.tool()
def get_recent_concept_fund_flows(days: int = 5) -> str:
    """Get recent N days all concept fund flows as JSON./获取近N日所有概念流向"""
    data = adata.stock.market.all_capital_flow_east(days_type=days)
    df = pd.DataFrame(data)
    return df.to_json(orient="records", force_ascii=False)

@mcp.tool()
def get_stock_financial_core(stock_code: str) -> str:
    """Get financial core indicators for a stock as JSON./获取股票财务核心指标"""
    data = adata.stock.finance.get_core_index(stock_code=stock_code)
    df = pd.DataFrame(data)
    return df.to_json(orient="records", force_ascii=False)

@mcp.tool()
def get_hot_concept_20_ths() -> str:
    """Get hot_concept_20_ths as JSON./获取股票财务核心指标热门概念板块TOP20"""
    data = adata.sentiment.hot.hot_concept_20_ths()
    df = pd.DataFrame(data)
    return df.to_json(orient="records", force_ascii=False)

if __name__ == "__main__":
    # Initialize and run the server
    mcp.run(transport='stdio')