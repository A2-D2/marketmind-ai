from dataclasses import dataclass


@dataclass(frozen=True)
class Lesson:
    key: str
    unit: str
    title: str
    text: str
    exercise: str
    check: str
    reference: str
    url: str


COURSE = [
    Lesson(
        "ownership",
        "Business",
        "What do you own?",
        "A share represents part ownership of a business. Start with the customer. A grocery chain can grow sales by opening stores while each existing store sells less. The headline hides a question about demand. Separate the observation from your explanation before looking at the share price.",
        "Choose a company in Research. Name its paying customer, what brings them back and one observation that would weaken your explanation.",
        "For the grocer, compare sales at stores open in both periods. Check whether price rises masked a fall in units sold.",
        "Investor.gov · Stocks",
        "https://www.investor.gov/introduction-investing/investing-basics/investment-products/stocks",
    ),
    Lesson(
        "cash",
        "Business",
        "Follow the cash",
        "A supplier can book revenue when it delivers goods on credit. Until the customer pays, the sale increases receivables. Profit can rise while operating cash flow falls. A growing balance might reflect brisk sales or slower collections. Compare several periods before choosing a story.",
        "Find operating cash flow and net income in an annual report. Record the period and explain one difference using a working capital line.",
        "An increase in receivables absorbs cash relative to earnings. Check payment terms and subsequent collections before blaming weak demand.",
        "Zerodha Varsity · Cash flow",
        "https://zerodha.com/varsity/chapter/cash-flow-statement/",
    ),
    Lesson(
        "value",
        "Valuation",
        "Put a price on an assumption",
        "A discounted cash flow valuation translates future cash into a value today. A higher discount rate reduces today's value for the same positive future payments. Growth also has a cost. A chain opening stores needs leases, inventory and equipment before customers arrive.",
        "Sketch a base case and a slower expansion case for the grocer. Which cash outlays shrink first? Which future receipts disappear?",
        "Hold the discount rate steady as you change expansion. Faster growth only helps if the extra receipts justify the investment.",
        "NYU · Aswath Damodaran, Valuation",
        "https://pages.stern.nyu.edu/~adamodar/New_Home_Page/webcastvalonline.htm",
    ),
    Lesson(
        "peers",
        "Valuation",
        "Question a cheap multiple",
        "Price divided by earnings per share gives the P/E multiple. A one-off gain can inflate earnings and make shares look unusually cheap. A meaningful comparison also needs similar growth prospects, risk and accounting periods.",
        "Choose two peers. Write down one reason the lower multiple might be justified and a filing disclosure that could settle it.",
        "Check for disposal gains and compare recurring earnings. Flag negative earnings before trying to rank the companies by P/E.",
        "NYU · Relative valuation",
        "https://pages.stern.nyu.edu/~adamodar/New_Home_Page/webcastvalonline.htm",
    ),
    Lesson(
        "levels",
        "Trade planning",
        "Test a price level",
        "Support describes an area where buying previously interrupted a decline. Selecting a perfect level after seeing a rebound tells you little about what you could have known earlier. Define the observation that would invalidate the level in advance.",
        "Pause a daily replay. Record a support zone and a failure rule, then reveal five candles. What changed?",
        "Distinguish a temporary move below the zone from a close below it. Use the rule you wrote before stepping.",
        "StockCharts ChartSchool · Support and resistance",
        "https://chartschool.stockcharts.com/table-of-contents/chart-analysis/support-and-resistance",
    ),
    Lesson(
        "risk",
        "Trade planning",
        "Plan for a gap",
        "A stop order can become a market order when triggered. A stock can open below the stop after bad news and execute at a worse price. The distance from entry to stop describes planned risk. The actual loss can be larger.",
        "Read a trader opinion in Updates. Write an independent reason to reject it and describe what happens if the next session opens below the stop.",
        "Separate the business thesis from the exit rule. A daily candle touching both stop and target cannot establish which came first.",
        "Fidelity Learn · Exit strategies",
        "https://www.fidelity.com/learning-center/trading-investing/trading/exit-strategies",
    ),
]
