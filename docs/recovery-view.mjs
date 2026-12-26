import recorded from "./recovery-sample.mjs";
import { inspectRecovery } from "./recovery.mjs";

const output = document.querySelector("#recovery-output");
const input = document.querySelector("#report-file");
const example = document.querySelector("#report-example");
const download = document.querySelector("#report-download");
const format = new Intl.NumberFormat("fr-FR").format;
let version = 0;

download.href = URL.createObjectURL(new Blob([recorded], { type: "application/json" }));
function show(text, source) {
  const { saved, remaining, accepted, rejected, replayed } = inspectRecovery(JSON.parse(text));
  const summary = document.createElement("strong");
  summary.textContent = source + " · Aucun ajout au rejeu";
  const steps = document.createElement("ol");
  for (const step of [
    `Arrêt simulé après ${saved} fichiers sur ${saved + remaining}.`,
    `Reprise des ${remaining} autres. Au total, ${format(accepted)} lignes acceptées et ${format(rejected)} isolées.`,
    `Nouvel import des ${format(replayed)} lignes. Les compteurs et les empreintes enregistrés sont identiques.`,
  ]) {
    const item = document.createElement("li");
    item.textContent = step;
    steps.append(item);
  }
  output.replaceChildren(summary, steps);
  output.removeAttribute("data-error");
}

function reset() {
  version++;
  input.value = "";
  show(recorded, "Exemple enregistré");
}
input.addEventListener("change", async () => {
  const file = input.files[0];
  if (!file) return;
  const request = ++version;
  input.value = "";
  output.textContent = "Vérification en cours…";
  try {
    if (file.size > 1048576) throw Error("Rapport refusé. Maximum 1 Mio.");
    const bytes = await file.arrayBuffer();
    if (request !== version) return;
    show(new TextDecoder("utf-8", { fatal: true }).decode(bytes), "Votre rapport");
  } catch (error) {
    if (request !== version) return;
    output.dataset.error = "true";
    output.textContent = error instanceof Error && error.message.startsWith("Rapport refusé.")
      ? error.message : "Rapport illisible. Choisissez un fichier JSON en UTF-8.";
  }
});
example.addEventListener("click", reset);
document.querySelector("#report-import").addEventListener("click", () => input.click());
reset();
