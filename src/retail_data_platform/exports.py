"""Exports contractuels, audit reproductible, lineage et dashboard autonome."""

from __future__ import annotations

import hashlib
import html
import json
import os
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import psycopg
from psycopg.rows import dict_row, tuple_row

OFFER_COLUMNS = (
    "id",
    "supplier",
    "name",
    "brand",
    "variant",
    "pack",
    "quantity",
    "unit",
    "price_cents",
    "source",
)


def _json_safe(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    return value


def _atomic_write(path: Path, content: str) -> None:
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    temporary.write_text(content, encoding="utf-8")
    temporary.replace(path)


def _write_json(path: Path, payload: Any) -> None:
    _atomic_write(
        path,
        json.dumps(_json_safe(payload), ensure_ascii=False, indent=2, sort_keys=True) + "\n",
    )


def _data_fingerprint(connection: psycopg.Connection[Any]) -> str:
    digest = hashlib.sha256()
    queries = (
        "select event_id from raw.events order by event_id",
        "select quarantine_id from raw.quarantine_events order by quarantine_id",
        """
        select id || '|' || observed_at::text || '|' || price_cents::text
        from analytics.fct_offer_prices order by id, observed_at
        """,
    )
    with connection.cursor(row_factory=tuple_row) as cursor:
        for query in queries:
            cursor.execute(query)
            for row in cursor:
                digest.update(str(row[0]).encode("utf-8"))
                digest.update(b"\n")
    return digest.hexdigest()


def audit_snapshot(dsn: str) -> dict[str, Any]:
    """Capture les volumes et une empreinte stable des faits, sans modifier la base."""
    with psycopg.connect(dsn, row_factory=dict_row) as connection:
        counts = connection.execute(
            """
            select
                (select count(*) from raw.events) as raw_events,
                (select count(*) from raw.quarantine_events) as quarantine_events,
                (select count(*) from analytics.int_offer_versions) as offer_versions,
                (select count(*) from analytics.mart_purchase_offers) as current_offers,
                (select count(*) from analytics.mart_anomalies) as anomalies,
                (select coalesce(sum(units), 0) from analytics.fct_sales_daily) as sold_units,
                (select count(*) from analytics.fct_stock_daily) as stock_daily_rows
            """
        ).fetchone()
        return {
            "counts": _json_safe(dict(counts)),
            "data_fingerprint": _data_fingerprint(connection),
        }


def save_audit_snapshot(dsn: str, output_path: Path) -> dict[str, Any]:
    snapshot = audit_snapshot(dsn)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    _write_json(output_path, snapshot)
    return snapshot


def _read_lineage(manifest_path: Path) -> dict[str, Any]:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    catalog: dict[str, dict[str, Any]] = {}
    catalog.update(manifest.get("nodes", {}))
    catalog.update(manifest.get("sources", {}))

    nodes: list[dict[str, Any]] = []
    for unique_id, node in catalog.items():
        resource_type = node.get("resource_type")
        if resource_type not in {"model", "source"}:
            continue
        dependencies = []
        for dependency_id in node.get("depends_on", {}).get("nodes", []):
            dependency = catalog.get(dependency_id, {})
            dependencies.append(dependency.get("name", dependency_id))
        nodes.append(
            {
                "id": unique_id,
                "name": node.get("name", unique_id),
                "resource_type": resource_type,
                "materialized": node.get("config", {}).get("materialized"),
                "depends_on": sorted(dependencies),
            }
        )
    return {
        "format_version": 1,
        "generated_by": "dbt manifest",
        "nodes": sorted(nodes, key=lambda node: (node["resource_type"], node["name"])),
    }


def _format_eur(cents: int) -> str:
    return f"{cents / 100:,.2f} €".replace(",", " ").replace(".", ",")


def _dashboard_html(data: dict[str, Any]) -> str:
    offers = data["offers"]
    anomalies = data["anomalies"]
    incidents = data["incidents"]
    suppliers = data["suppliers"]
    history = data["price_history"]
    stats = data["stats"]
    replay_label = "confirmé" if data["idempotent_replay"] else "non évalué"

    best = {item["base_id"]: item for item in data["comparisons"]}

    def alternative(identifier: str) -> str:
        candidate = best.get(identifier)
        if candidate is None:
            return "Aucune"
        code = html.escape(candidate["alternative_id"])
        supplier = html.escape(candidate["supplier"])
        gap = _format_eur(int(candidate["savings_cents"]))
        return (
            f'<strong data-alternative="{code}">{supplier} · {code}</strong>'
            f"<small>{gap} de moins par lot</small>"
        )

    offer_rows = "".join(
        "<tr>"
        f'<td><span class="offer-id">{html.escape(str(offer["id"]))}</span></td>'
        f"<td><strong>{html.escape(str(offer['name']))}</strong>"
        f"<small>{html.escape(str(offer['brand']))} · {html.escape(str(offer['variant']))}</small></td>"
        f"<td>{html.escape(str(offer['supplier']))}</td>"
        f"<td>{offer['pack']} × {offer['quantity']} {html.escape(str(offer['unit']))}</td>"
        f'<td class="money">{_format_eur(int(offer["price_cents"]))}</td>'
        f"<td>{alternative(offer['id'])}</td>"
        f"<td><code>{html.escape(str(offer['source']))}</code></td>"
        "</tr>"
        for offer in offers
    )
    anomaly_rows = "".join(
        f'<article class="incident incident--{html.escape(str(item["severity"]))}" '
        f'data-severity="{html.escape(str(item["severity"]))}">'
        f'<div><span class="incident__type">{html.escape(str(item["anomaly_type"]))}</span>'
        f"<time>{html.escape(str(item['event_date']))}</time></div>"
        f"<h3>{html.escape(str(item['offer_id']))}</h3>"
        f"<p>{html.escape(str(item['detail']))}</p>"
        "</article>"
        for item in anomalies[:24]
    )
    incident_rows = "".join(
        "<tr>"
        f"<td>{html.escape(str(item['error_code']))}</td>"
        f"<td><code>{html.escape(str(item['source_file']))}:{item['source_line']}</code></td>"
        f"<td>{html.escape(str(item['error_detail']))}</td>"
        "</tr>"
        for item in incidents
    )
    supplier_rows = "".join(
        "<li>"
        f"<span>{html.escape(str(item['supplier']))}</span>"
        f"<strong>{item['offer_count']} offres</strong>"
        f"<small>{item['anomaly_count']} signaux</small>"
        "</li>"
        for item in suppliers
    )
    maximum_price = max((int(item["price_cents"]) for item in history), default=1)
    history_bars = "".join(
        "<li>"
        f"<span>{html.escape(str(item['id']))}</span>"
        f'<div class="price-bar"><i style="--width:{max(4, round(100 * int(item["price_cents"]) / maximum_price))}%"></i></div>'
        f"<strong>{_format_eur(int(item['price_cents']))}</strong>"
        f"<time>{html.escape(str(item['observed_at']))[:10]}</time>"
        "</li>"
        for item in history
    )
    embedded_data = json.dumps(_json_safe(data), ensure_ascii=False, separators=(",", ":")).replace(
        "<", "\\u003c"
    )

    template = """<!doctype html>
<html lang="fr">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="color-scheme" content="light">
  <title>Vigie Rayon — contrôle des données retail</title>
  <style>
    :root {
      --paper: #f4f0e5;
      --paper-deep: #e8e0cf;
      --ink: #17231d;
      --muted: #59665f;
      --line: #c9c1af;
      --cobalt: #3156d3;
      --signal: #d84f35;
      --acid: #c8ef72;
      --white: #fffdf7;
      --radius: 18px;
      --shadow: 0 18px 50px rgba(23, 35, 29, .10);
      --mono: ui-monospace, "SFMono-Regular", Consolas, monospace;
      --sans: Inter, ui-sans-serif, system-ui, -apple-system, "Segoe UI", sans-serif;
    }
    * { box-sizing: border-box; }
    html { scroll-behavior: smooth; }
    body {
      margin: 0;
      color: var(--ink);
      background:
        linear-gradient(90deg, rgba(23,35,29,.035) 1px, transparent 1px) 0 0 / 28px 28px,
        linear-gradient(rgba(23,35,29,.035) 1px, transparent 1px) 0 0 / 28px 28px,
        var(--paper);
      font: 16px/1.5 var(--sans);
    }
    .skip-link { position: fixed; left: 1rem; top: -5rem; z-index: 20; padding: .7rem 1rem; background: var(--ink); color: white; }
    .skip-link:focus { top: 1rem; }
    .shell { width: min(1240px, calc(100% - 32px)); margin: 0 auto; padding: 28px 0 72px; }
    .mast {
      display: grid;
      grid-template-columns: minmax(0, 1.65fr) minmax(260px, .75fr);
      min-height: 330px;
      border: 2px solid var(--ink);
      border-radius: 30px;
      overflow: hidden;
      background: var(--white);
      box-shadow: var(--shadow);
    }
    .mast__main { position: relative; padding: clamp(30px, 6vw, 72px); isolation: isolate; }
    .eyebrow { display: inline-flex; gap: .6rem; align-items: center; margin: 0 0 2rem; font: 700 .76rem/1 var(--mono); letter-spacing: .14em; text-transform: uppercase; }
    .eyebrow::before { content: ""; width: 34px; height: 8px; background: var(--signal); }
    h1 { max-width: 760px; margin: 0; font-size: clamp(2.7rem, 7vw, 6.7rem); line-height: .88; letter-spacing: -.075em; }
    .lede { max-width: 680px; margin: 2rem 0 0; color: var(--muted); font-size: clamp(1rem, 2vw, 1.2rem); }
    .mast__rail { display: flex; flex-direction: column; justify-content: space-between; padding: 32px; color: var(--paper); background: var(--ink); }
    .rail-code { color: var(--acid); font: 700 .82rem var(--mono); letter-spacing: .12em; }
    .rail-score { margin-top: 3rem; }
    .rail-score strong { display: block; font-size: clamp(4rem, 9vw, 7rem); line-height: .8; letter-spacing: -.08em; }
    .rail-score span { display: block; margin-top: 1rem; color: #b8c2bc; }
    .rail-foot { padding-top: 1rem; border-top: 1px solid #536159; font: .78rem var(--mono); }
    .kpis { display: grid; grid-template-columns: repeat(4, 1fr); gap: 14px; margin: 22px 0 48px; }
    .kpi { padding: 22px; border: 1px solid var(--line); border-radius: var(--radius); background: rgba(255,253,247,.82); }
    .kpi span { display: block; color: var(--muted); font: .74rem var(--mono); text-transform: uppercase; letter-spacing: .08em; }
    .kpi strong { display: block; margin-top: .5rem; font-size: 2rem; letter-spacing: -.05em; }
    .kpi--acid { background: var(--acid); border-color: var(--ink); }
    section { margin-top: 48px; }
    .section-head { display: flex; align-items: end; justify-content: space-between; gap: 20px; margin-bottom: 18px; }
    .section-head h2 { margin: 0; font-size: clamp(1.7rem, 4vw, 3.2rem); letter-spacing: -.055em; }
    .section-head p { max-width: 480px; margin: 0; color: var(--muted); }
    .surface { border: 1px solid var(--line); border-radius: var(--radius); background: var(--white); box-shadow: 0 8px 26px rgba(23,35,29,.06); overflow: hidden; }
    .table-wrap { overflow-x: auto; }
    table { width: 100%; border-collapse: collapse; min-width: 820px; }
    caption { padding: 16px 20px; text-align: left; color: var(--muted); font-size: .86rem; }
    th { color: var(--muted); background: var(--paper-deep); font: 700 .72rem var(--mono); letter-spacing: .06em; text-align: left; text-transform: uppercase; }
    th, td { padding: 15px 18px; border-bottom: 1px solid var(--line); vertical-align: top; }
    tbody tr:last-child td { border-bottom: 0; }
    tbody tr:hover { background: #f8f6ef; }
    td small { display: block; margin-top: 3px; color: var(--muted); }
    code, .offer-id { font: 700 .76rem var(--mono); }
    .offer-id { display: inline-block; padding: 4px 8px; color: white; background: var(--cobalt); border-radius: 999px; }
    .money { font-weight: 850; white-space: nowrap; }
    .split { display: grid; grid-template-columns: 1.2fr .8fr; gap: 22px; }
    .panel { padding: clamp(22px, 4vw, 38px); }
    .panel h2, .panel h3 { margin-top: 0; letter-spacing: -.04em; }
    .history { list-style: none; margin: 1.5rem 0 0; padding: 0; }
    .history li { display: grid; grid-template-columns: 35px minmax(80px, 1fr) 70px 95px; gap: 10px; align-items: center; padding: 9px 0; border-top: 1px solid var(--line); font: .78rem var(--mono); }
    .price-bar { height: 10px; background: var(--paper-deep); border-radius: 20px; overflow: hidden; }
    .price-bar i { display: block; width: var(--width); height: 100%; background: var(--cobalt); border-radius: inherit; transform-origin: left; animation: grow .7s ease-out both; }
    .suppliers { list-style: none; margin: 1rem 0 0; padding: 0; }
    .suppliers li { display: grid; grid-template-columns: 1fr auto; padding: 14px 0; border-top: 1px solid #536159; }
    .suppliers small { grid-column: 1 / -1; color: #a7b3ac; }
    .panel--dark { color: var(--paper); background: var(--ink); }
    .filters { display: flex; flex-wrap: wrap; gap: 8px; }
    button { padding: 9px 14px; border: 1px solid var(--ink); border-radius: 999px; color: var(--ink); background: transparent; font: 700 .78rem var(--mono); cursor: pointer; }
    button:hover, button:focus-visible, button[aria-pressed="true"] { color: white; background: var(--ink); outline-offset: 3px; }
    .incident-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px; margin-top: 18px; }
    .incident { min-height: 170px; padding: 20px; border: 1px solid var(--ink); border-radius: var(--radius); background: var(--white); }
    .incident--haute { border-top: 8px solid var(--signal); }
    .incident--moyenne { border-top: 8px solid var(--cobalt); }
    .incident > div { display: flex; justify-content: space-between; gap: 8px; color: var(--muted); font: .72rem var(--mono); }
    .incident h3 { margin: 1.6rem 0 .4rem; font-size: 1.5rem; }
    .incident p { margin: 0; color: var(--muted); }
    .incident[hidden] { display: none; }
    footer { display: flex; justify-content: space-between; gap: 24px; margin-top: 64px; padding-top: 24px; border-top: 2px solid var(--ink); font: .78rem var(--mono); }
    @keyframes grow { from { transform: scaleX(0); } }
    @media (max-width: 900px) {
      .mast, .split { grid-template-columns: 1fr; }
      .mast__rail { min-height: 260px; }
      .kpis { grid-template-columns: repeat(2, 1fr); }
      .incident-grid { grid-template-columns: repeat(2, 1fr); }
    }
    @media (max-width: 580px) {
      .shell { width: min(100% - 20px, 1240px); padding-top: 10px; }
      .mast { border-radius: 20px; }
      .mast__main, .mast__rail { padding: 24px; }
      .mast__rail { min-height: auto; gap: 14px; }
      .rail-score { display: flex; align-items: center; gap: 16px; margin: 0; }
      .rail-score strong { font-size: 3rem; }
      .rail-score span { margin-top: 0; }
      .kpis { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; margin: 12px 0 24px; }
      .kpi { padding: 14px; }
      .kpi span { font-size: .67rem; letter-spacing: .02em; }
      .kpi strong { font-size: 1.65rem; }
      .incident-grid { grid-template-columns: 1fr; }
      section { margin-top: 28px; }
      h1 { font-size: clamp(2.1rem, 10.5vw, 2.7rem); line-height: .98; }
      .lede { margin-top: 1.1rem; }
      .eyebrow { margin-bottom: 1.2rem; }
      .table-wrap:focus-visible { outline: 3px solid var(--cobalt); outline-offset: 3px; }
      .section-head, footer { align-items: start; flex-direction: column; }
      .history li { grid-template-columns: 30px 1fr 70px; }
      .history time { grid-column: 2 / -1; }
    }
    @media (prefers-reduced-motion: reduce) {
      *, *::before, *::after { scroll-behavior: auto !important; animation: none !important; transition: none !important; }
    }
  </style>
</head>
<body>
  <a class="skip-link" href="#contenu">Aller au contenu</a>
  <main class="shell" id="contenu">
    <header class="mast">
      <div class="mast__main">
        <p class="eyebrow">Vigie rayon · contrôle local</p>
        <h1>Les écarts avant les décisions.</h1>
        <p class="lede">Vue française des offres, historiques de prix, ruptures et rejets. Les chiffres proviennent du warehouse PostgreSQL et des modèles dbt de cette exécution.</p>
      </div>
      <aside class="mast__rail" aria-label="État du pipeline">
        <span class="rail-code">RDP / SNAPSHOT 01</span>
        <div class="rail-score"><strong>__OFFER_COUNT__</strong><span>offres actuelles contrôlées</span></div>
        <div class="rail-foot">Replay idempotent : __REPLAY_LABEL__<br>Contrat local v1 · données synthétiques</div>
      </aside>
    </header>

    <section class="kpis" aria-label="Indicateurs principaux">
      <article class="kpi kpi--acid"><span>Événements bruts</span><strong>__RAW_EVENTS__</strong></article>
      <article class="kpi"><span>Versions de prix</span><strong>__VERSIONS__</strong></article>
      <article class="kpi"><span>Anomalies</span><strong>__ANOMALIES__</strong></article>
      <article class="kpi"><span>Quarantaines</span><strong>__QUARANTINES__</strong></article>
    </section>

    <section aria-labelledby="offres-title">
      <div class="section-head"><h2 id="offres-title">Offres actuelles</h2><p>Le prix est celui du lot. La source conserve le fichier et la ligne pour remonter jusqu'au snapshot.</p></div>
      <div class="surface table-wrap" tabindex="0" role="region" aria-label="Prix et comparaisons par lot">
        <table>
          <caption>Les écarts concernent les lots de même famille, marque, variante, quantité et unité.</caption>
          <thead><tr><th scope="col">ID</th><th scope="col">Produit</th><th scope="col">Fournisseur</th><th scope="col">Conditionnement</th><th scope="col">Prix</th><th scope="col">Offre moins chère</th><th scope="col">Source</th></tr></thead>
          <tbody>__OFFER_ROWS__</tbody>
        </table>
      </div>
    </section>

    <section class="split" aria-label="Historique et fournisseurs">
      <article class="surface panel"><h2>Trajectoires de prix</h2><p>Chaque barre est une observation historique dédupliquée.</p><ol class="history">__HISTORY_BARS__</ol></article>
      <article class="surface panel panel--dark"><h2>Fournisseurs</h2><p>Couverture de la dernière photographie et signaux associés.</p><ul class="suppliers">__SUPPLIER_ROWS__</ul></article>
    </section>

    <section aria-labelledby="anomalies-title">
      <div class="section-head"><div><h2 id="anomalies-title">Signaux à examiner</h2><p>Ce sont des règles explicites, pas des recommandations d'achat.</p></div>
        <div class="filters" aria-label="Filtrer par sévérité"><button type="button" data-filter="all" aria-pressed="true">Toutes</button><button type="button" data-filter="haute" aria-pressed="false">Haute</button><button type="button" data-filter="moyenne" aria-pressed="false">Moyenne</button></div>
      </div>
      <div class="incident-grid" aria-live="polite">__ANOMALY_ROWS__</div>
    </section>

    <section aria-labelledby="quality-title">
      <div class="section-head"><h2 id="quality-title">Quarantaine</h2><p>Les lignes invalides restent visibles sans entrer dans les faits analytiques.</p></div>
      <div class="surface table-wrap"><table><caption>Incidents de qualité conservés par source.</caption><thead><tr><th scope="col">Code</th><th scope="col">Source</th><th scope="col">Motif</th></tr></thead><tbody>__INCIDENT_ROWS__</tbody></table></div>
    </section>

    <footer><span>Vigie Rayon · démonstration locale privée</span><span>PostgreSQL 16 → dbt-postgres → HTML autonome</span></footer>
  </main>
  <script type="application/json" id="dashboard-data">__EMBEDDED_DATA__</script>
  <script>
    (() => {
      const buttons = [...document.querySelectorAll('[data-filter]')];
      const cards = [...document.querySelectorAll('[data-severity]')];
      buttons.forEach((button) => button.addEventListener('click', () => {
        const selected = button.dataset.filter;
        buttons.forEach((candidate) => candidate.setAttribute('aria-pressed', String(candidate === button)));
        cards.forEach((card) => { card.hidden = selected !== 'all' && card.dataset.severity !== selected; });
      }));
    })();
  </script>
</body>
</html>
"""
    replacements = {
        "__OFFER_COUNT__": str(len(offers)),
        "__REPLAY_LABEL__": replay_label,
        "__RAW_EVENTS__": str(stats["raw_events"]),
        "__VERSIONS__": str(stats["offer_versions"]),
        "__ANOMALIES__": str(len(anomalies)),
        "__QUARANTINES__": str(stats["quarantine_events"]),
        "__OFFER_ROWS__": offer_rows,
        "__HISTORY_BARS__": history_bars,
        "__SUPPLIER_ROWS__": supplier_rows,
        "__ANOMALY_ROWS__": anomaly_rows,
        "__INCIDENT_ROWS__": incident_rows,
        "__EMBEDDED_DATA__": embedded_data,
    }
    for marker, value in replacements.items():
        template = template.replace(marker, value)
    return template


def export_artifacts(
    dsn: str,
    output_dir: Path,
    *,
    manifest_path: Path,
    before_snapshot: dict[str, Any] | None = None,
    intentional_failure_exit_code: int | None = None,
) -> dict[str, Any]:
    """Produit les artefacts locaux atomiquement depuis les marts dbt."""
    output_dir.mkdir(parents=True, exist_ok=True)
    with psycopg.connect(dsn, row_factory=dict_row) as connection:
        offer_rows = connection.execute(
            """
            select id, supplier, name, brand, variant, pack, quantity, unit,
                   price_cents, source
            from analytics.mart_purchase_offers
            order by case id when 'a1' then 1 when 'b1' then 2 when 'c1' then 3 else 4 end,
                     id
            """
        ).fetchall()
        offers = [{column: row[column] for column in OFFER_COLUMNS} for row in offer_rows]
        comparisons = connection.execute(
            """
            select distinct on (m.base_id)
                m.base_id, m.alternative_id, m.savings_cents, candidate.supplier
            from analytics.mart_offer_comparisons m
            join analytics.mart_purchase_offers candidate on candidate.id = m.alternative_id
            order by m.base_id, m.savings_cents desc, m.alternative_id
            """
        ).fetchall()
        anomalies = connection.execute(
            """
            select anomaly_type, event_date, offer_id, severity, detail, metric_value
            from analytics.mart_anomalies
            order by case severity when 'haute' then 1 else 2 end, event_date desc, offer_id
            limit 100
            """
        ).fetchall()
        incidents = connection.execute(
            """
            select error_code, source_file, source_line, error_detail
            from analytics.mart_data_quality_incidents
            order by source_file, source_line
            """
        ).fetchall()
        suppliers = connection.execute(
            """
            select supplier, offer_count, average_price_cents, anomaly_count
            from analytics.mart_supplier_summary order by supplier
            """
        ).fetchall()
        price_history = connection.execute(
            """
            select id, supplier, price_cents, observed_at
            from analytics.fct_offer_prices
            order by id, observed_at
            """
        ).fetchall()
        stats = connection.execute(
            """
            select
                (select count(*) from raw.events) as raw_events,
                (select count(*) from raw.quarantine_events) as quarantine_events,
                (select count(*) from analytics.int_offer_versions) as offer_versions
            """
        ).fetchone()
        runs = connection.execute(
            """
            select run_id, mode, status, files_completed, resume_count,
                   started_at::text, completed_at::text, failure_reason
            from ops.ingestion_runs order by started_at, run_id
            """
        ).fetchall()
        run_events = connection.execute(
            """
            select run_id, event_type, details, created_at::text
            from ops.run_events order by event_id
            """
        ).fetchall()
        file_checkpoints = connection.execute(
            """
            select run_id, file_name, status, seen_count, accepted_count,
                   quarantined_count, duplicate_count
            from ops.ingestion_files order by run_id, file_name
            """
        ).fetchall()

    current_snapshot = audit_snapshot(dsn)
    idempotent_replay = bool(
        before_snapshot
        and before_snapshot.get("data_fingerprint") == current_snapshot["data_fingerprint"]
        and before_snapshot.get("counts") == current_snapshot["counts"]
    )
    dashboard_data = {
        "offers": _json_safe(offers),
        "comparisons": _json_safe(comparisons),
        "anomalies": _json_safe([dict(row) for row in anomalies]),
        "incidents": _json_safe([dict(row) for row in incidents]),
        "suppliers": _json_safe([dict(row) for row in suppliers]),
        "price_history": _json_safe([dict(row) for row in price_history]),
        "stats": _json_safe(dict(stats)),
        "idempotent_replay": idempotent_replay,
    }
    report = {
        "format_version": 1,
        "intentional_failure_exit_code": intentional_failure_exit_code,
        "intentional_failure_observed": intentional_failure_exit_code == 75,
        "idempotent_replay": idempotent_replay,
        "before_replay": before_snapshot,
        "after_replay": current_snapshot,
        "runs": _json_safe([dict(row) for row in runs]),
        "run_events": _json_safe([dict(row) for row in run_events]),
        "file_checkpoints": _json_safe([dict(row) for row in file_checkpoints]),
    }
    lineage = _read_lineage(manifest_path)

    _write_json(output_dir / "offers.json", {"version": 1, "offers": offers})
    _write_json(output_dir / "lineage.json", lineage)
    _write_json(output_dir / "run-report.json", report)
    _atomic_write(output_dir / "index.html", _dashboard_html(dashboard_data))
    return {
        "offer_count": len(offers),
        "anomaly_count": len(anomalies),
        "quarantine_count": len(incidents),
        "idempotent_replay": idempotent_replay,
        "output_dir": str(output_dir.resolve()),
    }
