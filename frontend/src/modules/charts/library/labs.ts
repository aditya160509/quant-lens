export default String.raw`
=== Likely Range Ahead | Volatility
//@version=6
indicator("Likely Range Ahead", overlay = true, max_lines_count = 100)
days = input.int(21, "Bars ahead", minval = 1, maxval = 120)
length = input.int(33, "Memory, bars", minval = 5)
wide = input.float(1, "Deviations", minval = 0.25, step = 0.25)
drawnBack = input.bool(true, "Where it stood for bars gone by")
r = math.log(close / close[1])
var float v = na
v := na(v) ? ta.variance(r, 20) : nz(v[1]) + 2 / (length + 1) * (nz(r) * nz(r) - nz(v[1]))
s = math.sqrt(v)
if barstate.islast
    up = array.new<chart.point>()
    dn = array.new<chart.point>()
    for i = 0 to days
        w = wide * s * math.sqrt(i)
        up.push(chart.point.from_index(bar_index + i, close * math.exp(w)))
        dn.push(chart.point.from_index(bar_index + i, close * math.exp(-w)))
    for i = dn.size() - 1 to 0
        up.push(dn.get(i))
    polyline.new(up, false, true, line_color = color.new(#2962ff, 40), fill_color = color.new(#2962ff, 85))
    label.new(bar_index + days, close * math.exp(wide * s * math.sqrt(days)), str.tostring(close * math.exp(wide * s * math.sqrt(days)), format.mintick), style = label.style_none, textcolor = #2962ff, size = size.small)
    label.new(bar_index + days, close * math.exp(-wide * s * math.sqrt(days)), str.tostring(close * math.exp(-wide * s * math.sqrt(days)), format.mintick), style = label.style_none, textcolor = #2962ff, size = size.small)
a = plot(drawnBack ? close[days] * math.exp(wide * s[days] * math.sqrt(days)) : na, "Upper then", color.new(#787b86, 60))
b = plot(drawnBack ? close[days] * math.exp(-wide * s[days] * math.sqrt(days)) : na, "Lower then", color.new(#787b86, 60))
fill(a, b, color.new(#787b86, 94))
=== Volatility and Its Forecast | Volatility
//@version=6
indicator("Volatility and Its Forecast")
now = request.security("V:VOL_" + syminfo.ticker, "D", close, ignore_invalid_symbol = true)
next = request.security("V:NEXT_" + syminfo.ticker, "D", close, ignore_invalid_symbol = true)
a = plot(now, "Last 21 days", #787b86, 2)
b = plot(next, "Likely next month", #2962ff, 2)
fill(a, b, next > now ? color.new(#f23645, 85) : color.new(#089981, 85))
=== Volatility Place in Five Years | Volatility
//@version=6
indicator("Volatility Place in Five Years")
p = request.security("V:PLACE_" + syminfo.ticker, "D", close, ignore_invalid_symbol = true)
plot(p, "Place", p > 80 ? #f23645 : p < 20 ? #089981 : #2962ff, 2)
hline(80, "High", #787b86)
hline(20, "Low", #787b86)
=== Market State | Volatility
//@version=6
indicator("Market State", overlay = true)
s = request.security("V:STATE_" + syminfo.ticker, "D", close, ignore_invalid_symbol = true)
bgcolor(s >= 2 ? color.new(#f23645, 85) : s >= 1 ? color.new(#ff9800, 92) : na)
=== Barometer | Volatility
//@version=6
indicator("Barometer")
b = request.security("V:BAROMETER", "D", close)
plot(b, "Barometer", b > 70 ? #f23645 : b < 30 ? #089981 : #2962ff, 2)
hline(70, "Stress", #787b86)
hline(30, "Calm", #787b86)
=== VIX Term Structure | Volatility
//@version=6
indicator("VIX Term Structure")
c = request.security("V:CURVE", "D", close)
plot(c, "VIX over three months", c > 1 ? #f23645 : #089981, 2, plot.style_area, histbase = 1)
hline(1, "Flat", #787b86)
=== Factor Line | Factors
//@version=6
indicator("Factor Line")
f = input.symbol("F:MOM_12", "Factor")
length = input.int(200, "Average", minval = 1)
v = request.security(f, "D", close)
plot(v, "Factor", #2962ff, 2)
plot(ta.sma(v, length), "Average", #ff9800)
=== Moves With a Factor | Factors
//@version=6
indicator("Moves With a Factor")
f = input.symbol("F:MOM_12", "Factor")
length = input.int(63, "Length", minval = 10)
v = request.security(f, "D", close)
x = v / v[1] - 1
y = close / close[1] - 1
plot(ta.correlation(x, y, length), "Correlation", #2962ff, 2)
plot(ta.correlation(x, y, length) * ta.stdev(y, length) / ta.stdev(x, length), "Beta", #ff9800)
hline(0, "Zero", #787b86)
`;
