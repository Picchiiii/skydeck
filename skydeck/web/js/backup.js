/** Backups on the settings page. */

import { api, el } from "./api.js";

const byId = (id) => document.getElementById(id);
const restore = byId("restore");
const file = byId("restore-file");
const message = byId("backup-message");

const when = (iso) => new Date(iso).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });

/** Load and draw the automatic backups. */
export async function openBackups() {
  const state = await api("backups").catch(() => null);
  byId("backup").hidden = !state; // Away from home, or stored on the phone.
  if (!state) return;
  const { automatic, can_restore: here, folder } = state;
  restore.hidden = !here;
  byId("restore-elsewhere").hidden = here;
  restore.name.replaceChildren(...automatic.map((b) =>
    el("option", { value: b.name, text: `${when(b.made_at)}${b.before_restore ? ", before a restore" : ""}` })));
  for (const element of [restore.name.parentElement, restore.querySelector("button")]) element.hidden = !automatic.length;
  byId("backup-note").textContent = automatic.length
    ? `SkyDeck also makes a backup by itself on each day you use it. The latest is from ${when(automatic[0].made_at)}.`
    : "SkyDeck also makes a backup by itself on each day you use it, once your logbook has a flight.";
  byId("backup-folder").textContent = folder ? `Folder: ${folder}` : "";
}

async function run(request, what) {
  if (!confirm(`Replace your logbook, roster and settings with ${what}? SkyDeck keeps a copy of the current ones.`)) return;
  message.textContent = "Restoring…";
  try {
    const { flights } = await request();
    message.textContent = `Restored ${flights === 1 ? "1 flight" : `${flights} flights`}. Reloading…`;
    setTimeout(() => location.reload(), 1500); // Every page may show old data.
  } catch (error) {
    message.textContent = error.message;
  }
}

/** Send a file as it is. */
async function upload(content) {
  const response = await fetch("/api/backup", { method: "PUT", body: content }).catch(() => null);
  if (response?.ok) return response.json();
  const { detail } = (await response?.json().catch(() => null)) ?? {};
  throw new Error(typeof detail === "string" ? detail : "Could not send the file to SkyDeck.");
}

restore.addEventListener("submit", (event) => {
  event.preventDefault();
  const name = restore.name.value;
  run(() => api(`backups/${encodeURIComponent(name)}/restore`, "POST"), "this backup");
});
file.addEventListener("change", async () => {
  const [chosen] = file.files;
  if (chosen) await run(() => upload(chosen), chosen.name);
  file.value = "";
});
