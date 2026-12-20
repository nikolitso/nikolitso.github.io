const columnNames = {
  Call: "Pick",
  "Model total": "Projected goals",
  "Model line": "Projected goals",
  "Actual total": "Final goals",
  "Model − line": "Difference (goals)",
  "Line now": "Current market line",
  "Beat line by": "Margin vs line (goals)",
  "Model said": "Predicted chance",
  "Price implies": "Chance from odds",
};

const matchColumns = {
  Match: "match", League: "league", Date: "date", Pick: "pick", Odds: "odds",
  "Projected goals": "projection", "Difference (goals)": "difference",
  "Market line": "line", "Current market line": "current",
};

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function refreshWith(node, update) {
  if (!node) return;
  update();
  new MutationObserver(update).observe(node, { childList: true });
}

function renameColumns(table, extra = {}) {
  for (const header of table.tHead?.rows[0].cells ?? []) {
    const old = header.textContent.trim();
    const label = extra[old] || columnNames[old];
    if (label) header.textContent = label;
  }
}

function matchTable(table) {
  renameColumns(table);
  const columns = [...(table.tHead?.rows[0].cells ?? [])];
  if (!columns.length || !columns.every(header => matchColumns[header.textContent.trim()])) return;

  table.classList.add("hb-matches");
  table.setAttribute("role", "table");
  table.tHead.setAttribute("role", "rowgroup");
  table.tHead.rows[0].setAttribute("role", "row");
  table.tBodies[0].setAttribute("role", "rowgroup");
  for (const header of columns) {
    header.scope = "col";
    header.setAttribute("role", "columnheader");
  }
  for (const row of table.tBodies[0].rows) {
    if (row.cells.length !== columns.length) continue;
    row.setAttribute("role", "row");
    for (const [index, header] of columns.entries()) {
      const label = header.textContent.trim();
      const cell = row.cells[index];
      cell.setAttribute("role", "cell");
      cell.dataset.hbColumn = matchColumns[label];
      cell.dataset.hbLabel = label;
      const movement = cell.querySelector(".pos, .neg");
      if (cell.dataset.hbColumn === "current" && movement) {
        const note = movement.classList.contains("pos") ? "Toward model" : "Away from model";
        movement.append(element("span", note, "hb-line-direction"));
      }
    }
    const current = row.querySelector('[data-hb-column="current"]');
    const difference = row.querySelector('[data-hb-column="difference"]');
    if (current && difference) {
      const desktopValue = element("span", "", "hb-desktop-line");
      desktopValue.append(...current.childNodes);
      const details = element("details", "", "hb-market-details");
      details.append(element("summary", "Market details"));
      const values = element("dl");
      for (const [label, value] of [["Current market line", desktopValue], ["Difference (goals)", difference]]) {
        values.append(element("dt", label), element("dd", value.textContent.replace(/(\d)(Toward|Away)/, "$1 · $2")));
      }
      details.append(values);
      current.append(desktopValue, details);
    }
  }
}

function navigation(main) {
  const nav = document.querySelector(".an-head nav.an-tabs");
  if (!nav) return;
  const byId = id => nav.querySelector(`[data-id="${id}"]`);
  const order = [byId("home"), byId("games"), byId("leagues")];   // Leagues: standings and every match, by league (owner, 21 Dec 2026)
  if (order[0]) order[0].textContent = "Overview";

  for (const [id, label, title] of [
    ["lt", "Live test", "#ltH"], ["bt", "Backtest", "#arH"],   // house words on every site (14 Dec 2026)
  ]) {
    const over = byId(`${id}-overs`);
    const under = byId(`${id}-unders`);
    if (!over || !under) continue;
    const active = [over, under].find(link => link.hasAttribute("aria-current"));
    if (active) {
      const heading = main.querySelector(title);
      const visibleHeading = heading?.getClientRects().length ? heading : main.querySelector("#league h2");
      if (visibleHeading) {
        const sides = element("nav", "", "hb-sides");
        sides.setAttribute("aria-label", `${label} by pick type`);
        for (const [link, text] of [[over, "Overs"], [under, "Unders"]]) {
          const option = element("a", text);
          option.href = link.getAttribute("href");
          if (link === active) option.setAttribute("aria-current", "true");
          sides.append(option);
        }
        visibleHeading.after(sides);
      }
    }
    const primary = active || over;
    primary.textContent = label;
    (primary === over ? under : over).remove();
    order.push(primary);
  }

  const magdeburg = byId("done-by-the-break");
  if (magdeburg) magdeburg.textContent = "Magdeburg at half-time";
  order.push(byId("data"), magdeburg, byId("greek-league"), byId("how"));   // How it works last, as on every site
  nav.prepend(...order.filter(Boolean));
  nav.setAttribute("aria-label", "Handball pages");
}

function homepage(main) {
  const home = main.querySelector("#home");
  const title = home.querySelector("h2");
  if (!title) return;   // the Overview (assets/overview.js) replaced the old home blocks (PR 437); nothing to rearrange
  const intro = home.querySelector("#hmLead");
  const picks = home.querySelector("#sgQBox");
  const pickTitle = picks.querySelector("#sgQH");
  const results = home.querySelector("#sgTiles");
  const closingNote = results.nextElementSibling?.matches(".an-clvnote") ? results.nextElementSibling : null;
  const log = home.querySelector("#sgPicks");

  title.textContent = "Handball goal projections";
  intro.textContent = "See how many goals the model expects in a match and how that compares with the market’s over/under line.";
  intro.after(main.querySelector("#updTop"));
  pickTitle.textContent = "Upcoming picks";
  picks.querySelector(".ophd").append(Object.assign(element("a", "View all projections", "hb-all-projections"), {
    href: `${main.dataset.base}projections/`,
  }));
  const pickTable = picks.querySelector("#sgQ");
  const note = picks.querySelector("#sgQNote");
  note.textContent = pickTable.tHead ? "Each pick shows the line and odds recorded when it was flagged. The current line can change before the match." : "";
  const empty = pickTable.querySelector(".empty");
  if (empty) empty.textContent = "No upcoming picks right now.";

  const summary = element("div", "", "hb-results");
  summary.append(element("h3", "Live results"));
  const more = element("details", "", "hb-more-results");
  more.append(element("summary", "More live statistics"));
  for (const tile of results.querySelectorAll(":scope > .tile")) {
    const label = tile.querySelector(".klabel");
    if (label.textContent === "Open picks") tile.remove();
    if (label.textContent === "ROI") label.textContent = "Return (ROI)";
    if (["Longest losing run", "Line moves after the pick"].includes(label.textContent)) more.append(tile);
  }
  const explanation = element("p", "The live record uses the line and odds recorded when each pick was flagged. Return is profit divided by the amount staked on wins and losses. Ties at the line are excluded.", "muted small");
  picks.after(summary);
  summary.append(results, explanation, log, more);
  if (closingNote) results.after(closingNote);
  const logButtons = results.querySelectorAll(".pick");
  const labelLog = () => logButtons.forEach(button => button.setAttribute("aria-expanded", String(!log.hidden)));
  logButtons.forEach(button => button.setAttribute("aria-controls", log.id));
  labelLog();
  new MutationObserver(labelLog).observe(log, { attributeFilter: ["hidden"] });

  home.querySelector("#hmCalH").textContent = "How accurate are the model’s chances?";
  const calibrationNote = home.querySelector("#hmCalNote");
  const historicalLinks = [...calibrationNote.querySelectorAll("a")];
  const waiting = home.querySelector("#hmCalW").hidden;
  const linkedResults = element("span", waiting ? " See the historical comparisons for " : " See the ");
  for (const [index, link] of historicalLinks.entries()) {
    if (index) linkedResults.append(" and ");
    linkedResults.append(link);
  }
  linkedResults.append(".");
  calibrationNote.replaceChildren(waiting
    ? "The live chart will appear once 50 settled picks have a recorded model chance."
    : "The live chart compares the model’s recorded chances with how often the picks won.", linkedResults);
  const grading = home.querySelector("#sgLM").closest(".tbl").previousElementSibling;
  grading.previousElementSibling.textContent = "Results at each market line";
  grading.textContent = "The first row uses the recorded pick line and odds. The opening and closing rows show how the same picks would have done at those lines and odds, where available. A positive margin means the score went past the line in the pick’s direction.";

  picks.querySelector("#sgMd h3").textContent = "Magdeburg at half-time";
  const magdeburg = home.querySelector('#hmPages a[href*="done-by-the-break"] .klabel');
  if (magdeburg) magdeburg.textContent = "Magdeburg at half-time";
  const related = home.querySelectorAll('#hmPages a[href*="/historical/results/"] .klabel');
  related.forEach(label => { label.textContent = label.textContent.replace(/^Backtest (\w)/, (_, letter) => `Backtest · ${letter.toUpperCase()}`); });
}

function methodology(main) {
  const section = main.querySelector("#how");
  const overview = section.querySelector(".mbox ul");
  // the template's box carries the house labels (What goes in / How it projects / When it picks / How it is checked) and the
  // current rule; the old unlabelled rewrite below runs only on an old page
  if (overview && !overview.querySelector("b")) overview.replaceChildren(
    element("li", "The model uses this season’s results to rate how each team attacks and defends. It adjusts for the opposition and the league."),
    element("li", "Both teams must have played at least six matches. An over needs a projection at least 2.2 goals above the line. An under needs a projection at least 2.2 goals below it."),
    element("li", "The base rating settings were fitted on 2022–23 through 2024–25. The league adjustments, selection of pick types and displayed chances also used 2025–26. The live results show how the picks performed after those choices were made."),
  );
  for (const item of section.querySelectorAll("ol > li")) {
    const text = item.textContent;
    if (text.startsWith("A match is flagged")) {
      item.textContent = text.replace("Each league has one side: Over or Under.", "A league can be followed for overs, unders or both.");
    } else if (text.startsWith("A pick is graded")) {
      item.textContent = "A match must meet the pick rule at the opening line. This is the first market total offered by at least two sources, and it stays fixed once recorded. The live record scores the pick using the line and odds recorded when it was flagged, at equal stakes. ROI is profit divided by the amount staked on won and lost picks. A push at the line is left out.";
    } else if (text.startsWith("Line movement:")) {
      item.textContent = "The results comparison scores each pick at the recorded, opening and closing lines, using the odds recorded for each line. The closing line is the last line before the match.";
    }
  }
}

function captions(main) {
  const projections = main.querySelector("#games");
  projections.querySelector("p.muted").textContent = "Compare the projected goals, the market line and the final score. Select a match to see how its projection was calculated.";
  projections.querySelector("p.small").textContent = "The difference is projected goals minus the market line. For played matches, the line shown is the last one recorded before the start.";

  const live = main.querySelector("#projections");
  const open = live.querySelector("#ltOpenH");
  open.textContent = "Open picks";
  live.querySelector("#ltDoneH").nextElementSibling.textContent = "Newest first. The pick and odds are those recorded when it was flagged. The opening and closing lines show how the market changed.";
  live.querySelector("#sgNext").closest(".tbl").nextElementSibling.textContent = "Matches in the next five days, once both teams have played at least six games. Projected goals are the model’s expected total. When the market line has moved, the table shows the opening line followed by the current one.";
  const allLeagues = live.querySelector("#ltSides > p");
  if (allLeagues) {
    allLeagues.textContent = "Live picks since each league joined. Where opening and closing odds are available, the results compare both.";
  }

  const historical = main.querySelector("#arH");
  historical.textContent = historical.textContent.replace(/^Backtest: (\w)/, (_, letter) => `Backtest · ${letter.toUpperCase()}`);
  const section = main.querySelector("#backtesting");
  const leagues = section.querySelector("#btBothH").nextElementSibling;
  leagues.textContent = leagues.textContent.replace(/^The \d+ (?:League Data|Data Analysis|Lines vs Results) leagues on this side/, "The leagues covered in Lines vs Results");
  const calibration = [...section.querySelectorAll("h3")].find(heading => heading.textContent === "Calibration");
  calibration.textContent = "How accurate were the model’s chances?";
  calibration.nextElementSibling.textContent = "Each dot compares the average predicted chance in a group with how often its picks won. The model’s chances were fitted using matches from 2022–23 through 2025–26, the same seasons shown here. The live test uses later matches.";

  const magdeburg = main.querySelector("#done-by-the-break");
  magdeburg.querySelector("h2").textContent = "Magdeburg at half-time";
  magdeburg.querySelector(".what .big").textContent = "How far ahead were Magdeburg at half-time when they were strong favourites at home?";
  magdeburg.querySelector(".what .small").textContent = "In these matches, their half-time lead was usually larger than half the full-match handicap. See the past scores and half-time leads below.";
}

const svgNS = "http://www.w3.org/2000/svg";

function svgElement(tag, attributes = {}, text = "") {
  const node = document.createElementNS(svgNS, tag);
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
  if (text) node.textContent = text;
  return node;
}

function drawCalibration(table) {
  const container = table.closest(".tbl");
  const points = [...(table.tBodies[0]?.rows ?? [])].map(row => ({
    band: row.cells[0]?.textContent.trim(),
    count: row.cells[1]?.textContent.trim(),
    predicted: parseFloat(row.cells[3]?.textContent),
    observed: parseFloat(row.cells[4]?.textContent),
  })).filter(point => point.band !== "All" && Number.isFinite(point.predicted) && Number.isFinite(point.observed));

  const previous = container.previousElementSibling;
  if (previous?.classList.contains("hb-calibration")) previous.remove();
  if (!points.length) return;

  const values = points.flatMap(point => [point.predicted, point.observed]);
  const bottom = Math.max(0, Math.floor((Math.min(...values) - 4) / 10) * 10);
  const top = Math.min(100, Math.ceil((Math.max(...values) + 4) / 10) * 10);
  const scale = value => (value - bottom) / (top - bottom) * 234;
  const x = value => 65 + scale(value);
  const y = value => 253 - scale(value);
  const chart = svgElement("svg", { viewBox: "0 0 325 304", role: "img", "aria-label": "Predicted chance versus actual win rate" });
  const line = (x1, y1, x2, y2, className) => svgElement("line", { x1, y1, x2, y2, class: className });
  chart.append(svgElement("desc", {}, "Dots above the diagonal won more often than predicted. The table below lists the values and the number of picks in each group."));
  for (let tick = bottom; tick <= top; tick += top - bottom > 60 ? 20 : 10) {
    chart.append(
      line(x(tick), y(bottom), x(tick), y(top), "hb-chart-grid"),
      line(x(bottom), y(tick), x(top), y(tick), "hb-chart-grid"),
      svgElement("text", { x: x(tick), y: 272, "text-anchor": "middle" }, `${tick}%`),
      svgElement("text", { x: 57, y: y(tick) + 4, "text-anchor": "end" }, `${tick}%`),
    );
  }
  chart.append(
    line(x(bottom), y(bottom), x(top), y(top), "hb-chart-reference"),
    svgElement("text", { class: "hb-axis-title", x: 182, y: 298, "text-anchor": "middle" }, "Predicted chance"),
    svgElement("text", { class: "hb-axis-title", transform: "translate(15 136) rotate(-90)", "text-anchor": "middle" }, "Actual win rate"),
  );
  for (const point of points) {
    const dot = svgElement("circle", { cx: x(point.predicted), cy: y(point.observed), r: 5, class: "hb-chart-dot" });
    dot.append(svgElement("title", {}, `${point.predicted}% predicted, ${point.observed}% won, ${point.count} picks`));
    chart.append(dot);
  }
  const figure = element("figure", "", "hb-calibration");
  figure.append(chart, element("figcaption", "The diagonal marks an exact match between predicted and observed results. See each group’s pick count in the table.", "muted small"));
  container.before(figure);
}

function drawLeagueChart(output, data) {
  const leagues = (data?.leagues ?? []).filter(row => Number.isFinite(row.diff) && row.n > 0);
  if (!leagues.length) return;
  const max = Math.max(0.01, ...leagues.map(row => Math.abs(row.diff)));
  const signed = new Intl.NumberFormat("en-GB", { signDisplay: "exceptZero", minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const bySize = [...leagues].sort((a, b) => Math.abs(b.diff) - Math.abs(a.diff));
  const figure = element("figure", "", "hb-league-chart");
  const head = element("figcaption");
  head.append(element("h3", "Goals above or below the closing line"));
  const extent = element("p", "", "muted small");
  const control = element("button", "", "chip");
  control.type = "button";
  control.setAttribute("aria-controls", "hb-league-bars");
  const key = element("p", "", "hb-league-key muted small");
  key.append(element("span", "Fewer goals than the line"), element("span", "More goals than the line"));
  const list = element("ol", "", "hb-league-bars");
  list.id = "hb-league-bars";
  head.append(extent);
  if (leagues.length > 8) head.append(control);
  figure.append(head, key, list);

  let expanded = false;
  function draw() {
    const rows = (expanded ? [...bySize] : bySize.slice(0, 8)).sort((a, b) => b.diff - a.diff);
    list.replaceChildren(...rows.map(row => {
      const item = element("li");
      const track = element("span", "", "hb-league-track");
      const bar = element("span", "", row.diff < 0 ? "hb-league-bar below" : "hb-league-bar above");
      bar.style.setProperty("--hb-bar-width", `${Math.abs(row.diff) / max * 50}%`);
      track.setAttribute("aria-hidden", "true");
      track.append(bar);
      const label = element("span", data.names?.[row.lg] ?? row.lg);
      label.append(element("small", `${row.n.toLocaleString("en-GB")} matches`, "muted"));
      item.append(label, track, element("span", `${signed.format(row.diff)} goals`, "hb-league-value"));
      return item;
    }));
    control.textContent = expanded ? "Show largest gaps" : `Show all ${leagues.length} leagues`;
    control.setAttribute("aria-expanded", String(expanded));
    extent.textContent = `Average final goals minus the closing line. ${rows.length === leagues.length ? "All leagues" : "Eight largest gaps by size"}.`;
  }
  control.addEventListener("click", () => { expanded = !expanded; draw(); });
  draw();
  refreshWith(output, () => {
    if (!figure.isConnected) (output.querySelector(".an-reading-guide") ?? output.querySelector("h2")?.nextElementSibling)?.after(figure);
  });
}

export function enhanceHandball(main) {
  const stylesheet = element("link");
  stylesheet.rel = "stylesheet";
  stylesheet.href = new URL("./handball.css", import.meta.url);
  document.head.append(stylesheet);
  document.documentElement.classList.add("hb-site");
  navigation(main);
  captions(main);

  const update = main.querySelector("#updTop");
  const time = update.querySelector("b")?.textContent;
  if (time) update.textContent = `Updated ${time} (Greek time)`;
  if (main.dataset.page === "home") homepage(main);
  if (main.dataset.page === "how") methodology(main);

  for (const id of ["sgQ", "ltOpen", "sgNext", "gmNext"]) {
    const table = main.querySelector(`#${id}`);
    refreshWith(table, () => matchTable(table));
  }
  for (const id of ["sgPicksT", "sgLM", "ltDone", "gmPlayed", "btGap", "btGp", "btLg", "btSs", "btLn", "btMo"]) {
    const table = main.querySelector(`#${id}`);
    refreshWith(table, () => renameColumns(table, { Model: "Projected goals", Real: "Final goals", Total: "Final goals" }));
  }
  for (const id of ["hmCal", "hmCal2", "btCalG", "btCalP"]) {
    const table = main.querySelector(`#${id}`);
    refreshWith(table, () => {
      renameColumns(table, { Actual: "Actual win rate", "Actual − model": "Difference (percentage points)" });
      if (id === "hmCal" || id === "btCalP") drawCalibration(table);
    });
  }
  if (main.dataset.page === "data" && typeof D !== "undefined") drawLeagueChart(main.querySelector("#daOut"), D.analysis);
}
