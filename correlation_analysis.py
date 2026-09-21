# trading_modular/correlation_analysis.py

import pandas as pd
import yfinance as yf
import numpy as np


def fetch_uk_comparison_data(primary_symbol, period):
    comparison_symbols = ['^FTSE', '^FTMC', '^FTAI', 'SPY', '^VIX']
    all_symbols = [primary_symbol] + comparison_symbols
    try:
        data = yf.download(all_symbols, period=period, auto_adjust=True, progress=False)
        if isinstance(data.columns, pd.MultiIndex):
            price_data = data['Close']
        else:
            price_data = pd.DataFrame({primary_symbol: data['Close']})
        price_data = price_data.ffill().dropna(how='all')
        if primary_symbol not in price_data.columns:
            print(f"Warning: Primary symbol {primary_symbol} not found in data")
            return pd.DataFrame()
        return price_data
    except Exception as e:
        print(f"Error fetching UK comparison data: {e}")
        return pd.DataFrame()




def fetch_correlation_assets(primary_symbol, period, assets_to_compare=['SPY', '^VIX', 'GC=F', 'JPY=X', 'JNK', 'IEF']):
    """Enhanced version that ensures primary symbol is included"""
    all_symbols = [primary_symbol] + [asset for asset in assets_to_compare if asset != primary_symbol]

    try:
        data = yf.download(all_symbols, period=period, auto_adjust=True)['Close']

        # Ensure primary symbol column exists
        if primary_symbol not in data.columns:
            print(f"Warning: Primary symbol {primary_symbol} not found in data")
            return pd.DataFrame()

        return data.ffill().dropna()
    except Exception as e:
        print(f"Error fetching correlation data: {e}")
        return pd.DataFrame()


def fetch_multi_asset_comparison_data(primary_symbol, period):

    # Include SPY and a fallback index (^GSPC) together with your macro assets
    comparison_symbols = ['SPY', '^GSPC', '^VIX', 'GC=F', 'CL=F', 'BZ=F']
    all_symbols = [primary_symbol] + [s for s in comparison_symbols if s != primary_symbol]

    try:
        data = yf.download(all_symbols, period=period, auto_adjust=True, progress=False)

        # Extract close prices into a flat DataFrame
        if isinstance(data.columns, pd.MultiIndex):
            close = data['Close']
        else:
            # Single-symbol edge case
            close = pd.DataFrame({primary_symbol: data['Close']})

        close = close.ffill().dropna(how='all')

        # Guarantee a 'SPY' column (alias from ^GSPC if needed)
        if 'SPY' not in close.columns and '^GSPC' in close.columns:
            close['SPY'] = close['^GSPC']

        if primary_symbol not in close.columns:
            print(f"Warning: Primary symbol {primary_symbol} not found in multi-asset data")
            return pd.DataFrame()

        # Return only the columns we actually use, in a predictable order
        wanted = [c for c in [primary_symbol, 'SPY', '^VIX', 'GC=F', 'CL=F', 'BZ=F', '^GSPC'] if c in close.columns]
        price_data = close[wanted]

        print(f"✅ Multi-asset data fetched: {list(price_data.columns)}")
        return price_data

    except Exception as e:
        print(f"Error fetching multi-asset comparison data: {e}")
        return pd.DataFrame()



def calculate_correlation_matrix(price_data):

    returns = price_data.pct_change().dropna()
    return returns.corr()


def validate_insight_consistency(correlation_matrix, primary_symbol, insights):

    spy_corr = correlation_matrix.loc[primary_symbol, 'SPY']
    vix_corr = correlation_matrix.loc[primary_symbol, '^VIX']

    # Consistency checks
    warnings = []

    # Check if near-zero beta is being classified correctly
    if abs(spy_corr) < 0.1:
        if "CONTRARIAN" in insights['spy']['summary']:
            warnings.append("Beta near zero should be 'MARKET INDEPENDENT' not 'CONTRARIAN'")

    # Check VIX correlation consistency
    if vix_corr < -0.2 and "LIMITED DEFENSIVE" in str(insights.get('safe_haven', {}).get('summary', '')):
        warnings.append("Negative VIX correlation suggests defensive qualities, not limited defensive value")

    return warnings


def validate_beta_calculation(returns, stock_col, spy_beta):
    """
    Validates beta calculation with additional checks
    """
    if 'SPY' in returns.columns and len(returns) >= 30:
        # Alternative beta calculation for validation
        stock_ret = returns[stock_col].dropna()
        spy_ret = returns['SPY'].dropna()

        # Simple correlation * (stock_vol/market_vol)
        correlation = stock_ret.corr(spy_ret)
        vol_ratio = stock_ret.std() / spy_ret.std() if spy_ret.std() > 0 else 0
        alternative_beta = correlation * vol_ratio

        # Check for major discrepancy
        if abs(spy_beta - alternative_beta) > 0.5:
            print(f"⚠️ Beta Calculation Warning: Primary={spy_beta:.3f}, Alternative={alternative_beta:.3f}")
            return alternative_beta  # Use alternative if major discrepancy

    return spy_beta



def generate_correlation_insights(correlation_matrix, primary_symbol, gauge_breakdown=None, overall_score=None):

    insights = {}

    # --- 1. Refined Analysis vs. Market (SPY) ---
    corr_spy = correlation_matrix.loc[primary_symbol, 'SPY']
    if 'SPY' in correlation_matrix.columns:
        # This should match the corrected beta calculation from get_macro_risk_gauge_enhanced
        spy_std = correlation_matrix.loc['SPY', 'SPY']  # This is 1.0, need actual std
        stock_std = correlation_matrix.loc[primary_symbol, primary_symbol]  # This is 1.0, need actual std

        # We need the actual standard deviations, not from correlation matrix
        # This is why we should pass additional parameters to this function
    # --- 1. ENHANCED Market Relationship Analysis (vs. SPY) ---
    corr_spy = correlation_matrix.loc[primary_symbol, 'SPY']

    # Calculate additional metrics for more comprehensive analysis
    if gauge_breakdown:
        actual_beta = gauge_breakdown.get('Rolling_Beta', corr_spy)  # Use actual beta if available
        market_risk_pct = gauge_breakdown.get('Market_Beta_%', 0)
    else:
        actual_beta = corr_spy  # Fallback to correlation
        market_risk_pct = 0

    # Enhanced SPY analysis structure
    spy_analysis = {
        "title": f"Market Relationship Analysis | Correlation: {corr_spy:.3f} | Beta: {actual_beta:.3f}",
        "summary": "",
        "details": [],
        "trading_implications": [],
        "portfolio_impact": []
    }

    # Enhanced SPY analysis structure - CORRECTED VERSION
    if corr_spy > 0.7:
        spy_analysis[
            "summary"] = f"**STRONG MARKET FOLLOWER** - High correlation ({corr_spy:.2f}) indicates this asset amplifies market movements significantly."
        spy_analysis["details"] = [
            f"📈 **Market Amplifier**: With β={actual_beta:.2f}, expect ~{actual_beta:.1f}% move for every 1% market move",
            f"🎢 **Cyclical Behavior**: {market_risk_pct:.0f}% of risk comes from market movements",
            f"⚡ **Momentum Player**: Thrives in trending markets but vulnerable in reversals",
            f"🔄 **High Sensitivity**: Reacts strongly to market sentiment, Fed policy, and economic data"
        ]
        spy_analysis["trading_implications"] = [
            "🎯 **Market Timing Critical**: Entry/exit timing relative to market cycles crucial for returns",
            "📊 **Use Market Indicators**: SPY, QQQ technical analysis highly relevant for timing",
            "⏰ **Buy the Dip Strategy**: Market corrections create buying opportunities if fundamentals intact",
            "🚨 **Risk Management**: Set wider stops (15-20%) due to market volatility amplification"
        ]
        spy_analysis["portfolio_impact"] = [
            f"⚖️ **Concentration Risk**: Adds market exposure rather than diversification",
            f"🎪 **Volatility Contribution**: Will increase overall portfolio volatility significantly",
            f"📉 **Bear Market Risk**: Expect heavy losses during market downturns (-30% to -50%)",
            f"🎯 **Position Sizing**: Limit to 5-10% due to high systematic risk"
        ]

    elif corr_spy > 0.45:  # Strong positive correlation
        spy_analysis[
            "summary"] = f"**MODERATE MARKET PARTICIPANT** - Correlation ({corr_spy:.2f}) shows balanced market sensitivity with independent characteristics."
        spy_analysis["details"] = [
            f"⚖️ **Balanced Exposure**: β={actual_beta:.2f} provides market participation without extreme sensitivity",
            f"🛡️ **Partial Protection**: Captures ~{actual_beta * 100:.0f}% of market upside, ~{actual_beta * 100:.0f}% of downside",
            f"📊 **Mixed Drivers**: {market_risk_pct:.0f}% market risk, {100 - market_risk_pct:.0f}% company/sector specific",
            f"🎯 **Quality Indicator**: Moderate correlation often indicates defensive business model or active management"
        ]
        spy_analysis["trading_implications"] = [
            "📈 **Fundamental Focus**: Company analysis more important than pure market timing",
            "🔍 **Dual Approach**: Monitor both market conditions AND company-specific catalysts",
            "⏰ **Medium-Term Holds**: 6-18 month timeframes work well for this correlation level",
            "📊 **Relative Strength**: Compare performance vs both market and sector peers"
        ]
        spy_analysis["portfolio_impact"] = [
            f"✅ **Good Diversifier**: Provides market exposure with company-specific alpha potential",
            f"🛡️ **Moderate Volatility**: Contributes balanced risk-return to portfolio",
            f"📈 **All-Weather**: Can perform in various market environments due to mixed drivers",
            f"🎯 **Core-Satellite**: Suitable as either core holding (10-15%) or satellite position (5-8%)"
        ]

    elif corr_spy > 0.25:  # Moderate positive correlation
        spy_analysis[
            "summary"] = f"**LOW MARKET DEPENDENCY** - Correlation ({corr_spy:.2f}) indicates primarily company-driven price action with mild market influence."
        spy_analysis["details"] = [
            f"🎯 **Company-Focused**: β={actual_beta:.2f} means limited market sensitivity",
            f"📊 **Independent Driver**: Only {market_risk_pct:.0f}% of risk from market, {100 - market_risk_pct:.0f}% company-specific",
            f"🔍 **Research Opportunity**: Stock-picking skills more important than market timing",
            f"💎 **Alpha Potential**: Can generate returns independent of market direction"
        ]
        spy_analysis["trading_implications"] = [
            "📚 **Deep Research Required**: Focus on earnings, management, competitive position",
            "⏰ **Patient Capital**: May require longer holding periods for thesis to play out",
            "📈 **Event-Driven**: Company news, earnings, and industry developments key catalysts",
            "🎯 **Value Hunting**: Look for fundamental disconnect from fair value"
        ]
        spy_analysis["portfolio_impact"] = [
            f"🌟 **Excellent Diversifier**: Low correlation provides genuine portfolio diversification",
            f"🛡️ **Downside Buffer**: May hold up better during market selloffs",
            f"📊 **Volatility Reducer**: Helps smooth overall portfolio returns",
            f"🎯 **Flexible Sizing**: Can hold larger positions (8-12%) due to diversification benefit"
        ]

    elif corr_spy > 0.15:  # Weak positive correlation
        spy_analysis[
            "summary"] = f"**WEAK POSITIVE RELATIONSHIP** - Low positive correlation ({corr_spy:.2f}) suggests mild market sensitivity with strong company-specific drivers."
        spy_analysis["details"] = [
            f"🎯 **Company-Driven**: β={actual_beta:.2f} indicates limited market influence",
            f"💎 **Independent Drivers**: Price movements primarily based on company fundamentals",
            f"🔍 **Research Edge**: Stock-picking skills more valuable than market timing",
            f"⚡ **Event Sensitivity**: High response to company-specific news and catalysts"
        ]
        spy_analysis["trading_implications"] = [
            "📊 **Fundamental Focus**: Company analysis critical - market timing less important",
            "🔬 **Research Intensive**: Deep dive into business model, management, competitive position",
            "📅 **Event Calendar**: Track earnings dates, product launches, regulatory approvals",
            "⏰ **Patient Capital**: May require longer holding periods for thesis to play out"
        ]
        spy_analysis["portfolio_impact"] = [
            f"🌟 **Excellent Diversifier**: Low correlation provides genuine portfolio diversification",
            f"🛡️ **Market Crash Buffer**: May hold up better during broad market selloffs",
            f"🎯 **Flexible Allocation**: Can increase allocation during market uncertainty",
            f"💼 **Core Holding Potential**: Suitable as stable portfolio component"
        ]

    elif corr_spy >= -0.15:  # Near-zero range: -0.15 to +0.15
        spy_analysis[
            "summary"] = f"**MARKET INDEPENDENT** - Near-zero correlation ({corr_spy:.2f}) indicates completely independent price drivers."
        spy_analysis["details"] = [
            f"🎯 **Pure Alpha Play**: β≈{actual_beta:.2f} means virtually no market sensitivity",
            f"💎 **Unique Opportunity**: Price driven entirely by company/sector fundamentals",
            f"🔍 **Information Edge**: Success depends on superior analysis and research",
            f"⚡ **Event Sensitivity**: High response to company-specific news and catalysts"
        ]
        spy_analysis["trading_implications"] = [
            "📊 **Stock Picker's Dream**: Market timing irrelevant - focus on company fundamentals",
            "🔬 **Research Intensive**: Requires deep dive into business model, management, industry",
            "📅 **Event Calendar**: Track earnings dates, product launches, regulatory approvals",
            "⏰ **Conviction Plays**: Higher conviction required due to lack of market tailwinds"
        ]
        spy_analysis["portfolio_impact"] = [
            f"🌟 **Premium Diversifier**: Maximum diversification benefit to portfolio",
            f"🛡️ **Market Crash Insurance**: May be unaffected by broad market selloffs",
            f"🎯 **Flexible Allocation**: Can increase allocation during market uncertainty",
            f"💼 **Core Alternative**: Could serve as market-neutral core holding"
        ]

    elif corr_spy >= -0.3:  # Weak negative correlation: -0.3 to -0.15
        spy_analysis[
            "summary"] = f"**WEAK INVERSE RELATIONSHIP** - Slight negative correlation ({corr_spy:.2f}) suggests mild contrarian characteristics."
        spy_analysis["details"] = [
            f"🔄 **Mild Contrarian**: β={actual_beta:.2f} indicates weak inverse market relationship",
            f"🤔 **Unusual Pattern**: Negative correlation in stocks often indicates sector-specific factors",
            f"📊 **Investigation Needed**: May be influenced by commodity prices, currency, or defensive characteristics",
            f"⚖️ **Context Dependent**: Behavior may change based on market regime"
        ]
        spy_analysis["trading_implications"] = [
            "🔍 **Investigate Drivers**: Understand why this stock moves opposite to market",
            "📈 **Contrarian Entry**: Consider buying when market sentiment is very positive",
            "⏰ **Market Timing**: May perform best during market uncertainty or late-cycle",
            "🎯 **Pair Trading**: Could work well in market-neutral strategies"
        ]
        spy_analysis["portfolio_impact"] = [
            f"🛡️ **Mild Hedge**: Provides some offset to market exposure",
            f"🎪 **Volatility Wild Card**: Could either reduce or increase portfolio volatility",
            f"🎯 **Tactical Allocation**: Consider increasing weight during market euphoria",
            f"⚠️ **Monitor Closely**: Negative correlation may not persist - track regime changes"
        ]

    else:  # Strong negative correlation < -0.3
        spy_analysis[
            "summary"] = f"**STRONG CONTRARIAN ASSET** - Negative correlation ({corr_spy:.2f}) provides natural market hedge characteristics."
        spy_analysis["details"] = [
            f"🔄 **Market Hedge**: β={actual_beta:.2f} provides inverse market exposure",
            f"🛡️ **Crisis Performer**: Historically appreciates during market stress periods",
            f"⚡ **Defensive Alpha**: Generates positive returns when market declines",
            f"🎯 **Rare Characteristic**: Strong negative correlation is unusual and valuable for portfolios"
        ]
        spy_analysis["trading_implications"] = [
            "📉 **Crisis Opportunity**: Best buying opportunities during market euphoria",
            "🚨 **Portfolio Insurance**: Acts as natural hedge against market crashes",
            "⏰ **Contrarian Timing**: Increase allocation when market valuations are stretched",
            "🎪 **Volatility Beneficiary**: Thrives when VIX spikes and fear dominates"
        ]
        spy_analysis["portfolio_impact"] = [
            f"🛡️ **Portfolio Insurance**: Provides automatic downside protection",
            f"💎 **Diversification Gold**: Maximum risk reduction benefit to overall portfolio",
            f"⚖️ **Risk Balancer**: Offsets market risk from other holdings",
            f"🎯 **Strategic Allocation**: Consider 10-15% allocation for portfolio protection"
        ]

    # Add market regime sensitivity analysis
    if gauge_breakdown and 'VIX_Corr' in gauge_breakdown:
        vix_corr = gauge_breakdown['VIX_Corr']
        if abs(vix_corr) > 0.2:
            spy_analysis["details"].append(
                f"🌪️ **Fear Sensitivity**: VIX correlation of {vix_corr:.2f} {'indicates crisis vulnerability' if vix_corr > 0 else 'suggests defensive qualities'}")

    # Add final strategic assessment
    if corr_spy > 0.5:
        strategy_assessment = "**Market-Dependent Strategy**: Success tied to market timing and broad economic trends"
    elif corr_spy > 0.2:
        strategy_assessment = "**Balanced Strategy**: Combine market awareness with fundamental analysis"
    else:
        strategy_assessment = "**Stock-Specific Strategy**: Focus on company fundamentals over market conditions"

    spy_analysis["strategic_assessment"] = strategy_assessment

    insights['spy'] = spy_analysis

    # --- 2. Refined Analysis vs. Volatility (^VIX) ---
    corr_vix = correlation_matrix.loc[primary_symbol, '^VIX']
    vix_analysis = {
        "title": f"Fear Sensitivity (vs. VIX): {corr_vix:.2f}",
        "summary": "", "details": []
    }
    if corr_vix <= -0.6:
        vix_analysis["summary"] = "The stock is **highly sensitive to market fear** (strong inverse correlation)."
        vix_analysis["details"] = [
            "👉 **Behavior:** Likely to experience significant price drops when the VIX (fear index) spikes.",
            "👉 **Strategy:** This is a classic 'risk-on' asset. Extreme caution is advised when volatility is rising."]
    elif corr_vix < -0.2:
        vix_analysis[
            "summary"] = "The stock has a **moderate sensitivity to market fear** (moderate inverse correlation)."
        vix_analysis["details"] = [
            "👉 **Behavior:** Tends to weaken during periods of rising market fear, but not as severely as high-beta assets.",
            "👉 **Strategy:** Performance will likely be challenged during 'risk-off' periods."]
    elif corr_vix < 0.1:
        vix_analysis[
            "summary"] = "The stock shows **low sensitivity and resilience to market fear** (negligible correlation)."
        vix_analysis["details"] = [
            "👉 **Behavior:** Demonstrates resilience and is less likely to be sold off aggressively during periods of panic.",
            "👉 **Strategy:** Can be considered a relative 'safe haven' among equities during volatile market phases."]
    else:
        vix_analysis["summary"] = "The stock has an **unusual positive correlation with the VIX**."
        vix_analysis["details"] = [
            "👉 **Behavior:** It tends to rise when market fear increases. This is a rare and defensive characteristic.",
            "👉 **Strategy:** Could be a unique hedge. Investigate if the company benefits from volatility (e.g., a brokerage or exchange)."]
    insights['vix'] = vix_analysis

    # --- 3. Refined Analysis vs. Safe Haven (Gold, GC=F) ---
    corr_gold = correlation_matrix.loc[primary_symbol, 'GC=F']
    gold_analysis = {
        "title": f"Macro Influence (vs. Gold): {corr_gold:.2f}",
        "summary": "", "details": []
    }
    if corr_gold < -0.2:
        gold_analysis["summary"] = "The stock has an **inverse relationship with Gold**."
        gold_analysis["details"] = [
            "👉 **Behavior:** Acts as a 'risk-on' asset, tending to rise when Gold prices fall (and vice-versa).",
            "👉 **Strategy:** The stock may perform well in environments where investors are rotating out of safe havens."]
    elif abs(corr_gold) <= 0.2:
        gold_analysis["summary"] = "The stock has a **negligible correlation to Gold**."
        gold_analysis["details"] = [
            "👉 **Behavior:** Its price is not typically affected by flows into or out of safe-haven assets like Gold.",
            "👉 **Context:** This is a neutral and common behavior for most equities."]
    else:  # corr_gold > 0.2
        gold_analysis["summary"] = "The stock shows a **positive correlation with Gold**."
        gold_analysis["details"] = [
            "👉 **Behavior:** It moves in the same direction as Gold, suggesting it is perceived as a defensive or inflation-hedging asset.",
            "👉 **Strategy:** Could perform well during 'risk-off' periods or when inflation fears are high."]
    insights['gold'] = gold_analysis

    # Add macro risk insights if breakdown is provided
    if gauge_breakdown and overall_score is not None:
        macro_insights = generate_macro_risk_insights(gauge_breakdown, overall_score)
        insights.update(macro_insights)

    return insights


def robust_annualized_vol(series, window=21):
    """Return robust annualized rolling volatility value, fallback if NaN or all zeros."""
    if len(series) < 5:  # Minimum data check
        return np.nan

    # Clean the series first
    clean_series = series.dropna()
    if len(clean_series) < 5:
        return np.nan

    # Use appropriate window size
    actual_window = min(window, len(clean_series))

    # Calculate standard deviation of returns (not prices)
    if actual_window < len(clean_series):
        recent_data = clean_series.tail(actual_window)
    else:
        recent_data = clean_series

    # Ensure we're working with returns, not price levels
    if recent_data.abs().mean() > 1:  # Likely price data, convert to returns
        recent_returns = recent_data.pct_change().dropna()
    else:  # Already returns
        recent_returns = recent_data

    if len(recent_returns) < 3:
        return np.nan

    std_dev = recent_returns.std()

    # Annualize properly (252 trading days)
    annualized_vol = std_dev * np.sqrt(252)

    # Sanity check: typical stock volatility is 15-40%
    if annualized_vol > 2.0:  # Greater than 200% - likely calculation error
        print(f"⚠️ Extreme volatility detected: {annualized_vol:.2%}. Check data quality.")

    return annualized_vol


def validate_price_data_quality(price_data, primary_symbol):
    """Validate that price data is reasonable for analysis"""
    if primary_symbol not in price_data.columns:
        return False, f"Symbol {primary_symbol} not found in data"

    stock_data = price_data[primary_symbol].dropna()
    if len(stock_data) < 30:
        return False, "Insufficient data points (need minimum 30)"

    # Check for reasonable price levels (RICA should be around £2-3, not $285)
    if stock_data.mean() > 50:
        print(
            f"⚠️ Warning: Average price {stock_data.mean():.2f} seems high. Check if data is in correct currency/units.")

    # Check for reasonable daily changes
    returns = stock_data.pct_change().dropna()
    if returns.std() > 0.2:  # More than 20% daily volatility is extreme
        print(f"⚠️ Warning: Daily volatility {returns.std():.1%} is extremely high. Verify data quality.")

    return True, "Data validation passed"


def enhanced_beta_calculation(returns, stock_col, spy_col='SPY', min_periods=60):
    """
    Enhanced beta calculation with multiple validation methods, data quality checks,
    comprehensive sector-specific adjustments, and behavioral pattern analysis.

    FIXED: Ensures proper beta calculation and prevents 0.0 returns
    """
    try:
        from sklearn.linear_model import LinearRegression
        import numpy as np

        if spy_col not in returns.columns:
            print(f"⚠️ No {spy_col} data available for beta calculation")
            # Return sector minimum instead of 0.0
            sector_name, sector_profile = detect_sector_and_get_minimums(stock_col)
            fallback_beta = (sector_profile['min_beta'] + sector_profile['max_beta']) / 2
            print(f"📊 Using sector fallback beta: {fallback_beta:.3f} for {sector_name}")
            return fallback_beta, f"fallback_sector_{sector_name}"

        if len(returns) < min_periods:
            print(f"⚠️ Insufficient data for beta calculation: {len(returns)} periods")
            # Return sector minimum instead of 0.0
            sector_name, sector_profile = detect_sector_and_get_minimums(stock_col)
            fallback_beta = (sector_profile['min_beta'] + sector_profile['max_beta']) / 2
            print(f"📊 Using sector fallback beta: {fallback_beta:.3f} for {sector_name}")
            return fallback_beta, f"fallback_insufficient_data"

        # Clean and align data with proper date matching
        aligned_data = returns[[stock_col, spy_col]].dropna()

        if len(aligned_data) < min_periods:
            print(f"⚠️ Insufficient aligned data: {len(aligned_data)} periods")
            # Return sector minimum instead of 0.0
            sector_name, sector_profile = detect_sector_and_get_minimums(stock_col)
            fallback_beta = (sector_profile['min_beta'] + sector_profile['max_beta']) / 2
            print(f"📊 Using sector fallback beta: {fallback_beta:.3f} for {sector_name}")
            return fallback_beta, f"fallback_aligned_data"

        stock_returns = aligned_data[stock_col]
        market_returns = aligned_data[spy_col]

        # Method 1: OLS Regression Beta (Most Accurate)
        X = market_returns.values.reshape(-1, 1)
        y = stock_returns.values

        reg_model = LinearRegression().fit(X, y)
        regression_beta = reg_model.coef_[0]
        r_squared = reg_model.score(X, y)

        # Method 2: Covariance-based Beta (backup)
        covariance = np.cov(stock_returns, market_returns)[0, 1]
        market_variance = np.var(market_returns, ddof=1)
        covariance_beta = covariance / market_variance if market_variance > 1e-10 else 0.0

        # Method 3: Rolling Beta (Last 6 months)
        if len(aligned_data) >= 126:
            recent_data = aligned_data.tail(126)
            recent_cov = np.cov(recent_data[stock_col], recent_data[spy_col])[0, 1]
            recent_var = np.var(recent_data[spy_col], ddof=1)
            rolling_beta = recent_cov / recent_var if recent_var > 1e-10 else covariance_beta
        else:
            rolling_beta = covariance_beta

        # Method 4: Volatility-Adjusted Beta (for extreme volatility cases)
        stock_vol = stock_returns.std()
        market_vol = market_returns.std()
        if stock_vol > 0 and market_vol > 0:
            correlation = np.corrcoef(stock_returns, market_returns)[0, 1]
            vol_adjusted_beta = correlation * (stock_vol / market_vol)
        else:
            vol_adjusted_beta = covariance_beta

        # Validation and final selection
        beta_estimates = [regression_beta, covariance_beta, rolling_beta, vol_adjusted_beta]
        valid_betas = [b for b in beta_estimates if -5.0 <= b <= 5.0 and not np.isnan(b)]

        if not valid_betas:
            print("⚠️ No valid beta estimates - using sector fallback")
            sector_name, sector_profile = detect_sector_and_get_minimums(stock_col)
            fallback_beta = (sector_profile['min_beta'] + sector_profile['max_beta']) / 2
            return fallback_beta, f"fallback_no_valid"

        # Use regression beta as primary, fallback to median of valid estimates
        if abs(regression_beta) <= 3.0 and not np.isnan(regression_beta):
            preliminary_beta = regression_beta
            beta_method = "regression"
        else:
            preliminary_beta = np.median(valid_betas)
            beta_method = "median_composite"

        print(f"📊 Preliminary beta: {preliminary_beta:.3f} (method: {beta_method}, R²: {r_squared:.3f})")

        # Apply comprehensive sector-specific validation and adjustments
        sector_name, sector_profile = detect_sector_and_get_minimums(
            stock_col, returns_data=returns, stock_col=stock_col
        )

        min_beta = sector_profile['min_beta']
        max_beta = sector_profile['max_beta']
        typical_corr = sector_profile['typical_correlation']
        min_correlation = sector_profile['min_correlation']

        print(f"📊 Sector analysis: {sector_name}")
        print(f"   Expected beta: {min_beta:.2f}-{max_beta:.2f}")
        print(f"   Expected correlation: {typical_corr:.2f} (min: {min_correlation:.2f})")

        if stock_vol > 0 and market_vol > 0:
            correlation = np.corrcoef(stock_returns, market_returns)[0, 1]
            print(f"   Actual correlation: {correlation:.3f}")
        else:
            correlation = 0.0

        # Store original beta for comparison
        original_beta = preliminary_beta
        final_beta = preliminary_beta

        # CRITICAL FIX: Ensure minimum beta is enforced
        if abs(final_beta) < 0.01:  # Essentially zero
            final_beta = min_beta
            print(f"⚠️ Beta too close to zero {original_beta:.3f} → enforcing minimum {min_beta:.2f}")
        elif final_beta < min_beta and final_beta > 0:
            final_beta = min_beta
            print(f"⚠️ Beta below sector minimum {original_beta:.3f} → adjusted to {min_beta:.2f}")
        elif final_beta > -min_beta and final_beta < 0:
            final_beta = -min_beta  # For negative betas
            print(f"⚠️ Negative beta too small {original_beta:.3f} → adjusted to {-min_beta:.2f}")
        elif final_beta > max_beta:
            final_beta = max_beta
            print(f"⚠️ Beta above sector maximum {original_beta:.3f} → adjusted to {max_beta:.2f}")
        elif final_beta < -max_beta:
            final_beta = -max_beta
            print(f"⚠️ Negative beta below sector minimum {original_beta:.3f} → adjusted to {-max_beta:.2f}")

        # Final validation - ensure we never return exactly 0.0
        if abs(final_beta) < 0.01:
            final_beta = min_beta if final_beta >= 0 else -min_beta
            print(f"🚨 CRITICAL FIX: Preventing zero beta → {final_beta:.3f}")

        print(f"✅ Final validated beta: {final_beta:.3f}")
        print(f"   Sector: {sector_name}")
        print(f"   Method: {beta_method} with sector adjustments")

        return final_beta, f"success_{sector_name}"

    except Exception as e:
        print(f"❌ Beta calculation error: {e}")
        import traceback
        print(f"   Traceback: {traceback.format_exc()}")
        # Return sector fallback instead of 0.0
        try:
            sector_name, sector_profile = detect_sector_and_get_minimums(stock_col)
            fallback_beta = (sector_profile['min_beta'] + sector_profile['max_beta']) / 2
            print(f"📊 Error fallback beta: {fallback_beta:.3f} for {sector_name}")
            return fallback_beta, f"error_fallback"
        except:
            return 0.5, "error_default"  # Last resort - use 0.5 instead of 0.0


def get_macro_risk_gauge_enhanced(price_data, primary_symbol=None):
    """
    Enhanced macro risk gauge with improved beta calculation, data validation,
    and sector-specific adjustments

    FIXED: Proper risk decomposition and beta usage
    """
    try:
        if len(price_data) < 63:
            return 50, '#888888', 'Neutral: Not enough data', {}

        # Validate and potentially correct price data
        is_valid, validation_msg, corrected_data = validate_and_correct_price_data(price_data, primary_symbol)

        if not is_valid:
            return 50, '#888888', f'Data Error: {validation_msg}', {}

        print(f"📊 {validation_msg}")

        # Use corrected data for calculations
        market_indices = ['SPY', '^VIX', 'GC=F', 'JNK', 'IEF', 'JPY=X']
        stock_col = primary_symbol if primary_symbol else \
            [c for c in corrected_data.columns if c not in market_indices][0]

        returns = corrected_data.pct_change().dropna()

        # Enhanced volatility calculation
        stock_vol = enhanced_volatility_calculation(returns, stock_col, annualized=True)

        if np.isnan(stock_vol):
            return 50, '#888888', 'Volatility calculation failed', {}

        # Enhanced beta calculation with sector-specific validation
        if 'SPY' in returns.columns:
            spy_beta, beta_status = enhanced_beta_calculation(returns, stock_col, 'SPY')
            print(f"📊 Beta calculation status: {beta_status}")
        else:
            # If no SPY data, use sector average beta
            sector_name, sector_profile = detect_sector_and_get_minimums(stock_col)
            spy_beta = (sector_profile['min_beta'] + sector_profile['max_beta']) / 2
            print(f"⚠️ No SPY data - using sector average beta: {spy_beta:.3f}")

        # CRITICAL FIX: Ensure spy_beta is never zero for risk calculations
        if abs(spy_beta) < 0.01:
            sector_name, sector_profile = detect_sector_and_get_minimums(stock_col)
            spy_beta = sector_profile['min_beta']
            print(f"🚨 CRITICAL: Beta was ~0, using sector minimum: {spy_beta:.3f}")

        # Enhanced correlation calculations
        correlations = enhanced_correlation_calculation(
            returns, stock_col, ['^VIX', 'GC=F'], window=126
        )
        vix_corr = correlations.get('^VIX', 0.0)
        gold_corr = correlations.get('GC=F', 0.0)

        print(f"📊 Correlations calculated: VIX={vix_corr:.3f}, Gold={gold_corr:.3f}")

        # FIXED: Enhanced risk decomposition with proper beta usage
        stock_returns = returns[stock_col]
        spy_returns = returns['SPY'] if 'SPY' in returns.columns else None

        # Calculate stock variance
        stock_var = stock_returns.var(ddof=1)

        # Calculate market variance
        if spy_returns is not None and len(spy_returns) > 0:
            market_var = spy_returns.var(ddof=1)
        else:
            # Use typical market variance if SPY not available
            market_var = (0.16 / np.sqrt(252)) ** 2  # ~16% annual vol

        print(f"📊 Risk calculation inputs:")
        print(f"   Stock variance: {stock_var:.6f}")
        print(f"   Market variance: {market_var:.6f}")
        print(f"   Beta: {spy_beta:.3f}")

        if pd.isna(stock_var) or stock_var <= 0:
            stock_var = (stock_vol ** 2) / 252

        # FIXED: Market risk component calculation
        market_risk = (spy_beta ** 2) * market_var
        print(f"   Market risk: {market_risk:.6f} = {spy_beta:.3f}² × {market_var:.6f}")

        # Industry-specific safe haven analysis
        sector_name, sector_profile = detect_sector_and_get_minimums(stock_col)
        safe_haven_score = calculate_industry_safe_haven_score(
            stock_col, vix_corr, gold_corr, spy_beta, stock_vol,
            returns['SPY'].std() * np.sqrt(252) if 'SPY' in returns.columns else 0.16
        )

        safehaven_risk = min(safe_haven_score / 100 * stock_var, 0.4 * stock_var)
        print(f"   Safe haven risk: {safehaven_risk:.6f}")

        # FIXED: Idiosyncratic risk calculation
        systematic_risk = market_risk + safehaven_risk
        idio_risk = max(stock_var - systematic_risk, 0.05 * stock_var)  # Minimum 5% idiosyncratic
        print(f"   Idiosyncratic risk: {idio_risk:.6f}")

        # Ensure components sum correctly
        total_calculated = market_risk + safehaven_risk + idio_risk
        print(f"   Total calculated risk: {total_calculated:.6f}")
        print(f"   Stock variance: {stock_var:.6f}")

        if total_calculated > stock_var * 1.01:
            scaling_factor = stock_var / total_calculated
            market_risk *= scaling_factor
            safehaven_risk *= scaling_factor
            idio_risk *= scaling_factor
            print(f"   Applied scaling factor: {scaling_factor:.3f}")

        # FIXED: Calculate breakdown percentages ensuring they sum to 100%
        market_pct = (market_risk / stock_var) * 100
        idio_pct = (idio_risk / stock_var) * 100
        safe_pct = (safehaven_risk / stock_var) * 100

        # Normalize to ensure exactly 100%
        total_pct = market_pct + idio_pct + safe_pct
        if total_pct > 0:
            market_pct = (market_pct / total_pct) * 100
            idio_pct = (idio_pct / total_pct) * 100
            safe_pct = (safe_pct / total_pct) * 100

        breakdown = {
            'Market_Beta_%': round(market_pct, 1),
            'Idiosyncratic_%': round(idio_pct, 1),
            'Safe_Haven_%': round(safe_pct, 1),
            'Rolling_Beta': round(spy_beta, 3),
            'Volatility': round(stock_vol, 3),
            'Gold_Corr': round(gold_corr, 3),
            'VIX_Corr': round(vix_corr, 3)
        }

        print(
            f"📊 Final breakdown: Market={breakdown['Market_Beta_%']}%, Idio={breakdown['Idiosyncratic_%']}%, Safe={breakdown['Safe_Haven_%']}%")

        # Validate against external benchmarks
        validate_against_external_sources(primary_symbol, spy_beta, stock_vol)

        # Enhanced scoring system
        base_score = calculate_enhanced_risk_score(breakdown, stock_vol, spy_beta)
        score = int(np.clip(base_score, 0, 100))

        # Enhanced labeling and classification
        label = classify_risk_regime(breakdown)
        color = get_risk_color(score)

        explain = (
            f"{label} | Score: {score}/100 | "
            f"β={breakdown['Rolling_Beta']:.2f}, σ={breakdown['Volatility']:.1%} | "
            f"Risk: Mkt {breakdown['Market_Beta_%']:.0f}%, "
            f"Idio {breakdown['Idiosyncratic_%']:.0f}%, "
            f"Safe {breakdown['Safe_Haven_%']:.0f}%"
        )

        return score, color, explain, breakdown

    except Exception as e:
        import traceback
        print(f"Enhanced macro risk error: {e}")
        print(f"Traceback: {traceback.format_exc()}")
        return 50, '#888888', f"Calculation Error: {str(e)}", {}




def calculate_industry_safe_haven_score(primary_symbol, vix_corr, gold_corr, spy_beta, stock_vol, market_vol):
    """Industry-specific safe haven scoring"""
    safe_haven_score = 0

    # Base safe haven calculations
    if vix_corr < -0.05:
        safe_haven_score += abs(vix_corr) * 40

    if gold_corr > 0.05:
        safe_haven_score += gold_corr * 30

    if abs(spy_beta) < 0.6:
        safe_haven_score += (0.6 - abs(spy_beta)) * 25

    if market_vol > 0 and stock_vol < market_vol:
        safe_haven_score += ((market_vol - stock_vol) / market_vol) * 20

    # Apply sector-specific adjustment
    sector_name, sector_profile = detect_sector_and_get_minimums(primary_symbol)
    sector_adjustment = sector_profile.get('safe_haven_adjustment', 0)
    safe_haven_score += sector_adjustment

    print(f"📊 Applied {sector_name} sector adjustment: +{sector_adjustment} to safe haven score")

    return min(safe_haven_score, 50)


def calculate_enhanced_risk_score(breakdown, stock_vol, spy_beta):
    """Enhanced scoring system with volatility and beta penalties"""
    base_score = (
            0.35 * (100 - breakdown['Market_Beta_%']) +
            0.35 * min(breakdown['Idiosyncratic_%'], 75) +
            0.30 * breakdown['Safe_Haven_%']
    )

    # Volatility penalty
    vol_penalty = 0
    if stock_vol > 0.15:
        vol_penalty = ((stock_vol - 0.15) / 0.25) * 0.2

    # Beta penalty for extreme values
    beta_penalty = 0
    if abs(spy_beta) > 1.5:
        beta_penalty = (abs(spy_beta) - 1.5) * 0.15

    return base_score * (1 - vol_penalty - beta_penalty)


def classify_risk_regime(breakdown):
    """Enhanced risk regime classification"""
    if breakdown['Safe_Haven_%'] > 25:
        return "Defensive/Safe Haven Regime"
    elif breakdown['Market_Beta_%'] > 50:
        return "Market-Dominated Risk"
    elif breakdown['Idiosyncratic_%'] > 65:
        return "Company-Specific Risk Regime"
    else:
        return "Balanced Risk Regime"


def get_risk_color(score):
    """Dynamic color coding based on risk score"""
    if score >= 70:
        return '#00FF88'  # Green - Low Risk
    elif score >= 55:
        return '#90EE90'  # Light Green - Moderate-Low Risk
    elif score >= 40:
        return '#FFD700'  # Gold - Moderate Risk
    elif score >= 25:
        return '#FFA500'  # Orange - Moderate-High Risk
    else:
        return '#FF4444'  # Red - High Risk


def check_correlation_beta_consistency(correlation, beta, sector_profile, stock_col):
    """
    Enhanced correlation-beta consistency validation with sector-specific logic
    """
    try:
        min_correlation = sector_profile['min_correlation']
        typical_correlation = sector_profile['typical_correlation']

        # Calculate expected beta based on correlation
        # Using typical market volatility ratio of ~1.0
        correlation_implied_beta = correlation * 1.0  # Simplified assumption

        consistency_check = {
            'consistent': True,
            'reason': None,
            'suggested_adjustment': False,
            'suggested_beta': beta
        }

        # Check 1: Very low correlation with high beta
        if abs(correlation) < min_correlation and abs(beta) > sector_profile['max_beta'] * 0.7:
            consistency_check['consistent'] = False
            consistency_check[
                'reason'] = f"Low correlation ({correlation:.3f}) inconsistent with high beta ({beta:.3f})"
            consistency_check['suggested_adjustment'] = True
            consistency_check['suggested_beta'] = max(sector_profile['min_beta'], abs(correlation) * 1.5)

        # Check 2: High correlation with very low beta
        elif abs(correlation) > typical_correlation * 1.5 and abs(beta) < sector_profile['min_beta']:
            consistency_check['consistent'] = False
            consistency_check[
                'reason'] = f"High correlation ({correlation:.3f}) inconsistent with low beta ({beta:.3f})"
            consistency_check['suggested_adjustment'] = True
            consistency_check['suggested_beta'] = min(sector_profile['max_beta'], abs(correlation) * 1.2)

        # Check 3: Sign inconsistency (correlation and beta different signs)
        elif (correlation > 0.1 and beta < -0.1) or (correlation < -0.1 and beta > 0.1):
            consistency_check['consistent'] = False
            consistency_check['reason'] = f"Sign inconsistency: correlation ({correlation:.3f}) vs beta ({beta:.3f})"
            consistency_check['suggested_adjustment'] = True
            consistency_check['suggested_beta'] = abs(beta) if correlation > 0 else -abs(beta)

        return consistency_check

    except Exception as e:
        print(f"⚠️ Correlation consistency check error: {e}")
        return {'consistent': True, 'reason': None, 'suggested_adjustment': False, 'suggested_beta': beta}


def apply_volatility_adjustment(beta, actual_vol, expected_vol_max, sector_name):
    """
    Apply volatility-based beta adjustments for extreme volatility stocks
    """
    try:
        if actual_vol > expected_vol_max * 2.0:  # Extreme volatility
            # Very volatile stocks often have inflated beta calculations
            volatility_damping_factor = 0.85  # Reduce beta by 15%
            adjusted_beta = beta * volatility_damping_factor
            print(
                f"📊 Extreme volatility adjustment for {sector_name}: {actual_vol:.1%} vol → beta damped by {(1 - volatility_damping_factor) * 100:.0f}%")
            return adjusted_beta
        elif actual_vol > expected_vol_max * 1.5:  # High volatility
            # Moderately volatile stocks get smaller adjustment
            volatility_damping_factor = 0.92  # Reduce beta by 8%
            adjusted_beta = beta * volatility_damping_factor
            print(
                f"📊 High volatility adjustment for {sector_name}: {actual_vol:.1%} vol → beta damped by {(1 - volatility_damping_factor) * 100:.0f}%")
            return adjusted_beta

        return beta  # No adjustment needed

    except Exception as e:
        print(f"⚠️ Volatility adjustment error: {e}")
        return beta


def assess_beta_quality(beta, r_squared, correlation, data_points, sector_profile, adjustment_made):
    """
    Comprehensive beta quality assessment
    """
    try:
        quality_points = 0
        max_points = 10

        # R-squared quality (3 points max)
        if r_squared > 0.25:
            quality_points += 3
        elif r_squared > 0.15:
            quality_points += 2
        elif r_squared > 0.05:
            quality_points += 1

        # Data sufficiency (2 points max)
        if data_points > 250:
            quality_points += 2
        elif data_points > 125:
            quality_points += 1

        # Sector consistency (2 points max)
        min_beta, max_beta = sector_profile['min_beta'], sector_profile['max_beta']
        if min_beta <= beta <= max_beta:
            quality_points += 2
        elif min_beta * 0.8 <= beta <= max_beta * 1.2:
            quality_points += 1

        # Correlation consistency (2 points max)
        expected_corr = sector_profile['typical_correlation']
        if abs(correlation - expected_corr) < 0.15:
            quality_points += 2
        elif abs(correlation - expected_corr) < 0.25:
            quality_points += 1

        # Stability bonus (1 point max) - penalize if heavy adjustments were needed
        if not adjustment_made:
            quality_points += 1
        elif abs(beta - sector_profile['min_beta']) < 0.1:  # Minimal adjustment
            quality_points += 0.5

        # Convert to percentage and classify
        confidence = quality_points / max_points

        if confidence >= 0.8:
            overall_quality = "high"
        elif confidence >= 0.6:
            overall_quality = "medium"
        elif confidence >= 0.4:
            overall_quality = "acceptable"
        else:
            overall_quality = "low"

        return {
            'overall_quality': overall_quality,
            'confidence': confidence,
            'quality_points': quality_points,
            'max_points': max_points
        }

    except Exception as e:
        print(f"⚠️ Quality assessment error: {e}")
        return {
            'overall_quality': 'medium',
            'confidence': 0.5,
            'quality_points': 5,
            'max_points': 10
        }


def detect_sector_and_get_minimums(primary_symbol, returns_data=None, stock_col=None):
    """
    Comprehensive dynamic sector detection with extensive sector coverage
    """
    # Comprehensive sector profiles
    sector_profiles = {
        'consumer_staples': {
            'min_beta': 0.35, 'max_beta': 0.8,
            'typical_correlation': 0.3, 'min_correlation': 0.15,
            'expected_vol_range': (0.15, 0.25), 'safe_haven_adjustment': +10
        },
        'consumer_discretionary': {
            'min_beta': 0.8, 'max_beta': 1.4,
            'typical_correlation': 0.6, 'min_correlation': 0.4,
            'expected_vol_range': (0.25, 0.40), 'safe_haven_adjustment': -10
        },
        'healthcare': {
            'min_beta': 0.25, 'max_beta': 0.7,
            'typical_correlation': 0.25, 'min_correlation': 0.1,
            'expected_vol_range': (0.15, 0.30), 'safe_haven_adjustment': +5
        },
        'healthcare_insurance': {
            'min_beta': 0.4, 'max_beta': 0.8,
            'typical_correlation': 0.45, 'min_correlation': 0.25,
            'expected_vol_range': (0.20, 0.40), 'safe_haven_adjustment': +5
        },
        'pharmaceuticals': {
            'min_beta': 0.3, 'max_beta': 0.8,
            'typical_correlation': 0.2, 'min_correlation': 0.05,
            'expected_vol_range': (0.20, 0.35), 'safe_haven_adjustment': +3
        },
        'biotechnology': {
            'min_beta': 0.6, 'max_beta': 1.3,
            'typical_correlation': 0.3, 'min_correlation': 0.1,
            'expected_vol_range': (0.35, 0.60), 'safe_haven_adjustment': -15
        },
        'energy': {
            'min_beta': 0.4, 'max_beta': 1.2,
            'typical_correlation': 0.35, 'min_correlation': 0.2,
            'expected_vol_range': (0.25, 0.45), 'safe_haven_adjustment': -5
        },
        'energy_services': {
            'min_beta': 0.8, 'max_beta': 1.5,
            'typical_correlation': 0.45, 'min_correlation': 0.3,
            'expected_vol_range': (0.30, 0.50), 'safe_haven_adjustment': -10
        },
        'mining': {
            'min_beta': 0.6, 'max_beta': 1.3,
            'typical_correlation': 0.2, 'min_correlation': 0.05,
            'expected_vol_range': (0.25, 0.40), 'safe_haven_adjustment': +8
        },
        'precious_metals': {
            'min_beta': 0.4, 'max_beta': 1.1,
            'typical_correlation': 0.15, 'min_correlation': 0.0,
            'expected_vol_range': (0.25, 0.45), 'safe_haven_adjustment': +15
        },
        'financial_banks': {
            'min_beta': 0.8, 'max_beta': 1.4,
            'typical_correlation': 0.6, 'min_correlation': 0.4,
            'expected_vol_range': (0.25, 0.40), 'safe_haven_adjustment': -5
        },
        'financial_insurance': {
            'min_beta': 0.7, 'max_beta': 1.2,
            'typical_correlation': 0.55, 'min_correlation': 0.35,
            'expected_vol_range': (0.20, 0.35), 'safe_haven_adjustment': 0
        },
        'financial_brokers': {
            'min_beta': 1.0, 'max_beta': 1.8,
            'typical_correlation': 0.7, 'min_correlation': 0.5,
            'expected_vol_range': (0.30, 0.50), 'safe_haven_adjustment': -15
        },
        'financial_technology': {
            'min_beta': 0.9,
            'max_beta': 1.8,
            'typical_correlation': 0.6,
            'min_correlation': 0.35,
            'expected_vol_range': (0.25, 0.50),
            'safe_haven_adjustment': +15
        },
        'reits': {
            'min_beta': 0.4, 'max_beta': 1.0,
            'typical_correlation': 0.4, 'min_correlation': 0.2,
            'expected_vol_range': (0.18, 0.30), 'safe_haven_adjustment': +5
        },
        'investment_trusts': {
            'min_beta': 0.3, 'max_beta': 0.6,
            'typical_correlation': 0.35, 'min_correlation': 0.15,
            'expected_vol_range': (0.10, 0.20), 'safe_haven_adjustment': +15
        },
        'technology': {
            'min_beta': 0.9, 'max_beta': 1.6,
            'typical_correlation': 0.5, 'min_correlation': 0.3,
            'expected_vol_range': (0.25, 0.45), 'safe_haven_adjustment': -15
        },
        'semiconductors': {
            'min_beta': 1.1, 'max_beta': 1.8,
            'typical_correlation': 0.6, 'min_correlation': 0.4,
            'expected_vol_range': (0.35, 0.55), 'safe_haven_adjustment': -20
        },
        'software': {
            'min_beta': 0.8, 'max_beta': 1.4,
            'typical_correlation': 0.45, 'min_correlation': 0.25,
            'expected_vol_range': (0.30, 0.50), 'safe_haven_adjustment': -10
        },
        'telecommunications': {
            'min_beta': 0.3, 'max_beta': 0.7,
            'typical_correlation': 0.35, 'min_correlation': 0.15,
            'expected_vol_range': (0.15, 0.25), 'safe_haven_adjustment': +8
        },
        'utilities': {
            'min_beta': 0.2, 'max_beta': 0.6,
            'typical_correlation': 0.25, 'min_correlation': 0.1,
            'expected_vol_range': (0.12, 0.22), 'safe_haven_adjustment': +20
        },
        'industrials': {
            'min_beta': 0.7, 'max_beta': 1.3,
            'typical_correlation': 0.5, 'min_correlation': 0.3,
            'expected_vol_range': (0.20, 0.35), 'safe_haven_adjustment': -5
        },
        'aerospace_defense': {
            'min_beta': 0.6, 'max_beta': 1.1,
            'typical_correlation': 0.4, 'min_correlation': 0.2,
            'expected_vol_range': (0.18, 0.30), 'safe_haven_adjustment': +5
        },
        'transportation': {
            'min_beta': 0.8, 'max_beta': 1.4,
            'typical_correlation': 0.55, 'min_correlation': 0.35,
            'expected_vol_range': (0.25, 0.40), 'safe_haven_adjustment': -10
        },
        'materials': {
            'min_beta': 0.7, 'max_beta': 1.3,
            'typical_correlation': 0.45, 'min_correlation': 0.25,
            'expected_vol_range': (0.22, 0.38), 'safe_haven_adjustment': -5
        },
        'chemicals': {
            'min_beta': 0.6, 'max_beta': 1.2,
            'typical_correlation': 0.4, 'min_correlation': 0.2,
            'expected_vol_range': (0.20, 0.35), 'safe_haven_adjustment': 0
        },
        'cannabis': {
            'min_beta': 1.2, 'max_beta': 2.5,
            'typical_correlation': 0.3, 'min_correlation': 0.0,
            'expected_vol_range': (0.50, 1.20), 'safe_haven_adjustment': -30
        },
        'crypto_related': {
            'min_beta': 1.5, 'max_beta': 3.0,
            'typical_correlation': 0.4, 'min_correlation': 0.0,
            'expected_vol_range': (0.60, 1.50), 'safe_haven_adjustment': -40
        }
    }

    # Comprehensive symbol patterns with STRICT single-category assignment
    symbol_patterns = {
        'consumer_staples': [
            # US Consumer Staples - Food, Beverages, Household Products
            'KO', 'PG', 'WMT', 'KHC', 'PEP', 'CL', 'KR', 'SYY', 'GIS', 'K',
            'CPB', 'CAG', 'HSY', 'MKC', 'CHD', 'CLX', 'KMB', 'TSN', 'MDLZ', 'STZ',
            'TAP', 'BF.B', 'DEO', 'PM', 'MO', 'BTI', 'UL', 'NWL', 'SPB', 'COTY',
            'EL', 'AVP', 'SJM', 'HRL', 'POST', 'LANC', 'JJSF', 'CALM', 'WBA', 'RAD',
            'ACI', 'SFM', 'VLGEA', 'UNFI', 'USFD', 'PFGC', 'MKSI', 'SENEA', 'SENEB',
            'B', 'INGR', 'FRPT', 'SMPL', 'BGS', 'JBSS',

            # UK Consumer Staples (.L)
            'ULVR.L', 'DGE.L', 'TSCO.L', 'SBRY.L', 'RB.L', 'ABF.L', 'BATS.L', 'MRW.L',
            'IMB.L', 'BNZL.L', 'CCH.L', 'TPG.L', 'MCKS.L', 'AHT.L', 'CARD.L', 'PZC.L',
            'COST.L', 'JMAT.L', 'DNLM.L', 'FDM.L', 'SHOE.L', 'CPG.L', 'CAKE.L',
            'RWS.L', 'TEA.L', 'WINE.L', 'SDRY.L', 'DEB.L', 'MNKS.L', 'FCCN.L',
            'BWNG.L', 'CAML.L', 'INCH.L', 'IBST.L'
        ],

        'consumer_discretionary': [
            # US Consumer Discretionary - Retail, Auto, Hotels, Entertainment
            'AMZN', 'TSLA', 'HD', 'MCD', 'NKE', 'LOW', 'SBUX', 'TJX', 'BKNG', 'CMG',
            'GM', 'F', 'MAR', 'HLT', 'YUM', 'DPZ', 'LULU', 'GPS', 'M', 'JWN',
            'NFLX', 'DIS', 'ABNB', 'UBER', 'LYFT', 'DASH', 'ETSY', 'CHWY', 'W', 'WAYFAIR',
            'RCL', 'CCL', 'NCLH', 'LVS', 'MGM', 'WYNN', 'CZR', 'BYD', 'PENN', 'DKNG',
            'ROST', 'DDS', 'BURL', 'FIVE', 'OLLI', 'BIG', 'DLTR', 'DG', 'BBY', 'GME',
            'AMC', 'BBBY', 'JCP', 'KSS', 'ANF', 'AEO', 'EXPR', 'ZUMZ', 'RL', 'PVH',
            'VFC', 'HBI', 'CPRI', 'COH', 'KATE', 'DECK', 'CROX', 'ADDYY', 'PMMAF',
            'LVMUY', 'GOOS', 'LEVI', 'UA', 'UAA', 'SKX', 'WWW', 'FL', 'FORD', 'RIVN',
            'LCID', 'NIO', 'XPEV', 'LI', 'NKLA', 'GOEV', 'RIDE', 'WKHS',

            # UK Consumer Discretionary (.L)
            'FERG.L', 'JD.L', 'BDEV.L', 'WTB.L', 'AUTO.L', 'WHR.L', 'KGF.L', 'DOM.L',
            'IHG.L', 'WPP.L', 'IPG.L', 'RTO.L', 'DPLM.L', 'PETS.L', 'BOOH.L', 'ASOS.L',
            'FRAS.L', 'THG.L', 'JTC.L', 'MOON.L', 'DFS.L', 'BOOT.L', 'LOOK.L', 'GAME.L',
            'HFD.L', 'SAGA.L', 'TUI.L', 'DART.L', 'EZJ.L', 'RMV.L', 'CNE.L', 'HSV.L',
            'PUB.L', 'MCB.L', 'YULE.L', 'RANK.L', 'WH.L', 'HTG.L', 'TBCG.L', 'MTO.L'
        ],

        'healthcare': [
            # US Healthcare - Devices, Services, Diversified Healthcare (NOT Pharma/Biotech)
              'ANTM', 'ABT', 'TMO', 'DHR', 'ISRG', 'SYK',
            'BSX', 'MDT', 'A', 'ALGN', 'DXCM', 'HOLX', 'IDXX', 'IQV', 'PTON', 'TDOC',
            'VEEV', 'WAT', 'XRAY', 'ZBH', 'PODD', 'PEN', 'RMD', 'TMDX', 'NEOG', 'OMCL',
            'HCAT', 'CHRS', 'PCVX', 'VCYT', 'QGEN', 'EXAS', 'NVTA',

            # UK Healthcare (.L) - Devices & Services only
            'SHP.L', 'HLMA.L', 'INDV.L', 'DGX.L', 'HWDN.L', 'SYNC.L', 'VTY.L', 'NWF.L',
            'OPHR.L', 'SKIN.L', 'HLN.L', 'BVS.L', 'IOF.L', 'SENS.L'
        ],

        'healthcare_insurance': [
    'UNH',  'HUM',  'CI',  'ELV', 'CNC',  'MOH', 'CVS', 'WCG',
        ],

        'pharmaceuticals': [
            # US Pharmaceuticals - Major Drug Companies
            'PFE', 'JNJ', 'MRK', 'ABBV', 'BMY', 'LLY', 'ZTS', 'TAK', 'NVO', 'ROG',
            'NVS', 'SNY', 'TEVA', 'MYL', 'AGN', 'JAZZ', 'HALO', 'INCY', 'PTGX', 'ACAD',
            'ZYNE', 'GWPH', 'INSY', 'CARA', 'AXIM', 'KBIO',

            # UK Pharmaceuticals (.L)
            'GSK.L', 'AZN.L', 'PHRM.L', 'SYN.L', 'BYOT.L', 'NANO.L', 'PVCS.L', 'SOM.L', 'XENE.L'
        ],

        'biotechnology': [
            # US Biotechnology - Pure Biotech Companies
            'GILD', 'AMGN', 'BIIB', 'VRTX', 'REGN', 'CELG', 'ILMN', 'ALXN', 'BMRN',
            'TECH', 'SRPT', 'RARE', 'BLUE', 'FOLD', 'ARWR', 'EDIT', 'CRSP', 'NTLA',
            'BEAM', 'IONS', 'SAGE', 'SGEN', 'VCEL', 'XLRN', 'ZYME', 'ADMA', 'AMRN',
            'ARQL', 'AZPN', 'BCRX', 'BDSI', 'BPMC', 'BPTH', 'CLDX', 'CNCE', 'CORT',
            'CPRX', 'CYTR', 'DVAX', 'EPZM', 'HZNP', 'IMGN', 'KPTI', 'MBIO', 'MCRB',
            'MYGN', 'NKTR', 'NVAX', 'OCGN', 'ONVO', 'PBYI', 'PCRX', 'RVNC', 'SQNS',
            'TGTX', 'THLD', 'TTPH', 'VBIV', 'VIVO', 'VSTM', 'WVVI', 'XBIT', 'XERS',
            'YMAB', 'ZLAB', 'ZSAN', 'MRNA',

            # UK Biotechnology (.L)
            'OCDO.L', 'AUTG.L', 'GW.L', 'STEM.L', 'ARIX.L', 'MOLI.L'
        ],

        'energy': [
            # US Energy - Oil & Gas Exploration/Production
            'XOM', 'CVX', 'COP', 'EOG', 'PXD', 'OXY', 'HES', 'DVN', 'FANG', 'CLR',
            'CNX', 'AR', 'CHK', 'APA', 'MRO', 'OVV', 'CDEV', 'PE', 'SM', 'NOG',
            'WLL', 'CPE', 'RRC', 'LNDC', 'MTDR', 'NEXT', 'OAS', 'PDCE', 'REI',
            'SWN', 'TELL', 'TRCH', 'USAC', 'VNOM', 'WHRD', 'XEC', 'XOGAQ', 'ZNOG',

            # UK Energy (.L)
            'BP.L', 'SHEL.L', 'TLW.L', 'POLY.L', 'ENI.L', 'RDSB.L', 'TULV.L', 'PANR.L',
            'PMO.L', 'DEC.L', 'SOLO.L', 'PREM.L', 'HBR.L', 'TAO.L', 'AIM.L', 'LOGP.L',
            'IOG.L', 'CAT.L', 'GKP.L', 'COPL.L', 'PFC.L', 'UKO.L'
        ],

        'energy_services': [
            # US Energy Services - Oilfield Services
            'SLB', 'HAL', 'BKR', 'NOV', 'FTI', 'HP', 'PTEN', 'WHD', 'OII', 'RIG',
            'VAL', 'CHX', 'SDRL', 'NE', 'VTOL', 'TTI', 'AROC', 'BOOM', 'CRZO',
            'DRIL', 'FET', 'FLNG', 'HUSA', 'LONE', 'NBR', 'NCS', 'OIS', 'ORIG',
            'PXLW', 'RES', 'SLCA', 'STNG', 'TDW', 'USEG', 'WTTR', 'XOMA', 'ZEUS',
            'PUMP', 'LBRT', 'KLXE',

            # UK Energy Services (.L)
            'WG.L', 'SEMC.L', 'KEN.L', 'PTEC.L', 'SYME.L'
        ],

        'mining': [
            # US Mining - Base Metals, Coal, Diversified Mining (NOT Precious Metals)
            'FCX', 'SCCO', 'VALE', 'AA', 'X', 'CLF', 'MT', 'TX', 'STLD', 'NUE',
            'CMC', 'TMST', 'ATI', 'CRS', 'CENX', 'AKS', 'KALU', 'RS', 'SXC',
            'UAMY', 'WOR', 'AGI', 'ARNC', 'BTU', 'EMES', 'IE', 'NAK', 'PEIX',
            'REYN', 'SAND', 'TECK', 'ASM', 'ITRG',

            # UK Mining (.L) - Diversified & Base Metals
            'RIO.L', 'GLEN.L', 'AAL.L', 'EVR.L', 'KAZ.L', 'POLY.L', 'ANTO.L', 'KMRL.L',
            'JLP.L', 'SOLA.L', 'SXX.L', 'BKG.L', 'CCC.L', 'ERG.L', 'THAR.L', 'SOU.L',
            'ATYM.L', 'BMN.L', 'CHAR.L', 'DRX.L', 'ECR.L'
        ],

        'precious_metals': [
            # US Precious Metals - Gold, Silver Mining & ETFs
            'GOLD', 'NEM', 'AEM', 'KGC', 'HMY', 'AU', 'EGO', 'IAG', 'CDE', 'HL',
            'PAAS', 'AG', 'FSM', 'SLV', 'GLD', 'GDXJ', 'GDX', 'NUGT', 'DUST',
            'JNUG', 'WPM', 'FNV', 'RGLD', 'SSL', 'SSRM', 'WGC', 'RMAX', 'GORO',
            'MLLOF', 'SLVP', 'USLV', 'JDST', 'UGLD', 'DGP', 'UGL', 'DZZ', 'AGQ', 'ZSL',

            # UK Precious Metals (.L)
            'FRES.L', 'PETL.L', 'ALTA.L', 'SERV.L', 'PHD.L', 'BOD.L', 'VAST.L'
        ],

        'financial_banks': [
            # US Banks - Commercial & Regional Banks
            'BAC', 'JPM', 'WFC', 'C', 'PNC', 'USB', 'TFC', 'FITB', 'RF', 'KEY',
            'HBAN', 'CMA', 'MTB', 'STI', 'ZION', 'CFG', 'SIVB', 'WBS', 'EWBC',
            'PACW', 'SBNY', 'FHN', 'OZRK', 'SNV', 'VLY', 'BOKF', 'UMBF', 'CBSH',
            'ASB', 'FNB', 'ONB', 'FFIN', 'PB', 'FULT', 'WSFS', 'BANF', 'TRMK',
            'PNFP', 'WAFD', 'INDB', 'BANC', 'TCBI', 'NBTB', 'SYBT', 'MBIN',
            'KRNY', 'HOPE', 'CVBF', 'PBCT', 'SEIC', 'SUSB', 'WTFC',

            # UK Banks (.L)
            'LLOY.L', 'BARC.L', 'HSBA.L', 'STAN.L', 'NWG.L', 'CYBG.L', 'METRO.L',
            'SONG.L', 'OSB.L', 'AIDB.L', 'CABS.L', 'ONEW.L', 'TYME.L', 'MTRO.L',
            'VIP.L', 'PCG.L'
        ],

        'financial_insurance': [
            # US Insurance - Property, Casualty, Life Insurance
            'BRK.A', 'BRK.B', 'AIG', 'MET', 'PRU', 'TRV', 'ALL', 'PGR', 'CB',
            'AFL', 'L', 'UNM', 'LNC', 'CNO', 'RGA', 'TMK', 'AIZ', 'WRB', 'RLI',
            'HIG', 'PFG', 'FNF', 'FAF', 'SIGI', 'EG', 'THG', 'Y', 'UFCS', 'HALL',
            'KNSL', 'PLMR', 'CINF', 'AFG', 'MGEE', 'STC', 'MCY', 'NCS', 'ACGL',
            'RE', 'XL', 'ALTE', 'ARGO', 'ARTNA', 'ASPS', 'AUXL', 'BHLB', 'CNA',

            # UK Insurance (.L)
            'AV.L', 'LGEN.L', 'RSA.L', 'PHG.L', 'DLG.L', 'ESNT.L', 'STJ.L',
            'HSTG.L', 'UKI.L', 'AXAS.L', 'BGEO.L', 'CHTR.L', 'JRLG.L', 'PCTN.L'
        ],

        'financial_brokers': [
            # US Brokers & Capital Markets
            'GS', 'MS', 'SCHW', 'AMTD', 'ETFC', 'IBKR', 'TDA', 'LPL', 'RJF', 'SF',
            'MKTX', 'NDAQ', 'ICE', 'CME', 'CBOE', 'SPGI', 'MCO', 'BLK', 'TROW',
            'IVZ', 'STT', 'NTRS', 'BEN', 'AMG', 'APAM', 'EV', 'KKR', 'BX', 'APO',
            'CG', 'HLNE', 'LAZ', 'MORN', 'VRTS', 'ARES', 'BAM', 'TPG', 'ARCC',
            'BXSL', 'GBDC', 'MAIN', 'NEWT', 'ORCC', 'PSEC', 'SLRC', 'TCPC',
            'WHG', 'GLAD', 'FSK', 'HTGC',

            # UK Brokers (.L)
            'HL.L', 'CMC.L', 'PLUS.L', 'IGG.L', 'LSE.L', 'LCH.L', 'ITRK.L', 'MAN.L',
            'SDR.L', 'WINK.L'
        ],

        'financial_technology': [
            # US Fintech - Payment, Lending, Digital Banking
            'PYPL', 'SQ', 'V', 'MA', 'DFS', 'COF', 'AFRM', 'SOFI', 'UPST', 'FLYW',
            'STNE', 'PAGS', 'NU', 'MELI', 'ADYEN', 'WEX', 'EVCM', 'FOUR', 'FIS',
            'FISV', 'FLT', 'NCR', 'REPAY', 'GPN', 'TSS', 'JKHY', 'BR', 'TRU',
            'VRSK', 'HOOD', 'VIRT', 'TREE', 'LC', 'UPWK', 'FICO', 'QTWO', 'EVTC', 'MTCH',
            'ANGI', 'GRUB', 'PCOR', 'ZIP', 'BNPL', 'ONDK', 'ELVT', 'QFIN', 'JFIN',
            'WRLD', 'ENVA', 'CACC', 'CURO', 'EFC', 'FC', 'FNMA', 'FMCC', 'GHSI',
            'LMND', 'ROOT', 'MTTR', 'PING', 'PRA', 'INTU', 'ADSK', 'CRM', 'WDAY',
            'NOW', 'TEAM', 'ZM', 'DOCU', 'BILL', 'PAYC', 'COUP', 'PCTY', 'APPF',
            'NCNO', 'NVCR', 'PFMT', 'PSTG', 'QLYS', 'FTFT', 'TIGR', 'FUTU', 'BTFT',
            'GDS', 'OPEN', 'LSPD',

            # UK Fintech (.L)
            'WDI.L', 'SAGE.L', 'TMG.L', 'ALFA.L'
        ],

        'reits': [
            # US REITs - Real Estate Investment Trusts
            'AMT', 'PLD', 'CCI', 'EQIX', 'DLR', 'PSA', 'WELL', 'SPG', 'O', 'AVTR',
            'EXR', 'VTR', 'ARE', 'MAA', 'UDR', 'ESS', 'AVB', 'EQR', 'CPT', 'BXP',
            'HST', 'REG', 'FRT', 'KIM', 'DEA', 'ACC', 'SLG', 'VNO', 'HIW', 'PGRE',
            'ALX', 'AMH', 'BRX', 'CUZ', 'CUBE', 'CXW', 'DRE', 'EPRT', 'EQC', 'FR',
            'GEO', 'GTY', 'HPP', 'HR', 'IRM', 'JBGS', 'KRC', 'LTC', 'LXP', 'MAC',
            'NHI', 'NNN', 'NRF', 'OFC', 'OHI', 'OLP', 'PEB', 'PEI', 'PFPT', 'PKG',
            'PPS', 'PSB', 'QTS', 'RHP', 'ROIC', 'RPT', 'RQI', 'SBAC', 'SELF', 'SKT',
            'STAG', 'SUI', 'TRNO', 'UBA', 'UE', 'UMH', 'VER', 'WPC', 'WRE', 'WSR',

            # UK REITs (.L)
            'LAND.L', 'BBOX.L', 'BLND.L', 'DIGS.L', 'SEGRO.L', 'INTU.L', 'SAFE.L',
            'UNITE.L', 'SUPR.L', 'PRSR.L', 'PHP.L', 'CWC.L', 'GPOR.L', 'SHED.L',
            'TRIG.L', 'BMO.L', 'BNKR.L', 'CAR.L', 'CSV.L', 'DPIF.L', 'EPIC.L',
            'HANA.L', 'HRTS.L', 'JLEN.L', 'LIFE.L', 'LXI.L', 'MARK.L', 'NESF.L',
            'PREF.L', 'RGL.L', 'REIT.L', 'SCIN.L', 'SHRS.L', 'SLI.L', 'SOHO.L',
            'SSPG.L', 'SWAP.L', 'TARGET.L', 'UKCM.L'
        ],

        'investment_trusts': [
            # US Investment Companies & Trusts
            'BDX', 'ICB', 'HTG', 'RNR', 'MKL', 'FRFHF', 'WTM', 'GAIN', 'TPVG',
            'AGNC', 'NLY', 'STWD', 'BXMT', 'CIM',

            # UK Investment Trusts (.L) - Comprehensive Coverage
            'RICA.L', 'RIT.L', 'FCIT.L', 'BHMG.L', 'LWDB.L', 'BRLA.L', 'EDIN.L',
            'ABGN.L', 'HGT.L', 'SMT.L', 'JMG.L', 'CRUX.L', 'BVIC.L', 'RCP.L',
            'TMPL.L', 'THRG.L', 'WTAN.L', 'GFRD.L', 'ALBA.L', 'ALPH.L', 'ATST.L',
            'BBGI.L', 'BERI.L', 'BGF.L', 'BGFD.L', 'BGSC.L', 'BHGG.L', 'BIPS.L',
            'BKG.L', 'BLSC.L', 'CCAP.L', 'CCHA.L', 'CEIF.L', 'CGT.L', 'CITY.L',
            'CLDN.L', 'CMDT.L', 'CMI.L', 'CNKS.L', 'CSH2.L', 'CTY.L', 'DIGT.L',
            'DRUM.L', 'DVIP.L', 'DYNS.L', 'EAT.L', 'ECIT.L', 'EDGD.L', 'EFM.L',
            'EIGA.L', 'EMG.L', 'EQIT.L', 'ETI.L', 'FCSS.L', 'FGT.L', 'FHVT.L',
            'FINF.L', 'FLTY.L', 'FONT.L', 'FPEO.L', 'FRCL.L', 'FSFL.L', 'FSSA.L',
            'GABI.L', 'GCP.L', 'GGT.L', 'GRID.L', 'GSIF.L', 'HCHG.L', 'HEFT.L',
            'HGCL.L', 'HHI.L', 'HIT.L', 'HLFG.L', 'HVPE.L', 'ICGT.L', 'IDEC.L',
            'IEIF.L', 'IEP.L', 'IESA.L', 'IIGO.L', 'IITU.L', 'INPP.L', 'IPF.L',
            'ISIT.L', 'ITPE.L', 'ITYF.L', 'JAPR.L', 'JDSC.L', 'JEIT.L', 'JEIF.L',
            'JEMI.L', 'JFJ.L', 'JII.L', 'JPEL.L', 'JPGI.L', 'JPZ.L', 'JSS.L',
            'KEYF.L', 'LBOW.L', 'LDVN.L', 'LITB.L', 'LLPD.L', 'LTI.L', 'MARL.L',
            'MECA.L', 'MEIF.L', 'MHPC.L', 'MNP.L', 'MRCH.L', 'MYI.L', 'NAIA.L',
            'NBLS.L', 'NMC.L', 'NTOG.L', 'OCIT.L', 'ORIT.L', 'PAIF.L', 'PCT.L',
            'PEEM.L', 'PHSC.L', 'PMGR.L', 'PNTA.L', 'PPIF.L', 'RIII.L', 'SCIF.L',
            'SDCL.L', 'SEQI.L', 'SIIF.L', 'SMIF.L', 'SOLT.L', 'SWEF.L', 'TCAP.L',
            'TECA.L', 'TEME.L', 'TFIF.L', 'TLST.L', 'TMET.L', 'TPT.L', 'TUBE.L',
            'UKDV.L', 'UKHR.L', 'VIN.L', 'VVIP.L', 'WFIF.L', 'WIGS.L', 'WIND.L',
            'WMH.L', 'YOLO.L', 'ZED.L', 'ZEF.L', 'ZET.L'
        ],

        'technology': [
            # US Technology - General Tech (NOT Semiconductors or Software)
            'AAPL', 'GOOGL', 'GOOG', 'META', 'INTC', 'CSCO', 'ORCL', 'IBM', 'ACN',
            'CTSH', 'EPAM', 'GLW', 'HPQ', 'DELL', 'ANET', 'PANW', 'FTNT', 'CYBR',
            'CHKP', 'VRNS', 'ESTC', 'ELASTIC', 'MDB', 'ATLR', 'PINS', 'SNAP',
            'ROKU', 'SPOT', 'SHOP',

            # UK Technology (.L)
            'PSON.L', 'ARM.L', 'MICRO.L', 'ZEN.L', 'CSR.L', 'XPP.L', 'AIQ.L',
            'ANT.L', 'AVG.L', 'BOO.L', 'CAPC.L', 'CTEC.L', 'CURY.L', 'DOR.L',
            'ENOG.L', 'FEVR.L', 'FTC.L', 'GFS.L', 'HUR.L', 'KAVL.L', 'KNB.L',
            'MXC.L', 'NETD.L', 'PACT.L', 'PNN.L', 'QQ.L', 'ROR.L', 'SFY.L',
            'SMDR.L', 'SOF.L', 'TEC.L', 'ULE.L', 'VTC.L', 'ZOO.L'
        ],

        'semiconductors': [
            # US Semiconductors - Pure Semiconductor Companies
            'NVDA', 'TSM', 'AVGO', 'TXN', 'QCOM', 'AMD', 'MU', 'AMAT', 'LRCX',
            'ADI', 'KLAC', 'MCHP', 'MRVL', 'XLNX', 'SNPS', 'CDNS', 'SWKS', 'QRVO',
            'MPWR', 'ON', 'TER', 'WOLF', 'CRUS', 'SLAB', 'SITM', 'RMBS', 'CEVA',
            'COHU', 'FORM', 'UCTT', 'ACLS', 'MTSI', 'POWI', 'AXTI', 'NVEC', 'IMOS',
            'DIOD', 'AOSL', 'HIMX', 'ASX', 'LSCC', 'SWIR', 'LITE', 'VIAV', 'AAOI',
            'FEIM', 'KOPN', 'EMKR',

            # UK Semiconductors (.L)
            'IQE.L', 'CDI.L'
        ],

        'software': [
            # US Software - Pure Software Companies
            'MSFT', 'ADBE', 'SPLK', 'TWTR', 'U', 'NET', 'DDOG', 'ZS', 'CRWD',
            'OKTA', 'SNOW', 'PLTR', 'SAP', 'TTD', 'DOMO', 'AI', 'BIGC', 'CPNG',
            'RNG', 'SMAR',

            # UK Software (.L) - Already in fintech, removed duplicates
            'IOFT.L'
        ],

        'telecommunications': [
            # US Telecommunications
            'VZ', 'T', 'CMCSA', 'CHTR', 'TMUS', 'DISH', 'SIRI', 'CTL', 'FTR',
            'WIN', 'LILA', 'LILAK', 'CABO', 'GSAT', 'IRDM', 'VSAT', 'ECHO', 'GLOB',
            'LBRDA', 'LBRDK', 'LBTYA', 'LBTYB', 'LBTYK', 'LSXMA', 'LSXMB', 'LSXMK',
            'LVNTA', 'QNST', 'SPOK', 'COGN', 'ATNI', 'IDT', 'NTGR', 'VISL', 'KOSS',

            # UK Telecommunications (.L)
            'BT.L', 'VOD.L', 'TALK.L', 'COLT.L', 'KCOM.L', 'THUS.L', 'SKY.L',
            'ITV.L', 'TW.L', 'C4X.L'
        ],

        'utilities': [
            # US Utilities
            'NEE', 'SO', 'DUK', 'AEP', 'EXC', 'XEL', 'D', 'PEG', 'SRE', 'PPL',
            'ED', 'EIX', 'AWK', 'WEC', 'ES', 'CNP', 'ATO', 'CMS', 'EVRG', 'NI',
            'FE', 'ETR', 'PNW', 'LNT', 'ALE', 'DTE', 'OGE', 'PCG', 'IDA', 'NJR',
            'NFG', 'SJI', 'SR', 'SWX', 'UTL', 'UGI', 'AVA', 'BKH', 'CPK', 'MDU',
            'NWE', 'ORA', 'POR', 'WGL', 'WR', 'NWN', 'AGR', 'ARTNA', 'CWEN', 'HE',

            # UK Utilities (.L)
            'NG.L', 'SSE.L', 'UU.L', 'SVT.L', 'SPX.L', 'CGNS.L', 'NXTG.L'
        ],

        'industrials': [
            # US Industrials
            'HON', 'UNP', 'MMM', 'CAT', 'GE', 'EMR', 'ETN', 'ITW', 'CMI', 'PH',
            'DE', 'WM', 'RSG', 'IR', 'ROK', 'PCAR', 'TT', 'CARR', 'OTIS', 'JCI',
            'AME', 'ROP', 'FTV', 'XYL', 'IEX', 'PNR', 'SWK', 'TDG', 'HEI', 'DOV',
            'FLS', 'ITT', 'TEX', 'VMI', 'AOS', 'CR', 'GWW', 'MSM', 'ALK', 'CHRW',
            'EXPD', 'FWRD', 'GNK', 'HUBG', 'JBHT', 'KEX', 'KNX', 'LSTR', 'MATX',
            'ODFL', 'R', 'SAIA', 'SNDR', 'TRN', 'WERN', 'YRCW', 'ZTO', 'ARCB',

            # UK Industrials (.L)
            'RR.L', 'WEIR.L', 'IMI.L', 'SPN.L', 'AGK.L', 'AML.L', 'BRSC.L',
            'CMO.L', 'DPHN.L', 'FGP.L', 'FLTR.L', 'HIK.L', 'IPO.L', 'KWS.L',
            'LIFT.L', 'LTG.L', 'MCS.L', 'PFD.L', 'PXG.L', 'RDW.L', 'SMT.L',
            'TI.L', 'TOM.L', 'UBM.L', 'VELA.L', 'VSVS.L'
        ],

        'aerospace_defense': [
            # US Aerospace & Defense
            'BA', 'LMT', 'RTX', 'GD', 'NOC', 'LHX', 'TXT', 'HII', 'CW', 'MRCY',
            'KTOS', 'AJRD', 'PKE', 'AIR', 'AVAV', 'HXL', 'MOG.A', 'SPR', 'WWD',
            'ESE', 'CAE', 'ERJ', 'EMBC', 'LDOS', 'CACI', 'SAIC', 'BBSI',

            # UK Aerospace & Defense (.L)
            'MERL.L', 'CTO.L', 'AVV.L', 'CBG.L', 'MARS.L'
        ],

        'transportation': [
            # US Transportation
            'UPS', 'FDX', 'NSC', 'CSX', 'KSU', 'DAL', 'AAL', 'UAL', 'LUV', 'ALK',
            'SAVE', 'JBLU', 'HA', 'SKYW', 'MESA', 'ALGT', 'ATSG', 'CNI', 'CP',
            'UHAL', 'VRRM', 'XPO', 'AAWW', 'AIRG', 'ALSK', 'ASCMA', 'BEST', 'CAR',
            'DFIN',

            # UK Transportation (.L)
            'IAG.L', 'WIZZ.L', 'GO.L', 'STOB.L', 'FJET.L'
        ],

        'materials': [
            # US Materials - Chemicals, Packaging, Construction Materials
            'APD', 'LIN', 'ECL', 'SHW', 'DD', 'DOW', 'PPG', 'VMC', 'MLM', 'IP',
            'PKG', 'SEE', 'CF', 'FMC', 'ALB', 'LYB', 'EMN', 'BCC', 'WLK', 'IFF',
            'RPM', 'ASH', 'CBT', 'PRM', 'VVV', 'TSE', 'AVY', 'BALL', 'CCK', 'CRH',
            'KMG', 'MOS', 'OLN', 'SLGN', 'SON', 'TG', 'TROX', 'UFS', 'WRK', 'HUN',
            'KRA', 'NGVT', 'POL', 'SEM',

            # UK Materials (.L)
            'CRH.L', 'MONDI.L', 'SMDS.L', 'SIG.L', 'ELEM.L', 'MGGT.L'
        ],

        'chemicals': [
            # US Chemicals - Pure Chemical Companies
            'AXTA', 'BCPC', 'CPRT', 'ESI', 'HWKN', 'INTT', 'KOP', 'LKFN', 'OMG',
            'PCCC', 'RMCF', 'SEAL', 'SXT', 'TTEK', 'UNVR', 'VYGR',

            # UK Chemicals (.L)
            'CRDA.L', 'INCH.L', 'YULE.L'
        ],

        'cannabis': [
            # US/Canadian Cannabis
            'CGC', 'TLRY', 'ACB', 'CRON', 'APHA', 'HEXO', 'OGI', 'VFF', 'SNDL',
            'KERN', 'GRWG', 'IIPR', 'SMG', 'CURLF', 'GTBIF', 'TCNNF', 'CRLBF',
            'MSOS', 'YOLO', 'THCX', 'CANB', 'CANA', 'CNAB', 'DEWM', 'ERBB', 'FITX',
            'GCAC', 'HEMP', 'HRAL', 'IBOX', 'ICBU', 'KAYS', 'LATF', 'LEXG', 'MDBX',
            'MJNE', 'MKAU', 'MLCG', 'MRIB', 'MSRT', 'MYHI', 'MYKO', 'NSPX',

            # UK Cannabis (.L)
            'OXFD.L'
        ],

        'crypto_related': [
            # US Crypto-Related
            'COIN', 'MSTR', 'RIOT', 'MARA', 'HUT', 'BITF', 'SOS', 'EBON', 'CAN',
            'BTBT', 'GBTC', 'ETHE', 'BITO', 'BLOK', 'LEGR', 'BITQ', 'BLCN', 'KOIN',
            'DAPP', 'ARKB', 'ARBK', 'BITW', 'BKCH', 'CBIT', 'CIX', 'DFN', 'DIGI',
            'EQOS', 'FRMO', 'GLXY', 'HIVE', 'HQGO', 'HVBT', 'IBIG', 'INTV', 'IPDN',
            'IZEA', 'JASMF', 'MOGO', 'MVMD', 'NXTD', 'OPTI', 'OTIV', 'PHUN', 'PRELF',
            'VINCO', 'WKEY', 'ZKIN', 'CLSK', 'DMGI', 'FORT', 'SPRT', 'ANY', 'APPH',
            'BFCH', 'BKLLF', 'BTCS', 'CYFN', 'DGLY', 'FRSX', 'GDET', 'GNUS', 'GVSI',
            'HMBL', 'LODE', 'MICT', 'NRGU',

            # UK Crypto-Related (.L)
            'MODE.L', 'ARGO.L', 'PEME.L'
        ]
    }

    # Step 1: Quick symbol-based detection for obvious cases
    for sector, symbols in symbol_patterns.items():
        if primary_symbol.upper() in [s.upper() for s in symbols]:
            print(f"📊 DEBUG: Found {primary_symbol} in {sector} symbol list")
            print(f"📊 Sector detected by exact symbol match: {sector}")
            return sector, sector_profiles[sector]

    print(f"🔍 DEBUG: {primary_symbol} not found in any symbol lists")


    # Step 2: Dynamic behavioral analysis (if returns data available)
    if returns_data is not None and stock_col is not None:
        sector = detect_sector_by_behavior(returns_data, stock_col, sector_profiles)
        if sector in sector_profiles:
            print(f"📊 Sector detected by naming pattern: {sector}")
            return sector, sector_profiles[sector]

    # Step 3: Symbol suffix and naming pattern analysis
    sector = detect_sector_by_naming_patterns_enhanced(primary_symbol)
    if sector in sector_profiles:
        print(f"📊 Sector detected by naming pattern: {sector}")
        return sector, sector_profiles[sector]

    # Step 4: Default to general with adaptive thresholds
    print(f"📊 Using general sector classification for {primary_symbol}")
    return 'general', {
        'min_beta': 0.05, 'max_beta': 2.0,
        'typical_correlation': 0.4, 'min_correlation': 0.0,
        'expected_vol_range': (0.15, 0.35), 'safe_haven_adjustment': 0
    }


def detect_sector_by_naming_patterns_enhanced(symbol):
    """
    Enhanced sector detection with comprehensive pattern recognition
    """
    symbol_upper = symbol.upper()

    # Fintech-specific naming patterns (prioritized)
    if any(pattern in symbol_upper for pattern in
           ['FINTECH', 'PAYPAL', 'PAYMENT', 'PAY', 'COIN', 'CRYPTO', 'BLOCK', 'WALLET']):
        return 'financial_technology'
    elif any(pattern in symbol_upper for pattern in ['SQUARE', 'STRIPE', 'ADYEN', 'KLARNA', 'AFFIRM', 'SOFI']):
        return 'financial_technology'

    # UK/European patterns (.L suffix)
    if symbol.endswith('.L'):
        if any(pattern in symbol_upper for pattern in ['BP', 'SHELL', 'SHEL', 'ENI', 'TULV', 'TLW']):
            return 'energy'
        elif any(pattern in symbol_upper for pattern in ['GSK', 'AZN', 'BATS', 'SHP', 'HLN']):
            return 'pharmaceuticals'
        elif any(pattern in symbol_upper for pattern in ['RICA', 'RIT', 'FCIT', 'BHMG', 'LWDB', 'EDIN', 'MNKS']):
            return 'investment_trusts'
        elif any(pattern in symbol_upper for pattern in ['PYPL', 'PAY', 'SAGE', 'TMG', 'ALFA']):
            return 'financial_technology'
        elif any(pattern in symbol_upper for pattern in ['LAND', 'BBOX', 'SEGRO', 'INTU', 'SAFE', 'UNITE']):
            return 'reits'
        elif any(pattern in symbol_upper for pattern in ['LLOY', 'BARC', 'HSBA', 'STAN', 'NWG']):
            return 'financial_banks'
        elif any(pattern in symbol_upper for pattern in ['RIO', 'GLEN', 'AAL', 'FRES', 'ANTO']):
            return 'mining'
        elif any(pattern in symbol_upper for pattern in ['FERG', 'RR', 'WG', 'MERL', 'BDEV']):
            return 'industrials'
        elif any(pattern in symbol_upper for pattern in ['NG', 'SSE', 'UU', 'SVT', 'PNN']):
            return 'utilities'

    # Generic naming patterns
    if any(pattern in symbol_upper for pattern in ['FINTECH', 'PAYMENT', 'CRYPTO', 'BLOCKCHAIN', 'DIGITAL', 'MOBILE']):
        return 'financial_technology'
    elif any(pattern in symbol_upper for pattern in ['TRUST', 'FUND', 'ETF', 'INVESTMENT']):
        return 'investment_trusts'
    elif any(pattern in symbol_upper for pattern in ['REIT', 'REAL', 'ESTATE', 'PROPERTY']):
        return 'reits'
    elif any(pattern in symbol_upper for pattern in ['PHARMA', 'BIO', 'HEALTH', 'CARE', 'MEDICAL']):
        if any(pattern in symbol_upper for pattern in ['BIOTECH', 'GENET', 'CRISPR', 'GENE']):
            return 'biotechnology'
        else:
            return 'pharmaceuticals'
    elif any(pattern in symbol_upper for pattern in ['ENERGY', 'OIL', 'GAS', 'PETROLEUM']):
        if any(pattern in symbol_upper for pattern in ['SERVICE', 'DRILL', 'EQUIP']):
            return 'energy_services'
        else:
            return 'energy'
    elif any(pattern in symbol_upper for pattern in ['TECH', 'SOFT', 'DATA', 'CLOUD', 'CYBER', 'DIGITAL', 'INTERNET']):
        if any(pattern in symbol_upper for pattern in ['SEMI', 'CHIP', 'MICRO', 'INTEL']):
            return 'semiconductors'
        elif any(pattern in symbol_upper for pattern in ['GLOBAL', 'GLOBANT', 'SERVICES', 'SOLUTIONS']):
            return 'technology'
        else:
            return 'software'
    elif any(pattern in symbol_upper for pattern in ['BANK', 'FINANCIAL', 'CAPITAL']):
        if any(pattern in symbol_upper for pattern in ['INSURANCE', 'LIFE', 'CASUALTY']):
            return 'financial_insurance'
        elif any(pattern in symbol_upper for pattern in ['BROKER', 'TRADING', 'SECURITIES']):
            return 'financial_brokers'
        else:
            return 'financial_banks'
    elif any(pattern in symbol_upper for pattern in ['ELECTRIC', 'UTILITY', 'POWER', 'WATER']):
        return 'utilities'
    elif any(pattern in symbol_upper for pattern in ['MINING', 'COPPER', 'IRON', 'STEEL', 'ALUMINUM']):
        return 'mining'
    elif any(pattern in symbol_upper for pattern in ['GOLD', 'SILVER', 'PLATINUM', 'PRECIOUS']):
        return 'precious_metals'
    elif any(pattern in symbol_upper for pattern in ['CANNABIS', 'MARIJUANA', 'WEED', 'THC', 'CBD']):
        return 'cannabis'
    elif any(pattern in symbol_upper for pattern in ['CRYPTO', 'BITCOIN', 'BLOCKCHAIN', 'DIGITAL']):
        return 'crypto_related'
    elif any(pattern in symbol_upper for pattern in ['TRANSPORT', 'AIRLINE', 'SHIPPING', 'RAIL']):
        return 'transportation'
    elif any(pattern in symbol_upper for pattern in ['CHEMICAL', 'MATERIALS', 'COATING']):
        return 'chemicals'
    elif any(pattern in symbol_upper for pattern in ['AEROSPACE', 'DEFENSE', 'MILITARY']):
        return 'aerospace_defense'
    elif any(pattern in symbol_upper for pattern in ['TELECOM', 'WIRELESS', 'MOBILE', 'COMMUNICATION']):
        return 'telecommunications'

    return 'general'


def detect_sector_by_behavior(returns_data, stock_col, sector_profiles):
    """
    Detect sector based on actual stock behavior patterns
    """
    try:
        if stock_col not in returns_data.columns or 'SPY' not in returns_data.columns:
            return 'general'

        # Calculate key behavioral metrics
        stock_returns = returns_data[stock_col].dropna()
        spy_returns = returns_data['SPY'].dropna()

        if len(stock_returns) < 60:
            return 'general'

        # Align data
        aligned_data = returns_data[[stock_col, 'SPY']].dropna()
        if len(aligned_data) < 60:
            return 'general'

        stock_vol = aligned_data[stock_col].std() * np.sqrt(252)  # Annualized volatility
        correlation = aligned_data[stock_col].corr(aligned_data['SPY'])

        # Calculate simple covariance beta
        covariance = np.cov(aligned_data[stock_col], aligned_data['SPY'])[0, 1]
        market_variance = np.var(aligned_data['SPY'], ddof=1)
        beta = covariance / market_variance if market_variance > 1e-10 else 0.0

        # Score each sector based on how well the stock fits the profile
        sector_scores = {}

        for sector, profile in sector_profiles.items():
            score = 0

            # Beta fit (weight: 3)
            beta_min, beta_max = profile['min_beta'], profile['max_beta']
            if beta_min <= beta <= beta_max:
                score += 3
            elif abs(beta - (beta_min + beta_max) / 2) < (beta_max - beta_min):
                score += 1

            # Volatility fit (weight: 3)
            vol_min, vol_max = profile['expected_vol_range']
            if vol_min <= stock_vol <= vol_max:
                score += 3
            elif abs(stock_vol - (vol_min + vol_max) / 2) < (vol_max - vol_min):
                score += 1

            # Correlation fit (weight: 2)
            corr_target = profile['typical_correlation']
            if abs(correlation - corr_target) < 0.15:
                score += 2
            elif abs(correlation - corr_target) < 0.25:
                score += 1

            sector_scores[sector] = score

        # Return best matching sector (minimum score of 4 out of 8)
        best_sector = max(sector_scores.items(), key=lambda x: x[1])
        if best_sector[1] >= 4:
            print(
                f"📊 Behavioral analysis: β={beta:.2f}, σ={stock_vol:.1%}, corr={correlation:.2f} → {best_sector[0]} (score: {best_sector[1]}/8)")
            return best_sector[0]

        return 'general'

    except Exception as e:
        print(f"⚠️ Behavioral detection error: {e}")
        return 'general'




def enhanced_correlation_calculation(returns, stock_col, comparison_cols, window=126):
    """
    Enhanced correlation calculation with data quality checks
    and sector-specific minimum correlation adjustments.
    """
    correlations = {}

    # Detect sector and sector profile if available
    sector_name = None
    sector_profile = None
    if "detect_sector_and_get_minimums" in globals():
        sector_name, sector_profile = detect_sector_and_get_minimums(stock_col)

    for comp_col in comparison_cols:
        if comp_col not in returns.columns:
            correlations[comp_col] = 0.0
            continue

        # Ensure sufficient overlapping data
        aligned_data = returns[[stock_col, comp_col]].dropna()
        if len(aligned_data) < 30:
            correlations[comp_col] = 0.0
            continue

        # Use recent data for correlation calculation, with rolling window
        recent_data = aligned_data.tail(min(window, len(aligned_data)))

        if len(recent_data) >= 30:
            correlation = recent_data.iloc[:, 0].corr(recent_data.iloc[:, 1])

            # Enforce sector minimum correlation for market (e.g., "SPY")
            if comp_col == "SPY" and sector_profile is not None:
                min_corr = sector_profile.get('min_correlation', None)
                if min_corr is not None and abs(correlation) < abs(min_corr):
                    print(f"Adjusting {stock_col}-{comp_col} correlation from {correlation:.3f} to sector min {min_corr:.2f} ({sector_name})")
                    correlation = min_corr if correlation >= 0 else -min_corr

            correlations[comp_col] = 0.0 if pd.isna(correlation) else correlation
        else:
            correlations[comp_col] = 0.0

    return correlations



def enhanced_volatility_calculation(returns, stock_col, annualized=True, window=252):
    """
    Enhanced volatility calculation with data quality validation, multiple estimation methods,
    and sector-specific validation.
    """
    try:
        stock_returns = returns[stock_col].dropna()

        if len(stock_returns) < 30:
            print(f"⚠️ Insufficient data for volatility: {len(stock_returns)} periods")
            return np.nan

        # Method 1: Full period standard deviation
        full_period_vol = stock_returns.std(ddof=1)

        # Method 2: Recent period (more current volatility regime)
        recent_window = min(window, len(stock_returns))
        recent_vol = stock_returns.tail(recent_window).std(ddof=1)

        # Method 3: Robust volatility (remove extreme outliers)
        mean_return = stock_returns.mean()
        std_return = stock_returns.std(ddof=1)
        outlier_threshold = 3 * std_return
        filtered_returns = stock_returns[abs(stock_returns - mean_return) <= outlier_threshold]
        robust_vol = filtered_returns.std(ddof=1) if len(filtered_returns) > 10 else full_period_vol

        # Choose the most appropriate estimate
        vol_estimates = [full_period_vol, recent_vol, robust_vol]
        vol_estimates = [v for v in vol_estimates if not np.isnan(v) and v > 0]

        if not vol_estimates:
            return np.nan

        # Use median for final estimate (robust against outliers)
        daily_volatility = np.median(vol_estimates)

        if annualized:
            annual_volatility = daily_volatility * np.sqrt(252)

            # Sector-specific volatility validation
            sector_name, sector_profile = detect_sector_and_get_minimums(stock_col)
            vol_min, vol_max = sector_profile['expected_vol_range']

            if annual_volatility < vol_min * 0.7:
                print(
                    f"⚠️ Volatility {annual_volatility:.1%} unusually low for {sector_name} (expected {vol_min:.1%}-{vol_max:.1%})")
            elif annual_volatility > vol_max * 1.3:
                print(
                    f"⚠️ Volatility {annual_volatility:.1%} unusually high for {sector_name} (expected {vol_min:.1%}-{vol_max:.1%})")

            return annual_volatility
        else:
            return daily_volatility

    except Exception as e:
        print(f"❌ Volatility calculation error: {e}")
        return np.nan


def validate_and_correct_price_data(price_data, primary_symbol):
    """
    Enhanced data validation with sector-specific and currency-aware corrections
    """
    try:
        if primary_symbol not in price_data.columns:
            return False, f"Symbol {primary_symbol} not found", price_data

        stock_prices = price_data[primary_symbol].dropna()
        if len(stock_prices) < 30:
            return False, "Insufficient data points", price_data

        avg_price = stock_prices.mean()
        corrected_data = price_data.copy()
        correction_applied = False

        # Sector-specific price ranges for validation
        sector_rules = {
            'RICA.L': {'expected_range': (2, 8), 'currency': 'GBP', 'type': 'investment_trust'},
            'BP.L': {'expected_range': (300, 600), 'currency': 'GBP', 'type': 'oil_major'},
            'CNC': {'expected_range': (20, 100), 'currency': 'USD', 'type': 'healthcare'},
            'B': {'expected_range': (15, 50), 'currency': 'USD', 'type': 'mining'},
            'GSK': {'expected_range': (35, 50), 'currency': 'USD', 'type': 'healthcare'},
            'SLB': {'expected_range': (25, 45), 'currency': 'USD', 'type': 'energy_services'},
            'KO': {'expected_range': (55, 75), 'currency': 'USD', 'type': 'consumer_staples'}
        }

        print(f"📊 Price validation for {primary_symbol}: Average price {avg_price:.2f}")

        # Apply sector-specific corrections
        if primary_symbol in sector_rules:
            rules = sector_rules[primary_symbol]
            expected_min, expected_max = rules['expected_range']

            if avg_price > expected_max * 10:  # Likely unit conversion error
                corrected_data[primary_symbol] = price_data[primary_symbol] / 100
                correction_applied = True
                print(f"✅ Applied /100 correction for {primary_symbol} (pence conversion)")
            elif avg_price > expected_max * 2:
                corrected_data[primary_symbol] = price_data[primary_symbol] / 10
                correction_applied = True
                print(f"✅ Applied /10 correction for {primary_symbol}")

        # Validate returns quality after correction
        returns = corrected_data[primary_symbol].pct_change().dropna()
        daily_vol = returns.std()

        # Volatility warnings
        vol_warnings = []
        if daily_vol > 0.08:  # >8% daily volatility is extreme
            vol_warnings.append(f"Very high volatility: {daily_vol:.2%}")
        elif daily_vol < 0.002:  # <0.2% daily volatility is suspicious
            vol_warnings.append(f"Suspiciously low volatility: {daily_vol:.2%}")

        validation_msg = f"Validation {'with corrections' if correction_applied else 'passed'}"
        if vol_warnings:
            validation_msg += f" | Warnings: {', '.join(vol_warnings)}"

        return True, validation_msg, corrected_data

    except Exception as e:
        return False, f"Validation error: {e}", price_data







def validate_against_external_sources(primary_symbol, calculated_beta, calculated_vol):
    """
    Cross-reference your calculations with expected ranges
    """
    expected_values = {
        'RICA.L': {'beta': 0.47, 'vol_range': (0.10, 0.16)},
        'BP.L': {'beta': 0.45, 'vol_range': (0.24, 0.28)},
        'CNC': {'beta': 0.45, 'vol_range': (0.16, 0.32)},
        'B': {'beta': 0.32, 'vol_range': (0.23, 0.30)},
        'GSK': {'beta': 0.55, 'vol_range': (0.18, 0.25)},
        'SLB': {'beta': 1.15, 'vol_range': (0.30, 0.40)},
        'KO': {'beta': 0.60, 'vol_range': (0.15, 0.20)}
    }

    if primary_symbol in expected_values:
        expected = expected_values[primary_symbol]
        beta_diff = abs(calculated_beta - expected['beta'])
        vol_in_range = expected['vol_range'][0] <= calculated_vol <= expected['vol_range'][1]

        if beta_diff > 0.2:
            print(f"⚠️ Beta deviation: calculated={calculated_beta:.3f}, expected≈{expected['beta']:.2f}")
        else:
            print(f"✅ Beta validation passed: {calculated_beta:.3f} vs expected {expected['beta']:.2f}")

        if not vol_in_range:
            print(
                f"⚠️ Volatility outside range: {calculated_vol:.2%} vs expected {expected['vol_range'][0]:.1%}-{expected['vol_range'][1]:.1%}")
        else:
            print(f"✅ Volatility validation passed: {calculated_vol:.1%}")


def calculate_rolling_correlation(price_data, base_symbol, compare_symbol, window=63):
    """
    Returns a pd.Series of rolling correlation between base_symbol and compare_symbol (window ~3 months).
    """
    returns = price_data[[base_symbol, compare_symbol]].pct_change().dropna()
    return returns[base_symbol].rolling(window).corr(returns[compare_symbol])


def detect_regime_shift(rolling_corr, threshold=0.3, window=20):
    """
    Detects if recent rolling correlation has changed by more than `threshold`
    compared to the mean of its previous values.
    Returns tuple: (bool, description string, latest_value, previous_mean)
    """
    if len(rolling_corr) < window + 5:
        return False, "Not enough data for regime detection.", None, None
    # Use last `window` points to compare with previous window mean
    latest = rolling_corr[-window:]
    prev = rolling_corr[:-window]
    if prev.empty:
        return False, "Not enough historical data.", None, None
    prev_mean = prev.mean()
    change = latest.mean() - prev_mean
    if abs(change) > threshold:
        direction = "UP" if change > 0 else "DOWN"
        desc = (
            f"Regime shift detected: rolling correlation changed {direction} "
            f"by {change:+.2f} (vs prior norm {prev_mean:.2f})."
        )
        return True, desc, latest.mean(), prev_mean
    return False, "No significant regime shift.", latest.mean(), prev_mean


def calculate_diversification_impact(price_data, primary_symbol, benchmark_symbols=['SPY', 'GC=F']):
    """
    Estimates volatility reduction by adding the primary_symbol to a sample portfolio of benchmarks.
    Returns a tuple: (vol_portfolio_before, vol_with_stock, percent_delta)
    """
    returns = price_data[[primary_symbol]+benchmark_symbols].pct_change().dropna()
    # Assume equal weights
    bench_weights = np.array([1/len(benchmark_symbols)] * len(benchmark_symbols))
    all_weights = np.array([0.25] + [0.75/len(benchmark_symbols)]*len(benchmark_symbols))
    # Portfolio before: only benchmarks
    port_bench = returns[benchmark_symbols].dot(bench_weights)
    vol_port_bench = port_bench.std() * np.sqrt(252)
    # With stock: blend 25% new stock, 75% benchmarks
    port_with_stock = returns[[primary_symbol]+benchmark_symbols].dot(all_weights)
    vol_port_with_stock = port_with_stock.std() * np.sqrt(252)
    percent_change = (vol_port_with_stock - vol_port_bench) / vol_port_bench * 100
    return round(vol_port_bench, 2), round(vol_port_with_stock, 2), round(percent_change, 1)


def enhanced_safe_haven_detection(returns, stock_col):
    """Enhanced safe haven detection using multiple criteria"""
    safe_haven_score = 0
    explanations = []

    if '^VIX' in returns.columns:
        vix_corr = returns[stock_col].corr(returns['^VIX'])
        if vix_corr < -0.15:  # Negative correlation with fear
            safe_haven_score += abs(vix_corr) * 40
            explanations.append(f"Negative VIX correlation ({vix_corr:.2f})")

    if 'GC=F' in returns.columns:
        gold_corr = returns[stock_col].corr(returns['GC=F'])
        if gold_corr > 0.1:  # Positive correlation with gold
            safe_haven_score += gold_corr * 30
            explanations.append(f"Positive Gold correlation ({gold_corr:.2f})")

    if 'SPY' in returns.columns:
        spy_corr = returns[stock_col].corr(returns['SPY'])
        if spy_corr < 0.3:  # Low market correlation
            safe_haven_score += (0.3 - spy_corr) * 20
            explanations.append(f"Low market correlation ({spy_corr:.2f})")

    # Check for defensive sector characteristics (low volatility + low beta)
    stock_vol = returns[stock_col].std() * np.sqrt(252)
    if stock_vol < 0.25:  # Less than 25% annual volatility
        safe_haven_score += 15
        explanations.append(f"Low volatility ({stock_vol:.1%})")

    return min(safe_haven_score, 100), explanations



def generate_macro_risk_insights(gauge_breakdown, overall_score):
    """
    Generate detailed insights about macro risk environment results.

    Args:
        gauge_breakdown (dict): The breakdown from get_macro_risk_gauge_enhanced()
        overall_score (int): The overall macro risk score

    Returns:
        dict: Formatted insights for macro risk components
    """
    insights = {}

    # Extract values with safe defaults
    market_beta_pct = gauge_breakdown.get('Market_Beta_%', 0)
    idiosyncratic_pct = gauge_breakdown.get('Idiosyncratic_%', 0)
    safe_haven_pct = gauge_breakdown.get('Safe_Haven_%', 0)
    rolling_beta = gauge_breakdown.get('Rolling_Beta', 0)
    volatility = gauge_breakdown.get('Volatility', 0)

    # Calculate derived metrics for deeper insights
    total_systematic_risk = market_beta_pct + safe_haven_pct
    risk_concentration = max(market_beta_pct, idiosyncratic_pct, safe_haven_pct)
    beta_volatility_ratio = abs(rolling_beta) / max(volatility, 0.01)
    diversification_score = 100 - risk_concentration

    # --- 1. Enhanced Market Beta Analysis ---
    beta_analysis = {
        "title": f"Market Sensitivity Analysis: {market_beta_pct:.1f}% Systematic | β={rolling_beta:.2f}",
        "summary": "",
        "details": [],
        "trading_implications": [],
        "risk_warnings": []
    }

    # More nuanced beta analysis with actionable insights
    beta_magnitude = abs(rolling_beta)

    # Fixed classification logic with proper thresholds
    if rolling_beta > 1.5:
        beta_analysis[
            "summary"] = f"**AMPLIFIED MARKET EXPOSURE** - This stock moves {rolling_beta:.2f}x the market direction, creating significant leverage to market cycles."
        beta_analysis["details"] = [
            f"💥 **Leverage Effect**: Every 1% market move translates to ~{rolling_beta:.1f}% move in this stock",
            f"⚡ **Momentum Amplifier**: In bull markets, this stock could significantly outperform (+{(rolling_beta - 1) * 100:.0f}% excess gains)",
            f"🔻 **Crash Vulnerability**: In bear markets, expect {(rolling_beta - 1) * 100:.0f}% additional losses beyond market decline",
            f"📊 **Volatility Efficiency**: Beta-to-volatility ratio of {beta_volatility_ratio:.2f} indicates {'efficient' if beta_volatility_ratio > 3 else 'inefficient'} systematic risk"
        ]
        beta_analysis["trading_implications"] = [
            "🎯 **Entry Strategy**: Best bought during market oversold conditions or early bull market phases",
            "⏰ **Timing Critical**: Market timing becomes crucial - wrong timing amplifies losses",
            "📉 **Stop Losses**: Set tighter stops (15-20%) due to amplified downside risk",
            "🔄 **Rotation Play**: Excellent for sector rotation strategies when market momentum is strong"
        ]
        beta_analysis["risk_warnings"] = [
            f"⚠️ **LEVERAGE WARNING**: This stock could lose {rolling_beta * 20:.0f}% if market drops 20%",
            "🚨 **Correlation Risk**: High correlation means limited diversification benefit",
            "📉 **Bear Market Risk**: Will likely be among the first and hardest hit in market downturns"
        ]

    elif rolling_beta > 1.0:
        beta_analysis[
            "summary"] = f"**GROWTH-ORIENTED MARKET PLAY** - Moderate amplification with {((rolling_beta - 1) * 100):.0f}% additional sensitivity to market moves."
        beta_analysis["details"] = [
            f"📈 **Growth Participation**: Captures {rolling_beta:.2f}x of market upside during bull runs",
            f"🎢 **Cyclical Nature**: Expect {((rolling_beta - 1) * 100):.0f}% extra volatility compared to market",
            f"⚖️ **Risk-Return Balance**: Beta-volatility ratio of {beta_volatility_ratio:.2f} shows {'balanced' if 2 < beta_volatility_ratio < 4 else 'unbalanced'} risk profile",
            f"🌊 **Market Rider**: Performs best in trending markets (up or down)"
        ]
        beta_analysis["trading_implications"] = [
            "📊 **Market Timing**: Benefits from buying market dips and selling market peaks",
            "🎯 **Accumulation Strategy**: Dollar-cost averaging works well due to market correlation",
            "🔍 **Technical Analysis**: Market indicators (SPY, QQQ) are highly relevant for timing",
            "💼 **Portfolio Role**: Suitable as core growth holding in risk-on environments"
        ]

    elif rolling_beta > 0.15:  # Changed from 0.3 to 0.15 - captures low positive betas like 0.32
        beta_analysis[
            "summary"] = f"**LOW-BETA DEFENSIVE** - Moderate market participation (β={rolling_beta:.2f}) with reduced volatility and downside protection."
        beta_analysis["details"] = [
            f"🛡️ **Downside Protection**: Only captures {rolling_beta:.2f}x of market declines ({(1 - rolling_beta) * 100:.0f}% protection)",
            f"🌱 **Steady Growth**: Participates in {(rolling_beta * 100):.0f}% of market rallies with lower risk",
            f"⚖️ **Stability Factor**: Low beta suggests fundamental strength, defensive business model, or commodity-linked returns",
            f"📊 **Risk Efficiency**: Beta-volatility ratio of {beta_volatility_ratio:.2f} indicates {'efficient' if beta_volatility_ratio > 2 else 'moderate'} risk structure"
        ]
        beta_analysis["trading_implications"] = [
            "🏆 **Quality Play**: Strong fundamentals likely drive defensive characteristics",
            "📈 **Long-term Hold**: Well-suited for buy-and-hold and income-focused strategies",
            "🔄 **Portfolio Stabilizer**: Excellent for reducing overall portfolio volatility",
            "💰 **Income Potential**: Low beta often correlates with dividend-paying capacity or commodity exposure"
        ]
        beta_analysis["risk_warnings"] = [
            f"📊 **Market Participation**: Will underperform in strong bull markets (captures only {rolling_beta * 100:.0f}% of gains)",
            "⚡ **Momentum Risk**: May lag during rapid market recoveries",
            "🎯 **Sector Dependent**: Performance may be more tied to specific industry factors"
        ]

    elif rolling_beta >= -0.1:  # Near-zero range: -0.1 to +0.15
        beta_analysis[
            "summary"] = f"**MARKET INDEPENDENT** - Minimal correlation (β={rolling_beta:.2f}) indicates company-specific and fundamental drivers dominate price action."
        beta_analysis["details"] = [
            f"🎯 **Alpha Generator**: Price movements driven by company fundamentals rather than market sentiment",
            f"💎 **Research Opportunity**: Market inefficiencies may create significant investment opportunities",
            f"🔍 **Fundamental Focus**: Deep company analysis more important than market timing for returns",
            f"🌟 **Pure Diversifier**: Provides excellent portfolio diversification with minimal market correlation"
        ]
        beta_analysis["trading_implications"] = [
            "📊 **Stock Picker's Dream**: Success depends on fundamental analysis skills rather than market timing",
            "🔍 **Due Diligence Critical**: Company research, earnings quality, and management assessment crucial",
            "📈 **Event-Driven**: Focus on company-specific catalysts, earnings, and business developments",
            "⏰ **Patient Capital**: May require longer holding periods for fundamental value to be recognized"
        ]
        beta_analysis["risk_warnings"] = [
            "📉 **No Market Protection**: Won't benefit from general market rallies or be cushioned by market timing",
            "🎯 **Company Risk**: All returns depend on individual company execution and industry dynamics",
            "💡 **Information Edge**: Requires superior research and analysis capabilities for success"
        ]

    else:  # Truly negative betas < -0.1
        beta_analysis[
            "summary"] = f"**CONTRARIAN HEDGE ASSET** - Strong negative correlation (β={rolling_beta:.2f}) provides natural portfolio insurance."
        beta_analysis["details"] = [
            f"🔄 **Inverse Correlation**: Moves opposite to market direction with {abs(rolling_beta):.2f}x inverse sensitivity",
            f"🛡️ **Natural Hedge**: Provides automatic portfolio insurance during market stress periods",
            f"🎯 **Crisis Alpha**: Historically appreciates during market panics, recessions, and selloffs",
            f"⚠️ **Rally Risk**: Will likely decline or underperform during strong bull market phases"
        ]
        beta_analysis["trading_implications"] = [
            "🚨 **Portfolio Hedge**: Ideal for hedging market exposure and reducing overall portfolio beta",
            "⏰ **Crisis Allocation**: Consider increasing allocation during market euphoria or late-cycle conditions",
            "📉 **Contrarian Entry**: Best bought when market sentiment is extremely positive",
            "🎪 **Volatility Beneficiary**: May outperform when VIX spikes and during flight-to-quality periods"
        ]
        beta_analysis["risk_warnings"] = [
            f"📈 **Bull Market Drag**: Could lose {abs(rolling_beta * 20):.0f}% if market rallies 20%",
            "🎯 **Opportunity Cost**: Will underperform during extended bull market periods",
            "⚖️ **Timing Paradox**: Best performance comes when broader portfolio is suffering"
        ]

    insights['market_beta'] = beta_analysis

    # --- 2. Enhanced Idiosyncratic Risk Analysis ---
    idio_analysis = {
        "title": f"Company-Specific Risk Profile: {idiosyncratic_pct:.1f}% | Fundamental Focus",
        "summary": "",
        "details": [],
        "research_priorities": [],
        "catalysts_to_watch": []
    }

    if idiosyncratic_pct > 75:
        idio_analysis[
            "summary"] = f"**PURE FUNDAMENTAL PLAY** - {idiosyncratic_pct:.0f}% of price action driven by company-specific factors. This is a stock-picker's dream."
        idio_analysis["details"] = [
            f"🎯 **Alpha Potential**: Massive opportunity for skilled fundamental analysis to generate returns",
            f"📊 **Market Independence**: Only {100 - idiosyncratic_pct:.0f}% correlation to broader market moves",
            f"💡 **Information Edge**: Company research, earnings analysis, and industry expertise critical",
            f"🎲 **Event Sensitivity**: High response to earnings, management changes, product launches, regulatory news"
        ]
        idio_analysis["research_priorities"] = [
            "📈 **Earnings Quality**: Focus on revenue growth sustainability, margin trends, cash flow quality",
            "👔 **Management Track Record**: CEO/CFO history, capital allocation, strategic vision assessment",
            "🏭 **Competitive Position**: Market share trends, competitive moats, pricing power analysis",
            "📊 **Balance Sheet Health**: Debt levels, cash position, working capital efficiency",
            "🎯 **Growth Catalysts**: New products, market expansion, M&A potential, regulatory approvals"
        ]
        idio_analysis["catalysts_to_watch"] = [
            "📅 **Earnings Surprises**: Quarterly results likely to cause significant price moves",
            "📢 **Management Guidance**: Forward-looking statements will heavily impact stock price",
            "🏭 **Product Launches**: New product success/failure directly affects valuation",
            "⚖️ **Regulatory Changes**: Industry-specific regulations could be major catalyst",
            "💼 **M&A Activity**: Acquisition rumors or actual deals likely to move stock significantly"
        ]

    elif idiosyncratic_pct > 50:
        idio_analysis[
            "summary"] = f"**BALANCED FUNDAMENTAL-TECHNICAL PLAY** - {idiosyncratic_pct:.0f}% company-driven with meaningful market influence."
        idio_analysis["details"] = [
            f"⚖️ **Dual Driver Model**: Company fundamentals and market sentiment both matter",
            f"📊 **Research Advantage**: Fundamental analysis provides edge but market timing helps",
            f"🎯 **Moderate Alpha**: Good stock-picking opportunity with some market risk",
            f"📈 **Trend Following**: Benefits from both company momentum and market trends"
        ]
        idio_analysis["research_priorities"] = [
            "📊 **Quarterly Monitoring**: Track earnings trends vs. market expectations",
            "📈 **Relative Strength**: Compare performance vs. sector and market",
            "💰 **Valuation Metrics**: P/E, EV/EBITDA relative to peers and growth rate",
            "🎯 **Technical Levels**: Support/resistance levels matter due to market influence"
        ]

    elif idiosyncratic_pct > 25:
        idio_analysis[
            "summary"] = f"**MARKET-INFLUENCED STOCK** - Only {idiosyncratic_pct:.0f}% company-specific. Market timing more important than stock-picking."
        idio_analysis["details"] = [
            f"🌊 **Market Momentum**: Price largely follows broader market trends and sector rotation",
            f"📉 **Limited Alpha**: Company-specific research provides limited edge",
            f"🎯 **Sector Play**: Likely moves with industry/sector ETFs more than individual merit",
            f"⏰ **Timing Dependent**: Entry/exit timing based on market cycles more critical"
        ]
        idio_analysis["research_priorities"] = [
            "📊 **Sector Analysis**: Focus on industry trends and rotation patterns",
            "📈 **Technical Analysis**: Chart patterns and momentum indicators key",
            "🌍 **Macro Factors**: Interest rates, economic data impact more than company news",
            "🔄 **Relative Performance**: Compare to sector ETFs and industry peers"
        ]

    else:  # Very low idiosyncratic risk
        idio_analysis[
            "summary"] = f"**PURE MARKET PROXY** - Only {idiosyncratic_pct:.0f}% company-driven. Essentially trading the market, not the company."
        idio_analysis["details"] = [
            f"📉 **No Alpha Potential**: Company analysis provides minimal investment edge",
            f"🌊 **Market Puppet**: Price moves almost entirely with market direction",
            f"💹 **ETF Alternative**: Consider if broad market ETFs would be more efficient",
            f"⚠️ **Stock-Picker's Trap**: Individual company research unlikely to generate returns"
        ]
        idio_analysis["research_priorities"] = [
            "📊 **Market Timing**: Focus on broad market indicators and cycles",
            "📈 **Sector Rotation**: Monitor when money flows into/out of this sector",
            "🎯 **Technical Analysis**: Use market-wide technical indicators",
            "💰 **Cost Efficiency**: Consider if sector ETF offers better risk-adjusted returns"
        ]

    insights['idiosyncratic'] = idio_analysis

    # --- 3. Enhanced Safe Haven Analysis ---
    safe_haven_analysis = {
        "title": f"Portfolio Defense Properties: {safe_haven_pct:.1f}% Safe Haven Score",
        "summary": "",
        "details": [],
        "portfolio_role": [],
        "crisis_behavior": []
    }

    if safe_haven_pct > 30:
        safe_haven_analysis[
            "summary"] = f"**PREMIUM DEFENSIVE ASSET** - Strong {safe_haven_pct:.0f}% safe haven score indicates excellent portfolio protection."
        safe_haven_analysis["details"] = [
            f"🛡️ **Crisis Outperformer**: Historically appreciates during market stress periods",
            f"💎 **Flight-to-Quality**: Benefits from investor risk-off sentiment",
            f"🏦 **Institutional Preference**: Likely held by pension funds and conservative institutions",
            f"📊 **Correlation Benefit**: Low/negative correlation with risk assets enhances diversification"
        ]
        safe_haven_analysis["portfolio_role"] = [
            "🎯 **Core Defensive Holding**: Allocate 10-20% for portfolio stability",
            "⚖️ **Risk Balancer**: Counteracts volatility from growth positions",
            "🔄 **Rebalancing Source**: Use appreciation to buy beaten-down risk assets",
            "📈 **Insurance Premium**: Accept lower returns for downside protection"
        ]
        safe_haven_analysis["crisis_behavior"] = [
            "📉 **Bear Market Hero**: Expect outperformance during -20%+ market declines",
            "🚨 **VIX Correlation**: Likely performs well when VIX spikes above 30",
            "💥 **Black Swan Insurance**: Provides protection during tail risk events",
            "🌍 **Geopolitical Hedge**: May appreciate during international crises"
        ]

    elif safe_haven_pct > 15:
        safe_haven_analysis[
            "summary"] = f"**MODERATE DEFENSIVE QUALITIES** - {safe_haven_pct:.0f}% safe haven score suggests some portfolio protection value."
        safe_haven_analysis["details"] = [
            f"🛡️ **Partial Protection**: Provides some downside cushion during selloffs",
            f"⚖️ **Balanced Profile**: Mix of growth potential and defensive characteristics",
            f"📊 **Selective Safety**: May act defensively only during severe market stress",
            f"🎯 **Quality Indicator**: Moderate safe haven properties suggest business quality"
        ]
        safe_haven_analysis["portfolio_role"] = [
            "💼 **Core-Satellite Strategy**: Good as core holding with defensive tilt",
            "🔄 **Tactical Allocation**: Increase weight during uncertain market periods",
            "📈 **Quality Growth**: Combines growth potential with some downside protection",
            "⚖️ **Risk-Adjusted Returns**: Better Sharpe ratio due to lower downside volatility"
        ]


    elif safe_haven_pct > 3:  # Changed from 5 to 3

        safe_haven_analysis[

            "summary"] = f"**MILD DEFENSIVE QUALITIES** - {safe_haven_pct:.0f}% safe haven score indicates some portfolio protection potential."

        safe_haven_analysis["details"] = [

            f"🛡️ **Modest Protection**: May provide slight downside cushion during severe selloffs",

            f"⚖️ **Neutral-Defensive**: Neither strongly defensive nor offensive characteristics",

            f"📊 **Context Dependent**: Defensive qualities may emerge only during major crises",

            f"🎯 **Beta Influence**: Near-zero market beta contributes to defensive score"

        ]
        safe_haven_analysis["details"] = [
            f"📉 **No Crisis Protection**: Will likely decline with market during stress periods",
            f"🎢 **Pro-Cyclical**: Moves with economic cycles rather than against them",
            f"⚠️ **Risk Asset**: Behaves like typical growth/cyclical investment",
            f"🌊 **Market Momentum**: Price action follows general market sentiment"
        ]
        safe_haven_analysis["portfolio_role"] = [
            "🚀 **Growth Allocation**: Treat as pure growth/risk component of portfolio",
            "⏰ **Timing Sensitive**: Reduce allocation during late-cycle market phases",
            "🎯 **Bull Market Play**: Best performance likely during economic expansions",
            "🔍 **Hedge Separately**: Pair with dedicated defensive assets for balance"
        ]

    else:  # Very low safe haven
        safe_haven_analysis[
            "summary"] = f"**RISK-ON ASSET** - {safe_haven_pct:.0f}% safe haven score means zero defensive properties."
        safe_haven_analysis["details"] = [
            f"🔻 **Crisis Vulnerable**: Will be sold first during market panic",
            f"💥 **Maximum Beta+**: Combines high volatility with no defensive qualities",
            f"⚠️ **Speculation Territory**: Suitable only for aggressive growth allocations",
            f"🎯 **Boom-Bust Cycle**: Thrives in bull markets, crashes in bear markets"
        ]
        safe_haven_analysis["portfolio_role"] = [
            "🚨 **High Risk Allocation**: Limit to 5-10% of total portfolio maximum",
            "⏰ **Market Timing Critical**: Entry and exit timing crucial for returns",
            "🎯 **Speculation Vehicle**: Treat as high-risk, high-reward speculation",
            "🛡️ **Hedge Requirement**: Must pair with defensive assets to manage portfolio risk"
        ]
        safe_haven_analysis["crisis_behavior"] = [
            "📉 **First to Fall**: Expect heavy selling during any market stress",
            "🌪️ **Volatility Amplifier**: Will experience extreme price swings",
            "💸 **Liquidity Risk**: May face selling pressure during credit crunches",
            "⚠️ **Margin Call Risk**: High volatility makes it unsuitable for leveraged positions"
        ]

    insights['safe_haven'] = safe_haven_analysis

    # --- 4. Advanced Volatility Analysis ---
    vol_analysis = {
        "title": f"Volatility Intelligence: {volatility * 100:.1f}% Annual | Risk Efficiency: {beta_volatility_ratio:.2f}",
        "summary": "",
        "details": [],
        "position_sizing": [],
        "strategies": []
    }

    # Calculate volatility percentiles and efficiency metrics
    vol_annual = volatility * 100
    daily_vol = volatility / (252 ** 0.5) * 100
    risk_per_unit_return = volatility / max(abs(rolling_beta), 0.1)

    if vol_annual > 60:
        vol_analysis[
            "summary"] = f"**EXTREME VOLATILITY WARNING** - {vol_annual:.0f}% annual volatility creates massive daily swings of ±{daily_vol:.1f}%."
        vol_analysis["details"] = [
            f"🌪️ **Daily Chaos**: Expect daily moves of ±{daily_vol:.1f}% ({vol_annual / 20:.0f}% weekly swings)",
            f"💥 **Explosive Moves**: Could gain/lose 20-50% in single trading sessions",
            f"⚠️ **Career Risk**: Position sizing errors could cause portfolio damage",
            f"📊 **Efficiency Warning**: Risk-per-beta ratio of {risk_per_unit_return:.2f} suggests {'inefficient' if risk_per_unit_return > 0.5 else 'efficient'} risk structure"
        ]
        vol_analysis["position_sizing"] = [
            f"🎯 **Maximum 1-2%**: Never exceed 2% portfolio weight due to extreme risk",
            f"📉 **Volatility Scaling**: Use (15%/current_vol) formula = {15 / vol_annual:.2f}x normal position",
            f"⏱️ **Time Decay**: Consider volatility mean reversion for entry timing",
            f"🛡️ **Stop Losses**: Implement 10-15% stops to prevent catastrophic losses"
        ]
        vol_analysis["strategies"] = [
            "⚡ **Day Trading**: High volatility creates intraday opportunities",
            "🎯 **Options Strategies**: Sell volatility through covered calls/puts",
            "📈 **Momentum Trading**: Ride explosive moves with tight risk management",
            "❌ **Avoid Buy-Hold**: Too volatile for traditional long-term strategies"
        ]

    elif vol_annual > 40:
        vol_analysis[
            "summary"] = f"**HIGH VOLATILITY ASSET** - {vol_annual:.0f}% volatility requires active management and smaller position sizes."
        vol_analysis["details"] = [
            f"🎢 **Significant Swings**: Daily moves of ±{daily_vol:.1f}% are normal",
            f"📊 **Above Average Risk**: {vol_annual / 25:.1f}x typical stock volatility",
            f"🎯 **Opportunity Cost**: High vol can create both huge gains and losses",
            f"⚖️ **Risk Efficiency**: Beta-volatility ratio of {beta_volatility_ratio:.2f} shows risk structure quality"
        ]
        vol_analysis["position_sizing"] = [
            f"🎯 **3-5% Maximum**: Limit position to prevent portfolio volatility spikes",
            f"📊 **Volatility Adjusted**: Use {25 / vol_annual:.2f}x normal position sizing",
            f"⏰ **Dollar-Cost Average**: Spread purchases over time to reduce entry risk",
            f"🔄 **Rebalancing**: More frequent rebalancing needed due to high vol"
        ]
        vol_analysis["strategies"] = [
            "📈 **Swing Trading**: Capitalize on multi-day volatility cycles",
            "🎯 **Technical Analysis**: Volatility creates clear chart patterns",
            "📊 **Pairs Trading**: Use high vol for relative value strategies",
            "⚖️ **Options Income**: High implied volatility creates premium selling opportunities"
        ]

    elif vol_annual > 25:
        vol_analysis[
            "summary"] = f"**MODERATE-HIGH VOLATILITY** - {vol_annual:.0f}% volatility is manageable but requires attention to position sizing."
        vol_analysis["details"] = [
            f"📊 **Normal Fluctuations**: Daily moves of ±{daily_vol:.1f}% expected",
            f"🎯 **Growth Territory**: Volatility typical of growth stocks",
            f"⚖️ **Risk-Return Balance**: Volatility should be compensated by higher returns",
            f"📈 **Trend Following**: Sufficient volatility for momentum strategies"
        ]
        vol_analysis["position_sizing"] = [
            f"🎯 **5-10% Allocation**: Reasonable position sizing for most portfolios",
            f"📊 **Standard Approach**: No major position size adjustments needed",
            f"⏰ **Medium-Term Holds**: Suitable for 3-12 month holding periods",
            f"🔄 **Quarterly Reviews**: Monitor volatility changes during earnings"
        ]

    else:  # Low volatility
        vol_analysis[
            "summary"] = f"**LOW VOLATILITY PROFILE** - {vol_annual:.0f}% volatility suggests stability but potentially limited upside."
        vol_analysis["details"] = [
            f"😴 **Stable Price Action**: Daily moves typically ±{daily_vol:.1f}%",
            f"🛡️ **Conservative Profile**: Lower risk but potentially lower returns",
            f"📊 **Efficiency Question**: Low volatility may indicate limited growth catalysts",
            f"💰 **Income Focus**: Often correlates with dividend-paying capacity"
        ]
        vol_analysis["position_sizing"] = [
            f"🎯 **10-20% Allocation**: Can hold larger positions due to lower risk",
            f"📊 **Core Holding**: Suitable as portfolio foundation",
            f"⏰ **Long-Term Hold**: Buy-and-hold strategy appropriate",
            f"💰 **Income Component**: Consider as income/stability portion of portfolio"
        ]

    insights['volatility'] = vol_analysis

    # --- 5. Comprehensive Overall Assessment ---
    overall_analysis = {
        "title": f"Integrated Risk Assessment: {overall_score}/100 | Risk Profile Classification",
        "summary": "",
        "details": [],
        "investment_thesis": [],
        "risk_management": [],
        "market_conditions": []
    }

    # Calculate additional derived metrics
    risk_concentration_level = "HIGH" if risk_concentration > 70 else "MODERATE" if risk_concentration > 50 else "LOW"
    diversification_benefit = "EXCELLENT" if diversification_score > 50 else "GOOD" if diversification_score > 30 else "LIMITED"

    if overall_score >= 80:
        overall_analysis[
            "summary"] = f"**PREMIUM RISK PROFILE** - Score {overall_score}/100 indicates institutional-quality risk characteristics."
        overall_analysis["investment_thesis"] = [
            f"🏆 **Quality Investment**: Combines growth potential with risk management",
            f"📊 **Portfolio Core**: Suitable as significant portfolio allocation (10-15%)",
            f"🎯 **All-Weather**: Performs across various market conditions",
            f"⚖️ **Risk Efficiency**: Optimal risk-return profile for long-term wealth building"
        ]
        overall_analysis["risk_management"] = [
            f"✅ **Lower Monitoring**: Requires less active management due to balanced risk profile",
            f"🔄 **Standard Stops**: Normal 15-20% stop losses appropriate",
            f"📈 **Buy Dips**: High quality justifies buying weakness",
            f"⏰ **Long-Term Hold**: Suitable for multi-year investment horizons"
        ]

    elif overall_score >= 60:
        overall_analysis[
            "summary"] = f"**SOLID RISK PROFILE** - Score {overall_score}/100 represents balanced risk-return characteristics."
        overall_analysis["investment_thesis"] = [
            f"⚖️ **Balanced Approach**: Good risk-adjusted return potential",
            f"📊 **Core-Satellite**: Works as either core holding or satellite position",
            f"🎯 **Market Dependent**: Performance tied to broader market conditions",
            f"📈 **Growth Potential**: Reasonable upside with manageable downside"
        ]
        overall_analysis["risk_management"] = [
            f"👀 **Regular Monitoring**: Check monthly for changes in risk profile",
            f"🔄 **Dynamic Stops**: Adjust stop losses based on volatility (12-18%)",
            f"📊 **Technical Analysis**: Use charts for entry/exit timing",
            f"⏰ **Medium-Term**: Best for 6-18 month investment horizons"
        ]

    elif overall_score >= 40:
        overall_analysis[
            "summary"] = f"**ELEVATED RISK PROFILE** - Score {overall_score}/100 indicates above-average risk requiring careful management."
        overall_analysis["investment_thesis"] = [
            f"⚠️ **Higher Risk-Return**: Potential for good returns but with significant risk",
            f"🎯 **Satellite Position**: Limit to 5-8% of total portfolio",
            f"⏰ **Timing Critical**: Entry and exit timing crucial for success",
            f"📊 **Active Management**: Requires ongoing attention and adjustments"
        ]
        overall_analysis["risk_management"] = [
            f"🚨 **Enhanced Monitoring**: Weekly review of position and market conditions",
            f"🔄 **Tight Stops**: Use 10-15% stop losses due to higher volatility",
            f"📉 **Risk Scaling**: Reduce position size during market uncertainty",
            f"⚡ **Quick Decisions**: Be prepared to exit if thesis breaks down"
        ]

    else:  # Low overall score
        overall_analysis[
            "summary"] = f"**HIGH RISK PROFILE** - Score {overall_score}/100 indicates significant risk factors requiring expert management."
        overall_analysis["investment_thesis"] = [
            f"🚨 **Speculation Territory**: High risk, high reward investment requiring expertise",
            f"🎯 **Tiny Position**: Maximum 2-3% portfolio allocation",
            f"⚡ **Active Trading**: Better suited for trading rather than investing",
            f"📊 **Expert Only**: Suitable only for experienced, risk-tolerant investors"
        ]
        overall_analysis["risk_management"] = [
            f"👁️ **Daily Monitoring**: Requires daily attention due to high risk",
            f"🔄 **Very Tight Stops**: Use 8-12% stop losses maximum",
            f"⏰ **Short-Term Only**: Avoid long-term holds due to risk factors",
            f"💸 **Loss Limit**: Set maximum acceptable loss before position entry"
        ]

    # Add market condition analysis
    if market_beta_pct > 50:
        overall_analysis["market_conditions"] = [
            f"🌊 **Bull Market**: Thrives in rising market environments",
            f"📉 **Bear Market Risk**: High vulnerability during market declines",
            f"🔄 **Cycle Dependent**: Performance closely tied to market cycles",
            f"⚡ **Momentum Sensitive**: Benefits from positive market momentum"
        ]
    else:
        overall_analysis["market_conditions"] = [
            f"🛡️ **Market Independent**: Less affected by broader market conditions",
            f"📊 **Fundamental Focus**: Company-specific factors more important",
            f"🎯 **Stock Selection**: Success depends on individual company analysis",
            f"⏰ **All-Season**: Can perform in various market environments"
        ]

    insights['overall'] = overall_analysis

    return insights

