export default String.raw`
=== Swing Highs and Lows | Price levels
//@version=6
indicator("Swing Highs and Lows", overlay = true, max_labels_count = 500)
left = input.int(10, "Bars to the left", minval = 1)
right = input.int(10, "Bars to the right", minval = 1)
h = ta.pivothigh(left, right)
l = ta.pivotlow(left, right)
if not na(h)
    label.new(bar_index - right, h, str.tostring(h, format.mintick), style = label.style_none, textcolor = #f23645, yloc = yloc.abovebar, size = size.small)
if not na(l)
    label.new(bar_index - right, l, str.tostring(l, format.mintick), style = label.style_none, textcolor = #089981, yloc = yloc.belowbar, size = size.small)
=== Support and Resistance | Price levels
//@version=6
indicator("Support and Resistance", overlay = true, max_boxes_count = 40, max_labels_count = 40)
side = input.int(12, "Bars on each side of a turn", minval = 2)
back = input.int(500, "Bars looked at", minval = 50)
wide = input.float(0.6, "Zone, times ATR", minval = 0.05, step = 0.05)
least = input.int(2, "Fewest touches", minval = 1)
most = input.int(8, "Most zones", minval = 1, maxval = 20)
a = ta.atr(200)
h = ta.pivothigh(side, side)
l = ta.pivotlow(side, side)
var float[] at = array.new<float>()
var int[] when = array.new<int>()
if not na(h)
    at.push(h)
    when.push(bar_index - side)
if not na(l)
    at.push(l)
    when.push(bar_index - side)
while when.size() > 0 and when.get(0) < bar_index - back
    when.shift()
    at.shift()
if barstate.islast and at.size() > 0
    zone = nz(a, ta.tr) * wide
    used = array.new<bool>(at.size(), false)
    int drawn = 0
    while drawn < most
        int best = -1
        int count = 0
        for i = 0 to at.size() - 1
            if not used.get(i)
                int n = 0
                for j = 0 to at.size() - 1
                    if not used.get(j) and math.abs(at.get(j) - at.get(i)) <= zone
                        n += 1
                if n > count
                    count := n
                    best := i
        if best < 0 or count < least
            break
        float sum = 0
        int first = bar_index
        base = at.get(best)
        for j = 0 to at.size() - 1
            if not used.get(j) and math.abs(at.get(j) - base) <= zone
                sum += at.get(j)
                first := math.min(first, when.get(j))
                used.set(j, true)
        mid = sum / count
        tone = mid > close ? #f23645 : #089981
        box.new(first, mid + zone / 2, bar_index + 1, mid - zone / 2, color.new(tone, 60), bgcolor = color.new(tone, 86), extend = extend.right)
        label.new(bar_index + 6, mid, str.tostring(mid, format.mintick) + "  " + str.tostring(count) + "x", style = label.style_none, textcolor = tone, size = size.small)
        drawn += 1
=== Trend Lines | Price levels
//@version=6
indicator("Trend Lines", overlay = true, max_lines_count = 60)
side = input.int(10, "Bars on each side of a turn", minval = 2)
keep = input.int(3, "Lines on each side", minval = 1, maxval = 10)
broken = input.bool(true, "Broken lines too")
h = ta.pivothigh(side, side)
l = ta.pivotlow(side, side)
type Trend
    line l
    bool up
    bool alive
var array<Trend> lines = array.new<Trend>()
var float ph = na
var int pi = na
var float pl = na
var int li = na
add(x1, y1, x2, y2, up) =>
    lines.push(Trend.new(line.new(x1, y1, x2, y2, extend = extend.right, color = up ? #089981 : #f23645, width = 2), up, true))
    int n = 0
    for i = lines.size() - 1 to 0
        t = lines.get(i)
        if t.up == up
            n += 1
            if n > keep
                line.delete(t.l)
                lines.remove(i)
if not na(h)
    if not na(ph) and h < ph
        add(pi, ph, bar_index - side, h, false)
    ph := h
    pi := bar_index - side
if not na(l)
    if not na(pl) and l > pl
        add(li, pl, bar_index - side, l, true)
    pl := l
    li := bar_index - side
bool cut = false
if lines.size() > 0
    for i = lines.size() - 1 to 0
        t = lines.get(i)
        y = line.get_price(t.l, bar_index)
        if t.alive and (t.up ? close < y : close > y)
            cut := true
            if broken
                t.alive := false
                t.l.set_extend(extend.none)
                t.l.set_xy2(bar_index, y)
                t.l.set_style(line.style_dashed)
            else
                line.delete(t.l)
                lines.remove(i)
alertcondition(cut, "Line broken", "{{ticker}} closed through a trend line")
=== Auto Fibonacci Retracement | Price levels
//@version=6
indicator("Auto Fibonacci Retracement", overlay = true, max_lines_count = 30, max_labels_count = 30)
depth = input.int(10, "Bars on each side of a turn", minval = 2)
size = input.float(3, "Smallest move, times ATR", minval = 0, step = 0.5)
right = input.bool(true, "Extend right")
flip = input.bool(false, "Turned over")
l1 = input.float(0.236, "Level 1", inline = "1")
l2 = input.float(0.382, "Level 2", inline = "1")
l3 = input.float(0.5, "Level 3", inline = "2")
l4 = input.float(0.618, "Level 4", inline = "2")
l5 = input.float(0.786, "Level 5", inline = "3")
l6 = input.float(1.618, "Level 6", inline = "3")
a = ta.atr(10)
h = ta.pivothigh(depth, depth)
l = ta.pivotlow(depth, depth)
type Leg
    int x1
    float y1
    int x2
    float y2
    int way = 0
var Leg z = Leg.new()
turn(p, i, w) =>
    if z.way == w
        if w * (p - z.y2) > 0
            z.x2 := i
            z.y2 := p
    else if na(z.y2) or math.abs(p - z.y2) >= nz(a) * size
        z.x1 := z.x2
        z.y1 := z.y2
        z.x2 := i
        z.y2 := p
        z.way := w
    0
if not na(h)
    turn(h, bar_index - depth, 1)
if not na(l)
    turn(l, bar_index - depth, -1)
draw(v, tone) =>
    y = flip ? z.y1 + (z.y2 - z.y1) * v : z.y2 + (z.y1 - z.y2) * v
    line.new(z.x1, y, bar_index, y, extend = right ? extend.right : extend.none, color = tone)
    label.new(z.x1, y, str.tostring(v) + "  " + str.tostring(y, format.mintick), style = label.style_label_right, color = color.new(tone, 100), textcolor = tone, size = size.small)
    y
if barstate.islast and not na(z.y1)
    line.new(z.x1, z.y1, z.x2, z.y2, color = #787b86, style = line.style_dashed)
    draw(0, #787b86)
    draw(l1, #f23645)
    draw(l2, #ff9800)
    draw(l3, #4caf50)
    draw(l4, #089981)
    draw(l5, #00bcd4)
    draw(1, #787b86)
    draw(l6, #2962ff)
=== Auto Fibonacci Extension | Price levels
//@version=6
indicator("Auto Fibonacci Extension", overlay = true, max_lines_count = 30, max_labels_count = 30)
depth = input.int(10, "Bars on each side of a turn", minval = 2)
var array<chart.point> turns = array.new<chart.point>()
var array<int> way = array.new<int>(1, 0)
h = ta.pivothigh(depth, depth)
l = ta.pivotlow(depth, depth)
put(p, i, w) =>
    if way.get(0) == w and turns.size() > 0
        if w * (p - turns.last().price) > 0
            turns.pop()
            turns.push(chart.point.from_index(i, p))
    else
        turns.push(chart.point.from_index(i, p))
        way.set(0, w)
    if turns.size() > 5
        turns.shift()
    0
if not na(h)
    put(h, bar_index - depth, 1)
if not na(l)
    put(l, bar_index - depth, -1)
if barstate.islast and turns.size() >= 3
    n = turns.size()
    a = turns.get(n - 3)
    b = turns.get(n - 2)
    c = turns.get(n - 1)
    line.new(a.index, a.price, b.index, b.price, color = #787b86, style = line.style_dashed)
    line.new(b.index, b.price, c.index, c.price, color = #787b86, style = line.style_dashed)
    for v in array.from(0, 0.382, 0.618, 1, 1.272, 1.618, 2, 2.618)
        y = c.price + (b.price - a.price) * v
        tone = v < 1 ? #ff9800 : v < 1.6 ? #089981 : #2962ff
        line.new(c.index, y, bar_index, y, extend = extend.right, color = tone)
        label.new(c.index, y, str.tostring(v) + "  " + str.tostring(y, format.mintick), style = label.style_label_right, color = color.new(tone, 100), textcolor = tone, size = size.small)
=== Auto Pitchfork | Price levels
//@version=6
indicator("Auto Pitchfork", overlay = true, max_lines_count = 20)
depth = input.int(10, "Bars on each side of a turn", minval = 2)
kind = input.string("Andrews", "Kind", options = ["Andrews", "Schiff", "Modified Schiff"])
var array<chart.point> turns = array.new<chart.point>()
var array<int> way = array.new<int>(1, 0)
h = ta.pivothigh(depth, depth)
l = ta.pivotlow(depth, depth)
put(p, i, w) =>
    if way.get(0) == w and turns.size() > 0
        if w * (p - turns.last().price) > 0
            turns.pop()
            turns.push(chart.point.from_index(i, p))
    else
        turns.push(chart.point.from_index(i, p))
        way.set(0, w)
    if turns.size() > 5
        turns.shift()
    0
if not na(h)
    put(h, bar_index - depth, 1)
if not na(l)
    put(l, bar_index - depth, -1)
if barstate.islast and turns.size() >= 3
    n = turns.size()
    a = turns.get(n - 3)
    b = turns.get(n - 2)
    c = turns.get(n - 1)
    ax = kind == "Modified Schiff" ? math.round((a.index + b.index) / 2) : a.index
    ay = kind == "Andrews" ? a.price : (a.price + b.price) / 2
    mx = math.round((b.index + c.index) / 2)
    my = (b.price + c.price) / 2
    k = mx == ax ? 0 : (my - ay) / (mx - ax)
    x = bar_index
    m = line.new(ax, ay, x, ay + k * (x - ax), extend = extend.right, color = #f23645, width = 2)
    for v in array.from(0.5, 1.0)
        u = line.new(mx + math.round((b.index - mx) * v), my + (b.price - my) * v, x, my + (b.price - my) * v + k * (x - mx - math.round((b.index - mx) * v)), extend = extend.right, color = v == 1 ? #2962ff : #4caf50)
        d = line.new(mx + math.round((c.index - mx) * v), my + (c.price - my) * v, x, my + (c.price - my) * v + k * (x - mx - math.round((c.index - mx) * v)), extend = extend.right, color = v == 1 ? #2962ff : #4caf50)
        linefill.new(u, d, color.new(v == 1 ? #2962ff : #4caf50, 92))
=== Market Structure | Smart money
//@version=6
indicator("Market Structure", overlay = true, max_lines_count = 300, max_labels_count = 300)
side = input.int(5, "Bars on each side of a turn", minval = 1)
marks = input.bool(true, "HH, HL, LH and LL")
paint = input.bool(false, "Colour bars by trend")
h = ta.pivothigh(side, side)
l = ta.pivotlow(side, side)
var float top = na
var int topAt = na
var bool topOpen = false
var float bottom = na
var int bottomAt = na
var bool bottomOpen = false
var int trend = 0
if not na(h)
    if marks
        label.new(bar_index - side, h, na(top) or h > top ? "HH" : "LH", style = label.style_none, textcolor = #787b86, yloc = yloc.abovebar, size = size.tiny)
    top := h
    topAt := bar_index - side
    topOpen := true
if not na(l)
    if marks
        label.new(bar_index - side, l, na(bottom) or l < bottom ? "LL" : "HL", style = label.style_none, textcolor = #787b86, yloc = yloc.belowbar, size = size.tiny)
    bottom := l
    bottomAt := bar_index - side
    bottomOpen := true
bool bos = false
bool choch = false
if topOpen and close > top
    turned = trend < 0
    line.new(topAt, top, bar_index, top, color = #089981, style = turned ? line.style_solid : line.style_dashed)
    label.new(math.round((topAt + bar_index) / 2), top, turned ? "CHoCH" : "BOS", style = label.style_label_down, color = color.new(#089981, 100), textcolor = #089981, size = size.tiny)
    topOpen := false
    trend := 1
    bos := not turned
    choch := turned
if bottomOpen and close < bottom
    turned = trend > 0
    line.new(bottomAt, bottom, bar_index, bottom, color = #f23645, style = turned ? line.style_solid : line.style_dashed)
    label.new(math.round((bottomAt + bar_index) / 2), bottom, turned ? "CHoCH" : "BOS", style = label.style_label_up, color = color.new(#f23645, 100), textcolor = #f23645, size = size.tiny)
    bottomOpen := false
    trend := -1
    bos := bos or not turned
    choch := choch or turned
barcolor(paint ? trend > 0 ? #089981 : trend < 0 ? #f23645 : na : na)
alertcondition(bos, "Break of structure", "{{ticker}} broke its structure")
alertcondition(choch, "Change of character", "{{ticker}} changed character")
=== Order Blocks | Smart money
//@version=6
indicator("Order Blocks", overlay = true, max_boxes_count = 200)
side = input.int(7, "Bars on each side of a turn", minval = 1)
keep = input.int(5, "Blocks on each side", minval = 1, maxval = 30)
body = input.bool(false, "Bodies only")
gone = input.string("Close", "Ends when touched by", options = ["Close", "Wick"])
h = ta.pivothigh(side, side)
l = ta.pivotlow(side, side)
type Block
    box b
    bool up
var array<Block> blocks = array.new<Block>()
var float top = na
var int topAt = na
var float bottom = na
var int bottomAt = na
if not na(h)
    top := h
    topAt := bar_index - side
if not na(l)
    bottom := l
    bottomAt := bar_index - side
add(from, up) =>
    int at = 0
    float best = up ? 1e18 : -1e18
    for i = 1 to math.min(400, bar_index - from)
        if up and low[i] < best
            best := low[i]
            at := i
        if not up and high[i] > best
            best := high[i]
            at := i
    hi = body ? math.max(open[at], close[at]) : high[at]
    lo = body ? math.min(open[at], close[at]) : low[at]
    tone = up ? #2962ff : #f23645
    blocks.push(Block.new(box.new(bar_index - at, hi, bar_index, lo, color.new(tone, 50), bgcolor = color.new(tone, 80), extend = extend.right), up))
    int n = 0
    for i = blocks.size() - 1 to 0
        if blocks.get(i).up == up
            n += 1
            if n > keep
                box.delete(blocks.get(i).b)
                blocks.remove(i)
    0
if not na(top) and close > top
    add(topAt, true)
    top := na
if not na(bottom) and close < bottom
    add(bottomAt, false)
    bottom := na
bool hit = false
if blocks.size() > 0
    for i = blocks.size() - 1 to 0
        b = blocks.get(i)
        if b.up ? (gone == "Close" ? close : low) < b.b.get_bottom() : (gone == "Close" ? close : high) > b.b.get_top()
            box.delete(b.b)
            blocks.remove(i)
            hit := true
alertcondition(hit, "Block broken", "{{ticker}} went through an order block")
=== Fair Value Gaps | Smart money
//@version=6
indicator("Fair Value Gaps", overlay = true, max_boxes_count = 400)
least = input.float(0.25, "Smallest, times ATR", minval = 0, step = 0.05)
keep = input.int(30, "Most kept open", minval = 1, maxval = 200)
half = input.bool(false, "Closed at half")
filled = input.bool(false, "Filled ones stay")
a = nz(ta.atr(50), high - low)
type Gap
    box b
    bool up
    float top
    float bottom
var array<Gap> gaps = array.new<Gap>()
up = low > high[2] and close[1] > high[2] and low - high[2] > a * least
down = high < low[2] and close[1] < low[2] and low[2] - high > a * least
if up
    gaps.push(Gap.new(box.new(bar_index - 1, low, bar_index, high[2], na, bgcolor = color.new(#089981, 78), extend = extend.right), true, low, high[2]))
if down
    gaps.push(Gap.new(box.new(bar_index - 1, low[2], bar_index, high, na, bgcolor = color.new(#f23645, 78), extend = extend.right), false, low[2], high))
if gaps.size() > keep
    box.delete(gaps.shift().b)
if gaps.size() > 0
    for i = gaps.size() - 1 to 0
        g = gaps.get(i)
        mid = half ? (g.top + g.bottom) / 2 : g.up ? g.bottom : g.top
        if g.up ? low <= mid : high >= mid
            if filled
                g.b.set_extend(extend.none)
                g.b.set_right(bar_index)
                g.b.set_bgcolor(color.new(#787b86, 88))
            else
                box.delete(g.b)
            gaps.remove(i)
alertcondition(up or down, "New gap", "{{ticker}} left a fair value gap")
=== Liquidity Sweeps | Smart money
//@version=6
indicator("Liquidity Sweeps", overlay = true, max_lines_count = 300, max_labels_count = 200)
side = input.int(10, "Bars on each side of a turn", minval = 1)
keep = input.int(8, "Levels on each side", minval = 1, maxval = 40)
type Level
    line l
    float y
    bool top
var array<Level> levels = array.new<Level>()
h = ta.pivothigh(side, side)
l = ta.pivotlow(side, side)
add(y, top) =>
    levels.push(Level.new(line.new(bar_index - side, y, bar_index, y, extend = extend.right, color = color.new(top ? #f23645 : #089981, 40), style = line.style_dotted), y, top))
    int n = 0
    for i = levels.size() - 1 to 0
        if levels.get(i).top == top
            n += 1
            if n > keep
                line.delete(levels.get(i).l)
                levels.remove(i)
    0
if not na(h)
    add(h, true)
if not na(l)
    add(l, false)
bool swept = false
if levels.size() > 0
    for i = levels.size() - 1 to 0
        v = levels.get(i)
        if v.top ? high > v.y : low < v.y
            back = v.top ? close < v.y : close > v.y
            v.l.set_extend(extend.none)
            v.l.set_x2(bar_index)
            if back
                swept := true
                label.new(bar_index, v.top ? high : low, "x", style = v.top ? label.style_label_down : label.style_label_up, color = v.top ? #f23645 : #089981, textcolor = color.white, size = size.tiny)
            levels.remove(i)
alertcondition(swept, "Sweep", "{{ticker}} took a level and closed back inside")
=== Premium and Discount | Smart money
//@version=6
indicator("Premium and Discount", overlay = true)
length = input.int(100, "Bars back", minval = 5)
h = ta.highest(length)
l = ta.lowest(length)
m = (h + l) / 2
a = plot(h, "High", #f23645)
b = plot(m, "Middle", #787b86)
c = plot(l, "Low", #089981)
fill(a, b, h, m, color.new(#f23645, 75), color.new(#f23645, 100))
fill(b, c, m, l, color.new(#089981, 100), color.new(#089981, 75))
=== Key Levels of Earlier Periods | Price levels
//@version=6
indicator("Key Levels of Earlier Periods", "Key levels", overlay = true, max_lines_count = 40, max_labels_count = 40)
day = input.bool(true, "Day before")
week = input.bool(true, "Week before")
month = input.bool(true, "Month before")
opens = input.bool(true, "This period's opens")
draw(tf, name, tone, on) =>
    [h, l, c] = request.security(syminfo.tickerid, tf, [high[1], low[1], close[1]], lookahead = barmerge.lookahead_on)
    [o, t] = request.security(syminfo.tickerid, tf, [open, time], lookahead = barmerge.lookahead_on)
    if barstate.islast and on
        put(h, name + " high", tone, t)
        put(l, name + " low", tone, t)
        if opens
            put(o, name + " open", color.new(tone, 40), t)
    c
put(y, name, tone, t) =>
    if not na(y)
        line.new(t, y, time_close, y, xloc = xloc.bar_time, extend = extend.right, color = tone)
        label.new(bar_index + 4, y, name, style = label.style_none, textcolor = tone, size = size.small)
    0
draw("D", "Day", #2962ff, day and timeframe.isintraday)
draw("W", "Week", #ff9800, week and not timeframe.isweekly and not timeframe.ismonthly)
draw("M", "Month", #7e57c2, month and not timeframe.ismonthly)
=== Gaps | Price levels
//@version=6
indicator("Gaps", overlay = true, max_boxes_count = 200)
least = input.float(1, "Smallest, percent", minval = 0, step = 0.25)
keep = input.int(15, "Most drawn", minval = 1, maxval = 100)
closed = input.bool(false, "Filled ones too")
type Gap
    box b
    float top
    float bottom
    bool up
    bool open
var array<Gap> gaps = array.new<Gap>()
up = low > high[1] and 100 * (low / high[1] - 1) >= least
down = high < low[1] and 100 * (low[1] / high - 1) >= least
if up or down
    t = up ? low : low[1]
    b = up ? high[1] : high
    gaps.push(Gap.new(box.new(bar_index - 1, t, bar_index, b, color.new(up ? #089981 : #f23645, 50), bgcolor = color.new(up ? #089981 : #f23645, 80), extend = extend.right), t, b, up, true))
    if gaps.size() > keep
        box.delete(gaps.shift().b)
if gaps.size() > 0
    for i = gaps.size() - 1 to 0
        g = gaps.get(i)
        if g.open and (g.up ? low < g.top : high > g.bottom)
            if g.up ? low <= g.bottom : high >= g.top
                g.open := false
                if closed
                    g.b.set_extend(extend.none)
                    g.b.set_right(bar_index)
                else
                    box.delete(g.b)
                    gaps.remove(i)
            else if g.up
                g.top := low
                g.b.set_top(low)
            else
                g.bottom := high
                g.b.set_bottom(high)
=== Opening Range | Sessions and time
//@version=6
indicator("Opening Range", overlay = true)
minutes = input.int(30, "Minutes", minval = 1)
ext = input.bool(true, "Targets")
var float h = na
var float l = na
var int start = na
if session.isfirstbar_regular
    h := high
    l := low
    start := time
inside = not na(start) and time < start + minutes * 60000
if inside
    h := math.max(h, high)
    l := math.min(l, low)
on = timeframe.isintraday and not na(h)
a = plot(on ? h : na, "High", #089981, 1, plot.style_linebr)
b = plot(on ? l : na, "Low", #f23645, 1, plot.style_linebr)
fill(a, b, inside ? color.new(#2962ff, 75) : color.new(#2962ff, 93))
plot(on and ext and not inside ? h + (h - l) : na, "Target up", color.new(#089981, 50), 1, plot.style_linebr)
plot(on and ext and not inside ? l - (h - l) : na, "Target down", color.new(#f23645, 50), 1, plot.style_linebr)
up = ta.crossover(close, h)
down = ta.crossunder(close, l)
alertcondition(on and not inside and up, "Up", "{{ticker}} closed above its opening range")
alertcondition(on and not inside and down, "Down", "{{ticker}} closed below its opening range")
=== Trading Sessions | Sessions and time
//@version=6
indicator("Trading Sessions", overlay = true, max_boxes_count = 300, max_labels_count = 300)
n1 = input.string("Tokyo", "Name", group = "First")
s1 = input.session("0900-1500", "Hours", group = "First")
z1 = input.string("Asia/Tokyo", "Zone", group = "First")
c1 = input.color(#2962ff, "Colour", group = "First")
n2 = input.string("London", "Name 2", group = "Second")
s2 = input.session("0830-1630", "Hours 2", group = "Second")
z2 = input.string("Europe/London", "Zone 2", group = "Second")
c2 = input.color(#ff9800, "Colour 2", group = "Second")
n3 = input.string("New York", "Name 3", group = "Third")
s3 = input.session("0930-1600", "Hours 3", group = "Third")
z3 = input.string("America/New_York", "Zone 3", group = "Third")
c3 = input.color(#089981, "Colour 3", group = "Third")
draw(name, hours, zone, tone) =>
    on = timeframe.isintraday and not na(time(timeframe.period, hours, zone))
    var box b = na
    if on and not on[1]
        b := box.new(bar_index, high, bar_index, low, color.new(tone, 40), bgcolor = color.new(tone, 90), text = name, text_color = color.new(tone, 30), text_size = size.small, text_valign = text.align_top, text_halign = text.align_left)
    else if on
        b.set_right(bar_index)
        b.set_top(math.max(b.get_top(), high))
        b.set_bottom(math.min(b.get_bottom(), low))
    0
draw(n1, s1, z1, c1)
draw(n2, s2, z2, c2)
draw(n3, s3, z3, c3)
=== Candles of a Longer Interval | Sessions and time
//@version=6
indicator("Candles of a Longer Interval", overlay = true, max_boxes_count = 300, max_lines_count = 500)
tf = input.timeframe("W", "Interval")
up = input.color(color.new(#089981, 85), "Up")
down = input.color(color.new(#f23645, 85), "Down")
var box b = na
var line w = na
var int x = 0
var float o = na
var float h = na
var float l = na
if timeframe.change(tf)
    x := bar_index
    o := open
    h := high
    l := low
    b := box.new(x, open, x, close, na)
    w := line.new(x, high, x, low)
h := math.max(h, high)
l := math.min(l, low)
if not na(b)
    tone = close >= o ? up : down
    b.set_right(bar_index)
    b.set_top(math.max(o, close))
    b.set_bottom(math.min(o, close))
    b.set_bgcolor(tone)
    b.set_border_color(color.new(tone, 40))
    m = math.round((x + bar_index) / 2)
    w.set_xy1(m, h)
    w.set_xy2(m, l)
    w.set_color(color.new(tone, 40))
=== Seasonality | Sessions and time
//@version=6
indicator("Seasonality", max_labels_count = 60)
years = input.int(10, "Years", minval = 1, maxval = 50)
var array<float> sum = array.new<float>(12, 0)
var array<int> n = array.new<int>(12, 0)
var array<int> won = array.new<int>(12, 0)
[c, m, y] = request.security(syminfo.tickerid, "M", [close[1] / close[2] - 1, month(time[1]), year(time[1])], lookahead = barmerge.lookahead_on)
if timeframe.change("M") and not na(c) and y >= year(timenow) - years
    k = m - 1
    sum.set(k, sum.get(k) + c)
    n.set(k, n.get(k) + 1)
    won.set(k, won.get(k) + (c > 0 ? 1 : 0))
if barstate.islast
    names = array.from("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
    t = table.new(position.middle_center, 13, 3, border_width = 1)
    t.cell(0, 1, "Average", text_color = #787b86)
    t.cell(0, 2, "Rose", text_color = #787b86)
    for k = 0 to 11
        v = n.get(k) > 0 ? 100 * sum.get(k) / n.get(k) : na
        t.cell(k + 1, 0, names.get(k), text_color = k == month(timenow) - 1 ? #2962ff : #787b86)
        t.cell(k + 1, 1, na(v) ? "" : str.tostring(v, "0.0") + "%", text_color = color.white, bgcolor = na(v) ? na : v >= 0 ? color.from_gradient(v, 0, 5, color.new(#089981, 80), #089981) : color.from_gradient(v, -5, 0, #f23645, color.new(#f23645, 80)))
        t.cell(k + 1, 2, n.get(k) > 0 ? str.tostring(100 * won.get(k) / n.get(k), "0") + "%" : "", text_color = #787b86)
=== Moon Phases | Sessions and time
//@version=6
indicator("Moon Phases", overlay = true, max_labels_count = 300)
full = 2551443000
phase = (time - 947182440000) % full / full
was = (time[1] - 947182440000) % full / full
if phase < was
    label.new(bar_index, 0, "", yloc = yloc.abovebar, style = label.style_circle, color = #363a45, size = size.tiny)
if phase >= 0.5 and was < 0.5
    label.new(bar_index, 0, "", yloc = yloc.belowbar, style = label.style_circle, color = #ffeb3b, size = size.tiny)
=== Pivot Reversal Levels Missed | Price levels
//@version=6
indicator("Missed Pivot Points", overlay = true, max_lines_count = 100)
keep = input.int(12, "Most drawn", minval = 1, maxval = 60)
tf = timeframe.isintraday ? "D" : timeframe.isdaily ? "W" : "M"
p = request.security(syminfo.tickerid, tf, hlc3[1], lookahead = barmerge.lookahead_on)
type Miss
    line l
    float y
var array<Miss> all = array.new<Miss>()
if timeframe.change(tf) and not na(p)
    all.push(Miss.new(line.new(bar_index, p, bar_index + 1, p, extend = extend.right, color = #ff9800, style = line.style_dashed), p))
    if all.size() > keep
        line.delete(all.shift().l)
if all.size() > 0
    for i = all.size() - 1 to 0
        m = all.get(i)
        if low <= m.y and high >= m.y
            line.delete(m.l)
            all.remove(i)
=== Heikin Ashi Over Candles | Trend
//@version=6
indicator("Heikin Ashi Over Candles", overlay = true)
smooth = input.int(1, "Smoothing", minval = 1)
[o, h, l, c] = request.security(ticker.heikinashi(syminfo.tickerid), timeframe.period, [open, high, low, close])
O = ta.ema(o, smooth)
H = ta.ema(h, smooth)
L = ta.ema(l, smooth)
C = ta.ema(c, smooth)
tone = C >= O ? color.new(#089981, 60) : color.new(#f23645, 60)
plotcandle(O, H, L, C, "Heikin Ashi", tone, tone, bordercolor = tone)
=== Power Law | Trend
//@version=6
indicator("Power Law", overlay = true)
dev = input.float(2, "Deviations", minval = 0, step = 0.5)
var float sx = 0
var float sy = 0
var float sxx = 0
var float sxy = 0
var float syy = 0
n = bar_index + 1
x = math.log(n + 100)
y = math.log(close)
sx += x
sy += y
sxx += x * x
sxy += x * y
syy += y * y
k = (n * sxy - sx * sy) / (n * sxx - sx * sx)
b = (sy - k * sx) / n
s = math.sqrt(math.max(0, (syy - b * sy - k * sxy) / n))
m = math.exp(b + k * x)
plot(n > 50 ? m : na, "Fit so far", #ff9800, 2)
plot(n > 50 ? m * math.exp(dev * s) : na, "Upper", #f23645)
plot(n > 50 ? m * math.exp(-dev * s) : na, "Lower", #089981)
`;
