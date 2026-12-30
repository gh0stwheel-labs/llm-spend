const $ = id => document.getElementById(id);
const dialog = document.querySelector("dialog");
const currency = new Intl.NumberFormat("en-US", {style:"currency", currency:"USD"});
const usd = cents => currency.format(cents / 100);
const signed = cents => (cents > 0 ? "+" : "") + usd(cents);
const total = rows => rows.reduce((sum, row) => sum + row.cents, 0);
const current = row => row.day >= "2025-09-08";
const owner = row => row.team ?? "Unallocated";

function tokens(rows) {
    const known = rows.filter(row => row.input_tokens !== null);
    if (!known.length) return "Unknown";
    const count = known.reduce((sum, row) => sum + row.input_tokens, 0);
    return count.toLocaleString("en-US") + (known.length < rows.length ? " · partial" : "");
}

function addRow(table, values) {
    const tr = $(table).insertRow();
    for (const value of values) tr.insertCell().append(value);
}

function inspect(name, rows) {
    $("name").textContent = name;
    $("records").replaceChildren();
    for (const r of rows) {
        addRow("records", [r.day, r.channel, r.resource, usd(r.cents), r.source + ":" + r.line]);
    }
    dialog.showModal();
    dialog.scrollTop = 0;
}

function chart(rows) {
    const daily = Array.from({length:14}, (_, i) =>
        total(rows.filter(row => Number(row.day.slice(-2)) === i + 1)));
    const max = Math.max(1, ...daily);
    $("chart").replaceChildren();
    ["Mon","Tue","Wed","Thu","Fri","Sat","Sun"].forEach((day,i) => {
        const el = document.createElement("div");
        el.className = "day";
        const pair = [daily[i], daily[i+7]];
        el.title = day + " · " + pair.map(usd).join(" → ");
        el.setAttribute("role", "img");
        el.setAttribute("aria-label", el.title);
        el.innerHTML = '<div class="bars">' + pair.map(v =>
            `<div class="bar" style="height:${v/max*84}%"><span>${usd(v)}</span></div>`
        ).join("") + "</div><small>" + day + "</small>";
        $("chart").append(el);
    });
}

function render() {
    const rows = facts.filter(r => !$("team").value || owner(r) === $("team").value);
    const week = rows.filter(current);
    const spend = total(week);
    const previous = total(rows) - spend;
    $("metrics").innerHTML = [
        ["Net spend", usd(spend), "Sep 8–14"],
        ["Weekly change", signed(spend-previous), "From " + usd(previous)],
        ["Unallocated", usd(total(week.filter(r => !r.team))), "No owner mapping"],
        ["Input tokens", tokens(week).split(" · ")[0], tokens(week).includes("partial") ? "Partial coverage" : "Reported usage"]
    ].map(([label,value,info]) => `<div><small>${label}</small><strong>${value}</strong><small>${info}</small></div>`).join("");
    chart(rows);
    const field = $("group").value;
    $("dimension").textContent = $("group").selectedOptions[0].text;
    const groups = new Map();
    for (const row of rows) {
        const key = row[field] ?? "Unallocated";
        if (!groups.has(key)) groups.set(key, []);
        groups.get(key).push(row);
    }
    $("details").replaceChildren();
    const summary = [...groups].map(([name, records]) => {
        const recent = records.filter(current);
        const after = total(recent);
        const before = total(records) - after;
        return {name, records, recent, before, after, change:after-before};
    }).sort((a,b) => Math.abs(b.change)-Math.abs(a.change));
    const top = summary[0];
    $("note").textContent = `Largest change · ${top.name} moved from ${usd(top.before)} to ${usd(top.after)} (${signed(top.change)}).`;
    for (const item of summary) {
        const button = document.createElement("button");
        button.textContent = item.name;
        button.onclick = () => inspect(item.name, item.records);
        addRow("details", [button, usd(item.before), usd(item.after), signed(item.change), tokens(item.recent)]);
    }
}

for (const name of new Set(facts.map(owner))) $("team").add(new Option(name, name));
$("team").onchange = $("group").onchange = render;
$("close").onclick = () => dialog.close();
render();
