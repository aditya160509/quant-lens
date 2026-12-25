"""Why each kind of factor is said to work, the case against, and what would show that it is gone. By theme, with a line of its own where a factor needs one."""

THEMES: dict[str, tuple[str, str, str]] = {
    "Momentum": ("News is taken in slowly, and people follow what has risen. Holders of winners are paid for the risk of a sudden turn.", "It loses years of gains in weeks when markets rebound, as in 1932 and 2009, and trades so much that costs take a large part.", "Winners and losers earning the same over ten years that include a rebound, after costs."),
    "Reversal": ("Prices overshoot when many must trade at once. Whoever takes the other side is paid for waiting.", "Most of it lies within a few days and in small names, where the cost of trading is higher than the gain.", "Nothing left after the cost of a trade, even in names that trade most."),
    "Low risk": ("Many cannot or will not borrow, so they buy risky shares to reach for return and pay too much for them.", "Much of it is a tilt to calm sectors and to falling interest rates, and it lags for years in strong markets.", "Risky shares earning as much more as their beta says over a full cycle, with sectors held equal."),
    "Market risk": ("Shares that fall most when everything falls hurt when money matters most, so they should pay more.", "How a share fell in the past says little about how it will fall next time.", "No link between past and later falls."),
    "Liquidity": ("Shares that are hard to sell must pay their holders for that.", "The pay is often no more than what it costs to trade them, and it has shrunk as trading became cheap.", "A premium smaller than the spread for five years."),
    "Seasonality": ("Money moves on a calendar: taxes, pensions, reports. The same names feel it at the same time each year.", "With twelve months and many names some pattern always appears, and it trades nearly everything every month.", "The coming month earning no more than any other for the names that did well in it before."),
    "Size": ("Small companies are riskier, harder to trade and followed by fewer people.", "Little is left since it was published in 1981, and most of that is in the smallest names and in January.", "It is widely held to be gone alone. It would be back if small, profitable companies beat large ones for ten years."),
    "Value": ("Cheap companies are in trouble and must pay for that risk, or people expect too much of the exciting ones.", "Book value misses what companies now own: brands, software, research. It lost for most of 2007 to 2020.", "Cheap companies earning less while the gap in price stays as it is, not because it widens."),
    "Profitability": ("People overlook steady profit, and profitable companies stay so for longer than prices say.", "It is dear when many hold it, and part of it is the reverse of value.", "Profitable companies no longer staying more profitable, or their price saying so in full."),
    "Quality": ("Profit that is cash, and accounts that are plain, are overlooked by people who look at one number.", "Each has its own definition, and the best ones were found by looking back.", "Weak accounts no longer followed by weak profit."),
    "Accruals": ("Profit not yet paid in cash tends to come back out of later profit, and people do not see it.", "It has been weak since it became well known around 2000.", "Companies with and without accruals earning the same for ten years."),
    "Investment": ("Companies that expand fast do so when money is cheap for them, or their managers build too much.", "It is close to value, and expanding was the right thing to do for the winners of the 2010s.", "Fast growers earning as much as slow ones with the price against book held equal."),
    "Debt": ("Debt makes shares riskier, so they should pay more.", "Once value is taken out little is left, and in crises it is the worst place to be.", "No difference once companies as cheap are compared."),
    "Leverage": ("Debt makes shares riskier, so they should pay more; others find the reverse, that little debt goes with quality.", "The two findings point opposite ways, so the measure of debt decides the answer.", "No difference once companies as cheap are compared."),
    "Debt issuance": ("Companies borrow and sell shares when their price is high.", "It overlaps with investment and buybacks.", "Issuers earning as much as others once growth is held equal."),
    "Profit growth": ("People are slow to believe that profit has changed direction.", "It fades within months and needs quick trading on fresh reports.", "The drift after reports being over within a day."),
    "Market": ("Shares can lose half their value, and holding them has to pay for that.", "The pay came unevenly: whole decades gave none.", "Shares earning less than bills over thirty years."),
}
OWN: dict[str, str] = {
    "mom_left": "Taking the market's part out halves its swings and softens the sudden turns.", "near_high": "People treat the highest price of the year as a ceiling and sell too early below it.", "mom_mid": "It suggests that what a share did seven to twelve months ago matters more than what it did last.", "no_lottery": "People pay too much for a small chance of a very large gain.", "overnight": "Those who trade at the open and at the close are different people, and each keeps doing the same.", "fewer_shares": "Managers buy when they think their shares are cheap, and sell new ones when they are dear.",
    "low_beta": "The well-known version borrows to bring calm shares up to the market's risk. This one does not.", "rev_1m": "The month before is left out of momentum because of it.",
}


def story(key: str, theme: str) -> dict[str, str] | None:
    got = THEMES.get(theme)
    return {"why": got[0], "against": got[1], "gone": got[2], "own": OWN.get(key, "")} if got else None
