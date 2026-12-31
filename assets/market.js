/* The board, drawn. One candlestick per line, settled sessions plus the bar built
   from the quote snapshot; a sorted strip of the snapshot's moves; turnover leaders.
   Reads data/candles.json and data/quotes.json. Helvetica, no bold, no dots. */
(function () {
  "use strict";
  if (!window.echarts) return;

  var INK = "#111111", QUIET = "#6b6b6b", RULE = "#e3e3e3", HAIR = "#f0f0f0",
      UP = "#14532d", DOWN = "#9f1239", FLAT = "#d5d5d5",
      PAPER = "#ffffff", OCHRE = "#b08d1e";
  var FONT = "Heros";

  var SHORT = {
    "KAP": "Kazatomprom", "KAP.Y": "Kazatomprom (GDR)",
    "AIRA": "Air Astana", "AIRA.U": "Air Astana (USD)", "AIRA.Y": "Air Astana (GDR)",
    "HSBK": "Halyk Bank", "HSBK.Y": "Halyk Bank (GDR)",
    "KMG": "KazMunayGas", "KEGC": "KEGOC", "CCBN": "CenterCredit",
    "CORE": "Solidcore (USD)", "CORE.K": "Solidcore (KZT)",
    "JXIR": "Jiaxin", "KSPI": "Kaspi.kz (GDR)", "KSPI.S": "Kaspi.kz",
    "FAR": "Ferro-Alloy", "FRHC": "Freedom Holding", "EUA": "Eurasia Mining",
    "ALMS": "Altynalmas", "ALMSP": "Altynalmas (pref.)",
    "FIXP.Y": "Fix Price (GDR)", "NNDQ": "NanduQ",
    "SOG": "Sozak Oil", "TCIB": "Teniz Capital"
  };
  function shortName(code) { return SHORT[code] || (lines_ && lines_[code] && lines_[code].name) || code; }
  var lines_ = null;

  var statsEl = document.getElementById("mkt-stats");
  var breadthEl = document.getElementById("mkt-breadth");
  var noteEl = document.getElementById("candle-note");
  var picksEl = document.getElementById("mkt-picks");
  if (!statsEl || !document.getElementById("chart-candles")) return;

  var base = {
    textStyle: { fontFamily: FONT, fontWeight: "normal", color: QUIET, fontSize: 13 },
    animation: false,
    tooltip: {
      backgroundColor: PAPER, borderColor: RULE, borderWidth: 1,
      textStyle: { color: INK, fontSize: 13, fontFamily: FONT, fontWeight: "normal" },
      extraCssText: "box-shadow:none;border-radius:0;padding:8px 10px;"
    }
  };
  function axis(extra) {
    var a = {
      axisLine: { lineStyle: { color: RULE } }, axisTick: { show: false },
      axisLabel: { color: QUIET, fontSize: 13, fontFamily: FONT, fontWeight: "normal" },
      splitLine: { show: false }
    };
    for (var k in extra || {}) a[k] = extra[k];
    return a;
  }
  function mount(id) {
    var el = document.getElementById(id);
    if (!el) return null;
    var c = echarts.init(el, null, { renderer: "canvas" });
    window.addEventListener("resize", function () { c.resize(); });
    return c;
  }
  function shortDate(iso) {
    var p = iso.split("-");
    var m = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"];
    return Number(p[2]) + " " + m[Number(p[1]) - 1];
  }
  function when(iso) {
    if (!iso) return "";
    return new Date(iso).toLocaleString("en-GB", {
      timeZone: "Asia/Almaty", day: "numeric", month: "short",
      hour: "2-digit", minute: "2-digit"
    }).replace(", ", " ");
  }
  function pct(v) {
    if (v === null || v === undefined) return "\u2013";
    return (v > 0 ? "+" : "") + Number(v).toFixed(2) + "%";
  }
  function money(v) {
    if (v === null || v === undefined) return "\u2013";
    if (v >= 1e9) return (v / 1e9).toFixed(2) + "bn";
    if (v >= 1e6) return (v / 1e6).toFixed(1) + "m";
    if (v >= 1e3) return (v / 1e3).toFixed(0) + "k";
    return String(Math.round(v));
  }
  function price(v) {
    if (v === null || v === undefined) return "\u2013";
    var a = Math.abs(v);
    var d = a >= 1000 ? 0 : a >= 100 ? 1 : a >= 1 ? 2 : 3;
    return Number(v).toLocaleString("en-GB", { minimumFractionDigits: d, maximumFractionDigits: d });
  }

  Promise.all([
    fetch("data/candles.json", { cache: "no-store" }).then(function (r) { return r.json(); }),
    fetch("data/quotes.json", { cache: "no-store" }).then(function (r) { return r.json(); })
      .catch(function () { return null; })
  ]).then(function (res) {
    var lines = res[0].lines || {};
    lines_ = lines;
    var quotes = res[1] || null;
    var rows = (quotes && quotes.rows) || [];
    var snapAt = quotes && quotes.snapshot_at;

    var traded = rows.filter(function (r) { return r.volume > 0; });
    var up = traded.filter(function (r) { return r.change_pct > 0; }).length;
    var down = traded.filter(function (r) { return r.change_pct < 0; }).length;
    var flat = traded.length - up - down;
    var turnover = rows.reduce(function (a, r) { return a + (r.turnover || 0); }, 0);

    if (!snapAt) {
      statsEl.textContent = "No live snapshot is loaded, so only the settled sessions are drawn.";
    } else {
      statsEl.textContent = "Snapshot " + when(snapAt) + ", Astana time. " +
        traded.length + " of " + rows.length + " lines have traded: " + up + " up, " +
        down + " down, " + flat + " flat, on " + money(turnover) + " KZT of turnover.";
    }
    if (breadthEl && traded.length) {
      breadthEl.innerHTML =
        '<span class="b-up" style="flex:' + up + '"></span>' +
        '<span class="b-flat" style="flex:' + flat + '"></span>' +
        '<span class="b-down" style="flex:' + down + '"></span>';
    } else if (breadthEl) {
      breadthEl.style.display = "none";
    }

    var candleChart = mount("chart-candles");
    var pickable = Object.keys(lines).filter(function (c) { return lines[c].bars.length > 20; });
    var rank = {};
    rows.forEach(function (r) { rank[r.code] = r.turnover || 0; });
    pickable.sort(function (a, b) { return (rank[b] || 0) - (rank[a] || 0); });
    var shown = pickable.slice(0, 8);
    var current = shown[0] || pickable[0];

    function drawCandles(code) {
      var line = lines[code];
      if (!line || !candleChart) return;
      var q = null;
      rows.forEach(function (r) { if (r.code === code) q = r; });
      var dates = [], ohlc = [], vols = [], live = -1;
      line.bars.forEach(function (b) {
        dates.push(shortDate(b[0]));
        ohlc.push([b[1], b[4], b[3], b[2]]);
        vols.push(b[5]);
      });
      if (q && q.last !== null && q.last !== undefined) {
        var o = q.open === null || q.open === undefined ? q.prev_close : q.open;
        var h = q.high === null || q.high === undefined ? q.last : q.high;
        var l = q.low === null || q.low === undefined ? q.last : q.low;
        dates.push("snapshot");
        ohlc.push([o, q.last, l, h]);
        vols.push(q.volume || 0);
        live = dates.length - 1;
      }
      var data = ohlc.map(function (v, i) {
        if (i === live) {
          return { value: v, itemStyle: { color: v[1] >= v[0] ? UP : DOWN,
                    color0: v[1] >= v[0] ? UP : DOWN,
                    borderColor: OCHRE, borderColor0: OCHRE, borderWidth: 1.4 } };
        }
        return v;
      });
      candleChart.setOption(Object.assign({}, base, {
        grid: [
          { left: 58, right: 4, top: 14, height: "66%" },
          { left: 58, right: 4, top: "87%", height: "11%" }
        ],
        tooltip: Object.assign({}, base.tooltip, {
          trigger: "axis", axisPointer: { type: "cross", label: { backgroundColor: QUIET } },
          formatter: function (ps) {
            var p = ps[0], v = p.value;
            return line.name + ", " + (p.dataIndex === live ? "snapshot bar" : dates[p.dataIndex]) +
              "<br>open " + price(v[0]) + ", " + (p.dataIndex === live ? "last " : "close ") + price(v[1]) +
              "<br>low " + price(v[2]) + ", high " + price(v[3]) +
              (vols[p.dataIndex] ? "<br>volume " + money(vols[p.dataIndex]) : "");
          }
        }),
        xAxis: [
          axis({ type: "category", data: dates, gridIndex: 0, boundaryGap: true,
            axisLabel: { show: false } }),
          axis({ type: "category", data: dates, gridIndex: 1, boundaryGap: true,
            axisLabel: { color: QUIET, fontSize: 13, fontFamily: FONT, fontWeight: "normal", interval: Math.max(1, Math.floor(dates.length / 6)) } })
        ],
        yAxis: [
          axis({ type: "value", scale: true, gridIndex: 0,
            splitLine: { show: true, lineStyle: { color: HAIR } } }),
          axis({ type: "value", gridIndex: 1, splitNumber: 1,
            axisLabel: { color: QUIET, fontSize: 13, fontFamily: FONT, fontWeight: "normal",
              formatter: function (v) { return v ? money(v) : "0"; } },
            splitLine: { show: false }, axisLine: { show: false } })
        ],
        series: [
          { type: "candlestick", xAxisIndex: 0, yAxisIndex: 0, data: data, barMaxWidth: 8,
            itemStyle: { color: UP, color0: DOWN, borderColor: UP, borderColor0: DOWN, borderWidth: 1 },
            markLine: live >= 0 ? {
              symbol: "none", silent: true, label: { show: false },
              lineStyle: { color: OCHRE, type: "dashed", width: 1 },
              data: [{ yAxis: ohlc[live][1] }]
            } : undefined },
          { type: "bar", xAxisIndex: 1, yAxisIndex: 1, data: vols, barWidth: 2, silent: true,
            itemStyle: { color: FLAT } }
        ]
      }), true);
      if (noteEl) {
        noteEl.textContent = shortName(code) + " (" + code + "). " + line.bars.length +
          " settled sessions" + (live >= 0 ? ", plus the bar built from the snapshot, outlined in ochre and dashed at the last price" : "") +
          ". The grey strip under the price is volume in units traded on the same sessions" +
          (snapAt ? ". Source: the exchange feed, snapshot " + when(snapAt) : ". Source: the exchange feed") + ".";
      }
    }

    if (picksEl) {
      shown.forEach(function (code, i) {
        var a = document.createElement("a");
        a.href = "#market";
        a.textContent = shortName(code);
        a.setAttribute("aria-current", i === 0 ? "true" : "false");
        a.addEventListener("click", function (ev) {
          ev.preventDefault();
          Array.prototype.forEach.call(picksEl.children, function (x) { x.setAttribute("aria-current", "false"); });
          a.setAttribute("aria-current", "true");
          drawCandles(code);
        });
        picksEl.appendChild(a);
      });
    }
    drawCandles(current);

    var heat = mount("chart-heat");
    if (heat) {
      var moved = rows.filter(function (r) { return r.change_pct !== null && r.change_pct !== undefined; })
        .sort(function (a, b) { return a.change_pct - b.change_pct; });
      heat.setOption(Object.assign({}, base, {
        grid: { left: 74, right: 58, top: 6, bottom: 4 },
        tooltip: Object.assign({}, base.tooltip, {
          formatter: function (p) {
            var r = moved[p.dataIndex];
            return (r.name || r.code) + ", " + pct(r.change_pct) +
              "<br>last " + price(r.last) + ", previous close " + price(r.prev_close) +
              "<br>volume " + money(r.volume) + ", turnover " + money(r.turnover) + " KZT";
          }
        }),
        xAxis: axis({ type: "value", splitLine: { show: true, lineStyle: { color: HAIR } },
          axisLabel: { color: QUIET, fontSize: 13, fontFamily: FONT, fontWeight: "normal", formatter: function (v) { return v + "%"; } } }),
        yAxis: axis({ type: "category", data: moved.map(function (r) { return r.code; }),
          axisLabel: { color: INK, fontSize: 13, fontFamily: FONT, fontWeight: "normal" } }),
        series: [{
          type: "bar", barMaxWidth: 10,
          data: moved.map(function (r) {
            var v = r.change_pct;
            return { value: v, itemStyle: { color: v > 0 ? UP : v < 0 ? DOWN : FLAT },
                     label: { position: v < 0 ? "left" : "right" } };
          }),
          label: { show: window.innerWidth >= 560, color: QUIET, fontSize: 13, fontFamily: FONT, fontWeight: "normal",
            formatter: function (p) { return pct(p.value); } }
        }]
      }), true);
    }

    var turn = mount("chart-turnover");
    if (turn) {
      var top = rows.slice().sort(function (a, b) { return (b.turnover || 0) - (a.turnover || 0); }).slice(0, 10).reverse();
      turn.setOption(Object.assign({}, base, {
        grid: { left: 74, right: 58, top: 6, bottom: 4 },
        tooltip: Object.assign({}, base.tooltip, {
          formatter: function (p) {
            var r = top[p.dataIndex];
            return (r.name || r.code) + "<br>" + money(r.turnover) + " KZT, " + money(r.volume) +
              " units, " + (r.trades || 0) + " trades<br>" + pct(r.change_pct);
          }
        }),
        xAxis: axis({ type: "value", splitLine: { show: true, lineStyle: { color: HAIR } },
          axisLabel: { color: QUIET, fontSize: 13, fontFamily: FONT, fontWeight: "normal", formatter: function (v) { return money(v); } } }),
        yAxis: axis({ type: "category", data: top.map(function (r) { return r.code; }),
          axisLabel: { color: INK, fontSize: 13, fontFamily: FONT, fontWeight: "normal" } }),
        series: [{
          type: "bar", barMaxWidth: 10,
          data: top.map(function (r) {
            var v = r.turnover || 0;
            return { value: v, itemStyle: { color: r.change_pct > 0 ? UP : r.change_pct < 0 ? DOWN : FLAT } };
          }),
          label: { show: true, position: "right", color: QUIET, fontSize: 13, fontFamily: FONT, fontWeight: "normal",
            formatter: function (p) { return money(p.value); } }
        }]
      }), true);
    }
  }).catch(function () {
    if (statsEl) statsEl.textContent = "The market panel could not load its data.";
  });
})();
