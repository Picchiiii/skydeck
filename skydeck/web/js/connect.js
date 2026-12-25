/** On the PC: the code that connects one phone, and which phone that is. */

import { api, el } from "./api.js";

const dialog = document.getElementById("pair");
const shortcut = document.getElementById("connect-text");
const targets = [document.getElementById("connect"), document.getElementById("pair-code")];
let onPc = false;

const clock = (seconds) => new Date(seconds * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });

function drawDeviceName(device) {
  shortcut.textContent = device ? device.name : "Connect phone";
}

/** Draw the code in the settings and in the dialog. @param {object} connection Answer of /api/connect. */
export function drawConnection({ urls, code, device, on_pc: here }) {
  for (const target of targets) {
    if (!here) {
      target.replaceChildren(el("p", { text: "This device is connected until SkyDeck closes. To connect another one instead, scan the code on your PC." }));
      continue;
    }
    const parts = [];
    if (device) {
      const end = el("button", { type: "button", text: "Disconnect" });
      end.addEventListener("click", () => api("pair", "DELETE").catch((error) => end.replaceWith(error.message)));
      parts.push(el("p", {}, el("b", { text: `${device.name} connected` }), ` since ${clock(device.since)}.`), end,
        el("p", { class: "note", text: "Only one device can be connected. Scan the new code to use another one instead." }));
    }
    if (!code) {
      target.replaceChildren(...parts, el("p", { text: "This PC is not on a local network." }));
      continue;
    }
    const image = el("div", { class: "qr" });
    image.innerHTML = code.qr_svg; // Drawn by SkyDeck itself, not by outside input.
    const text = [el("p", { text: "Scan this with your phone’s camera or the SkyDeck app. The phone must be on the same Wi-Fi." }),
      el("p", {}, "Or open ", el("b", { text: urls[0] }), " and type ", el("b", { class: "code", text: code.text })),
      ...urls.slice(1).map((url) => el("p", { class: "note", text: `If that fails, try ${url}` })),
      el("p", { class: "note", text: "Each code works once. Closing SkyDeck ends the connection." })];
    target.replaceChildren(...(device ? parts : []), el("div", { class: "pairing" }, image, el("div", {}, ...text)));
  }
}

async function refresh() {
  try {
    drawConnection(await api("connect"));
  } catch (error) {
    targets[1].textContent = error.message;
  }
}

async function open() {
  await refresh();
  if (!dialog.open) dialog.showModal();
}

document.getElementById("connect-phone").addEventListener("click", open);
document.getElementById("pair-close").addEventListener("click", () => dialog.close());

/** Show the code once after each start of SkyDeck. @param {object} hello */
export function greet({ pc, session, device }) {
  onPc = pc;
  document.body.toggleAttribute("data-pc", pc);
  if (!pc) return;
  drawDeviceName(device);
  if (device || sessionStorage.getItem("code-shown") === session) return;
  sessionStorage.setItem("code-shown", session);
  open();
}

/** A phone was connected or cut off, so there is a new code. */
export function updateDevice({ device }) {
  if (!onPc) return;
  drawDeviceName(device);
  refresh();
  if (device && dialog.open) setTimeout(() => dialog.close(), 2500);
}

/** Lead a browser that is no longer connected to the page for the code. */
export async function checkConnected() {
  const state = await api("pair").catch(() => null);
  if (state && !state.connected) location.replace("/pair.html");
}
