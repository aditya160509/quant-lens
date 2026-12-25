/** Scripts of ours, each after a line of "=== name | group". */
export default String.raw`
=== Hull Moving Average | Averages
//@version=6
indicator("Hull Moving Average", "HMA", overlay = true)
length = input.int(9, "Length", minval = 1)
src = input.source(close, "Source")
turn = input.bool(true, "Colour by direction")
up = input.color(#089981, "Up", inline = "c")
down = input.color(#f23645, "Down", inline = "c")
h = ta.hma(src, length)
plot(h, "HMA", turn ? h > h[1] ? up : down : up, 2)
=== Weighted Moving Average | Averages
//@version=6
indicator("Weighted Moving Average", "WMA", overlay = true)
length = input.int(9, "Length", minval = 1)
src = input.source(close, "Source")
plot(ta.wma(src, length), "WMA", #2962ff, 2)
=== Volume Weighted Moving Average | Averages
//@version=6
indicator("Volume Weighted Moving Average", "VWMA", overlay = true)
length = input.int(20, "Length", minval = 1)
src = input.source(close, "Source")
plot(ta.vwma(src, length), "VWMA", #2962ff, 2)
=== Double Exponential Moving Average | Averages
//@version=6
indicator("Double Exponential Moving Average", "DEMA", overlay = true)
length = input.int(9, "Length", minval = 1)
src = input.source(close, "Source")
e = ta.ema(src, length)
plot(2 * e - ta.ema(e, length), "DEMA", #43a047, 2)
=== Triple Exponential Moving Average | Averages
//@version=6
indicator("Triple Exponential Moving Average", "TEMA", overlay = true)
length = input.int(9, "Length", minval = 1)
src = input.source(close, "Source")
e1 = ta.ema(src, length)
e2 = ta.ema(e1, length)
e3 = ta.ema(e2, length)
plot(3 * (e1 - e2) + e3, "TEMA", #2962ff, 2)
=== Tillson T3 | Averages
//@version=6
indicator("Tillson T3", "T3", overlay = true)
length = input.int(8, "Length", minval = 1)
v = input.float(0.7, "Volume factor", minval = 0, maxval = 1, step = 0.1)
src = input.source(close, "Source")
gd(x) =>
    e = ta.ema(x, length)
    e * (1 + v) - ta.ema(e, length) * v
t3 = gd(gd(gd(src)))
plot(t3, "T3", t3 > t3[1] ? #089981 : #f23645, 2)
=== Arnaud Legoux Moving Average | Averages
//@version=6
indicator("Arnaud Legoux Moving Average", "ALMA", overlay = true)
length = input.int(9, "Window", minval = 1)
offset = input.float(0.85, "Offset", minval = 0, maxval = 1, step = 0.05)
sigma = input.float(6, "Sigma", minval = 0.1)
src = input.source(close, "Source")
plot(ta.alma(src, length, offset, sigma), "ALMA", #2962ff, 2)
=== Kaufman Adaptive Moving Average | Averages
//@version=6
indicator("Kaufman Adaptive Moving Average", "KAMA", overlay = true)
length = input.int(10, "Efficiency length", minval = 1)
fast = input.int(2, "Fast", minval = 1)
slow = input.int(30, "Slow", minval = 1)
src = input.source(close, "Source")
change = math.abs(src - src[length])
noise = math.sum(math.abs(src - src[1]), length)
er = noise == 0 ? 0 : change / noise
sc = math.pow(er * (2 / (fast + 1) - 2 / (slow + 1)) + 2 / (slow + 1), 2)
var float kama = na
kama := na(kama) or na(sc) ? src : kama + sc * (src - kama)
plot(kama, "KAMA", #7e57c2, 2)
=== McGinley Dynamic | Averages
//@version=6
indicator("McGinley Dynamic", overlay = true)
length = input.int(14, "Length", minval = 1)
src = input.source(close, "Source")
first = ta.ema(src, length)
var float md = na
md := na(md) ? first : md + (src - md) / (length * math.pow(src / md, 4))
plot(md, "McGinley", #2962ff, 2)
=== Fractal Adaptive Moving Average | Averages
//@version=6
indicator("Fractal Adaptive Moving Average", "FRAMA", overlay = true)
length = input.int(16, "Length, even", minval = 4, step = 2)
src = input.source(hl2, "Source")
half = length / 2
n1 = (ta.highest(high, half) - ta.lowest(low, half)) / half
n2 = (ta.highest(high, half)[half] - ta.lowest(low, half)[half]) / half
n3 = (ta.highest(high, length) - ta.lowest(low, length)) / length
dimension = n1 > 0 and n2 > 0 and n3 > 0 ? (math.log(n1 + n2) - math.log(n3)) / math.log(2) : 1.5
alpha = math.max(0.01, math.min(1, math.exp(-4.6 * (dimension - 1))))
var float f = na
f := na(f) ? src : alpha * src + (1 - alpha) * f
plot(f, "FRAMA", #ff9800, 2)
=== MESA Adaptive Moving Average | Averages
//@version=6
indicator("MESA Adaptive Moving Average", "MAMA", overlay = true)
src = input.source(hl2, "Source")
fast = input.float(0.5, "Fast limit", step = 0.05)
slow = input.float(0.05, "Slow limit", step = 0.01)
var float period = 0.0
var float phase = 0.0
var float mama = na
var float fama = na
var float i2 = 0.0
var float q2 = 0.0
var float re = 0.0
var float im = 0.0
hilbert(x, k) => (0.0962 * nz(x) + 0.5769 * nz(x[2]) - 0.5769 * nz(x[4]) - 0.0962 * nz(x[6])) * k
smooth = (4 * src + 3 * nz(src[1], src) + 2 * nz(src[2], src) + nz(src[3], src)) / 10
k = 0.075 * nz(period[1]) + 0.54
detrender = hilbert(smooth, k)
q1 = hilbert(detrender, k)
i1 = nz(detrender[3])
ji = hilbert(i1, k)
jq = hilbert(q1, k)
i2 := 0.2 * (i1 - jq) + 0.8 * nz(i2[1])
q2 := 0.2 * (q1 + ji) + 0.8 * nz(q2[1])
re := 0.2 * (i2 * nz(i2[1]) + q2 * nz(q2[1])) + 0.8 * nz(re[1])
im := 0.2 * (i2 * nz(q2[1]) - q2 * nz(i2[1])) + 0.8 * nz(im[1])
raw = im != 0 and re != 0 ? 2 * math.pi / math.atan(im / re) : nz(period[1])
held = math.max(6, math.min(50, math.max(0.67 * nz(period[1]), math.min(1.5 * nz(period[1], raw), raw))))
period := 0.2 * held + 0.8 * nz(period[1])
phase := i1 != 0 ? math.todegrees(math.atan(q1 / i1)) : 0
alpha = math.max(slow, fast / math.max(1, nz(phase[1]) - phase))
mama := alpha * src + (1 - alpha) * nz(mama[1], src)
fama := 0.5 * alpha * mama + (1 - 0.5 * alpha) * nz(fama[1], src)
a = plot(mama, "MAMA", #2962ff, 2)
b = plot(fama, "FAMA", #ff9800, 2)
fill(a, b, mama > fama ? color.new(#089981, 85) : color.new(#f23645, 85))
=== Super Smoother | Averages
//@version=6
indicator("Super Smoother", overlay = true)
length = input.int(20, "Length", minval = 2)
src = input.source(close, "Source")
a = math.exp(-1.414 * math.pi / length)
b = 2 * a * math.cos(1.414 * math.pi / length)
c3 = -a * a
c1 = 1 - b - c3
var float s = na
s := c1 * (src + nz(src[1], src)) / 2 + b * nz(s[1], src) + c3 * nz(s[2], src)
plot(s, "Super smoother", #2962ff, 2)
=== Moving Average Ribbon | Averages
//@version=6
indicator("Moving Average Ribbon", overlay = true)
kind = input.string("EMA", "Kind", options = ["SMA", "EMA", "RMA", "WMA", "HMA", "VWMA"])
src = input.source(close, "Source")
first = input.int(20, "First", minval = 1)
step = input.int(10, "Step", minval = 1)
shade = input.bool(true, "Fill between")
ma(n) =>
    switch kind
        "SMA" => ta.sma(src, n)
        "EMA" => ta.ema(src, n)
        "RMA" => ta.rma(src, n)
        "WMA" => ta.wma(src, n)
        "HMA" => ta.hma(src, n)
        => ta.vwma(src, n)
m1 = ma(first)
m2 = ma(first + step)
m3 = ma(first + step * 2)
m4 = ma(first + step * 3)
m5 = ma(first + step * 4)
m6 = ma(first + step * 5)
m7 = ma(first + step * 6)
m8 = ma(first + step * 7)
tone = m1 > m8 ? #089981 : #f23645
p1 = plot(m1, "First", tone)
plot(m2, "Second", color.new(tone, 15))
plot(m3, "Third", color.new(tone, 25))
plot(m4, "Fourth", color.new(tone, 35))
plot(m5, "Fifth", color.new(tone, 45))
plot(m6, "Sixth", color.new(tone, 55))
plot(m7, "Seventh", color.new(tone, 65))
p8 = plot(m8, "Eighth", color.new(tone, 70))
fill(p1, p8, shade ? color.new(tone, 88) : na)
=== Average on Another Interval | Averages
//@version=6
indicator("Average on Another Interval", "MTF MA", overlay = true)
tf = input.timeframe("W", "Interval")
kind = input.string("EMA", "Kind", options = ["SMA", "EMA", "RMA", "WMA", "HMA"])
length = input.int(20, "Length", minval = 1)
src = input.source(close, "Source")
closed = input.bool(true, "Closed bars only")
ma = switch kind
    "SMA" => ta.sma(src, length)
    "EMA" => ta.ema(src, length)
    "RMA" => ta.rma(src, length)
    "WMA" => ta.wma(src, length)
    => ta.hma(src, length)
now = request.security(syminfo.tickerid, tf, ma)
last = request.security(syminfo.tickerid, tf, ma[1], lookahead = barmerge.lookahead_on)
plot(closed ? last : now, "MA", #ff9800, 2, plot.style_stepline)
=== Gaussian Channel | Averages
//@version=6
indicator("Gaussian Channel", overlay = true)
length = input.int(144, "Length", minval = 2)
poles = input.int(4, "Poles", minval = 1, maxval = 4)
width = input.float(1.414, "Width", minval = 0, step = 0.1)
src = input.source(hlc3, "Source")
beta = (1 - math.cos(2 * math.pi / length)) / (math.pow(1.414, 2 / poles) - 1)
alpha = -beta + math.sqrt(beta * beta + 2 * beta)
pole(x) =>
    var float y = na
    y := alpha * x + (1 - alpha) * nz(y[1], x)
    y
chain(x) =>
    a = pole(x)
    b = pole(a)
    c = pole(b)
    d = pole(c)
    poles == 1 ? a : poles == 2 ? b : poles == 3 ? c : d
mid = chain(src)
band = chain(nz(ta.tr, high - low)) * width
tone = mid > mid[1] ? #089981 : #f23645
u = plot(mid + band, "Upper", tone)
plot(mid, "Middle", tone, 2)
l = plot(mid - band, "Lower", tone)
fill(u, l, color.new(tone, 90))
=== Nadaraya Watson Envelope | Averages
//@version=6
indicator("Nadaraya Watson Envelope", overlay = true)
width = input.float(8, "Bandwidth", minval = 1)
mult = input.float(3, "Width", minval = 0, step = 0.5)
size = input.int(200, "Bars looked at", minval = 20, maxval = 500)
src = input.source(close, "Source")
fit() =>
    float sum = 0
    float weight = 0
    for i = 0 to math.min(size, bar_index)
        w = math.exp(-(i * i) / (2 * width * width))
        sum += src[i] * w
        weight += w
    sum / weight
mid = fit()
band = ta.sma(math.abs(src - mid), size) * mult
plot(mid, "Fit", mid > mid[1] ? #089981 : #f23645, 2)
plot(mid + band, "Upper", color.new(#f23645, 30))
plot(mid - band, "Lower", color.new(#089981, 30))
=== Half Trend | Averages
//@version=6
indicator("Half Trend", overlay = true)
amplitude = input.int(2, "Amplitude", minval = 1)
deviation = input.float(2, "Channel width", minval = 0)
var int trend = 0
var int next = 0
var float top = low
var float bottom = high
var float up = 0.0
var float down = 0.0
hi = ta.highest(high, amplitude)
lo = ta.lowest(low, amplitude)
hma = ta.sma(high, amplitude)
lma = ta.sma(low, amplitude)
if next == 1
    top := math.max(lo, top)
    if hma < top and close < nz(low[1], low)
        trend := 1
        next := 0
        bottom := hi
else
    bottom := math.min(hi, bottom)
    if lma > bottom and close > nz(high[1], high)
        trend := 0
        next := 1
        top := lo
flip = trend != trend[1]
if trend == 0
    up := flip ? nz(down[1], up) : math.max(top, nz(up[1], top))
else
    down := flip ? nz(up[1], down) : math.min(bottom, nz(down[1], bottom))
line = trend == 0 ? up : down
tone = trend == 0 ? #2962ff : #f23645
band = deviation * ta.atr(100) / 2
a = plot(line, "Half trend", tone, 2)
b = plot(trend == 0 ? line - band : line + band, "Edge", color.new(tone, 70))
fill(a, b, color.new(tone, 88))
plotshape(flip and trend == 0, "Turns up", shape.triangleup, location.belowbar, #2962ff)
plotshape(flip and trend == 1, "Turns down", shape.triangledown, location.abovebar, #f23645)
alertcondition(flip, "Turn", "Half trend turned on {{ticker}}")
=== Range Filter | Averages
//@version=6
indicator("Range Filter", overlay = true)
length = input.int(100, "Length", minval = 1)
mult = input.float(3, "Width", minval = 0.1, step = 0.1)
src = input.source(close, "Source")
avg = ta.ema(math.abs(src - src[1]), length)
size = ta.ema(avg, length * 2 - 1) * mult
var float f = na
f := na(f) ? src : src > f ? math.max(f, src - nz(size)) : math.min(f, src + nz(size))
var int way = 0
way := f > f[1] ? 1 : f < f[1] ? -1 : way
tone = way > 0 ? #089981 : way < 0 ? #f23645 : #787b86
u = plot(f + size, "Upper", color.new(tone, 60))
plot(f, "Filter", tone, 2)
l = plot(f - size, "Lower", color.new(tone, 60))
fill(u, l, color.new(tone, 90))
=== Volatility Stop | Bands and stops
//@version=6
indicator("Volatility Stop", "VStop", overlay = true)
length = input.int(20, "Length", minval = 2)
mult = input.float(2, "Multiplier", minval = 0.25, step = 0.25)
src = input.source(close, "Source")
var bool up = true
var float top = src
var float bottom = src
var float stop = na
a = nz(ta.atr(length) * mult, ta.tr)
top := math.max(top, src)
bottom := math.min(bottom, src)
stop := nz(up ? math.max(stop, top - a) : math.min(stop, bottom + a), src)
rising = src - stop >= 0
if rising != up
    top := src
    bottom := src
    stop := rising ? top - a : bottom + a
up := rising
plot(stop, "Stop", up ? #009688 : #f44336, 2, plot.style_cross)
=== ATR Trailing Stop | Bands and stops
//@version=6
indicator("ATR Trailing Stop", overlay = true)
length = input.int(10, "Length", minval = 1)
mult = input.float(3, "Multiplier", minval = 0.1, step = 0.1)
gap = ta.atr(length) * mult
var float stop = na
before = nz(stop, close - gap)
stop := close > before and close[1] > before ? math.max(before, close - gap) : close < before and close[1] < before ? math.min(before, close + gap) : close > before ? close - gap : close + gap
long = close > stop
plot(stop, "Stop", long ? #089981 : #f23645, 2)
plotshape(long and not long[1], "Up", shape.triangleup, location.belowbar, #089981)
plotshape(not long and long[1], "Down", shape.triangledown, location.abovebar, #f23645)
alertcondition(long != long[1], "Turn", "The trailing stop of {{ticker}} turned")
=== Linear Regression Channel | Bands and stops
//@version=6
indicator("Linear Regression Channel", overlay = true)
length = input.int(100, "Length", minval = 2, maxval = 1000)
up = input.float(2, "Upper deviation", step = 0.5)
down = input.float(2, "Lower deviation", step = 0.5)
src = input.source(close, "Source")
right = input.bool(true, "Extend right")
end = ta.linreg(src, length, 0)
start = ta.linreg(src, length, length - 1)
fitted = ta.correlation(src, bar_index, length)
if barstate.islast and bar_index >= length
    float sum = 0
    float hi = 0
    for i = 0 to length - 1
        fit = end + (start - end) * i / (length - 1)
        sum += math.pow(src[i] - fit, 2)
    dev = math.sqrt(sum / length)
    x1 = bar_index - length + 1
    ext = right ? extend.right : extend.none
    mid = line.new(x1, start, bar_index, end, extend = ext, color = color.new(#f23645, 0), style = line.style_dashed)
    a = line.new(x1, start + dev * up, bar_index, end + dev * up, extend = ext, color = #2962ff)
    b = line.new(x1, start - dev * down, bar_index, end - dev * down, extend = ext, color = #f23645)
    linefill.new(a, mid, color.new(#2962ff, 85))
    linefill.new(mid, b, color.new(#f23645, 85))
    label.new(x1, start - dev * down, str.tostring(fitted, "0.00"), style = label.style_none, textcolor = #787b86, yloc = yloc.price)
=== Median Band | Bands and stops
//@version=6
indicator("Median Band", overlay = true)
length = input.int(3, "Median length", minval = 1)
atr = input.int(14, "ATR length", minval = 1)
mult = input.float(2, "Multiplier", minval = 0, step = 0.5)
src = input.source(hl2, "Source")
m = ta.median(src, length)
e = ta.ema(m, length)
gap = ta.atr(atr) * mult
p = plot(m, "Median", #ff6d00, 2)
q = plot(e, "Average", color.new(#2962ff, 40))
plot(m + gap, "Upper", color.new(#787b86, 40))
plot(m - gap, "Lower", color.new(#787b86, 40))
fill(p, q, m > e ? color.new(#089981, 70) : color.new(#f23645, 70))
=== Bollinger Bars | Bands and stops
//@version=6
indicator("Bollinger Bars", overlay = true)
length = input.int(20, "Length", minval = 1)
mult = input.float(2, "Deviations", step = 0.5)
[m, u, l] = ta.bb(close, length, mult)
plotcandle(open, high, low, close, "Bars", close > u ? #00e676 : close < l ? #ff1744 : close > open ? color.new(#089981, 40) : color.new(#f23645, 40), #787b86, bordercolor = color.new(#787b86, 100))
plot(u, "Upper", color.new(#2962ff, 40))
plot(l, "Lower", color.new(#2962ff, 40))
=== Fibonacci Bollinger Bands | Bands and stops
//@version=6
indicator("Fibonacci Bollinger Bands", overlay = true)
length = input.int(200, "Length", minval = 1)
mult = input.float(3, "Deviations", minval = 0.1, step = 0.5)
src = input.source(hlc3, "Source")
m = ta.vwma(src, length)
d = mult * ta.stdev(src, length)
plot(m, "Basis", #e040fb, 2)
plot(m + 0.236 * d, "0.236", color.new(#787b86, 40))
plot(m + 0.382 * d, "0.382", color.new(#787b86, 40))
plot(m + 0.5 * d, "0.5", color.new(#787b86, 40))
plot(m + 0.618 * d, "0.618", color.new(#787b86, 40))
plot(m + d, "1", #f23645, 2)
plot(m - 0.236 * d, "-0.236", color.new(#787b86, 40))
plot(m - 0.382 * d, "-0.382", color.new(#787b86, 40))
plot(m - 0.5 * d, "-0.5", color.new(#787b86, 40))
plot(m - 0.618 * d, "-0.618", color.new(#787b86, 40))
plot(m - d, "-1", #089981, 2)
=== Trailing High and Low | Bands and stops
//@version=6
indicator("Trailing High and Low", overlay = true)
a = input.int(20, "Entry length", minval = 1)
b = input.int(10, "Exit length", minval = 1)
u = plot(ta.highest(a)[1], "Highest", #2962ff)
l = plot(ta.lowest(a)[1], "Lowest", #2962ff)
plot(ta.lowest(b)[1], "Exit long", color.new(#f23645, 40), style = plot.style_stepline)
plot(ta.highest(b)[1], "Exit short", color.new(#089981, 40), style = plot.style_stepline)
fill(u, l, color.new(#2962ff, 94))
`;
