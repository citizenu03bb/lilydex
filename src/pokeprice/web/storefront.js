// Public storefront: read-only, no account, no management code loaded.
"use strict";

const $ = (id) => document.getElementById(id);
const language = (code) => t(`language.${code}`, {}, code);
const PAGE = 48;
const state = { offset: 0, items: [], total: 0, request: 0, me: null, basket: [] };
const BASKET = "lilydex-basket";
const pageTitle = document.documentElement.dataset.pageTitle || document.title;
// Capture before submit handlers: a second click or Enter never starts another request.
const pendingForms = new WeakSet();
document.addEventListener("submit", (event) => {
  const form = event.target;
  if (!form.id?.endsWith("-form") || form.method === "dialog") return;
  if (pendingForms.has(form)) { event.preventDefault(); event.stopImmediatePropagation(); return; }
  pendingForms.add(form);
  form.setAttribute("aria-busy", "true");
  let status = form.querySelector(".submit-status");
  if (!status) { status = el("p", "", "submit-status"); status.setAttribute("role", "status"); form.append(status); }
  status.textContent = t("common.sending");
}, true);
function releaseForm(form) {
  pendingForms.delete(form);
  form.removeAttribute("aria-busy");
  const status = form.querySelector(".submit-status");
  if (status) status.textContent = "";
}

// Filled from /api/public/shipping: the server holds the only copy of the rates.
let shippingRates = null;

function shippingQuote(cardCount, totalCents, delivery) {
  if (delivery === "hand") {
    return { shipping_cents: 0, registered: false };
  }
  if (!shippingRates) return null;
  const weight = shippingRates.packing_grams + Math.max(0, cardCount) * shippingRates.card_weight_grams;
  const registered = totalCents >= shippingRates.registered_threshold_cents;
  const table = registered ? shippingRates.registered_tariffs : shippingRates.tracked_tariffs;
  let cost = table[table.length - 1].shipping_cents;
  for (const row of table) {
    if (weight <= row.max_grams) {
      cost = row.shipping_cents;
      break;
    }
  }
  return { shipping_cents: cost, registered };
}

async function loadShippingRates() {
  try {
    const res = await fetch("/api/public/shipping");
    if (res.ok) {
      shippingRates = await res.json();
      renderBasket();
    }
  } catch (_) {}
}

// The basket is a per-visitor convenience: it may vanish, the server decides.
function saveBasket() {
  try {
    localStorage.setItem(BASKET, JSON.stringify(state.basket));
  } catch {}
  renderAccount();
}
function readBasket() {
  try {
    const value = JSON.parse(localStorage.getItem(BASKET) || "[]");
    return Array.isArray(value) ? value.filter((x, index, entries) =>
      x && typeof x.id === "string" && x.id && Number.isSafeInteger(x.price_cents) &&
      x.price_cents >= 0 && entries.findIndex((entry) => entry?.id === x.id) === index
    ).slice(0, 50) : [];
  } catch {
    return [];
  }
}

async function call(path, options = {}) {
  const response = await fetch(path, {
    credentials: "same-origin",
    ...options,
    headers: options.body ? { "Content-Type": "application/json" } : {},
  }).catch(() => { throw new Error(t("error.network")); });
  const text = await response.text();
  let body = null;
  try {
    body = text ? JSON.parse(text) : null;
  } catch {}
  if (text && body === null) throw new Error(t("error.response"));
  if (!response.ok) {
    let detail = failure(body, t("error.http", { status: response.status }));
    if (Array.isArray(detail)) detail = t("error.fields");
    throw Object.assign(new Error(detail), { status: response.status, body });
  }
  return body;
}

// The server's French detail, in the page's language when its code is known.
const failure = (body, fallback) =>
  body?.code ? t(`error.${body.code}`, {}, fallback) : fallback;

const euros = (cents) =>
  (cents / 100).toLocaleString(t.locale, { style: "currency", currency: "EUR" });
const day = (iso) =>
  iso ? new Date(iso + "T12:00:00").toLocaleDateString(t.locale) : "";

function el(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function watchPhoto(image, interactive = true) {
  let attempt = 0;
  image.addEventListener("error", () => {
    // A failed optional format falls back to the JPEG candidates once.
    const picture = image.closest("picture");
    const sources = picture?.querySelectorAll("source");
    if (sources?.length) {
      sources.forEach(source => source.remove());
      image.src = image.src;
      return;
    }
    const holder = picture?.parentNode || image.parentNode;
    if (!holder || holder.querySelector(".photo-retry")) return;
    image.hidden = true;
    if (!interactive) { holder.append(el("span", t("photo.unavailable"), "photo-retry")); return; }
    const retry = el(interactive ? "button" : "span", t("photo.retry"), "photo-retry");
    retry.type = "button";
    image.hidden = true;
    retry.addEventListener("click", event => {
      event.preventDefault(); event.stopPropagation();
      retry.remove(); image.hidden = false;
      // WebKit retains failed image candidates even when src is assigned again.
      // Refresh every candidate so the browser keeps its responsive selection.
      const token = `${Date.now()}-${++attempt}`;
      const fresh = source => {
        const url = new URL(source, location.href);
        url.searchParams.set("_retry", token);
        return url.href;
      };
      if (image.srcset) image.srcset = image.srcset.split(",").map(candidate => {
        const [source, width] = candidate.trim().split(/\s+/);
        return `${fresh(source)} ${width}`;
      }).join(", ");
      image.src = fresh(image.src);
    });
    holder.append(retry);
  });
}
function photo(listing, item, side, size) {
  return `/api/public/listings/${encodeURIComponent(listing.id)}/photo?item=${item.index}&side=${side}&size=${size}`;
}

// Width descriptors always use the actual server dimensions, never the preset name.
function photoSizes(media, usage) {
  const ratio = media?.width / media?.height || 1;
  const cap = (width, height) => `min(${width}, ${height * ratio}px)`;
  if (usage === "grid") return [
    `(max-width: 360px) ${cap("calc((100vw - 70px) / 2)", 154)}`,
    `(max-width: 700px) ${cap("calc((100vw - 82px) / 2)", 190)}`,
    `(max-width: 850px) ${cap("calc((100vw - 132px) / 3)", 160)}`,
    `(max-width: 1100px) ${cap("calc((100vw - 174px) / 3)", 194)}`,
    cap("236px", 194),
  ].join(", ");
  const mobile = `min(calc(100vw - 24px), ${44 * ratio}dvh, ${320 * ratio}px)`;
  const desktop = state.widePhoto
    ? `min(calc(100vw - 420px), ${88 * ratio}dvh)`
    : `min(560px, ${62 * ratio}dvh, ${560 * ratio}px)`;
  return `(max-width: 600px) ${mobile}, ${desktop}`;
}
// `priority`: "high" for the page's main photo, "eager" for the first visible tiles.
function adaptivePhoto(listing, item, face, usage, alt = "", interactive = false, priority = "") {
  const image = el("img");
  image.alt = alt;
  if (usage === "grid" && !priority) image.loading = "lazy";
  if (priority === "high" || usage === "detail") image.fetchPriority = "high";
  const media = item.media?.[face];
  const sizes = photoSizes(media, usage);
  const presets = usage === "grid" ? ["thumb", "grid1", "grid2", "grid3"] : ["view", "view2"];
  const variants = media?.variants?.filter(v => presets.includes(v.size) && v.width > 0 && v.height > 0) || [];
  const candidates = format => [...new Map(variants.filter(v => v.format === format)
    .sort((a, b) => a.width - b.width).map(v => [v.width, v])).values()];
  const jpeg = candidates("jpeg");
  const webp = candidates("webp");
  const picture = el("picture");
  // Grid JPEGs include the small legacy thumbnail; the grid's WebP starts at
  // the same width (grid1), so an ordinary-density display never overfetches.
  if (webp.length && (usage === "detail" || webp[0].width <= (jpeg[0]?.width ?? Infinity))) {
    const source = el("source");
    source.type = "image/webp";
    source.srcset = webp.map(v => `${v.url} ${v.width}w`).join(", ");
    source.sizes = sizes;
    picture.append(source);
  }
  // In its <picture> before any source: WebKit starts loading a detached
  // image's own srcset at once, then the WebP too (two or three downloads).
  picture.append(image);
  if (jpeg.length) {
    image.srcset = jpeg.map(v => `${v.url} ${v.width}w`).join(", ");
    image.sizes = sizes;
  }
  if (media?.width && media?.height) { image.width = media.width; image.height = media.height; }
  // Set sources before src to avoid a speculative second image download.
  image.src = jpeg[0]?.url || photo(listing, item, face, usage === "grid" ? "thumb" : "full");
  watchPhoto(image, interactive);
  return picture;
}

function facts(item) {
  return [
    [item.set_name, item.number].filter(Boolean).join(" · "),
    language(item.language),
    // An unconfirmed condition is hidden by the server: say so instead.
    item.condition ? t("item.condition", { condition: item.condition }) : t("item.condition_see_photo"),
    item.finish && t(`finish.${item.finish}`, {}, item.finish),
    item.stamp && t("item.stamp", { stamp: item.stamp }),
    item.distribution,
  ].filter(Boolean);
}

// In a lot, the offered Energies are a gift: never counted as the lot's cards (0041).
const paid = (listing) => listing.items.filter((item) => !item.offered);
const offered = (listing) => listing.items.filter((item) => item.offered);

function title(listing) {
  return listing.items.length > 1
    ? listing.title || t("listing.lot", { count: paid(listing).length })
    : listing.items[0].name;
}

// The edition tells apart the many copies that share a name.
function label(listing) {
  if (listing.items.length > 1) return title(listing);
  const item = listing.items[0];
  return [item.name, item.set_name, item.number].filter(Boolean).join(" · ");
}

// The first tiles are in view on arrival: lazy loading would only delay them.
const EAGER_TILES = 4;
function tile(listing, index) {
  const li = el("li", undefined, "tile");
  // A real link: middle click or "open in a new tab" reach the card's address.
  const open = el("a", undefined, "tile-open");
  open.href = cardPath(listing) + location.hash;
  const first = listing.items[0];
  const figure = el("div", undefined, "tile-photo");
  if (first.photos.includes("front")) {
    const priority = index === 0 ? "high" : index < EAGER_TILES ? "eager" : "";
    figure.append(adaptivePhoto(listing, first, "front", "grid", "", false, priority));
  }
  if (listing.items.length > 1) {
    figure.append(el("span", t("tile.lot", { count: paid(listing).length }), "badge badge-lot"));
  }
  const text = el("div", undefined, "tile-text");
  const head = el("div", undefined, "tile-head");
  head.append(el("p", title(listing), "tile-name"), el("p", euros(listing.price_cents), "price"));
  text.append(head);
  if (listing.items.length === 1) {
    text.append(el("p", [first.set_name, first.number].filter(Boolean).join(" · "), "tile-facts"));
    text.append(el("p", [language(first.language), first.finish && t(`finish.${first.finish}`, {}, first.finish)].filter(Boolean).join(" · "), "tile-spec"));
    text.append(el("p", first.condition ? t("item.condition", { condition: first.condition }) : t("item.condition_unconfirmed"), "tile-state"));
  } else {
    text.append(el("p", t("tile.lot_facts"), "tile-facts"));
    const gifts = offered(listing).length;
    text.append(el("p", gifts ? t("tile.lot_offered", { count: gifts }) : t("tile.lot_spec"), "tile-spec"));
  }
  open.append(figure, text);
  open.addEventListener("click", (event) => {
    if (event.button || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    show(listing);
  });
  li.append(open);
  return li;
}

// A card's address: /carte/<publication id> under the language's home (/ or /en/),
// filters kept after the #. The server writes the home on <html>.
const HOME = document.documentElement.dataset.home || "/";
const CARD = /^(?:\/[a-z]{2})?\/carte\/([^/]+)$/;
function cardPath(listing) {
  return `${HOME}carte/${encodeURIComponent(listing.id)}`;
}

// The fiche is also a viewer: one photo at a time, the neighbouring cards of
// the list a swipe or an arrow key away.
function faces(listing) {
  return listing.items.flatMap((item) => item.photos.map((side) => ({ item, side })));
}

const side = (name) => (name === "front" ? t("viewer.front") : t("viewer.back"));

function drawFace() {
  destroyPhotoZoom();
  const listing = state.current;
  const all = faces(listing);
  const face = all[state.face];
  const stage = $("detail-stage");
  if (face) {
    stage.replaceChildren(adaptivePhoto(listing, face.item, face.side, "detail",
      t("viewer.alt", { side: side(face.side), name: face.item.name }), true));
  } else stage.replaceChildren(el("p", t("viewer.no_photo"), "help"));
  $("detail-zoom-open").hidden = !face;
  const flip = $("detail-flip");
  flip.hidden = all.length < 2;
  // One card: recto and verso. A lot: every photo in turn.
  flip.textContent =
    listing.items.length > 1
      ? t("viewer.photo_count", { index: state.face + 1, total: all.length })
      : side(face?.side === "front" ? "back" : "front");
  $("detail-caption").textContent = face
    ? [side(face.side), listing.items.length > 1 && face.item.name]
        .filter(Boolean)
        .join(" · ")
    : "";
}

function flip() {
  const count = faces(state.current).length;
  if (count < 2) return;
  state.face = (state.face + 1) % count;
  drawFace();
}

const position = () => state.items.findIndex((x) => x.id === state.current?.id);

function drawNav() {
  const index = position();
  // A card opened from its address may not be in the list loaded behind it.
  for (const id of ["detail-previous", "detail-next", "detail-position"]) $(id).hidden = index < 0;
  if (index < 0) return;
  $("detail-previous").disabled = index === 0;
  $("detail-next").disabled = index === state.items.length - 1 && state.items.length >= state.total;
  $("detail-position").textContent = `${(index + 1).toLocaleString(t.locale)} / ${state.total.toLocaleString(t.locale)}`;

}

async function step(delta) {
  if (state.stepping || position() < 0) return;
  state.stepping = true;
  try {
    if (position() + delta >= state.items.length && state.items.length < state.total) {
      state.offset = state.items.length;
      await load(false);
    }
    const next = state.items[position() + delta];
    if (next && $("detail").open) show(next, true);
  } finally {
    state.stepping = false;
  }
}

function show(listing, replace = false, recordView = true) {
  if (location.pathname !== cardPath(listing)) {
    const address = cardPath(listing) + location.hash;
    // Going from card to card keeps one history entry: Back returns to the list.
    if (replace) history.replaceState(history.state, "", address);
    else history.pushState({ card: listing.id }, "", address);
  }
  state.current = listing;
  document.title = `${title(listing)} · ${pageTitle}`;
  refreshLanguageLink();
  state.face = 0;
  drawFace();
  drawNav();
  const body = $("detail-body");
  body.replaceChildren();
  body.append(el("h2", title(listing), undefined));
  body.lastChild.id = "detail-title";
  body.append(
    el("p", t("detail.price", { price: euros(listing.price_cents), date: day(listing.price_date) }), "price"),
  );
  for (const item of paid(listing)) {
    const block = el("section", undefined, "detail-item");
    if (listing.items.length > 1) block.append(el("h3", item.name));
    const list = el("ul", undefined, "facts");
    for (const fact of facts(item)) list.append(el("li", fact));
    if (!item.photos.includes("back"))
      list.append(el("li", t("detail.no_back")));
    block.append(list);
    body.append(block);
  }
  if (paid(listing).some((item) => !item.condition))
    body.append(el("p", t("detail.condition_help"), "help"));
  const gifts = offered(listing);
  if (gifts.length) {
    const block = el("section", undefined, "detail-item detail-offered");
    block.append(el("h3", t("detail.offered_title", { count: gifts.length })));
    const names = new Map();
    for (const item of gifts) names.set(item.name, (names.get(item.name) || 0) + 1);
    const list = el("ul", undefined, "facts");
    for (const [name, count] of names) list.append(el("li", count > 1 ? `${name} × ${count}` : name));
    block.append(list, el("p", t("detail.offered_help"), "help"));
    body.append(block);
  }
  const action = el("p", undefined, "detail-action");
  // No account needed: the request itself carries the address.
  const inBasket = state.basket.some((x) => x.id === listing.id);
  const add = el("button", inBasket ? t("detail.in_basket") : t("detail.add"), "primary");
  add.type = "button";
  add.disabled = inBasket;
  const view = el("button", t("detail.view_basket"));
  view.type = "button";
  view.hidden = !inBasket;
  view.addEventListener("click", () => {
    $("detail").close();
    $("basket-open").click();
  });
  const added = el("span", "", "notice");
  added.setAttribute("role", "status");
  add.addEventListener("click", () => {
    state.basket.push({
      id: listing.id,
      label: label(listing),
      price_cents: listing.price_cents,
      card_count: listing.items ? listing.items.length : 1,
    });
    saveBasket();
    add.textContent = t("detail.added");
    add.disabled = true;
    view.hidden = false;
    added.textContent = t("detail.basket_count", { count: state.basket.length });
  });
  action.append(add, view, added);
  const share = el("button", t("detail.share"));
  share.type = "button";
  const shared = el("span", "", "help");
  shared.setAttribute("role", "status");
  share.addEventListener("click", async () => {
    const url = location.origin + cardPath(listing) + location.hash;
    try {
      await navigator.clipboard.writeText(url);
      shared.textContent = t("detail.shared");
    } catch {
      // Without clipboard access the link is still there to copy by hand.
      shared.textContent = url;
    }
  });
  action.append(share, shared);
  body.append(action);
  if (!$("detail").open) $("detail").showModal();
  $("detail").scrollTop = $("detail-body").scrollTop = 0;
  // Count the user's opening once, independently of photo size, face and zoom.
  if (recordView) call(`/api/public/listings/${encodeURIComponent(listing.id)}?view=1`).catch(error => {
    if (error.status === 404 && state.current === listing && $("detail").open) {
      $("detail").close();
      $("notice").textContent = t("results.card_gone");
      $("notice").hidden = false;
    }
  });
}

let photoZoom = null;
function destroyPhotoZoom() {
  photoZoom?.destroy();
  photoZoom = null;
  state.zoomMode = false;
  $("detail").classList.remove("photo-mode");
  $("detail-zoom-controls").hidden = $("detail-zoom-hint").hidden = true;
  $("detail-stage").removeAttribute("tabindex");
  $("detail-stage").removeAttribute("aria-label");
  $("detail-stage").removeAttribute("aria-describedby");
}
function exitPhotoZoom(focus = true) {
  if (!state.zoomMode) return;
  drawFace();
  if (focus) $("detail-zoom-open").focus({ preventScroll: true });
}
function enterPhotoZoom() {
  const face = faces(state.current)[state.face];
  if (!face || state.zoomMode) return;
  const stage = $("detail-stage");
  const image = el("img");
  image.alt = t("viewer.alt", { side: side(face.side), name: face.item.name });
  image.src = photo(state.current, face.item, face.side, "full");
  image.draggable = false;
  watchPhoto(image);
  stage.replaceChildren(image);
  state.zoomMode = true;
  $("detail").classList.add("photo-mode");
  $("detail-zoom-controls").hidden = $("detail-zoom-hint").hidden = false;
  stage.tabIndex = 0;
  stage.setAttribute("aria-label", t("viewer.pan"));
  stage.setAttribute("aria-describedby", "detail-zoom-hint");
  photoZoom = PhotoZoom.mount({
    frame: stage, image, range: $("detail-zoom-range"), output: $("detail-zoom-value"),
    reset: $("detail-zoom-reset"), minus: $("detail-zoom-minus"), plus: $("detail-zoom-plus"),
    formatPercent: percent => (percent / 100).toLocaleString(t.locale, { style: "percent" }),
  });
  stage.focus({ preventScroll: true });
}
$("detail-zoom-open").addEventListener("click", enterPhotoZoom);
$("detail-zoom-exit").addEventListener("click", () => exitPhotoZoom());
$("detail").addEventListener("cancel", event => {
  if (state.zoomMode) { event.preventDefault(); exitPhotoZoom(); }
});
$("detail").addEventListener("close", destroyPhotoZoom);

$("detail-previous").addEventListener("click", () => step(-1));
$("detail-next").addEventListener("click", () => step(1));
$("detail-flip").addEventListener("click", flip);
$("detail").addEventListener("keydown", (event) => {
  if (event.altKey || event.ctrlKey || event.metaKey) return;
  if (state.zoomMode) return;
  if (event.target.closest("input, select, textarea")) return;
  if (event.key === "ArrowLeft" || event.key === "ArrowRight") {
    event.preventDefault();
    step(event.key === "ArrowLeft" ? -1 : 1);
  } else if (event.key === "r" || event.key === "R") flip();
  else if (event.key === "f" || event.key === "F") fullView(!$("detail").classList.contains("full"));
});

// A horizontal swipe on the photo changes card; vertical scroll and pinch zoom stay native.
let swipe = null;
$("detail-stage").addEventListener("pointerdown", (event) => {
  if (state.zoomMode) { swipe = null; return; }
  swipe = event.isPrimary && event.pointerType !== "mouse" ? { x: event.clientX, y: event.clientY } : null;
});
$("detail-stage").addEventListener("pointercancel", () => (swipe = null));
$("detail-stage").addEventListener("pointerup", (event) => {
  if (state.zoomMode) { swipe = null; return; }
  if (!swipe) return;
  const dx = event.clientX - swipe.x;
  const dy = event.clientY - swipe.y;
  swipe = null;
  if (Math.abs(dx) > 50 && Math.abs(dx) > 1.5 * Math.abs(dy)) step(dx < 0 ? 1 : -1);
});

// On a computer the fiche can take the whole screen; a phone always shows it so.
// The choice is a per-visitor convenience, kept on the device.
const FULL = "lilydex-viewer-full";
function fullView(on) {
  state.widePhoto = on;
  $("detail").classList.toggle("full", on);
  $("detail-full").setAttribute("aria-pressed", String(on));
  $("detail-full").textContent = on ? t("viewer.reduce") : t("viewer.full");
  const face = state.current && faces(state.current)[state.face];
  if (face && !state.zoomMode) {
    const picture = $("detail-stage").querySelector("picture");
    const sizes = photoSizes(face.item.media?.[face.side], "detail");
    picture?.querySelectorAll("source,img").forEach(node => { node.sizes = sizes; });
  }
  try {
    if (on) localStorage.setItem(FULL, "1");
    else localStorage.removeItem(FULL);
  } catch {}
}
$("detail-full").addEventListener("click", () => fullView(!$("detail").classList.contains("full")));
try {
  fullView(localStorage.getItem(FULL) === "1");
} catch {}

// Closing the fiche goes back to the list, as the browser's Back button does.
// The open attribute is watched: some browsers skip the dialog's close event.
// Chrome ignores history.back() without a user gesture (Escape is not one):
// the address is then rewritten in place.
const leaveCard = () => {
  if (!$("detail").open) { document.title = pageTitle; refreshLanguageLink(); }
  if (!$("detail").open && CARD.test(location.pathname))
    history.replaceState(null, "", HOME + location.hash);
};
new MutationObserver(() => {
  if (!$("detail").open) destroyPhotoZoom();
  if ($("detail").open || !CARD.test(location.pathname)) return;
  if (history.state?.card) {
    history.back();
    setTimeout(leaveCard, 300);
  } else leaveCard();
}).observe($("detail"), { attributes: true, attributeFilter: ["open"] });

async function openFromAddress() {
  const match = CARD.exec(location.pathname);
  if (!match) {
    if ($("detail").open) $("detail").close();
    return;
  }
  try {
    show(await call(`/api/public/listings/${match[1]}?view=1`), false, false);
    // The server's plain copy of the fiche, for robots: the dialog now says it all.
    // It is already hidden (storefront.css) so the grid never moves under the dialog.
    document.getElementById("card-summary")?.remove();
  } catch {
    history.replaceState(null, "", HOME + location.hash);
    $("notice").textContent = t("results.card_gone");
    $("notice").hidden = false;
  }
}
window.addEventListener("popstate", openFromAddress);

// The other language opens on the same card, with the same filters.
function refreshLanguageLink() {
  const link = $("language-switch");
  link.href = link.dataset.home + location.pathname.replace(/^(?:\/[a-z]{2})?\//, "") + location.hash;
}
$("language-switch").addEventListener("click", refreshLanguageLink);
window.addEventListener("popstate", refreshLanguageLink);
window.addEventListener("hashchange", refreshLanguageLink);
refreshLanguageLink();

// Filters live after the #: the server never sees them, and old management
// links on / keep their redirect.
const FILTERS = [
  ["q", "q"], ["extension", "extension"], ["language", "langue"],
  ["max", "max"], ["finish", "finition"], ["condition", "condition"],
  ["kind", "type"], ["sort", "tri"],
];
function writeFilters() {
  const query = new URLSearchParams();
  for (const [id, key] of FILTERS) {
    const value = $(id).value.trim();
    if (value && !(id === "sort" && value === "recent")) query.set(key, value);
  }
  const hash = query.size ? "#" + query.toString() : "";
  if (location.hash !== hash)
    history.replaceState(history.state, "", location.pathname + location.search + hash);
  refreshLanguageLink();
}
function readFilters() {
  const query = new URLSearchParams(location.hash.slice(1));
  for (const [id, key] of FILTERS) {
    const value = (query.get(key) || "").slice(0, 200);
    const field = $(id);
    // Extension choices arrive with the first response. Keep a shared URL's
    // selection until then, even if the last matching publication was withdrawn.
    if (id === "extension" && value && !Array.from(field.options).some((o) => o.value === value)) {
      const option = el("option", value);
      option.value = value;
      field.append(option);
    }
    if (field.tagName === "SELECT")
      field.value = Array.from(field.options).some((o) => o.value === value) ? value : field.options[0].value;
    else field.value = value.slice(0, 200);
  }
}
window.addEventListener("hashchange", () => {
  if (openLink()) return;
  readFilters();
  load();
});

// A link sent by the seller: the token leaves the address bar and the history at once.
const LINK = /^#mot-de-passe=([\w-]{20,100})$/;
function openLink() {
  const link = LINK.exec(location.hash);
  if (!link) return false;
  state.link = link[1];
  history.replaceState(null, "", location.pathname + location.search);
  for (const dialog of document.querySelectorAll("dialog[open]")) dialog.close();
  $("password").showModal();
  return true;
}

function renderAccount() {
  const signedIn = Boolean(state.me);
  for (const id of ["login-open", "signup-open"]) $(id).hidden = signedIn;
  for (const id of ["requests-open", "account-open", "logout"]) $(id).hidden = !signedIn;
  $("basket-count").textContent = state.basket.length;
  $("basket-open").setAttribute("aria-label", t("basket.label", { count: state.basket.length }));
}

async function whoAmI() {
  try {
    state.me = await call("/api/me");
  } catch {
    state.me = null;
  }
  renderAccount();
}

function formError(form, message) {
  const error = form.querySelector(".error");
  error.textContent = message || "";
  error.hidden = !message;
}

// A quote never overwrites changes made while its request was in flight.
const basketFingerprint = () => JSON.stringify(state.basket.map(({ id, price_cents }) => [id, price_cents]));
let basketRefresh = 0;
function applyBasketQuote(quote, snapshot) {
  const quoted = new Map(quote.items.map((item) => [item.id, item]));
  const checked = new Set(snapshot.map((item) => item.id));
  const removed = snapshot.filter((item) => quote.unavailable.includes(item.id));
  let changed = false;
  state.basket = state.basket.flatMap((entry) => {
    if (!checked.has(entry.id)) return [entry];
    if (quote.unavailable.includes(entry.id)) return [];
    const current = quoted.get(entry.id);
    if (!current) return [entry];
    if (entry.price_cents !== current.price_cents) changed = true;
    return [{ ...entry, ...current,
      previous_price_cents: entry.price_cents !== current.price_cents
        ? entry.price_cents : entry.previous_price_cents }];
  });
  state.basketQuote = quote;
  const notes = [];
  if (changed) notes.push(t("basket.prices_changed"));
  if (removed.length) notes.push(t("basket.unavailable", { items: removed.map((item) => item.label).join(", ") }));
  if (notes.length) state.basketNotice = notes.join(" ");
  saveBasket();
  renderBasket();
  if ((changed || removed.length) && $("basket").open) {
    const notice = $("basket-updates");
    notice.tabIndex = -1;
    notice.focus({ preventScroll: true });
    $("basket-items").scrollIntoView({ block: "start" });
  }
  return changed || removed.length > 0;
}
async function refreshBasket() {
  if (!state.basket.length) return false;
  const sequence = ++basketRefresh;
  const fingerprint = basketFingerprint();
  const snapshot = state.basket.map((entry) => ({ ...entry }));
  const deliveryInput = document.querySelector('input[name="delivery"]:checked');
  const quote = await call("/api/public/quote", {
    method: "POST", body: JSON.stringify({ listing_ids: snapshot.map((entry) => entry.id),
      delivery: deliveryInput?.value || "shipping" }),
  });
  const currentDelivery = document.querySelector('input[name="delivery"]:checked')?.value || "shipping";
  if (sequence !== basketRefresh || fingerprint !== basketFingerprint() || quote.delivery !== currentDelivery) return false;
  return !applyBasketQuote(quote, snapshot) && state.basket.length > 0;
}
async function restoreBasket() {
  try { await refreshBasket(); }
  catch (error) {
    state.basketNotice = t("basket.check_failed");
    renderBasket();
  }
}

function renderBasket() {
  $("basket-title").textContent = t("basket.title");
  const list = $("basket-items");
  list.replaceChildren();
  for (const entry of state.basket) {
    const line = el("li");
    // Derived from the id, so baskets saved before the photo was shown get one too.
    const image = el("img", undefined, "basket-thumb");
    image.src = photo(entry, { index: 0 }, "front", "thumb");
    image.alt = "";
    image.addEventListener("error", () => image.remove());
    line.append(image, el("span", entry.label, "basket-name"), el("span", euros(entry.price_cents), "price"));
    if (Number.isSafeInteger(entry.previous_price_cents) && entry.previous_price_cents !== entry.price_cents) {
      line.append(el("span", t("basket.previous_price", { price: euros(entry.previous_price_cents) }), "help"));
    }
    const remove = el("button", t("basket.remove"));
    remove.type = "button";
    remove.addEventListener("click", () => {
      state.basket = state.basket.filter((x) => x.id !== entry.id);
      saveBasket();
      renderBasket();
    });
    line.append(remove);
    list.append(line);
  }
  const subtotal = state.basket.reduce((sum, x) => sum + x.price_cents, 0);
  const cardCount = state.basket.reduce((sum, x) => sum + (x.card_count || 1), 0);
  const deliveryInput = document.querySelector('input[name="delivery"]:checked');
  const delivery = deliveryInput ? deliveryInput.value : "shipping";
  const checkedQuote = state.basketQuote;
  const quote = checkedQuote && checkedQuote.delivery === delivery &&
    checkedQuote.items.length === state.basket.length && state.basket.every((entry) =>
      checkedQuote.items.some((item) => item.id === entry.id && item.price_cents === entry.price_cents))
    ? checkedQuote : shippingQuote(cardCount, subtotal, delivery);
  const summary = $("basket-summary");
  const conditionsNote = $("basket-conditions-note");

  if (state.basket.length) {
    if (summary) summary.hidden = false;
    if (conditionsNote) conditionsNote.hidden = false;
    const subEl = $("basket-subtotal");
    if (subEl) {
      subEl.hidden = false;
      subEl.textContent = t("basket.subtotal", { subtotal: euros(subtotal) });
    }
    const shipEl = $("basket-shipping");
    if (shipEl) {
      shipEl.hidden = !quote;
      if (!quote) {
        shipEl.textContent = "";
      } else if (delivery === "hand") {
        shipEl.textContent = t("basket.shipping_hand");
      } else if (quote.registered) {
        shipEl.textContent = t("basket.shipping_cost_registered", { cost: euros(quote.shipping_cents) });
      } else {
        shipEl.textContent = t("basket.shipping_cost", { cost: euros(quote.shipping_cents) });
      }
    }
    const regNotice = $("basket-registered-notice");
    if (regNotice) {
      regNotice.hidden = !quote || !quote.registered;
      if (quote && quote.registered)
        regNotice.textContent = t("basket.registered_notice", {
          threshold: euros(quote.registered_threshold_cents ?? shippingRates?.registered_threshold_cents),
        });
    }
    $("basket-total").textContent = quote
      ? t("basket.total", { total: euros(subtotal + quote.shipping_cents) })
      : t("basket.total_before_shipping", { total: euros(subtotal) });
  } else {
    if (summary) summary.hidden = false;
    if (conditionsNote) conditionsNote.hidden = true;
    const subEl = $("basket-subtotal");
    if (subEl) subEl.hidden = true;
    const shipEl = $("basket-shipping");
    if (shipEl) shipEl.hidden = true;
    const regNotice = $("basket-registered-notice");
    if (regNotice) regNotice.hidden = true;
    $("basket-total").textContent = t("basket.empty");
  }

  let notice = $("basket-updates");
  if (!notice) {
    notice = el("p", "", "notice");
    notice.id = "basket-updates";
    notice.setAttribute("role", "status");
    list.after(notice);
  }
  notice.textContent = state.basketNotice || "";
  notice.hidden = !state.basketNotice;
  $("basket-form").hidden = !state.basket.length;
  $("basket-browse").hidden = Boolean(state.basket.length);
  // A disabled fieldset is left out of the form's checks.
  const guest = $("basket-guest");
  guest.hidden = guest.disabled = Boolean(state.me);
}

// Shown only while the lot is reserved and unpaid: the server sends nothing otherwise.
function paymentBox(payment) {
  const box = el("div", undefined, "payment");
  const total = payment.shipping_cents
    ? t("payment.total_shipping", { total: euros(payment.total_cents), shipping: euros(payment.shipping_cents) })
    : euros(payment.total_cents);
  box.append(
    el("h4", t("payment.title")),
    el("p", t("payment.amount", { total, reference: payment.reference })),
  );
  const methods = [
    ["Wero", payment.wero, t("payment.wero.hint")],
    [t("payment.transfer"), payment.iban && `${payment.iban.replace(/(.{4})/g, "$1 ").trim()} · ${payment.holder}`, t("payment.transfer.hint")],
    ["PayPal", payment.paypal, t("payment.paypal.hint")],
  ].filter(([, value]) => value);
  if (!methods.length) {
    box.append(el("p", t("payment.by_email"), "help"));
    return box;
  }
  const list = el("dl");
  for (const [name, value, hint] of methods) {
    const detail = el("dd");
    detail.append(el("span", value, "payment-value"), el("span", ` (${hint})`, "help"));
    list.append(el("dt", name), detail);
  }
  box.append(list, el("p", t("payment.after"), "help"));
  return box;
}

// A sale's status, once there is one, says more than the request's.
const status = (request) =>
  request.sale_status
    ? t(`requests.sale.${request.sale_status}`, {}, request.status_label)
    : t(`requests.status.${request.status}`, {}, request.status_label);

async function renderRequests() {
  const box = $("requests-body");
  box.replaceChildren(el("p", t("common.loading"), "help"));
  try {
    const requests = await call("/api/me/requests");
    box.replaceChildren();
    if (!requests.length) box.append(el("p", t("requests.none"), "help"));
    for (const request of requests) {
      const section = el("section", undefined, "request");
      section.append(
        el("h3", `${status(request)} · ${euros(request.total_cents)}`),
        el("p", t("requests.sent_on", { date: new Date(request.created_at).toLocaleDateString(t.locale) }), "help"),
      );
      const lines = el("ul", undefined, "lines");
      for (const item of request.items) {
        const outcome = item.outcome && t(`requests.outcome.${item.outcome}`, {}, "");
        lines.append(el("li", `${item.label} · ${euros(item.price_cents)}${outcome ? " · " + outcome : ""}`));
      }
      section.append(lines);
      if (request.decision) section.append(el("p", t("requests.decision", { decision: request.decision })));
      if (request.payment) section.append(paymentBox(request.payment));
      if (request.status === "sent") {
        const cancel = el("button", t("requests.cancel"));
        cancel.type = "button";
        cancel.addEventListener("click", async () => {
          try {
            await call(`/api/me/requests/${encodeURIComponent(request.id)}/cancel`, {
              method: "POST",
              body: JSON.stringify({ expected_version: request.version }),
            });
            renderRequests();
          } catch (error) {
            section.append(el("p", error.message, "error"));
          }
        });
        section.append(cancel);
      }
      box.append(section);
    }
  } catch (error) {
    box.replaceChildren(el("p", error.message, "error"));
  }
}

function updateFilterUI() {
  const active = FILTERS.filter(([id]) => id !== "sort" && $(id).value.trim()).length;
  $("filter-count").textContent = active ? `(${active})` : "";
  $("filters-clear").hidden = !active && $("sort").value === "recent";
  document.querySelector("lilydex-filter-bar").refreshChips();
}

function updateFacets(result) {
  const extension = $("extension");
  const selected = extension.value;
  const values = new Set(result.extensions || []);
  if (selected) values.add(selected);
  extension.replaceChildren(...["", ...values].map((value) => {
    const option = el("option", value || t("filters.all"));
    option.value = value;
    return option;
  }));
  extension.value = selected;
  for (const [id, values] of [["language", result.languages], ["finish", result.finishes], ["condition", result.conditions]]) {
    // Safari ignores hidden options in a select: disable them as well.
    for (const option of $(id).options)
      option.hidden = option.disabled = Boolean(option.value) &&
        option.value !== $(id).value && !values?.includes(option.value);
  }
}

function drawHero() {
  const photos = state.items.filter((listing) => listing.items[0].photos.includes("front")).slice(0, 2);
  $("hero-art").hidden = photos.length < 2;
  // The grid's own sources: the browser downloads each photo once for both.
  // Lazy: the hero is hidden on a phone and must not compete with the first tile.
  $("hero-art").replaceChildren(...photos.map((listing) =>
    adaptivePhoto(listing, listing.items[0], "front", "grid")));
}

function filterLoading() {
  state.loading = true;
  $("filter-apply").disabled = true;
  $("filter-apply").textContent = t("filters.searching");
  $("count").textContent = "";
  $("results-status").textContent = t("results.loading");
  $("results-empty").hidden = true;
  $("results-retry").disabled = true;
  $("more").disabled = true;
}

async function load(reset = true) {
  // Repeated activations must not append the same page twice. A new search can
  // still supersede an in-flight request, including one waiting for its debounce.
  if (!reset && state.loading) return;
  const retryInitiated = document.activeElement === $("results-retry");
  state.offset = reset ? 0 : state.items.length;
  writeFilters();
  const request = ++state.request;
  updateFilterUI();
  filterLoading();
  $("grid").setAttribute("aria-busy", "true");
  const query = new URLSearchParams({
    sort: $("sort").value,
    limit: PAGE,
    offset: state.offset,
  });
  if ($("q").value.trim()) query.set("q", $("q").value.trim());
  if ($("language").value) query.set("language", $("language").value);
  if ($("extension").value) query.set("extension", $("extension").value);
  if ($("finish").value) query.set("finish", $("finish").value);
  if ($("condition").value) query.set("condition", $("condition").value);
  if ($("kind").value) query.set("kind", $("kind").value);
  if ($("max").value) query.set("max_eur", $("max").value);
  $("error").hidden = true;
  $("filter-error").hidden = true;
  let message = t("error.network");
  let tiles;
  try {
    const response = await fetch("/api/public/listings?" + query);
    message = response.ok ? t("error.response")
      : response.status === 429 ? t("error.too_many_requests")
      : response.status >= 500 ? t("error.server") : t("error.storefront");
    const result = await response.json();
    if (!response.ok) {
      // Known codes are translated, while unknown French details and technical
      // exceptions never become the visitor's error message.
      if (typeof result?.code === "string") message = t(`error.${result.code}`, {}, message);
      else if (Array.isArray(result?.detail)) message = t("error.fields");
      throw new Error(message);
    }
    if (!Array.isArray(result?.items) || !Number.isFinite(result.total) || result.total < 0 ||
        !result.items.every(listing => Array.isArray(listing?.items) && listing.items.length &&
          listing.items.every(item => item && Array.isArray(item.photos))))
      throw new Error(message);
    if (request !== state.request) return; // A newer search already answered.
    const items = reset ? result.items : state.items.concat(result.items);
    // Prepare the replacement before publishing any state. A malformed item or
    // a rendering failure must leave the previous cards available for retry.
    tiles = items.map(tile);
    updateFacets(result);
    state.items = items;
    state.total = result.total;
    state.approximate = Boolean(result.approximate);
  } catch (error) {
    if (request !== state.request) return;
    // Lily stops waiting: the message and its retry button take over.
    for (const waiting of $("grid").querySelectorAll(".tile-waiting")) waiting.remove();
    state.retryReset = reset;
    $("error").textContent = message;
    $("error").hidden = false;
    $("filter-error").textContent = message;
    $("filter-error").hidden = false;
    $("results-retry").hidden = false;
    $("results-status").textContent = state.items.length ? t("results.previous") : "";
    // Previous cards remain useful, but their count and next page cannot be
    // presented as results of the new criteria until the search succeeds.
    $("count").textContent = "";
    document.body.classList.toggle("catalogue-empty", !state.items.length);
    $("more").hidden = true;
    $("filter-apply").textContent = t("filters.retry");
    $("filter-apply").disabled = false;
    return;
  } finally {
    if (request === state.request) {
      state.loading = false;
      $("grid").setAttribute("aria-busy", "false");
      $("more").disabled = false;
      $("results-retry").disabled = false;
    }
  }
  // Chrome may move focus to body when the retry button is disabled. Remember
  // its initiating focus, but leave a field chosen during the request alone.
  const retryFocused = retryInitiated &&
    (document.activeElement === $("results-retry") || document.activeElement === document.body);
  $("results-retry").hidden = true;
  $("results-status").textContent = "";
  $("results-empty").hidden = state.total !== 0;
  document.body.classList.toggle("catalogue-empty", state.total === 0);
  $("grid").replaceChildren(...tiles);
  $("count").textContent = state.total
    ? t("results.count", { count: state.total }) +
      (state.approximate ? t("results.approximate", { q: $("q").value.trim() }) : "")
    : t("results.none");
  $("more").hidden = state.items.length >= state.total;
  $("more").textContent = t("results.more.count", {
    shown: state.items.length.toLocaleString(t.locale),
    total: state.total.toLocaleString(t.locale),
  });
  $("filter-apply").disabled = false;
  $("filter-apply").textContent = t("filters.apply.count", { count: state.total });
  updateFilterUI();
  if (reset) drawHero();
  if ($("detail").open) drawNav();
  if (!reset) $("results-status").textContent = t("results.more.count", {
    shown: state.items.length.toLocaleString(t.locale), total: state.total.toLocaleString(t.locale),
  });
  if (retryFocused) $("results").focus();
}

// On a phone, once the search form has scrolled away it comes back as a compact
// bar fixed at the top. Its place in the page stays reserved: nothing jumps.
const phone = window.matchMedia("(max-width: 700px)");
const STUCK_BAR = 64; // Height of the compact bar, also in storefront.css.
const isStuck = () => document.body.classList.contains("filters-stuck");
function followScroll() {
  const bar = $("storefront-filters");
  const browsing = phone.matches && !document.body.classList.contains("filters-open");
  const { bottom, height } = bar.getBoundingClientRect();
  const stuck = browsing && bottom <= STUCK_BAR;
  if (stuck !== isStuck()) {
    bar.style.minHeight = stuck ? `${height}px` : "";
    document.body.classList.toggle("filters-stuck", stuck);
  }
  $("to-top").hidden = !browsing || window.scrollY < 2 * window.innerHeight;
}
window.addEventListener("scroll", followScroll, { passive: true });
window.addEventListener("resize", followScroll);
$("to-top").addEventListener("click", () => {
  const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  // The button is about to disappear: the focus goes up with the page.
  document.querySelector(".top .brand").focus({ preventScroll: true });
  window.scrollTo({ top: 0, behavior: still ? "auto" : "smooth" });
});
// New criteria typed in the compact bar: show the first results, not the middle.
function showResults() {
  window.scrollBy(0, Math.ceil($("storefront-filters").getBoundingClientRect().bottom) - STUCK_BAR + 1);
  followScroll();
}
async function search() {
  await load();
  if (isStuck()) showResults();
}

function closeFilters() {
  if (!document.body.classList.contains("filters-open")) return;
  document.body.classList.remove("filters-open");
  $("filter-open").setAttribute("aria-expanded", "false");
  // Back to the same cards, or to the first results if the criteria changed.
  const from = state.filtersFrom;
  if (from?.stuck && from.hash !== location.hash) showResults();
  else if (from) window.scrollTo(0, from.y);
  followScroll();
}
$("filter-open").addEventListener("click", () => {
  state.filtersFrom = { y: window.scrollY, stuck: isStuck(), hash: location.hash };
  document.body.classList.add("filters-open");
  followScroll();
  window.scrollTo(0, 0);
  $("filter-open").setAttribute("aria-expanded", "true");
  $("extension").focus();
});
$("filter-close").addEventListener("click", () => {
  closeFilters();
  $("filter-open").focus({ preventScroll: true });
});
$("filter-apply").addEventListener("click", () => {
  if (!$("filter-error").hidden) return load(state.retryReset);
  closeFilters();
  $("filter-open").focus({ preventScroll: true });
});
window.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && document.body.classList.contains("filters-open")) {
    closeFilters();
    $("filter-open").focus({ preventScroll: true });
  }
});
phone.addEventListener("change", (event) => {
  if (!event.matches) closeFilters();
  followScroll();
});
function clearFilters() {
  clearTimeout(typing);
  $("filters").reset();
  return load();
}
$("filters-clear").addEventListener("click", clearFilters);
$("filter-reset").addEventListener("click", clearFilters);
$("results-retry").addEventListener("click", () => load(state.retryReset));
$("results-reset").addEventListener("click", () => {
  $("q").focus();
  return clearFilters();
});
$("how-open").addEventListener("click", () => $("how").showModal());
$("account-menu").addEventListener("click", (event) => {
  if (event.target.closest("button[id]")) $("account-menu").open = false;
});

let typing;
$("filters").addEventListener("input", () => {
  clearTimeout(typing);
  // Invalidate the previous response immediately, not only 250 ms later.
  state.request++;
  updateFilterUI();
  filterLoading();
  typing = setTimeout(search, 250);
});
$("filters").addEventListener("submit", (event) => {
  event.preventDefault();
  clearTimeout(typing);
  search();
});
$("more").addEventListener("click", () => {
  state.offset = state.items.length;
  load(false);
});
$("login-open").addEventListener("click", () => $("login").showModal());
$("signup-open").addEventListener("click", () => $("signup").showModal());
$("basket-open").addEventListener("click", () => {
  renderBasket();
  $("basket").showModal();
  restoreBasket();
});
$("requests-open").addEventListener("click", () => {
  renderRequests();
  $("requests").showModal();
});
$("account-open").addEventListener("click", () => {
  const form = $("profile-form");
  form.reset();
  form.display_name.value = state.me.display_name;
  form.email.value = state.me.pending_email || state.me.email;
  for (const box of [form, $("delete-form")]) formError(box, "");
  form.querySelector(".notice").hidden = true;
  $("delete-form").reset();
  $("account").showModal();
});
$("profile-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.target;
  try {
  formError(form, "");
  form.querySelector(".notice").hidden = true;
  try {
    state.me = await call("/api/me", {
      method: "PATCH",
      body: JSON.stringify({
        display_name: form.display_name.value.trim(),
        email: form.email.value.trim(),
        password: form.password.value,
      }),
    });
    form.password.value = "";
    const notice = form.querySelector(".notice");
    notice.textContent = state.me.pending_email ? t("profile.pending", { email: state.me.pending_email }) : t("profile.saved");
    notice.hidden = false;
  } catch (error) {
    formError(form, error.message);
  }
  } finally { releaseForm(form); }
});
$("delete-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.target;
  try {
  formError(form, "");
  let deleted;
  try {
    deleted = await call("/api/me/delete", {
      method: "POST",
      body: JSON.stringify({ password: form.password.value }),
    });
  } catch (error) {
    formError(form, error.message);
    return;
  }
  state.me = null;
  state.basket = [];
  saveBasket();
  $("account").close();
  $("notice").textContent = deleted.unverified_requests ? t("profile.deleted_unverified") : t("profile.deleted");
  $("notice").hidden = false;
  } finally { releaseForm(form); }
});
$("logout").addEventListener("click", async () => {
  try {
    await call("/api/logout", { method: "POST" });
  } catch (error) {
    // Without the server's answer the session may still be valid: say so, keep it.
    if (error.status !== 401) {
      const reason = error.status ? error.message : t("logout.no_answer");
      $("error").textContent = t("logout.failed", { reason });
      $("error").hidden = false;
      return;
    }
  }
  $("error").hidden = true;
  state.me = null;
  renderAccount();
});
$("login-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.target;
  try {
  formError(form, "");
  try {
    await call("/api/login", {
      method: "POST",
      body: JSON.stringify({ username: form.email.value.trim(), password: form.password.value }),
    });
    await whoAmI();
    if (!state.me) {
      // A seller account: its place is the management application.
      location.href = "/gestion";
      return;
    }
    form.reset();
    $("notice").hidden = true;
    $("login").close();
  } catch (error) {
    formError(form, error.message);
  }
  } finally { releaseForm(form); }
});
$("signup-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.target;
  try {
  formError(form, "");
  try {
    const result = await call("/api/public/signup", {
      method: "POST",
      body: JSON.stringify({
        email: form.email.value.trim(),
        display_name: form.display_name.value.trim(),
        password: form.password.value,
        consent: form.consent.checked,
      }),
    });
    form.reset();
    const notice = form.querySelector(".notice");
    notice.textContent = t("signup.sent");
    notice.hidden = false;
  } catch (error) {
    formError(form, error.message);
  }
  } finally { releaseForm(form); }
});
$("basket-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.target;
  try {
  formError(form, "");
  try {
    if (!await refreshBasket()) return;
  } catch (error) {
    formError(form, t("basket.check_failed"));
    return;
  }
  const snapshot = state.basket.map((entry) => ({ ...entry }));
  const deliveryInput = form.querySelector('input[name="delivery"]:checked');
  // The server sets the registered tier from the cards' total.
  const body = {
    listing_ids: snapshot.map((x) => x.id),
    expected_prices: Object.fromEntries(snapshot.map((x) => [x.id, x.price_cents])),
    message: form.message.value,
    delivery: deliveryInput ? deliveryInput.value : "shipping",
  };
  // A guest's address is read before the form is reset: the answer names it.
  const guest = state.me ? "" : form.email.value.trim();
  try {
    if (state.me) {
      await call("/api/me/requests", { method: "POST", body: JSON.stringify(body) });
    } else {
      await call("/api/public/requests", {
        method: "POST",
        body: JSON.stringify({
          ...body,
          display_name: form.display_name.value.trim(),
          email: guest,
          consent: form.consent.checked,
        }),
      });
    }
    state.basket = state.basket.filter((entry) => !body.listing_ids.includes(entry.id));
    state.basketNotice = "";
    state.basketQuote = null;
    saveBasket();
    form.reset();
    load();
    if (guest) {
      renderBasket();
      $("basket-total").textContent = t("basket.sent", { email: guest });
      $("basket-title").textContent = t("basket.success");
      return;
    }
    $("basket").close();
    renderRequests();
    $("requests").showModal();
  } catch (error) {
    if (error.status === 409 && error.body?.quote) {
      applyBasketQuote(error.body.quote, snapshot);
      formError(form, t("basket.review_again"));
    } else formError(form, error.message);
  }
  } finally { releaseForm(form); }
});
$("password-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.target;
  try {
  formError(form, "");
  try {
    await call("/api/public/password", {
      method: "POST",
      body: JSON.stringify({ token: state.link, password: form.password.value }),
    });
  } catch (error) {
    formError(form, error.message);
    return;
  }
  state.link = "";
  form.reset();
  $("password").close();
  await whoAmI();
  $("notice").textContent = t("password.saved");
  $("notice").hidden = false;
  } finally { releaseForm(form); }
});
// An opinion on the site: private, without any name or address (decision 0060).
for (const id of ["feedback-open", "feedback-menu"]) {
  $(id).addEventListener("click", () => {
    $("feedback-form").hidden = false;
    $("feedback-thanks").textContent = "";
    formError($("feedback-form"), "");
    $("feedback").showModal();
    // The menu closes behind the dialog: its button can no longer take the focus.
    if (id === "feedback-menu")
      $("feedback").addEventListener("close", () => $("account-menu").querySelector("summary").focus(), { once: true });
  });
}
$("feedback-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.target;
  try {
    formError(form, "");
    await call("/api/public/feedback", {
      method: "POST",
      body: JSON.stringify({
        topic: form.topic.value,
        message: form.message.value.trim(),
        language: HOME === "/en/" ? "en" : "fr",
      }),
    });
    form.reset();
    form.hidden = true;
    $("feedback-thanks").textContent = t("feedback.thanks");
    $("feedback-thanks").focus();
  } catch (error) {
    // The text stays in the form: nothing to write again.
    formError(form, error.message);
  } finally { releaseForm(form); }
});
openLink();
state.basket = readBasket();
renderAccount();
restoreBasket();
// The server marks the page when a session cookie came with it: without one,
// the visitor is signed out and /api/me would only answer 401.
if ("session" in document.body.dataset) whoAmI();
readFilters();
load();
openFromAddress();

const accountMenu = $("account-menu");
const accountTrigger = accountMenu.querySelector("summary");
document.addEventListener("pointerdown", event => {
  if (!accountMenu.contains(event.target)) accountMenu.open = false;
});
document.addEventListener("keydown", event => {
  if (event.key === "Escape" && accountMenu.open) {
    accountMenu.open = false; accountTrigger.focus();
  }
});
for (const id of ["login", "signup", "account", "requests"]) {
  const dialog = $(id);
  dialog.addEventListener("close", () => accountTrigger.focus());
}
for (const id of ["login-open", "signup-open"]) {
  $(id).addEventListener("click", () => {
    const dialog = $(id.replace("-open", ""));
    dialog.querySelector("input:not([type=hidden])")?.focus();
  });
}

$("basket-browse").addEventListener("click", () => { $("basket").close(); $("q").focus(); });
$("basket-form").addEventListener("change", (event) => {
  if (event.target.name === "delivery") renderBasket();
});
loadShippingRates();
