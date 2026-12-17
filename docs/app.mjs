import { $, el, money, metric, boot, table } from "./ui.mjs";
boot(({ rows, revenue, margin, alerts, issues }) => {
  const stats = el(
    "section",
    "stats",
    metric(
      "Chiffre d’affaires",
      money(revenue),
      rows.reduce((s, r) => s + r.units, 0) + " unités vendues",
      "featured",
    ),
    metric(
      "Marge brute",
      money(margin),
      revenue
        ? ((100 * margin) / revenue).toLocaleString("fr-FR", {
            maximumFractionDigits: 1,
          }) + " % du chiffre d’affaires"
        : "Taux non calculable",
    ),
    metric(
      "Alertes de stock",
      String(alerts),
      "Ruptures de stock · " + rows.filter((r) => !r.stock).length,
    ),
  );
  const chart = el(
    "section",
    "box",
    el("h2", "", "Ventes par produit"),
    el("p", "muted", "Les cinq premiers par chiffre d’affaires"),
  );
  const leaders = [...rows].sort((a, b) => b.revenue - a.revenue).slice(0, 5);
  for (const r of leaders) {
    const meter = el("meter");
    meter.max = leaders[0].revenue || 1;
    meter.value = r.revenue;
    meter.setAttribute("aria-label", r.name + " · " + money(r.revenue));
    chart.append(
      el(
        "div",
        "bar",
        el("span", "", r.name),
        meter,
        el("strong", "", money(r.revenue)),
      ),
    );
  }
  const problems = rows
    .filter((r) => r.alert || r.margin < 0)
    .sort((a, b) => a.stock - b.stock);
  const panel = el(
    "section",
    "box",
    el("h2", "", "À contrôler"),
    el("p", "muted", "Stock au seuil ou en dessous, marge négative"),
  );
  if (!problems.length) panel.append(el("p", "", "Aucun signal détecté."));
  for (const r of problems.slice(0, 4))
    panel.append(
      el(
        "div",
        "line",
        el("strong", "", r.name),
        el("span", "tag warn", r.alert || "Vente à perte"),
        el("span", "", r.alert ? r.stock + " en stock" : money(r.margin)),
      ),
    );
  const search = el("input");
  search.type = "search";
  search.placeholder = "Nom ou référence";
  search.setAttribute("aria-label", "Chercher un produit");
  const only = el("input");
  only.type = "checkbox";
  const [list, body, appendRow] = table([
    "Produit",
    "Ventes",
    "Chiffre d’affaires",
    "Marge brute",
    "Stock / seuil",
    "État",
  ]);
  const results = el("span", "muted");
  results.role = "status";
  let page = 0;
  const prev = el("button", "", "Précédent"),
    next = el("button", "", "Suivant");
  function update() {
    const data = (only.checked ? problems : rows).filter((r) =>
      (r.name + " " + r.id)
        .toLowerCase()
        .includes(search.value.trim().toLowerCase()),
    );
    const start = page * 20;
    body.replaceChildren();
    for (const r of data.slice(start, start + 20)) {
      const state = [r.alert, r.margin < 0 ? "Vente à perte" : ""]
        .filter(Boolean)
        .join(" · ");
      appendRow(
        el(
          "tr",
          "",
          el("td", "", el("strong", "", r.name), el("small", "", r.id)),
          el("td", "", r.units),
          el("td", "", money(r.revenue)),
          el("td", "", money(r.margin)),
          el("td", "", r.stock + " / " + r.threshold),
          el(
            "td",
            "",
            el("span", state ? "tag warn" : "tag", state || "Normal"),
          ),
        ),
      );
    }
    prev.disabled = !page;
    next.disabled = start + 20 >= data.length;
    results.textContent = data.length
      ? start +
        1 +
        " à " +
        Math.min(data.length, start + 20) +
        " sur " +
        data.length
      : "Aucun produit trouvé";
  }
  prev.onclick = () => {
    page--;
    update();
  };
  next.onclick = () => {
    page++;
    update();
  };
  search.oninput = only.onchange = () => {
    page = 0;
    update();
  };
  update();
  const report = el(
    "section",
    "box",
    el(
      "div",
      "head",
      el("h2", "", "Détail des produits"),
      el("div", "actions", el("label", "check", only, "À contrôler"), search),
    ),
    list,
    el("div", "head bottom", results, el("div", "actions", prev, next)),
  );
  $("#view").replaceChildren(stats, el("div", "split", chart, panel), report);
  if (issues.length) $("#view").before($("#issues"));
});
