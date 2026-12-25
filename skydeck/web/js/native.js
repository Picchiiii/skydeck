/** What the SkyDeck app for Android offers to the page. In a browser, `native` is null. */

/** Methods of Bridge.java. tests/test_android.py checks that both sides match. */
export const native = window.SkyDeckApp ?? null;

// The web view of Android has no speech of its own, so the app speaks instead.
if (native && !("speechSynthesis" in window)) {
  window.SpeechSynthesisUtterance = class {
    constructor(text) {
      this.text = text;
      this.rate = 1;
    }
  };
  window.speechSynthesis = {
    pending: false,
    get speaking() {
      return native.isSpeaking();
    },
    speak: ({ text, rate }) => native.speak(text, rate),
    cancel: () => native.stopSpeaking(),
  };
}

/** Hand a file to the app. @param {Blob} blob @param {string} name @param {boolean} share Or save it. */
export async function handOver(blob, name, share) {
  const bytes = new Uint8Array(await blob.arrayBuffer());
  let text = "";
  for (let i = 0; i < bytes.length; i += 0x8000) text += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  native.keepPicture(name, btoa(text), share);
}

/** The app asks what its back button should do. Returns whether the page handled it. */
window.skydeckBack = () => {
  const parent = { flight: null, controls: "flight", replay: "logbook", test: "settings" }[document.body.dataset.view];
  if (parent === null) return false;
  document.dispatchEvent(new CustomEvent("open-view", { detail: parent ?? "flight" }));
  return true;
};
