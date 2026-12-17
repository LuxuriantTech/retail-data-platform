// One physical line per record. Keep the line number for row-level feedback.
export function readCSV(text, header, parse, limit) {
  const lines = text.replace(/^\uFEFF/, "").split(/\r\n?|\n/);
  const title = lines.shift().trim();
  const sep = title.includes(";") ? ";" : ",";
  if (
    title
      .split(sep)
      .map((s) => s.trim())
      .join(",") !== header
  )
    throw Error("Colonnes inattendues. Utilisez l’en-tête du modèle CSV.");
  if (lines.length > limit + 1)
    throw Error("Limite de " + limit + " lignes dépassée.");
  const rows = [],
    issues = [],
    ids = new Set();
  for (const [i, line] of lines.entries()) {
    if (!line.trim()) continue;
    if (i >= limit) throw Error("Limite de " + limit + " lignes dépassée.");
    try {
      if (
        line.length > 2048 ||
        /[\x00-\x08\x0b-\x1f\u202a-\u202e\u2066-\u2069]/u.test(line)
      )
        throw Error("ligne trop longue ou caractères de contrôle");
      const values = [];
      let part = "",
        quoted = false,
        closed = false;
      for (let j = 0; j < line.length; j++) {
        const c = line[j];
        if (quoted && c === '"' && line[j + 1] === '"') {
          part += '"';
          j++;
        } else if (c === '"' && quoted) {
          quoted = false;
          closed = true;
        } else if (c === sep && !quoted) {
          values.push(part.trim());
          part = "";
          closed = false;
        } else if (c === '"' && !part && !closed) quoted = true;
        else if (closed || c === '"') throw Error("guillemets incorrects");
        else part += c;
      }
      if (quoted) throw Error("guillemets non fermés");
      values.push(part.trim());
      if (
        values.length !== header.split(",").length ||
        values.some((v) => !v || v.length > 96)
      )
        throw Error("colonne manquante, vide, en trop ou trop longue");
      const row = parse(values);
      if (ids.has(row.id)) throw Error("identifiant déjà présent");
      ids.add(row.id);
      rows.push({ ...row, line: i + 2 });
    } catch (error) {
      issues.push("Ligne " + (i + 2) + " · " + error.message);
    }
  }
  if (!rows.length)
    throw Error(issues[0] || "Le fichier ne contient aucune donnée.");
  return { rows, issues };
}
export function count(value, label, min = 0) {
  if (!/^\d{1,6}$/.test(value) || +value < min)
    throw Error(label + " incorrect");
  return +value;
}
export function cents(value) {
  if (!/^\d{1,5}([.,]\d{1,2})?$/.test(value)) throw Error("prix incorrect");
  return Math.round(Number(value.replace(",", ".")) * 100);
}
