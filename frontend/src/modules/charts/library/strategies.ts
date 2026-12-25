/** A strategy's opening line, the same costs for all. */
const S = (name: string, more = "") => `//@version=6\nstrategy("${name}", overlay = true, default_qty_type = strategy.percent_of_equity, default_qty_value = 100, initial_capital = 100000, commission_value = 0.02, slippage = 1${more})`;
export default String.raw`
=== Moving Average Cross Strategy | Strategies
${S("Moving Average Cross Strategy")}
fast = input.int(20, "Fast", minval = 1)
slow = input.int(50, "Slow", minval = 1)
kind = input.string("SMA", "Kind", options = ["SMA", "EMA"])
shorts = input.bool(false, "Short too")
f = kind == "SMA" ? ta.sma(close, fast) : ta.ema(close, fast)
s = kind == "SMA" ? ta.sma(close, slow) : ta.ema(close, slow)
plot(f, "Fast", #2962ff)
plot(s, "Slow", #ff6d00)
if ta.crossover(f, s)
    strategy.entry("Long", strategy.long)
if ta.crossunder(f, s)
    if shorts
        strategy.entry("Short", strategy.short)
    else
        strategy.close("Long")
=== MACD Strategy | Strategies
${S("MACD Strategy")}
a = input.int(12, "Fast")
b = input.int(26, "Slow")
c = input.int(9, "Signal")
shorts = input.bool(false, "Short too")
[m, s, h] = ta.macd(close, a, b, c)
if ta.crossover(h, 0)
    strategy.entry("Long", strategy.long)
if ta.crossunder(h, 0)
    if shorts
        strategy.entry("Short", strategy.short)
    else
        strategy.close("Long")
=== RSI Strategy | Strategies
${S("RSI Strategy")}
length = input.int(14, "Length")
lo = input.int(30, "Oversold")
hi = input.int(70, "Overbought")
shorts = input.bool(false, "Short too")
r = ta.rsi(close, length)
if ta.crossover(r, lo)
    strategy.entry("Long", strategy.long)
if ta.crossunder(r, hi)
    if shorts
        strategy.entry("Short", strategy.short)
    else
        strategy.close("Long")
=== Bollinger Bands Strategy | Strategies
${S("Bollinger Bands Strategy")}
length = input.int(20, "Length", minval = 1)
mult = input.float(2, "Deviations", step = 0.5)
shorts = input.bool(false, "Short too")
[m, u, l] = ta.bb(close, length, mult)
plot(u, "Upper", #2962ff)
plot(m, "Middle", color.new(#ff6d00, 30))
plot(l, "Lower", #2962ff)
if ta.crossover(close, l)
    strategy.entry("Long", strategy.long, stop = l, oca_name = "bb", oca_type = strategy.oca.cancel)
else
    strategy.cancel("Long")
if ta.crossunder(close, u)
    if shorts
        strategy.entry("Short", strategy.short, stop = u, oca_name = "bb", oca_type = strategy.oca.cancel)
    else
        strategy.close("Long")
else
    strategy.cancel("Short")
=== Supertrend Strategy | Strategies
${S("Supertrend Strategy")}
length = input.int(10, "ATR length")
factor = input.float(3, "Factor", step = 0.1)
shorts = input.bool(false, "Short too")
[line, way] = ta.supertrend(factor, length)
plot(way < 0 ? line : na, "Up", #089981, 2, plot.style_linebr)
plot(way > 0 ? line : na, "Down", #f23645, 2, plot.style_linebr)
if ta.change(way) < 0
    strategy.entry("Long", strategy.long)
if ta.change(way) > 0
    if shorts
        strategy.entry("Short", strategy.short)
    else
        strategy.close("Long")
=== Channel Breakout Strategy | Strategies
${S("Channel Breakout Strategy")}
length = input.int(20, "Entry length", minval = 1)
out = input.int(10, "Exit length", minval = 1)
shorts = input.bool(false, "Short too")
u = ta.highest(length)
l = ta.lowest(length)
plot(u, "Highest", #2962ff)
plot(l, "Lowest", #2962ff)
strategy.entry("Long", strategy.long, stop = u + syminfo.mintick)
if shorts
    strategy.entry("Short", strategy.short, stop = l - syminfo.mintick)
lo = ta.lowest(out)
hi = ta.highest(out)
if strategy.position_size > 0
    strategy.exit("Out", "Long", stop = lo)
if strategy.position_size < 0
    strategy.exit("Out short", "Short", stop = hi)
=== Price Channel Strategy | Strategies
${S("Price Channel Strategy")}
length = input.int(20, "Length", minval = 1)
hh = ta.highest(high, length)
ll = ta.lowest(low, length)
plot(hh, "Highest", #089981)
plot(ll, "Lowest", #f23645)
strategy.entry("Long", strategy.long, stop = hh)
strategy.entry("Short", strategy.short, stop = ll)
=== Keltner Channels Strategy | Strategies
${S("Keltner Channels Strategy")}
length = input.int(20, "Length", minval = 1)
mult = input.float(2, "Multiplier", step = 0.5)
[m, u, l] = ta.kc(close, length, mult)
plot(u, "Upper", #2962ff)
plot(m, "Middle", color.new(#2962ff, 50))
plot(l, "Lower", #2962ff)
if ta.crossover(close, u)
    strategy.entry("Long", strategy.long, stop = high + syminfo.mintick)
if ta.crossunder(close, m)
    strategy.cancel("Long")
    strategy.close("Long")
=== Parabolic SAR Strategy | Strategies
${S("Parabolic SAR Strategy")}
start = input.float(0.02, "Start", step = 0.01)
inc = input.float(0.02, "Step", step = 0.01)
most = input.float(0.2, "Most", step = 0.05)
p = ta.sar(start, inc, most)
plot(p, "SAR", p < close ? #089981 : #f23645, style = plot.style_circles)
if p < close
    strategy.entry("Long", strategy.long)
else
    strategy.entry("Short", strategy.short)
=== Momentum Strategy | Strategies
${S("Momentum Strategy")}
length = input.int(12, "Length", minval = 1)
m = close - close[length]
if m > 0 and m > m[1]
    strategy.entry("Long", strategy.long, stop = high + syminfo.mintick)
else
    strategy.cancel("Long")
if m < 0 and m < m[1]
    strategy.entry("Short", strategy.short, stop = low - syminfo.mintick)
else
    strategy.cancel("Short")
=== Stochastic Strategy | Strategies
${S("Stochastic Strategy")}
length = input.int(14, "Length", minval = 1)
smooth = input.int(3, "Smoothing", minval = 1)
hi = input.int(80, "Overbought")
lo = input.int(20, "Oversold")
k = ta.sma(ta.stoch(close, high, low, length), smooth)
d = ta.sma(k, smooth)
if ta.crossover(k, d) and k < lo
    strategy.entry("Long", strategy.long)
if ta.crossunder(k, d) and k > hi
    strategy.entry("Short", strategy.short)
=== Pivot Reversal Strategy | Strategies
${S("Pivot Reversal Strategy")}
left = input.int(4, "Bars to the left", minval = 1)
right = input.int(2, "Bars to the right", minval = 1)
h = fixnan(ta.pivothigh(left, right))
l = fixnan(ta.pivotlow(left, right))
if high < h
    strategy.entry("Long", strategy.long, stop = h + syminfo.mintick)
if low > l
    strategy.entry("Short", strategy.short, stop = l - syminfo.mintick)
=== Pivot Extension Strategy | Strategies
${S("Pivot Extension Strategy")}
left = input.int(4, "Bars to the left", minval = 1)
right = input.int(2, "Bars to the right", minval = 1)
h = ta.pivothigh(left, right)
l = ta.pivotlow(left, right)
if not na(l)
    strategy.entry("Long", strategy.long)
if not na(h)
    strategy.entry("Short", strategy.short)
=== Inside Bar Strategy | Strategies
${S("Inside Bar Strategy")}
if high < high[1] and low > low[1]
    if close > open
        strategy.entry("Long", strategy.long)
    if close < open
        strategy.entry("Short", strategy.short)
=== Outside Bar Strategy | Strategies
${S("Outside Bar Strategy")}
if high > high[1] and low < low[1]
    if close > open
        strategy.entry("Long", strategy.long)
    if close < open
        strategy.entry("Short", strategy.short)
=== Consecutive Bars Strategy | Strategies
${S("Consecutive Bars Strategy")}
up = input.int(3, "Rises in a row", minval = 1)
down = input.int(3, "Falls in a row", minval = 1)
var int u = 0
var int d = 0
u := close > close[1] ? u + 1 : 0
d := close < close[1] ? d + 1 : 0
if u >= up
    strategy.entry("Long", strategy.long)
if d >= down
    strategy.entry("Short", strategy.short)
=== Up Bar Down Bar Strategy | Strategies
${S("Up Bar Down Bar Strategy")}
if close > open and open > close[1]
    strategy.entry("Long", strategy.long)
if close < open and open < close[1]
    strategy.entry("Short", strategy.short)
=== Volatility Expansion Strategy | Strategies
${S("Volatility Expansion Strategy")}
length = input.int(5, "Length", minval = 1)
mult = input.float(0.75, "ATR multiplier", step = 0.05)
a = ta.sma(ta.tr, length) * mult
strategy.entry("Long", strategy.long, stop = close + a)
strategy.entry("Short", strategy.short, stop = close - a)
=== Gap Strategy | Strategies
${S("Gap Strategy", ", pyramiding = 3")}
target = input.int(100, "Target, in steps of price")
risk = input.int(300, "Stop, in steps of price")
most = input.int(3, "Entries in a day", minval = 1)
strategy.risk.max_intraday_filled_orders(most * 2)
if open > high[1]
    strategy.entry("Long", strategy.long)
if open < low[1]
    strategy.entry("Short", strategy.short)
strategy.exit("Out long", "Long", profit = target, loss = risk)
strategy.exit("Out short", "Short", profit = target, loss = risk)
=== ADX Breakout Strategy | Strategies
${S("ADX Breakout Strategy")}
length = input.int(8, "ADX length", minval = 1)
quiet = input.float(18, "Quiet below", step = 0.5)
box = input.int(20, "Box length", minval = 1)
target = input.float(4, "Target, times ATR", step = 0.5)
risk = input.float(2, "Stop, times ATR", step = 0.5)
[p, m, adx] = ta.dmi(length, length)
a = ta.atr(14)
u = ta.highest(high, box)
l = ta.lowest(low, box)
plot(u, "Box top", color.new(#2962ff, 30))
plot(l, "Box bottom", color.new(#2962ff, 30))
if adx < quiet and strategy.position_size == 0
    strategy.entry("Long", strategy.long, stop = u, oca_name = "box", oca_type = strategy.oca.cancel)
    strategy.entry("Short", strategy.short, stop = l, oca_name = "box", oca_type = strategy.oca.cancel)
var float r = na
if strategy.position_size != 0 and strategy.position_size[1] == 0
    r := a
strategy.exit("Out long", "Long", limit = strategy.position_avg_price + r * target, stop = strategy.position_avg_price - r * risk)
strategy.exit("Out short", "Short", limit = strategy.position_avg_price - r * target, stop = strategy.position_avg_price + r * risk)
=== Mean Reversion Strategy | Strategies
${S("Mean Reversion Strategy")}
length = input.int(2, "RSI length", minval = 1)
lo = input.float(10, "Buy below")
trend = input.int(200, "Trend average", minval = 1)
out = input.int(5, "Exit average", minval = 1)
r = ta.rsi(close, length)
t = ta.sma(close, trend)
e = ta.sma(close, out)
plot(t, "Trend", #ff6d00, 2)
plot(e, "Exit", color.new(#2962ff, 30))
if r < lo and close > t
    strategy.entry("Long", strategy.long)
if close > e
    strategy.close("Long")
=== Turtle Strategy | Strategies
${S("Turtle Strategy", ", pyramiding = 4")}
entry = input.int(20, "Entry length", minval = 1)
out = input.int(10, "Exit length", minval = 1)
risk = input.float(1, "Risk each unit, percent", step = 0.25)
n = ta.rma(ta.tr(true), 20)
u = ta.highest(entry)[1]
x = ta.lowest(out)[1]
size = math.max(1, math.floor(strategy.equity * risk / 100 / (2 * n)))
var float last = na
if strategy.position_size == 0 and close > u
    strategy.entry("Long", strategy.long, qty = size)
    last := close
else if strategy.position_size > 0 and close > last + 0.5 * n and strategy.opentrades < 4
    strategy.entry("Long", strategy.long, qty = size)
    last := close
if strategy.position_size > 0
    strategy.exit("Out", stop = math.max(x, last - 2 * n))
plot(u, "Entry", #2962ff)
plot(x, "Exit", #f23645)
=== Opening Range Strategy | Strategies
${S("Opening Range Strategy")}
minutes = input.int(30, "Minutes", minval = 1)
rr = input.float(2, "Target, times the risk", step = 0.5)
var float h = na
var float l = na
var int start = na
var bool done = false
if session.isfirstbar_regular
    h := high
    l := low
    start := time
    done := false
inside = not na(start) and time < start + minutes * 60000
if inside
    h := math.max(h, high)
    l := math.min(l, low)
else if timeframe.isintraday and not done and strategy.position_size == 0
    strategy.entry("Long", strategy.long, stop = h, oca_name = "or", oca_type = strategy.oca.cancel)
    strategy.entry("Short", strategy.short, stop = l, oca_name = "or", oca_type = strategy.oca.cancel)
if strategy.position_size != 0
    done := true
strategy.exit("Out long", "Long", stop = l, limit = h + (h - l) * rr)
strategy.exit("Out short", "Short", stop = h, limit = l - (h - l) * rr)
if session.islastbar
    strategy.close_all("End of day", immediately = true)
    strategy.cancel_all()
=== Buy and Hold | Strategies
${S("Buy and Hold")}
from = input.time(timestamp("2010-01-01"), "From")
if time >= from and strategy.position_size == 0
    strategy.entry("Long", strategy.long)
`;
