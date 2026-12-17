import { readCSV, count, cents } from "./csv.mjs";
const header = "sku,produit,ventes,prix_eur,cout_eur,stock,seuil";
export function load(text) {
  const data = readCSV(
    text,
    header,
    ([id, name, sales, price, cost, onHand, min]) => {
      const units = count(sales, "volume");
      const revenue = units * cents(price);
      const margin = revenue - units * cents(cost);
      const stock = count(onHand, "stock"),
        threshold = count(min, "seuil");
      const alert =
        stock === 0 ? "Rupture" : stock <= threshold ? "Stock bas" : "";
      return { id, name, units, revenue, margin, stock, threshold, alert };
    },
    5000,
  );
  let revenue = 0,
    margin = 0,
    alerts = 0;
  for (const row of data.rows) {
    revenue += row.revenue;
    margin += row.margin;
    if (row.alert) alerts++;
    if (!Number.isSafeInteger(revenue) || !Number.isSafeInteger(margin))
      throw Error("Total hors limites. Réduisez le fichier.");
  }
  return { ...data, revenue, margin, alerts };
}
