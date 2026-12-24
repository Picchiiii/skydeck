/** REST calls to SkyDeck. */

/**
 * @param {string} path Path below /api/.
 * @param {string} [method]
 * @param {object} [body] Sent as JSON.
 * @returns {Promise<any>}
 * @throws {Error} With a message that can be shown to the user.
 */
export async function api(path, method = "GET", body) {
  let response;
  try {
    response = await fetch(`/api/${path}`, {
      method,
      headers: body ? { "Content-Type": "application/json" } : {},
      body: body && JSON.stringify(body),
    });
  } catch {
    throw new Error("Can’t reach SkyDeck. Check that it is running on your PC.");
  }
  if (response.ok) return response.json();
  const { detail } = await response.json().catch(() => ({}));
  const error = new Error(typeof detail === "string" ? detail : "SkyDeck did not accept that value.");
  error.status = response.status;
  throw error;
}

/** Create an element. Text is never parsed as HTML. */
export function el(tag, { text, ...attributes } = {}, ...children) {
  const element = document.createElement(tag);
  for (const [name, value] of Object.entries(attributes)) element.setAttribute(name, value);
  if (text !== undefined) element.textContent = text;
  element.append(...children);
  return element;
}
