// Draws the page from the files that pipeline/publish.py writes into data/.

const SCALE = [            // CPCB's categories and the highest AQI in each
  ["Good", 50], ["Satisfactory", 100], ["Moderate", 200],
  ["Poor", 300], ["Very Poor", 400], ["Severe", 500],
];
const POLLUTANTS = {
  "PM2.5": "fine dust (PM2.5)", PM10: "coarse dust (PM10)", O3: "ozone", CO: "carbon monoxide",
  NO2: "nitrogen dioxide", SO2: "sulphur dioxide", NH3: "ammonia",
};
const PLACE_TO_START = "bengaluru";

const byId = id => document.getElementById(id);
const level = aqi => SCALE.findIndex(([, highest]) => aqi <= highest);
const colour = aqi => `var(--aqi-${level(aqi) + 1})`;
const safe = text => String(text ?? "").replace(/[&<>"]/g, c => `&#${c.charCodeAt(0)};`);
const date = (day, options) => new Date(day).toLocaleDateString("en-GB", { timeZone: "UTC", ...options });
const longDate = day => date(day, { day: "numeric", month: "long", year: "numeric" });
const pollutants = city => (city.pollutants ?? "").split(" ").filter(Boolean).map(name => POLLUTANTS[name] ?? name);
const millions = n => `${(n / 1e6).toFixed(1)} million`;

let data;                  // latest.json
let history = {};          // the chosen city's own file

// ---------- small box that follows the pointer ----------

function showTip(event, text) {
  const tip = byId("tip");
  tip.textContent = text;
  tip.hidden = false;
  const right = Math.min(event.pageX + 14, window.scrollX + document.documentElement.clientWidth - tip.offsetWidth - 8);
  tip.style.left = `${right}px`;
  tip.style.top = `${event.pageY - tip.offsetHeight - 12}px`;
}
const hideTip = () => { byId("tip").hidden = true; };

// ---------- today ----------

function drawMap() {
  // A simple map projection: one degree east is shorter than one degree north.
  const x = city => (city.lon - 67.5) * 0.92 * 22;
  const y = city => (36 - city.lat) * 22;
  const placed = data.cities.filter(city => city.lat !== null).reverse();   // worst cities on top
  byId("map").innerHTML = `<svg viewBox="0 0 570 640" role="img" aria-label="Map of India with one dot per city, coloured by air quality">
    ${placed.map(city => `<circle cx="${x(city).toFixed(1)}" cy="${y(city).toFixed(1)}" r="7" fill="${colour(city.aqi)}" data-slug="${city.slug}"/>`).join("")}
    <text id="map-label"></text></svg>`;

  const cityAt = event => data.cities.find(city => city.slug === event.target.dataset.slug);
  byId("map").onclick = event => { if (cityAt(event)) location.hash = cityAt(event).slug; };
  byId("map").onpointermove = event => {
    const city = cityAt(event);
    city ? showTip(event, `${city.name}: ${city.aqi}, ${city.category}`) : hideTip();
  };
  byId("map").onpointerleave = hideTip;
}

function drawScale() {
  const counts = SCALE.map((_, i) => data.cities.filter(city => level(city.aqi) === i).length);
  const most = Math.max(...counts);
  byId("scale").tBodies[0].innerHTML = SCALE.map(([name, highest], i) => `<tr>
    <th scope="row">${name}</th>
    <td>${i ? SCALE[i - 1][1] + 1 : 0} to ${highest}</td>
    <td class="bar"><i style="width:${78 * counts[i] / most}%;background:var(--aqi-${i + 1})"></i>${counts[i]}</td></tr>`).join("");
}

function drawReading(city) {
  const sentences = [];
  if (city.change !== null) {
    sentences.push(city.change === 0 ? "The same as the day before."
      : `${Math.abs(city.change)} points ${city.change > 0 ? "higher" : "lower"} than the day before.`);
  }
  sentences.push(`Average of the last 7 days: ${city.week}${city.lastYear === null ? "" : `; of the same days a year earlier: ${city.lastYear}`}.`);
  const main = pollutants(city);
  if (main.length) sentences.push(`Main pollutant${main.length > 1 ? "s" : ""}: ${main.join(", ")}.`);
  sentences.push(city.stations === 1 ? "The city has one station." : `${city.reporting} of ${city.stations} stations reported.`);
  byId("reading").innerHTML = `<div class="value"><span class="number">${city.aqi}</span>
    <span class="category"><span class="swatch" style="background:${colour(city.aqi)}"></span> ${city.category}</span></div>
    <p>${sentences.map(safe).join(" ")}</p>`;
}

function drawRanks() {
  const row = city => `<tr><td><button data-slug="${city.slug}">${safe(city.name)}</button></td>
    <td class="state">${safe(city.state)}</td>
    <td class="number"><span class="swatch" style="background:${colour(city.aqi)}"></span> ${city.aqi}</td></tr>`;
  byId("highest").tBodies[0].innerHTML = data.cities.slice(0, 10).map(row).join("");
  byId("lowest").tBodies[0].innerHTML = data.cities.slice(-10).reverse().map(row).join("");
  document.querySelector(".ranks").onclick = event => {
    if (!event.target.dataset.slug) return;
    location.hash = event.target.dataset.slug;
    byId("city").scrollIntoView({ block: "center" });
  };
  byId("all").tBodies[0].innerHTML = [...data.cities].sort((a, b) => a.name.localeCompare(b.name)).map(city => `<tr>
    <td>${safe(city.name)}</td><td>${safe(city.state)}</td><td class="number">${city.aqi}</td><td>${city.category}</td>
    <td>${safe(pollutants(city).join(", "))}</td><td class="number">${city.reporting} of ${city.stations}</td></tr>`).join("");
}

// ---------- charts ----------

// The frame all charts share: gridlines at round values, and room for the labels.
function frame(element, height, highest, ticks, right = 8) {
  const width = element.clientWidth, left = 38, top = 12, bottom = height - 26;
  const y = value => bottom - (bottom - top) * value / highest;
  const grid = ticks.filter(tick => tick <= highest).map(tick => `<line class="grid" x1="${left}" x2="${width - right}" y1="${y(tick)}" y2="${y(tick)}"/>
    <text x="${left - 8}" y="${y(tick) + 5}" text-anchor="end">${tick}</text>`).join("");
  return { width, left, right: width - right, bottom, y, grid };
}

function drawDaily() {
  const element = byId("daily"), { start, aqi } = history.daily;
  const fits = Math.min(aqi.length, Math.floor((element.clientWidth - 46) / 2.2));      // fewer days on a phone
  const first = aqi.length - fits;
  const highest = Math.max(120, ...aqi.slice(first)) * 1.06;
  const f = frame(element, 240, highest, [0, 50, 100, 200, 300, 400, 500]);
  const step = Math.min((f.right - f.left) / fits, 12);      // a new city has only a few days
  const dayOf = i => new Date(Date.parse(start) + (first + i) * 864e5);
  let marks = "", months = "";
  for (let i = 0; i < fits; i++) {
    const value = aqi[first + i], x = f.left + i * step;
    if (value !== null) marks += `<rect x="${x.toFixed(2)}" y="${f.y(value).toFixed(1)}" width="${Math.max(step - 0.6, 1).toFixed(2)}" height="${(f.bottom - f.y(value)).toFixed(1)}" fill="${colour(value)}"/>`;
    const day = dayOf(i);
    if (day.getUTCDate() === 1 && i < fits - 12) {
      months += `<text x="${x}" y="${f.bottom + 19}">${date(day, { month: "short" })}${day.getUTCMonth() === 0 ? ` ${day.getUTCFullYear()}` : ""}</text>`;
    }
  }
  months ||= `<text x="${f.left}" y="${f.bottom + 19}">From ${longDate(dayOf(0))}</text>`;
  element.innerHTML = `<svg viewBox="0 0 ${f.width} 240" role="img" aria-label="Air quality index of ${safe(history.name)} on each of the last ${fits} days">${f.grid}${marks}${months}</svg>`;
  followPointer(element, f.left, step, fits, i => {
    const value = aqi[first + i], day = date(dayOf(i), { weekday: "short", day: "numeric", month: "short", year: "numeric" });
    return value === null ? `${day}: no value` : `${day}: ${value}, ${SCALE[level(value)][0]}`;
  });
}

function drawMonthly() {
  const element = byId("monthly"), { start, aqi } = history.monthly;
  if (aqi.length < 2) {
    element.innerHTML = `<p>${safe(history.name)} is new in the bulletin. The line starts after two finished months.</p>`;
    element.onpointermove = null;
    return;
  }
  const highest = Math.max(120, ...aqi) * 1.08;
  const f = frame(element, 220, highest, [0, 50, 100, 200, 300, 400, 500]);
  const step = (f.right - f.left) / Math.max(aqi.length - 1, 1);
  const firstMonth = new Date(start);
  const monthOf = i => new Date(Date.UTC(firstMonth.getUTCFullYear(), firstMonth.getUTCMonth() + i));
  let path = "", years = "", pen = "M";
  aqi.forEach((value, i) => {
    const x = (f.left + i * step).toFixed(1);
    if (value === null) pen = "M";                       // leave a gap where there are no readings
    else { path += `${pen}${x} ${f.y(value).toFixed(1)}`; pen = "L"; }
    if (monthOf(i).getUTCMonth() === 0 && i < aqi.length - 5 && (step > 4 || monthOf(i).getUTCFullYear() % 2)) {
      years += `<text x="${x}" y="${f.bottom + 19}">${monthOf(i).getUTCFullYear()}</text>`;
    }
  });
  element.innerHTML = `<svg viewBox="0 0 ${f.width} 220" role="img" aria-label="Monthly average air quality index of ${safe(history.name)}">${f.grid}
    <path class="line" stroke="var(--ink)" d="${path}"/>${years}</svg>`;
  followPointer(element, f.left - step / 2, step, aqi.length, i => {
    const month = date(monthOf(i), { month: "long", year: "numeric" });
    return aqi[i] === null ? `${month}: no readings` : `${month}: ${aqi[i]} on average`;
  });
}

function drawTrend() {
  const element = byId("trend"), years = data.trend, last = years.length - 1;
  const change = key => Math.round(100 * (years[last][key] / years[0][key] - 1));
  const moved = key => `${change(key) < 0 ? "fell" : "rose"} ${Math.abs(change(key))}%`;
  const names = { same: `The same ${years[last].sameStations} stations`, all: "All stations" };
  const room = 168, f = frame(element, 290, 170, [0, 50, 100, 150], room);
  const step = (f.right - f.left) / last, x = i => f.left + i * step;
  const line = (key, stroke) => `<path class="line" stroke="${stroke}" d="M${years.map((year, i) => `${x(i).toFixed(1)} ${f.y(year[key]).toFixed(1)}`).join("L")}"/>
    <circle cx="${x(last)}" cy="${f.y(years[last][key])}" r="4.5" fill="${stroke}"/>
    <text class="name" x="${x(last) + 12}" y="${f.y(years[last][key]) - 2}">${names[key]}</text>
    <text x="${x(last) + 12}" y="${f.y(years[last][key]) + 16}">${moved(key)} since ${years[0].year}</text>`;
  const labels = years.map((year, i) => i % (step > 40 ? 1 : 2) ? "" : `<text x="${x(i)}" y="${f.bottom + 19}" text-anchor="middle">${year.year}</text>`).join("");
  element.innerHTML = `<svg viewBox="0 0 ${f.width} 290" role="img" aria-label="Average index per year for all stations and for the stations that reported in every year">${f.grid}${line("same", "var(--blue)")}${line("all", "var(--orange)")}${labels}</svg>`;
  followPointer(element, f.left - step / 2, step, years.length, i =>
    `${years[i].year}\n${names.same}: ${Math.round(years[i].same)}\nAll ${years[i].stations} stations: ${Math.round(years[i].all)}`);
  byId("trend-text").textContent = `Averaged over all stations, the index ${moved("all")} from ${years[0].year} to ${years[last].year}. `
    + `But the network grew from ${years[0].stations} to ${years[last].stations} stations, and many of the new ones stand in cleaner places. `
    + `At the ${years[last].sameStations} stations that reported in every year, it ${moved("same")}. (January to November of each year.)`;
}

function followPointer(element, left, step, count, text) {
  element.onpointermove = event => {
    const i = Math.floor((event.clientX - element.getBoundingClientRect().left - left) / step);
    i >= 0 && i < count ? showTip(event, text(i)) : hideTip();
  };
  element.onpointerleave = hideTip;
}

// ---------- choosing a city ----------

async function choose(slug) {
  const city = data.cities.find(c => c.slug === slug) ?? data.cities.find(c => c.slug === PLACE_TO_START) ?? data.cities[0];
  byId("city").value = city.slug;
  drawReading(city);
  document.querySelectorAll(".city-name").forEach(span => { span.textContent = city.name; });

  document.querySelector(".map .chosen")?.classList.remove("chosen");
  const dot = document.querySelector(`.map [data-slug="${city.slug}"]`), label = byId("map-label");
  label.textContent = "";
  if (dot) {
    dot.classList.add("chosen");
    label.before(dot);                                   // draw it above its neighbours
    const atRight = dot.cx.baseVal.value > 380;
    label.textContent = city.name;
    label.setAttribute("x", dot.cx.baseVal.value + (atRight ? -14 : 14));
    label.setAttribute("y", dot.cy.baseVal.value + 6);
    label.setAttribute("text-anchor", atRight ? "end" : "start");
  }

  history = await fetch(`data/city/${city.slug}.json`).then(response => response.json());
  drawDaily();
  drawMonthly();
}

async function start() {
  data = await fetch("data/latest.json", { cache: "no-cache" }).then(response => response.json());
  const { facts } = data, daysOld = (Date.now() - Date.parse(data.day)) / 864e5;
  byId("lead").textContent = `The official air quality index (AQI) of ${data.cities.length} cities on ${longDate(data.day)}. `
    + (daysOld > 4 ? "No newer bulletin has arrived yet." : "This page updates itself every evening.");

  const when = new Date(data.updated).toLocaleString("en-GB", { timeZone: "Asia/Kolkata", day: "numeric", month: "long", year: "numeric", hour: "numeric", minute: "2-digit", hour12: true });
  byId("last-run").textContent = `Last run: ${when}, India time. ${facts.tests.passed} of ${facts.tests.run} data tests passed.`;
  byId("step-tables").textContent = `SQL models rebuild the tables from ${millions(facts.readings)} hourly readings of ${facts.stations} stations and ${facts.bulletins} bulletins. Readings from sensors that are stuck on one value (${facts.stuck.toLocaleString("en-US")} so far) are marked and left out.`;
  byId("step-tests").textContent = `${facts.tests.run} tests check the result. If an important one fails, the job stops and this page keeps the values of the day before.`;
  byId("step-check").textContent = `One test compares both sources. Worked out from the stations, the index is within 1 point of the official one on ${(100 * facts.agree / facts.compared).toFixed(1)}% of ${facts.compared.toLocaleString("en-US")} city-days.`;

  drawMap();
  drawScale();
  drawRanks();
  drawTrend();
  const names = [...data.cities].sort((a, b) => a.name.localeCompare(b.name));
  byId("city").innerHTML = names.map(city => `<option value="${city.slug}">${safe(city.name)}</option>`).join("");
  byId("city").disabled = false;
  // The chosen city is part of the address, so a link like .../#delhi opens Delhi.
  byId("city").onchange = event => { location.hash = event.target.value; };
  window.onhashchange = () => { if (names.some(city => `#${city.slug}` === location.hash)) choose(location.hash.slice(1)); };
  let waiting;
  window.onresize = () => { clearTimeout(waiting); waiting = setTimeout(() => { drawTrend(); drawDaily(); drawMonthly(); }, 150); };
  await choose(location.hash.slice(1));
}

start().catch(() => {
  byId("lead").textContent = "The data could not be loaded. Reload the page, or read the bulletins in the GitHub project linked below.";
});
