export default String.raw`
=== VWAP with Bands | Volume
//@version=6
indicator("VWAP with Bands", "VWAP", overlay = true)
anchor = input.string("Day", "Starts each", options = ["Day", "Week", "Month", "Quarter", "Year", "All"])
src = input.source(hlc3, "Source")
b1 = input.float(1, "First band", minval = 0, step = 0.5)
b2 = input.float(2, "Second band", minval = 0, step = 0.5)
b3 = input.float(3, "Third band", minval = 0, step = 0.5)
tf = switch anchor
    "Day" => timeframe.isdwm ? "M" : "D"
    "Week" => "W"
    "Month" => "M"
    "Quarter" => "3M"
    "Year" => "12M"
    => "120M"
[v, u, l] = ta.vwap(src, timeframe.change(tf), 1)
d = u - v
plot(v, "VWAP", #2962ff, 2)
p1 = plot(b1 > 0 ? v + d * b1 : na, "Upper 1", color.new(#089981, 30))
q1 = plot(b1 > 0 ? v - d * b1 : na, "Lower 1", color.new(#089981, 30))
plot(b2 > 0 ? v + d * b2 : na, "Upper 2", color.new(#ff9800, 40))
plot(b2 > 0 ? v - d * b2 : na, "Lower 2", color.new(#ff9800, 40))
plot(b3 > 0 ? v + d * b3 : na, "Upper 3", color.new(#f23645, 50))
plot(b3 > 0 ? v - d * b3 : na, "Lower 3", color.new(#f23645, 50))
fill(p1, q1, color.new(#089981, 94))
=== VWAP Auto Anchored | Volume
//@version=6
indicator("VWAP Auto Anchored", overlay = true)
from = input.string("Highest high", "Starts at", options = ["Highest high", "Lowest low", "Highest volume", "Earnings gap"])
length = input.int(252, "Bars back", minval = 2)
src = input.source(hlc3, "Source")
hi = -ta.highestbars(high, length)
lo = -ta.lowestbars(low, length)
vo = -ta.highestbars(volume, length)
ga = -ta.highestbars(math.abs(open / close[1] - 1), length)
back = from == "Highest high" ? hi : from == "Lowest low" ? lo : from == "Highest volume" ? vo : ga
if barstate.islast and not na(back)
    float pv = 0
    float v = 0
    points = array.new<chart.point>()
    for i = back to 0
        pv += src[i] * volume[i]
        v += volume[i]
        points.push(chart.point.from_index(bar_index - i, pv / v))
    polyline.new(points, line_color = #2962ff, line_width = 2)
    label.new(bar_index - back, points.get(0).price, "Start", style = label.style_label_down, color = #2962ff, textcolor = color.white, size = size.small)
=== Time Weighted Average Price | Volume
//@version=6
indicator("Time Weighted Average Price", "TWAP", overlay = true)
tf = input.timeframe("D", "Starts each")
src = input.source(ohlc4, "Source")
var float sum = 0
var int n = 0
if timeframe.change(timeframe.isdwm ? "12M" : tf)
    sum := 0
    n := 0
sum += src
n += 1
plot(sum / n, "TWAP", #ff9800, 2)
=== Visible Average Price | Volume
//@version=6
indicator("Visible Average Price", overlay = true)
src = input.source(hlc3, "Source")
weighted = input.bool(true, "Weighted by volume")
var float sum = 0
var float n = 0
inView = time >= chart.left_visible_bar_time and time <= chart.right_visible_bar_time
if inView
    w = weighted ? nz(volume, 1) : 1
    sum += src * w
    n += w
plot(inView ? sum / n : na, "So far", color.new(#2962ff, 40))
if barstate.islast and n > 0
    line.new(chart.left_visible_bar_time, sum / n, chart.right_visible_bar_time, sum / n, xloc = xloc.bar_time, color = #2962ff, width = 2)
=== Up and Down Volume | Order flow
//@version=6
indicator("Up and Down Volume", format = format.volume)
own = input.bool(false, "Another interval inside")
lower = input.timeframe("5", "Interval inside")
inside = own ? lower : timeframe.isintraday ? "1" : timeframe.isdaily ? "5" : "60"
[o, c, v] = request.security_lower_tf(syminfo.tickerid, inside, [open, close, volume])
float up = 0
float down = 0
if array.size(v) > 0
    for i = 0 to array.size(v) - 1
        a = array.get(c, i) - array.get(o, i)
        if a > 0
            up += array.get(v, i)
        else if a < 0
            down += array.get(v, i)
has = array.size(v) > 0
plot(has ? up : na, "Up", #089981, style = plot.style_columns)
plot(has ? -down : na, "Down", #f23645, style = plot.style_columns)
plot(has ? up - down : na, "Delta", color.white, 2)
hline(0, "Zero", #787b86)
=== Volume Delta | Order flow
//@version=6
indicator("Volume Delta", format = format.volume)
own = input.bool(false, "Another interval inside")
lower = input.timeframe("5", "Interval inside")
inside = own ? lower : timeframe.isintraday ? "1" : timeframe.isdaily ? "5" : "60"
deltas = request.security_lower_tf(syminfo.tickerid, inside, close > open ? volume : close < open ? -volume : close > close[1] ? volume : close < close[1] ? -volume : 0)
float run = 0
float top = 0
float bottom = 0
for d in deltas
    run += d
    top := math.max(top, run)
    bottom := math.min(bottom, run)
has = deltas.size() > 0
tone = run >= 0 ? #089981 : #f23645
plotcandle(has ? 0 : na, top, bottom, run, "Delta", tone, tone, bordercolor = tone)
hline(0, "Zero", #787b86)
=== Cumulative Volume Delta | Order flow
//@version=6
indicator("Cumulative Volume Delta", "CVD", format = format.volume)
anchor = input.timeframe("D", "Starts each")
own = input.bool(false, "Another interval inside")
lower = input.timeframe("5", "Interval inside")
inside = own ? lower : timeframe.isintraday ? "1" : timeframe.isdaily ? "5" : "60"
deltas = request.security_lower_tf(syminfo.tickerid, inside, close > open ? volume : close < open ? -volume : close > close[1] ? volume : close < close[1] ? -volume : 0)
var float total = 0
fresh = timeframe.change(timeframe.isintraday ? anchor : timeframe.isdaily ? "3M" : "12M")
if fresh
    total := 0
start = total
top = total
bottom = total
for d in deltas
    total += d
    top := math.max(top, total)
    bottom := math.min(bottom, total)
has = deltas.size() > 0
tone = total >= start ? #089981 : #f23645
plotcandle(has ? start : na, top, bottom, total, "CVD", tone, tone, bordercolor = tone)
hline(0, "Zero", #787b86)
=== Volume at Its Usual Time | Volume
//@version=6
indicator("Volume at Its Usual Time", "Relative volume")
days = input.int(10, "Days compared", minval = 1)
sum = input.bool(true, "Added up through the day")
var map<int, array<float>> past = map.new<int, array<float>>()
var float day = 0
if timeframe.change("D")
    day := 0
day += nz(volume)
v = sum ? day : volume
key = timeframe.isintraday ? hour * 60 + minute : 0
list = past.get(key)
if na(list)
    list := array.new<float>()
    past.put(key, list)
usual = list.size() > 0 ? list.avg() : na
if barstate.isconfirmed
    list.push(v)
    if list.size() > days
        list.shift()
r = v / usual
plot(r, "Times the usual", r > 1 ? close >= open ? #089981 : #f23645 : color.new(#787b86, 40), style = plot.style_columns)
hline(1, "Usual", #787b86)
=== Volume in 24 Hours | Volume
//@version=6
indicator("Volume in 24 Hours", format = format.volume)
money = input.bool(true, "In money")
var float[] v = array.new<float>()
var int[] t = array.new<int>()
v.push(volume * (money ? hlc3 : 1))
t.push(time)
while t.size() > 1 and t.get(0) <= time - 86400000
    t.shift()
    v.shift()
plot(v.sum(), "Volume", close >= close[1] ? #089981 : #f23645, style = plot.style_columns)
=== Volume Weighted Momentum | Volume
//@version=6
indicator("Volume Weighted MACD")
a = input.int(12, "Fast", minval = 1)
b = input.int(26, "Slow", minval = 1)
s = input.int(9, "Signal", minval = 1)
m = ta.vwma(close, a) - ta.vwma(close, b)
g = ta.ema(m, s)
h = m - g
plot(h, "Histogram", h >= 0 ? h > h[1] ? #26a69a : #b2dfdb : h < h[1] ? #ff5252 : #ffcdd2, style = plot.style_columns)
plot(m, "MACD", #2962ff)
plot(g, "Signal", #ff6d00)
=== Twiggs Money Flow | Volume
//@version=6
indicator("Twiggs Money Flow")
length = input.int(21, "Length", minval = 1)
hi = math.max(high, close[1])
lo = math.min(low, close[1])
ad = hi == lo ? 0 : volume * (2 * close - hi - lo) / (hi - lo)
v = ta.rma(volume, length)
m = ta.rma(ad, length)
plot(v == 0 ? 0 : m / v, "Money flow", #089981, 2)
hline(0, "Zero", #787b86)
=== Volume Spread | Volume
//@version=6
indicator("Volume Spread", format = format.volume)
length = input.int(20, "Average", minval = 1)
big = input.float(2, "Large, times the average", step = 0.1)
v = ta.sma(volume, length)
r = high - low
a = ta.sma(r, length)
climax = volume > v * big and r > a * 1.5
churn = volume > v * big and r < a * 0.7
quiet = volume < v * 0.5
plot(volume, "Volume", climax ? close > open ? #00e676 : #ff1744 : churn ? #ff9800 : quiet ? color.new(#787b86, 40) : close > open ? color.new(#089981, 40) : color.new(#f23645, 40), style = plot.style_columns)
plot(v, "Average", #2962ff)
plot(v * big, "Large", color.new(#ff9800, 40))
=== Market Facilitation Index | Volume
//@version=6
indicator("Market Facilitation Index", "MFI BW")
m = (high - low) / volume * 1000000
up = m > m[1]
vu = volume > volume[1]
plot(m, "Index", up and vu ? #089981 : not up and not vu ? #8d6e63 : up ? #2962ff : #e91e63, style = plot.style_columns)
=== Volume Profile of Each Period | Order flow
//@version=6
indicator("Volume Profile of Each Period", "Period profile", overlay = true, max_boxes_count = 500, max_lines_count = 200)
tf = input.timeframe("D", "Period")
rows = input.int(24, "Rows", minval = 5, maxval = 100)
last = input.int(6, "Periods drawn", minval = 1, maxval = 20)
wide = input.float(60, "Width, percent of the period", minval = 5, maxval = 100)
share = input.float(70, "Value area, percent", minval = 10, maxval = 99)
split = input.bool(true, "Buying and selling apart")
period = timeframe.isintraday ? tf : timeframe.isdaily ? "M" : "12M"
type Day
    int first
    int end
    float top
    float bottom
    array<float> h
    array<float> l
    array<float> v
    array<bool> up
var array<Day> days = array.new<Day>()
if timeframe.change(period) or bar_index == 0
    days.push(Day.new(bar_index, bar_index, high, low, array.new<float>(), array.new<float>(), array.new<float>(), array.new<bool>()))
    if days.size() > last
        days.shift()
d = days.last()
d.end := bar_index
d.top := math.max(d.top, high)
d.bottom := math.min(d.bottom, low)
d.h.push(high)
d.l.push(low)
d.v.push(nz(volume))
d.up.push(close >= open)
if barstate.islast
    for q in days
        step = (q.top - q.bottom) / rows
        if step > 0
            buy = array.new<float>(rows, 0)
            sell = array.new<float>(rows, 0)
            for i = 0 to q.v.size() - 1
                a = math.max(0, math.min(rows - 1, math.floor((q.l.get(i) - q.bottom) / step)))
                b = math.max(0, math.min(rows - 1, math.floor((q.h.get(i) - q.bottom) / step)))
                part = q.v.get(i) / (b - a + 1)
                for k = a to b
                    if q.up.get(i)
                        buy.set(k, buy.get(k) + part)
                    else
                        sell.set(k, sell.get(k) + part)
            float most = 0
            float all = 0
            int poc = 0
            for k = 0 to rows - 1
                x = buy.get(k) + sell.get(k)
                all += x
                if x > most
                    most := x
                    poc := k
            int lo = poc
            int hi = poc
            float sum = most
            while sum < all * share / 100 and (lo > 0 or hi < rows - 1)
                below = lo > 0 ? buy.get(lo - 1) + sell.get(lo - 1) : -1
                above = hi < rows - 1 ? buy.get(hi + 1) + sell.get(hi + 1) : -1
                if above >= below
                    hi += 1
                    sum += above
                else
                    lo -= 1
                    sum += below
            size = math.max(2, (q.end - q.first + 1) * wide / 100)
            for k = 0 to rows - 1
                y = q.bottom + k * step
                x1 = q.first + math.round(buy.get(k) / most * size)
                x2 = x1 + math.round(sell.get(k) / most * size)
                fade = k >= lo and k <= hi ? 55 : 80
                if split
                    box.new(q.first, y + step * 0.92, x1, y, na, bgcolor = color.new(#2962ff, fade))
                    box.new(x1, y + step * 0.92, x2, y, na, bgcolor = color.new(#ff9800, fade))
                else
                    box.new(q.first, y + step * 0.92, x2, y, na, bgcolor = color.new(#2962ff, fade))
            line.new(q.first, q.bottom + (poc + 0.5) * step, q.end + 1, q.bottom + (poc + 0.5) * step, color = #f23645, width = 2)
            line.new(q.first, q.bottom + (hi + 1) * step, q.end + 1, q.bottom + (hi + 1) * step, color = color.new(#787b86, 20), style = line.style_dotted)
            line.new(q.first, q.bottom + lo * step, q.end + 1, q.bottom + lo * step, color = color.new(#787b86, 20), style = line.style_dotted)
`;
