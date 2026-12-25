export default String.raw`
=== Directional Movement | Trend
//@version=6
indicator("Directional Movement", "DMI", format = format.price, precision = 2)
length = input.int(14, "DI length", minval = 1)
smooth = input.int(14, "ADX smoothing", minval = 1, maxval = 50)
[p, m, adx] = ta.dmi(length, smooth)
plot(adx, "ADX", #f50057, 2)
plot(p, "+DI", #2962ff)
plot(m, "-DI", #ff6d00)
hline(25, "Trend", color.new(#787b86, 40))
=== Aroon Oscillator | Trend
//@version=6
indicator("Aroon Oscillator")
length = input.int(14, "Length", minval = 1)
o = 100 * (ta.highestbars(high, length + 1) - ta.lowestbars(low, length + 1)) / length
p = plot(o, "Aroon", o > 0 ? #089981 : #f23645, 2)
z = plot(0, "Zero", color.new(#787b86, 50))
fill(p, z, o > 0 ? color.new(#089981, 80) : color.new(#f23645, 80))
hline(90, "High", color.new(#787b86, 60))
hline(-90, "Low", color.new(#787b86, 60))
=== Stochastic Momentum Index | Oscillators
//@version=6
indicator("Stochastic Momentum Index", "SMI")
k = input.int(10, "Length", minval = 1)
d = input.int(3, "Smoothing", minval = 1)
e = input.int(3, "Signal", minval = 1)
hh = ta.highest(k)
ll = ta.lowest(k)
twice(x) => ta.ema(ta.ema(x, d), d)
range = twice(hh - ll)
smi = range == 0 ? 0 : 200 * twice(close - (hh + ll) / 2) / range
hline(40, "Overbought", #787b86)
hline(-40, "Oversold", #787b86)
plot(smi, "SMI", #2962ff)
plot(ta.ema(smi, e), "Signal", #ff6d00)
=== Price Momentum Oscillator | Oscillators
//@version=6
indicator("Price Momentum Oscillator", "PMO")
a = input.int(35, "First smoothing", minval = 2)
b = input.int(20, "Second smoothing", minval = 2)
s = input.int(10, "Signal", minval = 1)
src = input.source(close, "Source")
own(x, n) =>
    var float y = na
    y := na(y) ? x : y + (x - y) * 2 / n
    y
pmo = own(10 * own(nz(ta.roc(src, 1)), a), b)
sig = ta.ema(pmo, s)
plot(pmo, "PMO", #2962ff, 2)
plot(sig, "Signal", #ff6d00)
hline(0, "Zero", #787b86)
=== Pring Special K | Oscillators
//@version=6
indicator("Pring Special K", "Special K")
s1 = input.int(100, "First signal", minval = 1)
s2 = input.int(100, "Second signal", minval = 1)
part(n, m, w) => ta.sma(ta.roc(close, n), m) * w
k = part(10, 10, 1) + part(15, 10, 2) + part(20, 10, 3) + part(30, 15, 4) + part(40, 50, 1) + part(65, 65, 2) + part(75, 75, 3) + part(100, 100, 4) + part(195, 130, 1) + part(265, 130, 2) + part(390, 130, 3) + part(530, 195, 4)
sig = ta.sma(k, s1)
plot(k, "Special K", #2962ff, 2)
plot(ta.sma(sig, s2), "Signal", #ff6d00)
hline(0, "Zero", #787b86)
=== Woodies CCI | Oscillators
//@version=6
indicator("Woodies CCI")
turbo = input.int(6, "Turbo length", minval = 3, maxval = 14)
length = input.int(14, "Length", minval = 7, maxval = 20)
t = ta.cci(close, turbo)
c = ta.cci(close, length)
above = ta.barssince(c < 0)
below = ta.barssince(c > 0)
tone = nz(above) >= 5 ? #089981 : nz(below) >= 5 ? #f23645 : #787b86
plot(c, "Histogram", color.new(tone, 30), 3, plot.style_histogram)
plot(t, "Turbo", #009688)
plot(c, "CCI", #f44336)
hline(0, "Zero", #787b86)
hline(100, "Hundred", #787b86)
hline(-100, "Minus hundred", #787b86)
=== RCI Ribbon | Oscillators
//@version=6
indicator("RCI Ribbon")
a = input.int(10, "Short", minval = 2)
b = input.int(30, "Middle", minval = 2)
c = input.int(50, "Long", minval = 2)
src = input.source(close, "Source")
rci(n) =>
    float d = 0
    if bar_index >= n
        for i = 0 to n - 1
            float rank = 1
            for j = 0 to n - 1
                if src[j] > src[i]
                    rank += 1
                else if src[j] == src[i] and j != i
                    rank += 0.5
            d += math.pow(i + 1 - rank, 2)
    bar_index >= n ? 100 * (1 - 6 * d / (n * (n * n - 1))) : na
plot(rci(a), "Short", #f23645)
plot(rci(b), "Middle", #2962ff)
plot(rci(c), "Long", #089981)
hline(80, "High", #787b86)
hline(0, "Zero", color.new(#787b86, 50))
hline(-80, "Low", #787b86)
=== BBTrend | Trend
//@version=6
indicator("BBTrend")
a = input.int(20, "Short length", minval = 1)
b = input.int(50, "Long length", minval = 1)
mult = input.float(2, "Deviations", minval = 0.1, step = 0.5)
[m1, u1, l1] = ta.bb(close, a, mult)
[m2, u2, l2] = ta.bb(close, b, mult)
v = (math.abs(l1 - l2) - math.abs(u1 - u2)) / m1 * 100
tone = v > 0 ? v > v[1] ? #089981 : color.new(#089981, 50) : v < v[1] ? #f23645 : color.new(#f23645, 50)
plot(v, "BBTrend", tone, style = plot.style_columns)
=== Wave Trend | Oscillators
//@version=6
indicator("Wave Trend")
n1 = input.int(10, "Channel length", minval = 1)
n2 = input.int(21, "Average length", minval = 1)
hi = input.int(53, "Overbought")
lo = input.int(-53, "Oversold")
e = ta.ema(hlc3, n1)
d = ta.ema(math.abs(hlc3 - e), n1)
w1 = ta.ema((hlc3 - e) / (0.015 * d), n2)
w2 = ta.sma(w1, 4)
plot(w1 - w2, "Difference", color.new(#2962ff, 60), style = plot.style_area)
plot(w1, "Wave", #089981, 2)
plot(w2, "Signal", #f23645)
hline(hi, "Overbought", #787b86)
hline(lo, "Oversold", #787b86)
hline(0, "Zero", color.new(#787b86, 50))
up = ta.crossover(w1, w2)
down = ta.crossunder(w1, w2)
plotshape(up and w1 < lo ? w1 : na, "Up", shape.circle, location.absolute, #089981, size = size.tiny)
plotshape(down and w1 > hi ? w1 : na, "Down", shape.circle, location.absolute, #f23645, size = size.tiny)
alertcondition(up and w1 < lo, "Up from oversold", "Wave trend of {{ticker}} turned up")
alertcondition(down and w1 > hi, "Down from overbought", "Wave trend of {{ticker}} turned down")
=== QQE | Oscillators
//@version=6
indicator("QQE")
length = input.int(14, "RSI length", minval = 1)
smooth = input.int(5, "Smoothing", minval = 1)
factor = input.float(4.236, "Factor", minval = 0.1)
r = ta.ema(ta.rsi(close, length), smooth)
n = length * 2 - 1
d = ta.ema(ta.ema(math.abs(r - r[1]), n), n) * factor
var float up = 0.0
var float down = 0.0
var int way = 1
nu = r - d
nd = r + d
up := r[1] > up[1] and r > up[1] ? math.max(nz(up[1]), nu) : nu
down := r[1] < down[1] and r < down[1] ? math.min(nz(down[1], nd), nd) : nd
above = ta.cross(r, down[1])
below = ta.cross(up[1], r)
way := above ? 1 : below ? -1 : nz(way[1], 1)
line = way == 1 ? up : down
p = plot(r, "RSI", way == 1 ? #089981 : #f23645, 2)
q = plot(line, "Trailing", #787b86)
fill(p, q, way == 1 ? color.new(#089981, 80) : color.new(#f23645, 80))
hline(50, "Middle", color.new(#787b86, 50))
=== Laguerre RSI | Oscillators
//@version=6
indicator("Laguerre RSI")
g = input.float(0.7, "Gamma", minval = 0, maxval = 0.99, step = 0.05)
src = input.source(close, "Source")
var float l0 = 0.0
var float l1 = 0.0
var float l2 = 0.0
var float l3 = 0.0
l0 := (1 - g) * src + g * nz(l0[1], src)
l1 := -g * l0 + nz(l0[1], src) + g * nz(l1[1], src)
l2 := -g * l1 + nz(l1[1], src) + g * nz(l2[1], src)
l3 := -g * l2 + nz(l2[1], src) + g * nz(l3[1], src)
cu = math.max(l0 - l1, 0) + math.max(l1 - l2, 0) + math.max(l2 - l3, 0)
cd = math.max(l1 - l0, 0) + math.max(l2 - l1, 0) + math.max(l3 - l2, 0)
plot(cu + cd == 0 ? 0 : 100 * cu / (cu + cd), "Laguerre RSI", #7e57c2, 2)
hline(80, "High", #787b86)
hline(20, "Low", #787b86)
=== RSI with Divergence | Oscillators
//@version=6
indicator("RSI with Divergence", "RSI Div", max_lines_count = 200, max_labels_count = 200)
length = input.int(14, "RSI length", minval = 1)
src = input.source(close, "Source")
left = input.int(5, "Bars to the left", minval = 1)
right = input.int(5, "Bars to the right", minval = 1)
far = input.int(60, "Most bars between", minval = 5)
near = input.int(5, "Fewest bars between", minval = 1)
hidden = input.bool(false, "Hidden divergence")
r = ta.rsi(src, length)
plot(r, "RSI", #7e57c2, 2)
top = hline(70, "Overbought", #787b86)
hline(50, "Middle", color.new(#787b86, 50))
bottom = hline(30, "Oversold", #787b86)
fill(top, bottom, color.new(#7e57c2, 92))
isLow = not na(ta.pivotlow(r, left, right))
isHigh = not na(ta.pivothigh(r, left, right))
gapL = ta.barssince(isLow[1])
gapH = ta.barssince(isHigh[1])
lr = ta.valuewhen(isLow, r[right], 1)
lp = ta.valuewhen(isLow, low[right], 1)
hr = ta.valuewhen(isHigh, r[right], 1)
hp = ta.valuewhen(isHigh, high[right], 1)
okL = gapL >= near and gapL <= far
okH = gapH >= near and gapH <= far
bull = isLow and okL and r[right] > lr and low[right] < lp
bear = isHigh and okH and r[right] < hr and high[right] > hp
hbull = hidden and isLow and okL and r[right] < lr and low[right] > lp
hbear = hidden and isHigh and okH and r[right] > hr and high[right] < hp
if bull or hbull
    line.new(bar_index - right - gapL - 1, lr, bar_index - right, r[right], color = #089981, width = 2)
    label.new(bar_index - right, r[right], bull ? "Bull" : "Hidden bull", style = label.style_label_up, color = #089981, textcolor = color.white, size = size.tiny)
if bear or hbear
    line.new(bar_index - right - gapH - 1, hr, bar_index - right, r[right], color = #f23645, width = 2)
    label.new(bar_index - right, r[right], bear ? "Bear" : "Hidden bear", style = label.style_label_down, color = #f23645, textcolor = color.white, size = size.tiny)
alertcondition(bull, "Bullish divergence", "RSI of {{ticker}} made a higher low while price made a lower one")
alertcondition(bear, "Bearish divergence", "RSI of {{ticker}} made a lower high while price made a higher one")
=== Knoxville Divergence | Oscillators
//@version=6
indicator("Knoxville Divergence", overlay = true, max_lines_count = 200)
back = input.int(30, "Bars back", minval = 5, maxval = 200)
length = input.int(21, "RSI length", minval = 1)
mom = input.int(20, "Momentum length", minval = 1)
m = close - close[mom]
r = ta.rsi(close, length)
hiR = ta.highest(r, back)
loR = ta.lowest(r, back)
atTop = high >= ta.highest(high, back)
atLow = low <= ta.lowest(low, back)
bear = 0
bull = 0
for i = 4 to back
    if bear == 0 and close > close[i] and m < m[i] and hiR >= 70 and atTop
        bear := i
    if bull == 0 and close < close[i] and m > m[i] and loR <= 30 and atLow
        bull := i
if bear > 0
    line.new(bar_index - bear, high[bear], bar_index, high, color = #f23645, width = 2)
if bull > 0
    line.new(bar_index - bull, low[bull], bar_index, low, color = #2962ff, width = 2)
=== Williams VIX Fix | Volatility
//@version=6
indicator("Williams VIX Fix")
pd = input.int(22, "Lookback", minval = 1)
bbl = input.int(20, "Band length", minval = 1)
mult = input.float(2, "Deviations", minval = 1, maxval = 5)
lb = input.int(50, "Percentile lookback", minval = 1)
ph = input.float(0.85, "Highest percentile", step = 0.05)
w = (ta.highest(close, pd) - low) / ta.highest(close, pd) * 100
upper = ta.sma(w, bbl) + mult * ta.stdev(w, bbl)
range = ta.highest(w, lb) * ph
plot(w, "Fear", w >= upper or w >= range ? #089981 : #787b86, 4, plot.style_histogram)
plot(upper, "Upper band", color.new(#2962ff, 30))
plot(range, "Percentile", color.new(#ff9800, 30))
=== Average Day Range | Volatility
//@version=6
indicator("Average Day Range", "ADR")
length = input.int(14, "Length", minval = 1)
share = input.bool(false, "In percent")
d = request.security(syminfo.tickerid, timeframe.isintraday ? "D" : timeframe.period, share ? ta.sma(100 * (high / low - 1), length) : ta.sma(high - low, length))
plot(d, "ADR", #2962ff, 2)
=== Historical Volatility Rank | Volatility
//@version=6
indicator("Historical Volatility Rank", "HV Rank")
length = input.int(20, "Length", minval = 2)
year = input.int(252, "Year", minval = 20)
hv = 100 * ta.stdev(math.log(close / close[1]), length) * math.sqrt(252)
rank = 100 * (hv - ta.lowest(hv, year)) / (ta.highest(hv, year) - ta.lowest(hv, year))
pct = ta.percentrank(hv, year)
plot(rank, "Rank", #2962ff, 2)
plot(pct, "Percentile", #ff9800)
hline(50, "Middle", color.new(#787b86, 50))
=== Range Based Volatility | Volatility
//@version=6
indicator("Range Based Volatility")
length = input.int(20, "Length", minval = 2)
year = input.int(252, "Bars in a year", minval = 1)
o = math.log(open / close[1])
c = math.log(close / open)
u = math.log(high / open)
d = math.log(low / open)
park = math.sqrt(ta.sma(math.pow(math.log(high / low), 2), length) / (4 * math.log(2)) * year) * 100
gk = math.sqrt(ta.sma(0.5 * math.pow(u - d, 2) - (2 * math.log(2) - 1) * c * c, length) * year) * 100
rs = ta.sma(u * (u - c) + d * (d - c), length)
k = 0.34 / (1.34 + (length + 1) / (length - 1))
yz = math.sqrt((ta.variance(o, length, false) + k * ta.variance(c, length, false) + (1 - k) * rs) * year) * 100
plot(ta.stdev(math.log(close / close[1]), length, false) * math.sqrt(year) * 100, "Close to close", #787b86)
plot(park, "Parkinson", #ff9800)
plot(gk, "Garman Klass", #7e57c2)
plot(yz, "Yang Zhang", #2962ff, 2)
=== Z Score | Statistics
//@version=6
indicator("Z Score")
length = input.int(20, "Length", minval = 2)
src = input.source(close, "Source")
z = (src - ta.sma(src, length)) / ta.stdev(src, length)
plot(z, "Z", z > 2 ? #f23645 : z < -2 ? #089981 : #2962ff, 2)
hline(2, "High", #787b86)
hline(0, "Zero", color.new(#787b86, 50))
hline(-2, "Low", #787b86)
=== Hurst Exponent | Statistics
//@version=6
indicator("Hurst Exponent")
length = input.int(100, "Length", minval = 40)
smooth = input.int(5, "Smoothing", minval = 1)
r = math.log(close / close[1])
rs(n) =>
    m = ta.sma(r, n)
    s = ta.stdev(r, n)
    float walk = 0
    float hi = 0
    float lo = 0
    if bar_index > n
        for i = n - 1 to 0
            walk += r[i] - m
            hi := math.max(hi, walk)
            lo := math.min(lo, walk)
    s > 0 ? math.log((hi - lo) / s) : na
x1 = math.log(length / 8)
x2 = math.log(length / 4)
x3 = math.log(length / 2)
x4 = math.log(length)
y1 = rs(math.round(length / 8))
y2 = rs(math.round(length / 4))
y3 = rs(math.round(length / 2))
y4 = rs(length)
mx = (x1 + x2 + x3 + x4) / 4
my = (y1 + y2 + y3 + y4) / 4
h = ((x1 - mx) * (y1 - my) + (x2 - mx) * (y2 - my) + (x3 - mx) * (y3 - my) + (x4 - mx) * (y4 - my)) / (math.pow(x1 - mx, 2) + math.pow(x2 - mx, 2) + math.pow(x3 - mx, 2) + math.pow(x4 - mx, 2))
plot(ta.sma(h, smooth), "Hurst", #2962ff, 2)
hline(0.5, "Random walk", #787b86)
=== Beta | Statistics
//@version=6
indicator("Beta")
length = input.int(60, "Length", minval = 5)
against = input.symbol("SPY", "Against")
b = request.security(against, timeframe.period, close)
x = b / b[1] - 1
y = close / close[1] - 1
beta = ta.correlation(x, y, length) * ta.stdev(y, length) / ta.stdev(x, length)
plot(beta, "Beta", #2962ff, 2)
hline(1, "One", #787b86)
=== Relative Strength Line | Statistics
//@version=6
indicator("Relative Strength Line")
against = input.symbol("SPY", "Against")
length = input.int(50, "Average", minval = 1)
b = request.security(against, timeframe.period, close)
r = close / b
start = ta.valuewhen(bar_index == 0 or na(r[1]) and not na(r), r, 0)
v = 100 * r / start
top = v >= ta.highest(v, 252)
plot(v, "Relative strength", #2962ff, 2)
plot(ta.ema(v, length), "Average", #ff9800)
plotshape(top ? v : na, "New high", shape.circle, location.absolute, #089981, size = size.tiny)
=== Performance | Statistics
//@version=6
indicator("Performance")
v(n) => 100 * (close / close[n] - 1)
var t = table.new(position.top_right, 7, 2, border_width = 1)
cell(x, name, n) =>
    p = v(n)
    if barstate.islast
        t.cell(x, 0, name, text_color = #787b86, text_size = size.small)
        t.cell(x, 1, na(p) ? "" : str.tostring(p, "0.0") + "%", text_color = color.white, bgcolor = na(p) ? na : p >= 0 ? color.new(#089981, 20) : color.new(#f23645, 20), text_size = size.small)
per = timeframe.isdaily ? 1.0 : timeframe.isweekly ? 0.2 : 1.0
cell(0, "Week", math.max(1, math.round(5 * per)))
cell(1, "Month", math.max(1, math.round(21 * per)))
cell(2, "3 months", math.round(63 * per))
cell(3, "6 months", math.round(126 * per))
cell(4, "Year", math.round(252 * per))
cell(5, "3 years", math.round(756 * per))
cell(6, "5 years", math.round(1260 * per))
plot(v(math.round(252 * per)), "Year", #2962ff, 2)
plot(v(math.round(63 * per)), "3 months", #ff9800)
hline(0, "Zero", #787b86)
=== Drawdown | Statistics
//@version=6
indicator("Drawdown")
length = input.int(0, "Bars back, 0 for all", minval = 0)
var float top = high
top := math.max(top, high)
peak = length == 0 ? top : ta.highest(high, math.max(1, length))
d = 100 * (close / peak - 1)
var float worst = 0
worst := math.min(worst, d)
plot(d, "Drawdown", #f23645, 1, plot.style_area)
plot(worst, "Deepest", color.new(#787b86, 30))
=== Technical Ratings | Trend
//@version=6
indicator("Technical Ratings", "Ratings")
part = input.string("Both", "Made of", options = ["Averages", "Oscillators", "Both"])
sign2(a, b) => a > b ? 1 : a < b ? -1 : 0
ma = 0.0
ma += sign2(close, ta.sma(close, 10)) + sign2(close, ta.sma(close, 20)) + sign2(close, ta.sma(close, 30)) + sign2(close, ta.sma(close, 50)) + sign2(close, ta.sma(close, 100)) + sign2(close, ta.sma(close, 200))
ma += sign2(close, ta.ema(close, 10)) + sign2(close, ta.ema(close, 20)) + sign2(close, ta.ema(close, 30)) + sign2(close, ta.ema(close, 50)) + sign2(close, ta.ema(close, 100)) + sign2(close, ta.ema(close, 200))
ma += sign2(close, ta.hma(close, 9)) + sign2(close, ta.vwma(close, 20))
ma /= 14
r = ta.rsi(close, 14)
k = ta.sma(ta.stoch(close, high, low, 14), 3)
d = ta.sma(k, 3)
c = ta.cci(close, 20)
[dp, dm, adx] = ta.dmi(14, 14)
ao = ta.sma(hl2, 5) - ta.sma(hl2, 34)
mom = close - close[10]
[m, s, h] = ta.macd(close, 12, 26, 9)
w = ta.wpr(14)
rs = ta.stoch(r, r, r, 14)
rk = ta.sma(rs, 3)
rd = ta.sma(rk, 3)
bp = close - ta.ema(close, 13)
os = 0.0
os += r < 30 and r > r[1] ? 1 : r > 70 and r < r[1] ? -1 : 0
os += k < 20 and d < 20 and k > d and k[1] < d[1] ? 1 : k > 80 and d > 80 and k < d and k[1] > d[1] ? -1 : 0
os += c < -100 and c > c[1] ? 1 : c > 100 and c < c[1] ? -1 : 0
os += adx > 20 and dp > dm and dp[1] < dm[1] ? 1 : adx > 20 and dp < dm and dp[1] > dm[1] ? -1 : 0
os += ao > 0 and ao[1] < 0 or ao > 0 and ao > ao[1] and ao[1] < ao[2] ? 1 : ao < 0 and ao[1] > 0 or ao < 0 and ao < ao[1] and ao[1] > ao[2] ? -1 : 0
os += sign2(mom, mom[1]) + sign2(m, s)
os += w < -80 and w > w[1] ? 1 : w > -20 and w < w[1] ? -1 : 0
os += rk < 20 and rd < 20 and rk > rd ? 1 : rk > 80 and rd > 80 and rk < rd ? -1 : 0
os += bp > 0 and bp > bp[1] ? 1 : bp < 0 and bp < bp[1] ? -1 : 0
os /= 10
v = part == "Averages" ? ma : part == "Oscillators" ? os : (ma + os) / 2
tone = v > 0.5 ? #2962ff : v > 0.1 ? color.new(#2962ff, 50) : v >= -0.1 ? #787b86 : v >= -0.5 ? color.new(#f23645, 50) : #f23645
plot(v, "Rating", tone, style = plot.style_columns)
hline(0.5, "Strong", color.new(#787b86, 50))
hline(-0.5, "Strong down", color.new(#787b86, 50))
=== Elliott Wave Oscillator | Oscillators
//@version=6
indicator("Elliott Wave Oscillator", "EWO")
a = input.int(5, "Fast", minval = 1)
b = input.int(35, "Slow", minval = 1)
s = input.int(5, "Signal", minval = 1)
v = ta.sma(hl2, a) - ta.sma(hl2, b)
plot(v, "EWO", v > 0 ? #089981 : #f23645, style = plot.style_columns)
plot(ta.sma(v, s), "Signal", #ff9800)
=== Instantaneous Trend | Trend
//@version=6
indicator("Instantaneous Trend", overlay = true)
a = input.float(0.07, "Alpha", step = 0.01, minval = 0.01, maxval = 1)
src = input.source(hl2, "Source")
var float t = na
t := bar_index < 7 ? (src + 2 * nz(src[1], src) + nz(src[2], src)) / 4 : (a - a * a / 4) * src + 0.5 * a * a * src[1] - (a - 0.75 * a * a) * src[2] + 2 * (1 - a) * t[1] - math.pow(1 - a, 2) * t[2]
lead = 2 * t - nz(t[2], t)
p = plot(t, "Trend", #f23645)
q = plot(lead, "Lead", #2962ff)
fill(p, q, lead > t ? color.new(#089981, 80) : color.new(#f23645, 80))
=== Roofing Filter | Oscillators
//@version=6
indicator("Roofing Filter")
hp = input.int(48, "Longest cycle", minval = 5)
lp = input.int(10, "Shortest cycle", minval = 2)
src = input.source(close, "Source")
w = 0.707 * 2 * math.pi / hp
a = (math.cos(w) + math.sin(w) - 1) / math.cos(w)
var float h = 0.0
h := math.pow(1 - a / 2, 2) * (src - 2 * nz(src[1], src) + nz(src[2], src)) + 2 * (1 - a) * nz(h[1]) - math.pow(1 - a, 2) * nz(h[2])
e = math.exp(-1.414 * math.pi / lp)
b = 2 * e * math.cos(1.414 * math.pi / lp)
var float f = 0.0
f := (1 - b + e * e) * (h + nz(h[1])) / 2 + b * nz(f[1]) - e * e * nz(f[2])
plot(f, "Filter", #2962ff, 2)
plot(f[2], "Two bars ago", #ff9800)
hline(0, "Zero", #787b86)
`;
