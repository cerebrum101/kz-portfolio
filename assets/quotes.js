/* Renders the quote board from data/quotes.json.
   The file is written by a scheduled job, not by this page: nothing here polls
   the exchange, and every figure is shown with the time it belongs to. */
(function () {
  var body = document.getElementById("qbody");
  if (!body) return;
  var state = document.getElementById("qstate");
  var foot = document.getElementById("qfoot");


  var NAMES = {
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

  function num(v, d) {
    if (v === null || v === undefined) return "\u2013";
    return Number(v).toLocaleString("en-GB", { minimumFractionDigits: d, maximumFractionDigits: d });
  }
  function price(v) {
    if (v === null || v === undefined) return "\u2013";
    var a = Math.abs(v);
    return num(v, a >= 1000 ? 0 : a >= 100 ? 1 : a >= 1 ? 2 : a >= 0.1 ? 3 : 4);
  }
  function when(iso) {
    if (!iso) return "no trade";
    return new Date(iso).toLocaleString("en-GB", {
      timeZone: "Asia/Almaty", day: "numeric", month: "short",
      hour: "2-digit", minute: "2-digit"
    }).replace(", ", " ");
  }
  function ago(iso) {
    var mins = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
    if (!isFinite(mins) || mins < 0) return "";
    if (mins < 1) return "just now";
    if (mins < 60) return mins + (mins === 1 ? " minute ago" : " minutes ago");
    var h = Math.round(mins / 60);
    if (h < 48) return h + (h === 1 ? " hour ago" : " hours ago");
    var d = Math.round(h / 24);
    return d + (d === 1 ? " day ago" : " days ago");
  }
  var OPEN_MIN = 11 * 60;          // 11:00 pre-open
  var CLOSE_MIN = 17 * 60 + 5;     // 17:05 close
  var FRESH_MIN = 30;              // a snapshot older than this is not "live"

  function marketOpenNow() {
    var parts = new Intl.DateTimeFormat("en-GB", {
      timeZone: "Asia/Almaty", weekday: "short", hour: "2-digit", minute: "2-digit", hour12: false
    }).formatToParts(new Date());
    var o = {};
    parts.forEach(function (p) { o[p.type] = p.value; });
    if (o.weekday === "Sat" || o.weekday === "Sun") return false;
    var m = parseInt(o.hour, 10) * 60 + parseInt(o.minute, 10);
    return m >= OPEN_MIN && m <= CLOSE_MIN;
  }

  function cell(text, cls, label) {
    var td = document.createElement("td");
    td.textContent = text;
    if (cls) td.className = cls;
    if (label) td.setAttribute("data-label", label);
    return td;
  }

  fetch("data/quotes.json", { cache: "no-store" })
    .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
    .then(function (q) {
      var s = q.session || {};
      var last = s.last_trade_at;
      var agoTxt = ago(q.snapshot_at);
      var snap = "Snapshot taken " + when(q.snapshot_at) + (agoTxt ? " (" + agoTxt + ")" : "") + ", Astana time. ";
      var hours = "Session runs 11:00 pre-open to 17:05 close, Monday to Friday, Astana time.";
      var minsOld = (Date.now() - new Date(q.snapshot_at).getTime()) / 60000;
      var fresh = isFinite(minsOld) && minsOld <= FRESH_MIN;
      // The session word comes from the clock, not from the snapshot: an old
      // file that said "open" must not keep saying it all evening.
      if (!marketOpenNow()) {
        state.textContent = snap + "Market closed now. The most recent trade on the board printed " +
          when(last) + ". " + hours;
      } else if (!fresh) {
        state.textContent = snap + "Session hours are open now, but the board has not been refreshed since " +
          when(q.snapshot_at) + ", so these prices are stale. " + hours;
      } else if (s.status === "quiet") {
        state.textContent = snap + "Session hours are open but the exchange reports no trades yet today; " +
          "an exchange holiday reads the same way. The most recent trade on the board printed " + when(last) + ".";
      } else {
        state.textContent = snap + "Market open. The most recent trade on the board printed " + when(last) + ".";
      }

      (q.rows || []).forEach(function (r) {
        var tr = document.createElement("tr");
        var name = document.createElement("td");
        name.textContent = NAMES[r.code] || r.name || r.code;
        var tag = document.createElement("span");
        tag.className = "tag";
        tag.textContent = " " + r.code + (r.currency && r.currency !== "KZT" ? " (" + r.currency + ")" : "");
        name.appendChild(tag);
        tr.appendChild(name);

        tr.appendChild(cell(price(r.last), "n", "last"));
        tr.appendChild(cell(when(r.last_trade_at), "n", "traded"));
        var c = r.change_pct;
        var chg = document.createElement("td");
        chg.className = "n " + (c > 0 ? "up" : c < 0 ? "down" : "");
        chg.setAttribute("data-label", "change");
        chg.textContent = c === null || c === undefined ? "\u2013" : (c > 0 ? "+" : "") + num(c, 2) + "%";
        tr.appendChild(chg);
        tr.appendChild(cell(num(r.volume, 0), "n", "volume"));
        body.appendChild(tr);
      });

      var stale = (Date.now() - new Date(q.snapshot_at).getTime()) / 60000;
      foot.textContent = "No refresh job is running, so this table is a snapshot taken at the time above, not a live feed. " +
        "Last trade and volume are the exchange's own figures for the most recent trade. Prev close is the settled close of the previous session. " +
        "Bid and offer are the top of the order book at the snapshot, not a quote anyone is obliged to honour." +
        (stale > 180 ? " The snapshot is older than a session's worth of refreshes." : "");
    })
    .catch(function () {
      state.textContent = "No snapshot available: the quote file did not load. The research below does not depend on it.";
    });
})();
