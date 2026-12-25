export default String.raw`
=== Candle Patterns | Patterns
//@version=6
indicator("Candle Patterns", overlay = true, max_labels_count = 500)
trendBy = input.string("Average", "Trend by", options = ["Average", "Two averages", "None"])
length = input.int(50, "Average", minval = 1)
bulls = input.bool(true, "Bullish")
bears = input.bool(true, "Bearish")
others = input.bool(false, "Undecided")
s = ta.sma(close, length)
s2 = ta.sma(close, length * 4)
upT = trendBy == "None" or (trendBy == "Average" ? close > s : close > s and s > s2)
downT = trendBy == "None" or (trendBy == "Average" ? close < s : close < s and s < s2)
hi = math.max(open, close)
lo = math.min(open, close)
body = hi - lo
avg = ta.ema(body, 14)
small = body < avg
long = body > avg
top = high - hi
tail = lo - low
range = high - low
white = close > open
black = close < open
mid = (hi + lo) / 2
doji = range > 0 and body <= range * 0.05
mark(on, name, word, side) =>
    if on
        tone = side > 0 ? #089981 : side < 0 ? #f23645 : #787b86
        label.new(bar_index, 0, word, yloc = side < 0 ? yloc.abovebar : yloc.belowbar, style = side < 0 ? label.style_label_down : label.style_label_up, color = color.new(tone, 20), textcolor = color.white, size = size.tiny, tooltip = name)
    0
hammer = small and body > 0 and lo > hl2 and tail >= 2 * body and top <= range * 0.05
star = small and body > 0 and hi < hl2 and top >= 2 * body and tail <= range * 0.05
engulfUp = white and long and black[1] and small[1] and close >= open[1] and open <= close[1] and (close > open[1] or open < close[1])
engulfDown = black and long and white[1] and small[1] and close <= open[1] and open >= close[1] and (close < open[1] or open > close[1])
haramiUp = long[1] and black[1] and white and small and high <= hi[1] and low >= lo[1]
haramiDown = long[1] and white[1] and black and small and high <= hi[1] and low >= lo[1]
morning = long[2] and small[1] and long and black[2] and hi[1] < lo[2] and white and hi >= mid[2] and hi < hi[2]
evening = long[2] and small[1] and long and white[2] and lo[1] > hi[2] and black and lo <= mid[2] and lo > lo[2]
soldiers = long and long[1] and long[2] and white and white[1] and white[2] and close > close[1] and close[1] > close[2] and open < close[1] and open > open[1] and open[1] < close[2] and open[1] > open[2] and top < range * 0.05 + body * 0.1
crows = long and long[1] and long[2] and black and black[1] and black[2] and close < close[1] and close[1] < close[2] and open > close[1] and open < open[1] and open[1] > close[2] and open[1] < open[2] and tail < range * 0.05 + body * 0.1
piercing = black[1] and long[1] and white and open <= low[1] and close > mid[1] and close < open[1]
cloud = white[1] and long[1] and black and open >= high[1] and close < mid[1] and close > open[1]
near = math.abs(low - low[1]) <= avg * 0.05
nearTop = math.abs(high - high[1]) <= avg * 0.05
tweezBottom = near and black[1] and white and long[1]
tweezTop = nearTop and white[1] and black and long[1]
kickUp = long[1] and black[1] and top[1] <= range[1] * 0.05 and tail[1] <= range[1] * 0.05 and white and long and top <= range * 0.05 and tail <= range * 0.05 and low > high[1]
kickDown = long[1] and white[1] and top[1] <= range[1] * 0.05 and tail[1] <= range[1] * 0.05 and black and long and top <= range * 0.05 and tail <= range * 0.05 and high < low[1]
marubozu = long and top <= body * 0.05 and tail <= body * 0.05
spin = small and body > 0 and top >= range * 0.34 and tail >= range * 0.34 and not doji
risingThree = long[4] and white[4] and small[3] and black[3] and small[2] and black[2] and small[1] and black[1] and low[1] > low[4] and high[3] < high[4] and long and white and close > close[4]
fallingThree = long[4] and black[4] and small[3] and white[3] and small[2] and white[2] and small[1] and white[1] and high[1] < high[4] and low[3] > low[4] and long and black and close < close[4]
inside = high < high[1] and low > low[1]
mark(bulls and downT and hammer, "Hammer: a small body with a long lower shadow after a fall", "H", 1)
mark(bears and upT and hammer, "Hanging man: a small body with a long lower shadow after a rise", "HM", -1)
mark(bulls and downT and star, "Inverted hammer: a small body with a long upper shadow after a fall", "IH", 1)
mark(bears and upT and star, "Shooting star: a small body with a long upper shadow after a rise", "SS", -1)
mark(bulls and downT and engulfUp, "Bullish engulfing", "BE", 1)
mark(bears and upT and engulfDown, "Bearish engulfing", "BE", -1)
mark(bulls and downT[1] and haramiUp, "Bullish harami", "BH", 1)
mark(bears and upT[1] and haramiDown, "Bearish harami", "BH", -1)
mark(bulls and downT and morning, "Morning star", "MS", 1)
mark(bears and upT and evening, "Evening star", "ES", -1)
mark(bulls and soldiers, "Three white soldiers", "3WS", 1)
mark(bears and crows, "Three black crows", "3BC", -1)
mark(bulls and downT[1] and piercing, "Piercing line", "P", 1)
mark(bears and upT[1] and cloud, "Dark cloud cover", "DCC", -1)
mark(bulls and downT[1] and tweezBottom, "Tweezer bottom", "TB", 1)
mark(bears and upT[1] and tweezTop, "Tweezer top", "TT", -1)
mark(bulls and kickUp, "Bullish kicker", "K", 1)
mark(bears and kickDown, "Bearish kicker", "K", -1)
mark(bulls and upT and risingThree, "Rising three methods", "RTM", 1)
mark(bears and downT and fallingThree, "Falling three methods", "FTM", -1)
mark(bulls and marubozu and white, "White marubozu", "M", 1)
mark(bears and marubozu and black, "Black marubozu", "M", -1)
mark(others and doji and tail >= range * 0.6, "Dragonfly doji", "D", 1)
mark(others and doji and top >= range * 0.6, "Gravestone doji", "D", -1)
mark(others and doji and tail < range * 0.6 and top < range * 0.6, "Doji", "D", 0)
mark(others and spin, "Spinning top", "ST", 0)
mark(others and inside, "Inside bar", "IB", 0)
up = hammer and downT or engulfUp and downT or haramiUp and downT[1] or morning and downT or soldiers or piercing and downT[1] or tweezBottom and downT[1] or kickUp
dn = star and upT or engulfDown and upT or haramiDown and upT[1] or evening and upT or crows or cloud and upT[1] or tweezTop and upT[1] or kickDown
alertcondition(up, "Bullish pattern", "A bullish candle pattern on {{ticker}}")
alertcondition(dn, "Bearish pattern", "A bearish candle pattern on {{ticker}}")
=== Chart Patterns | Patterns
//@version=6
indicator("Chart Patterns", overlay = true, max_lines_count = 300, max_labels_count = 100, max_polylines_count = 60)
depth = input.int(6, "Bars on each side of a turn", minval = 2)
near = input.float(0.6, "Equal within, times ATR", minval = 0.05, step = 0.05)
doubles = input.bool(true, "Double tops and bottoms")
heads = input.bool(true, "Head and shoulders")
wedges = input.bool(true, "Triangles and wedges")
a = nz(ta.atr(50), high - low)
h = ta.pivothigh(depth, depth)
l = ta.pivotlow(depth, depth)
var array<chart.point> t = array.new<chart.point>()
type Side
    int way = 0
var Side side = Side.new()
put(p, w) =>
    x = bar_index - depth
    if side.way == w and t.size() > 0
        if w * (p - t.last().price) > 0
            t.pop()
            t.push(chart.point.from_index(x, p))
            true
        else
            false
    else
        t.push(chart.point.from_index(x, p))
        side.way := w
        if t.size() > 8
            t.shift()
        true
fresh = false
if not na(h)
    fresh := put(h, 1)
if not na(l)
    fresh := put(l, -1) or fresh
y(i) => t.get(t.size() - 1 - i).price
x(i) => t.get(t.size() - 1 - i).index
draw(n, name, tone, up) =>
    pts = array.new<chart.point>()
    for i = n - 1 to 0
        pts.push(t.get(t.size() - 1 - i))
    polyline.new(pts, line_color = tone, line_width = 2, fill_color = color.new(tone, 90))
    label.new(x(0), y(0), name, style = up ? label.style_label_up : label.style_label_down, color = tone, textcolor = color.white, size = size.small)
    0
bool seen = false
if fresh and t.size() >= 6
    g = a * near
    if doubles and math.abs(y(0) - y(2)) < g and math.abs(y(0) - y(1)) > a * 2
        seen := true
        if side.way == 1 and y(1) > y(3)
            draw(4, "Double top", #f23645, false)
        else if side.way == -1 and y(1) < y(3)
            draw(4, "Double bottom", #089981, true)
    if heads and math.abs(y(0) - y(4)) < g * 1.6 and math.abs(y(1) - y(3)) < g * 1.6
        if side.way == 1 and y(2) > y(0) + g and y(2) > y(4) + g
            draw(6, "Head and shoulders", #f23645, false)
            seen := true
        if side.way == -1 and y(2) < y(0) - g and y(2) < y(4) - g
            draw(6, "Inverse head and shoulders", #089981, true)
            seen := true
    if wedges and math.abs(y(4) - y(3)) > 1.6 * math.abs(y(1) - y(0)) and math.abs(y(4) - y(3)) > a * 2
        s1 = (y(0) - y(4)) / (x(0) - x(4))
        s2 = (y(1) - y(3)) / (x(1) - x(3))
        top = side.way == 1 ? s1 : s2
        bot = side.way == 1 ? s2 : s1
        flat = a * 0.03
        name = math.abs(top) < flat and bot > flat ? "Ascending triangle" : math.abs(bot) < flat and top < -flat ? "Descending triangle" : top < -flat and bot > flat ? "Triangle" : top > flat and bot > top ? "Rising wedge" : bot < -flat and top < bot ? "Falling wedge" : ""
        if name != ""
            line.new(x(4), y(4), x(0), y(0), color = #2962ff, width = 2)
            line.new(x(3), y(3), x(1), y(1), color = #2962ff, width = 2)
            label.new(x(0), y(0), name, style = side.way == 1 ? label.style_label_down : label.style_label_up, color = #2962ff, textcolor = color.white, size = size.small)
            seen := true
alertcondition(seen, "Pattern", "A chart pattern on {{ticker}}")
=== Harmonic Patterns | Patterns
//@version=6
indicator("Harmonic Patterns", overlay = true, max_polylines_count = 60, max_labels_count = 60)
depth = input.int(6, "Bars on each side of a turn", minval = 2)
slack = input.float(8, "Ratios within, percent", minval = 1, maxval = 30)
h = ta.pivothigh(depth, depth)
l = ta.pivotlow(depth, depth)
var array<chart.point> t = array.new<chart.point>()
type Side
    int way = 0
var Side side = Side.new()
put(p, w) =>
    x = bar_index - depth
    if side.way == w and t.size() > 0
        if w * (p - t.last().price) > 0
            t.pop()
            t.push(chart.point.from_index(x, p))
            true
        else
            false
    else
        t.push(chart.point.from_index(x, p))
        side.way := w
        if t.size() > 6
            t.shift()
        true
fresh = false
if not na(h)
    fresh := put(h, 1)
if not na(l)
    fresh := put(l, -1) or fresh
in(v, a, b) => v >= a * (1 - slack / 100) and v <= b * (1 + slack / 100)
if fresh and t.size() >= 5
    n = t.size()
    X = t.get(n - 5).price
    A = t.get(n - 4).price
    B = t.get(n - 3).price
    C = t.get(n - 2).price
    D = t.get(n - 1).price
    ab = math.abs(B - A) / math.abs(A - X)
    bc = math.abs(C - B) / math.abs(B - A)
    cd = math.abs(D - C) / math.abs(C - B)
    ad = math.abs(D - A) / math.abs(A - X)
    name = not in(bc, 0.382, 0.886) ? "" : in(ab, 0.618, 0.618) and in(ad, 0.786, 0.786) and in(cd, 1.272, 1.618) ? "Gartley" : in(ab, 0.382, 0.5) and in(ad, 0.886, 0.886) and in(cd, 1.618, 2.618) ? "Bat" : in(ab, 0.786, 0.786) and in(ad, 1.272, 1.618) and in(cd, 1.618, 2.618) ? "Butterfly" : in(ab, 0.382, 0.618) and in(ad, 1.618, 1.618) and in(cd, 2.24, 3.618) ? "Crab" : ""
    if name != ""
        up = D < C
        tone = up ? #089981 : #f23645
        pts = array.new<chart.point>()
        for i = n - 5 to n - 1
            pts.push(t.get(i))
        polyline.new(pts, line_color = tone, line_width = 2, fill_color = color.new(tone, 85))
        label.new(t.last().index, D, name, style = up ? label.style_label_up : label.style_label_down, color = tone, textcolor = color.white, size = size.small)
=== Consecutive Bars | Patterns
//@version=6
indicator("Consecutive Bars", overlay = true)
n = input.int(3, "Bars in a row", minval = 2)
back = input.int(4, "Compared with the close so many bars before", minval = 1)
var int up = 0
var int down = 0
up := close > close[back] ? up + 1 : 0
down := close < close[back] ? down + 1 : 0
plotshape(down == 9, "Buy setup", shape.triangleup, location.belowbar, #089981, text = "9")
plotshape(up == 9, "Sell setup", shape.triangledown, location.abovebar, #f23645, text = "9")
barcolor(up >= n and up < 9 ? color.new(#089981, 40) : down >= n and down < 9 ? color.new(#f23645, 40) : na)
alertcondition(down == 9 or up == 9, "Nine in a row", "{{ticker}} finished a count of nine")
`;
