import { load } from "./engine.mjs";
import sample from "./sample.mjs";
export const $ = (s) => document.querySelector(s);
const euro = new Intl.NumberFormat("fr-FR", {
  style: "currency",
  currency: "EUR",
});
export const money = (n) => euro.format(n / 100);
export const signed = (n) => (n > 0 ? "+" : "") + money(n);
export function el(tag, cls = "", ...children) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  e.append(...children);
  return e;
}
export function metric(title, value, sub, cls = "") {
  return el(
    "div",
    "metric " + cls,
    el("span", "", title),
    el("strong", "", value),
    el("small", "", sub),
  );
}
export function select(title, options, value, fn) {
  const list = el("select");
  for (const [id, label] of options) list.add(new Option(label, id));
  list.value = value;
  list.onchange = () => fn(list.value);
  return el("label", "field", title, list);
}
export function table(head) {
  const body = el("tbody");
  const bar = el("tr");
  for (const label of head) {
    const th = el("th", "", label);
    th.scope = "col";
    bar.append(th);
  }
  const outer = el(
    "div",
    "scroll",
    el("table", "", el("thead", "", bar), body),
  );
  outer.tabIndex = 0;
  outer.setAttribute("role", "region");
  outer.setAttribute("aria-label", "Tableau détaillé à défilement horizontal");
  return [
    outer,
    body,
    (row) => {
      Array.from(row.cells).forEach((cell, i) => {
        cell.dataset.label = head[i];
      });
      body.append(row);
    },
  ];
}
export function boot(render) {
  let version = 0;
  function show(text, source) {
    const data = load(text);
    $("#error").hidden = true;
    $("#source").textContent =
      source +
      " · " +
      data.rows.length +
      (data.rows.length === 1 ? " ligne retenue" : " lignes retenues");
    const issues = $("#issues");
    issues.hidden = !data.issues.length;
    issues.open = false;
    issues.querySelector("summary").textContent =
      data.issues.length +
      (data.issues.length === 1
        ? " ligne ignorée · Voir le motif"
        : " lignes ignorées · Voir les motifs");
    issues
      .querySelector("ol")
      .replaceChildren(...data.issues.map((x) => el("li", "", x)));
    $("#status").textContent =
      $("#source").textContent +
      ". " +
      data.issues.length +
      (data.issues.length > 1 ? " erreurs." : " erreur.");
    render(data);
  }
  function reset() {
    version++;
    show(sample, "Exemple · " + $("#source").dataset.example);
  }
  $("#reset").onclick = reset;
  $("#import").onclick = () => $("#file").click();
  $("#file").onchange = async () => {
    const f = $("#file").files[0];
    if (!f) return;
    const epoch = ++version;
    $("#file").value = "";
    try {
      if (f.size > 1048576)
        throw Error("Fichier trop volumineux. Maximum 1 Mio.");
      const bytes = await f.arrayBuffer();
      if (epoch !== version) return;
      show(
        new TextDecoder("utf-8", { fatal: true }).decode(bytes),
        "Votre CSV",
      );
    } catch (e) {
      if (epoch !== version) return;
      $("#error").textContent =
        "Import refusé. " +
        (e instanceof TypeError ? "Vérifiez l’encodage UTF-8." : e.message) +
        " Les données précédentes restent affichées.";
      $("#error").hidden = false;
    }
  };
  reset();
}
