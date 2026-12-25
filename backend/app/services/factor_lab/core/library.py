"""The factors this app builds itself: what each one is, the paper it comes from, and how its score is made. A high score is always the side the paper buys."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np

from .scores import BETA, COSKEW, DOWN, OWN, SD, SKEW, TOP5, Scores

if TYPE_CHECKING:
    from .statements import Statements


@dataclass(frozen=True)
class Factor:
    key: str
    name: str
    theme: str
    says: str  # in plain words
    formula: str
    paper: str
    year: int  # published
    sample: tuple[int, int]  # the years the paper looked at
    make: Callable[[Scores, Statements], np.ndarray]
    needs: str = "prices"  # prices, sectors, statements
    twin: tuple[str, str] = ("", "")  # the published series it should move with: file and column


ALL: dict[str, Factor] = {}


def add(*given) -> None:
    f = Factor(*given)
    ALL[f.key] = f


MOM, REV, RISK, LIQ, SEASON, SIZE, VALUE, PROFIT, QUALITY, INVEST, DEBT, MARKET_RISK = "Momentum", "Reversal", "Low risk", "Liquidity", "Seasonality", "Size", "Value", "Profitability", "Quality", "Investment", "Debt", "Market risk"

add("mom_12", "Momentum, 12 months", MOM, "Buys what rose most over the past year, leaving out the last month.", "price 21 days ago / price 252 days ago - 1", "Jegadeesh and Titman", 1993, (1964, 1989), lambda s, f: s.past(252, 21), "prices", ("french", "Mom"))
add("mom_6", "Momentum, 6 months", MOM, "Buys what rose most over the past half year, leaving out the last month.", "price 21 days ago / price 126 days ago - 1", "Jegadeesh and Titman", 1993, (1964, 1989), lambda s, f: s.past(126, 21), "prices", ("jkp_usa", "ret_6_1"))
add("mom_mid", "Momentum, months 12 to 7", MOM, "Buys what rose most in the first half of the past year.", "price 126 days ago / price 252 days ago - 1", "Novy-Marx", 2012, (1927, 2010), lambda s, f: s.past(252, 126), "prices", ("jkp_usa", "ret_12_7"))
add("mom_left", "Residual momentum", MOM, "Buys what rose most for reasons of its own, with the market's part taken out.", "average of (return - beta x market) from 252 to 21 days ago, over its swing", "Blitz, Huij and Martens", 2011, (1930, 2009), lambda s, f: s.left_over(), "prices", ("jkp_usa", "resff3_12_1"))
add("mom_sector", "Sector momentum", MOM, "Buys the sectors that rose most over the past half year.", "average 126-day return of the name's sector", "Moskowitz and Grinblatt", 1999, (1963, 1995), lambda s, f: s.sector_past(), "sectors")
add("near_high", "52-week high", MOM, "Buys what trades close to its highest price of the year.", "price / highest price of 252 days", "George and Hwang", 2004, (1963, 2001), lambda s, f: s.peak(), "prices", ("jkp_usa", "prc_highprc_252d"))
add("rev_1m", "Reversal, 1 month", REV, "Buys what fell most over the past month.", "-(price / price 21 days ago - 1)", "Jegadeesh", 1990, (1934, 1987), lambda s, f: -s.past(21), "prices", ("jkp_usa", "ret_1_0"))
add("rev_long", "Reversal, 5 years", REV, "Buys what fell most from five years ago to one year ago.", "-(price 252 days ago / price 1,260 days ago - 1)", "De Bondt and Thaler", 1985, (1929, 1982), lambda s, f: -s.past(1260, 252), "prices", ("french", "LT_Rev"))
add("low_beta", "Low beta", RISK, "Buys what moves least with the market.", "-beta to the market over 252 days", "Frazzini and Pedersen", 2014, (1929, 2012), lambda s, f: -s.window(252, BETA), "prices", ("jkp_usa", "beta_60m"))
add("low_vol", "Low volatility", RISK, "Buys what swings least.", "-standard deviation of daily returns over 252 days", "Ang, Hodrick, Xing and Zhang", 2006, (1963, 2000), lambda s, f: -s.window(252, SD), "prices", ("jkp_usa", "ivol_capm_252d"))
add("low_own", "Low idiosyncratic volatility", RISK, "Buys what swings least once the market's part is taken out.", "-standard deviation of what the market does not explain over 21 days", "Ang, Hodrick, Xing and Zhang", 2006, (1963, 2000), lambda s, f: -s.window(21, OWN), "prices", ("jkp_usa", "ivol_capm_21d"))
add("no_lottery", "Low maximum return", RISK, "Avoids names with a few very large up days.", "-average of the five best days of the last 21", "Bali, Cakici and Whitelaw", 2011, (1962, 2005), lambda s, f: -s.window(21, TOP5), "prices", ("jkp_usa", "rmax5_21d"))
add("low_skew", "Low skewness", RISK, "Avoids names whose days lean to rare large gains.", "-skewness of daily returns over 21 days", "Bali, Engle and Murray", 2015, (1963, 2012), lambda s, f: -s.window(21, SKEW), "prices", ("jkp_usa", "rskew_21d"))
add("low_coskew", "Low coskewness", RISK, "Buys names that do badly when the market moves a lot, which should pay for that.", "-coskewness with the market over 252 days", "Harvey and Siddique", 2000, (1964, 1993), lambda s, f: -s.window(252, COSKEW), "prices", ("jkp_usa", "coskew_21d"))
add("down_beta", "High downside beta", MARKET_RISK, "Buys names that fall most when the market falls, which should pay for that.", "beta on days the market is below its average, over 252 days", "Ang, Chen and Xing", 2006, (1963, 2001), lambda s, f: s.window(252, DOWN), "prices", ("jkp_usa", "betadown_252d"))
add("little_traded", "Low dollar volume", LIQ, "Buys names with few dollars traded.", "-log of average dollars traded a day over 126 days", "Brennan, Chordia and Subrahmanyam", 1998, (1966, 1995), lambda s, f: -s.dollars(), "prices", ("jkp_usa", "dolvol_126d"))
add("illiquid", "Illiquidity", LIQ, "Buys names whose price moves far for each dollar traded.", "log of average (size of the day's return / dollars traded) over 252 days", "Amihud", 2002, (1964, 1997), lambda s, f: s.illiquid(), "prices", ("jkp_usa", "ami_126d"))
add("wide_spread", "Wide bid-ask spread", LIQ, "Buys names that cost most to trade.", "spread implied by daily highs and lows, 21-day average", "Amihud and Mendelson", 1986, (1961, 1980), lambda s, f: s.spread(), "prices", ("jkp_usa", "bidaskhl_21d"))
add("even_trading", "Steady volume", LIQ, "Buys names whose trading varies little.", "-standard deviation of dollars traded / its average over 252 days", "Chordia, Subrahmanyam and Anshuman", 2001, (1966, 1995), lambda s, f: -s.uneven(), "prices", ("jkp_usa", "dolvol_var_126d"))
add("same_month", "Seasonality, same month", SEASON, "Buys names that did well in the coming month in earlier years.", "average return of that month 2 to 5 years ago", "Heston and Sadka", 2008, (1965, 2002), lambda s, f: s.same_month(), "prices", ("jkp_usa", "seas_2_5an"))
add("overnight", "Overnight return", SEASON, "Buys names that rose most while the market was shut.", "average of open / close of the day before - 1, over 21 days", "Lou, Polk and Skouras", 2019, (1993, 2013), lambda s, f: s.overnight(), "prices")

add("small", "Small size", SIZE, "Buys small companies.", "-log of market value", "Banz", 1981, (1926, 1975), lambda s, f: -np.log(f.value), "statements", ("french", "SMB"))
add("book", "Book to price", VALUE, "Buys companies cheap against what they own.", "shareholders' equity / market value", "Fama and French", 1992, (1963, 1990), lambda s, f: f.positive("equity") / f.value, "statements", ("french", "HML"))
add("earnings", "Earnings to price", VALUE, "Buys companies cheap against what they earn.", "net income of a year / market value", "Basu", 1977, (1957, 1971), lambda s, f: f("net_income") / f.value, "statements", ("jkp_usa", "ni_me"))
add("sales", "Sales to price", VALUE, "Buys companies cheap against what they sell.", "sales of a year / market value", "Barbee, Mukherji and Raines", 1996, (1979, 1991), lambda s, f: f("revenue") / f.value, "statements", ("jkp_usa", "sale_me"))
add("cash_flow", "Cash flow to price", VALUE, "Buys companies cheap against the cash they make.", "operating cash flow of a year / market value", "Desai, Rajgopal and Venkatachalam", 2004, (1973, 1997), lambda s, f: f("op_cash") / f.value, "statements", ("jkp_usa", "ocf_me"))
add("cheap", "Value, four measures", VALUE, "The average rank of the four value measures.", "average rank of book, earnings, sales and cash flow to price", "Asness, Frazzini, Israel and Moskowitz", 2015, (1926, 2014), lambda s, f: f.together("book", "earnings", "sales", "cash_flow"), "statements", ("french", "HML"))
add("gross_profit", "Gross profit to assets", PROFIT, "Buys companies that make much from what they own.", "(sales - cost of sales) of a year / total assets", "Novy-Marx", 2013, (1963, 2010), lambda s, f: f("gross_profit") / f("assets"), "statements", ("jkp_usa", "gp_at"))
add("op_profit", "Operating profit to book", PROFIT, "Buys companies that earn much on their shareholders' money.", "operating income of a year / shareholders' equity", "Fama and French", 2006, (1977, 2003), lambda s, f: f("op_income") / f.positive("equity"), "statements", ("french", "RMW"))
add("roe", "Return on equity", PROFIT, "Buys companies with high profit on their shareholders' money.", "net income of a year / shareholders' equity", "Haugen and Baker", 1996, (1979, 1993), lambda s, f: f("net_income") / f.positive("equity"), "statements", ("jkp_usa", "ni_be"))
add("low_accruals", "Low accruals", QUALITY, "Buys companies whose profit is cash and not promises.", "-(net income - operating cash flow) / total assets", "Sloan", 1996, (1962, 1991), lambda s, f: -(f("net_income") - f("op_cash")) / f("assets"), "statements", ("jkp_usa", "oaccruals_at"))
add("slow_assets", "Low asset growth", INVEST, "Buys companies that expand little.", "-(total assets / total assets a year before - 1)", "Cooper, Gulen and Schill", 2008, (1968, 2003), lambda s, f: -f.growth("assets"), "statements", ("french", "CMA"))
add("fewer_shares", "Share buybacks", INVEST, "Buys companies that buy back their shares and avoids those that sell new ones.", "-(shares / shares a year before - 1)", "Pontiff and Woodgate", 2008, (1970, 2003), lambda s, f: -f.growth("shares"), "statements", ("jkp_usa", "chcsho_12m"))
add("slow_sales", "Low sales growth", INVEST, "Buys companies whose sales grew least, which the market tends to give up on.", "-(sales / sales a year before - 1)", "Lakonishok, Shleifer and Vishny", 1994, (1968, 1990), lambda s, f: -f.growth("revenue"), "statements", ("jkp_usa", "sale_gr1"))
add("debt", "High leverage", DEBT, "Buys companies with much debt against their market value.", "debt / market value", "Bhandari", 1988, (1952, 1981), lambda s, f: f("debt") / f.value, "statements", ("jkp_usa", "debt_me"))
