const labels = { node: "节点", tool: "工具", skill: "技能", ext: "文件扩展", agent: "团队", provider: "供应商" };
const statusLabels = { ready: "可安装", "build-only": "开发包", builtin: "维景内置", legacy: "待适配", unverified: "待校验", missing: "文件不可用", unpublished: "仅供浏览" };
const installTypes = new Set(["tool", "skill", "provider", "agent"]);
const checksumSources = { "vidora-build": "维景工坊构建", market: "上游市场校验" };
const publicHints = {
  ready: "仅安装你信任的插件；维景会在安装前要求确认。",
  "build-only": "此 MF2 节点随维景主应用构建。开发包包含源码和资源，不能在现有桌面端一键安装。",
  builtin: "维景已随桌面端提供此节点。在画布中添加「3D导演台」，无需重复安装。",
  legacy: "当前包使用 Toonflow 旧格式，需要用维景脚手架重新构建。",
  unverified: "文件缺少可信的 SHA-256 或校验不一致，暂不开放下载。",
  missing: "尚未取得可用的安装包。",
  unpublished: "当前未公开此插件的安装包。",
};
const icons = {
  node: "m12 3 8 4.5v9L12 21l-8-4.5v-9L12 3Zm0 9 8-4.5M12 12 4 7.5m8 4.5v9",
  tool: "m14 7 3 3 4-4a6 6 0 0 1-7.5 7.7l-6 6a2 2 0 0 1-2.8-2.8l6-6A6 6 0 0 1 18 3.3L14 7Z",
  skill: "M12 6v15m0-15C9 4 6 4 3 5v14c3-1 6-1 9 2 3-3 6-3 9-2V5c-3-1-6-1-9 1Z",
  ext: "M3 10h7V3h4v7h7v4h-7v7h-4v-7H3v-4Z",
};
const state = { plugins: [], category: "all", loading: false, error: "", publicCatalog: false };
const grid = document.querySelector("#grid");
const filters = document.querySelector("#filters");
const search = document.querySelector("#search");
const check = document.querySelector("#readyOnly");
const result = document.querySelector("#resultCount");
const dialog = document.querySelector("#details");
const notice = document.querySelector("#launchNotice");
let noticeTimer;

function element(tag, cssClass = "", text = "") {
  const node = document.createElement(tag);
  if (cssClass) node.className = cssClass;
  if (text) node.textContent = text;
  return node;
}

function icon(type) {
  const box = element("span", "typeIcon");
  box.dataset.kind = type;
  box.setAttribute("aria-hidden", "true");
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("fill", "none");
  const path = document.createElementNS(svg.namespaceURI, "path");
  path.setAttribute("d", icons[type] || icons.node);
  path.setAttribute("stroke", "currentColor");
  path.setAttribute("stroke-width", "1.6");
  path.setAttribute("stroke-linejoin", "round");
  path.setAttribute("stroke-linecap", "round");
  svg.append(path);
  box.append(svg);
  return box;
}

function cover(plugin) {
  const type = plugin.type;
  const artwork = element("div", "packageCover");
  artwork.dataset.kind = type;
  const caption = element("span", "coverCaption", (labels[type] || type) + " · 分类配图");
  artwork.append(icon(type), caption);
  if (/^covers\/[a-f0-9]{64}\.(?:png|jpg|webp|gif)$/.test(plugin.coverPath || "")) {
    const img = element("img", "coverImage pending");
    img.alt = "";
    img.loading = "lazy";
    img.decoding = "async";
    img.addEventListener("load", () => {
      img.classList.remove("pending");
      caption.textContent = "市场封面";
    }, { once: true });
    img.addEventListener("error", () => img.remove(), { once: true });
    img.src = new URL("./" + plugin.coverPath, import.meta.url).href;
    artwork.prepend(img);
  }
  return artwork;
}

function packageAddress(plugin) {
  const path = plugin.packagePath || "";
  const match = /^\/packages\/(\d+)\/([a-f0-9]{64})\/([^/?#]+)$/.exec(path);
  const isNodeBundle = plugin.type === "node" && plugin.status === "build-only";
  if ((!isNodeBundle && !isInstallable(plugin)) || match?.[1] !== String(plugin.id)) return null;
  if (plugin.sha256 !== undefined && plugin.sha256 !== match[2]) return null;
  try {
    const filename = decodeURIComponent(match[3]);
    if (!filename || filename === "." || filename === ".." || /[\\/\u0000-\u001f\u007f]/.test(filename)) return null;
    if (isNodeBundle && !/^[a-z][a-zA-Z0-9]*\.node\.zip$/.test(filename)) return null;
    const base = new URL("./", import.meta.url);
    const address = new URL("." + path, base);
    if (address.origin !== base.origin || address.pathname !== base.pathname + path.slice(1)) return null;
    return address;
  } catch {
    return null;
  }
}

function isInstallable(plugin) {
  return plugin.status === "ready" && installTypes.has(plugin.type);
}

function visibleStatus(plugin, address) {
  if (address) return plugin.status;
  return plugin.status === "ready" || plugin.status === "build-only" ? "missing" : plugin.status;
}

function statusLabel(plugin, status) {
  return status === "unverified" && plugin.sha256Check === "mismatch"
    ? "校验不一致" : statusLabels[status] || statusLabels.unpublished;
}

function statusHint(plugin, status) {
  if (status === "unverified" && plugin.sha256Check === "mismatch") {
    return "下载文件的 SHA-256 与上游声明不一致，未开放下载或安装。";
  }
  return state.publicCatalog ? publicHints[status] || publicHints.unpublished : plugin.hint || "";
}

function appendPackageActions(actions, plugin, address) {
  if (!address) {
    if (!state.publicCatalog) {
      const disabled = element("button", "installButton", "不可安装");
      disabled.disabled = true;
      disabled.title = plugin.hint || "";
      actions.append(disabled);
    }
    return;
  }
  const download = element("a", "detailsButton", isInstallable(plugin) ? "下载" : "下载开发包");
  download.href = address.href;
  download.download = "";
  download.setAttribute("aria-label", "下载 " + plugin.name);
  actions.append(download);
  if (!isInstallable(plugin)) return;

  const scheme = new URL("vidora://install");
  scheme.searchParams.set("type", plugin.type);
  scheme.searchParams.set("url", address.href);
  const link = element("a", "installButton", "＋ 安装到维景");
  link.href = scheme.href;
  link.setAttribute("aria-label", "安装 " + plugin.name + " 到维景");
  link.addEventListener("click", () => {
    const message = "请在维景中确认安装。若未唤起，可先下载安装包，再在桌面端手动导入。";
    if (link.closest("dialog")) {
      document.querySelector("#detailHint").textContent = message;
      return;
    }
    notice.className = "launchNotice";
    notice.textContent = message;
    clearTimeout(noticeTimer);
    noticeTimer = setTimeout(() => { notice.className = "srOnly"; notice.textContent = ""; }, 9000);
  });
  actions.append(link);
}

function details(plugin) {
  const address = packageAddress(plugin);
  const status = visibleStatus(plugin, address);
  document.querySelector("#detailType").textContent = labels[plugin.type] || plugin.type;
  document.querySelector("#detailTitle").textContent = plugin.name || plugin.identifier || "未命名插件";
  document.querySelector("#detailCover").replaceChildren(cover(plugin));
  document.querySelector("#detailVersion").textContent = status === "builtin" ? "随客户端" : plugin.version || "未提供";
  document.querySelector("#detailSupplier").textContent = plugin.supplier || "未提供";
  document.querySelector("#detailIdentifier").textContent = plugin.identifier || "未提供";
  document.querySelector("#detailStatus").textContent = statusLabel(plugin, status);
  const showChecksum = Boolean(address && Object.hasOwn(checksumSources, plugin.sha256Source) && plugin.sha256);
  document.querySelector("#detailChecksumRow").hidden = !showChecksum;
  document.querySelector("#detailChecksum").textContent = showChecksum ? plugin.sha256 : "";
  document.querySelector("#detailChecksumSource").textContent = showChecksum ? checksumSources[plugin.sha256Source] : "";
  document.querySelector("#detailDescription").textContent = plugin.description || "暂无插件说明。";
  document.querySelector("#detailHint").textContent = statusHint(plugin, status);
  const actions = document.querySelector("#detailActions");
  actions.replaceChildren();
  appendPackageActions(actions, plugin, address);
  dialog.showModal();
}

function card(plugin) {
  const address = packageAddress(plugin);
  const status = visibleStatus(plugin, address);
  const item = element("article", "card");
  const top = cover(plugin);
  const badge = element("span", "badge", statusLabel(plugin, status));
  badge.dataset.status = status;
  badge.title = statusHint(plugin, status);
  top.append(badge);
  const heading = element("h3", "", plugin.name || plugin.identifier || "未命名插件");
  const meta = [labels[plugin.type] || plugin.type, plugin.version && "v" + plugin.version.replace(/^v/i, ""), plugin.supplier].filter(Boolean).join("  ·  ");
  const actions = element("div", "cardActions");
  const button = element("button", "detailsButton", "查看详情");
  button.type = "button";
  button.setAttribute("aria-label", "查看 " + plugin.name + " 的详情");
  button.addEventListener("click", () => details(plugin));
  actions.append(button);
  appendPackageActions(actions, plugin, address);
  item.append(top, heading);
  if (!state.publicCatalog || plugin.description) {
    item.append(element("p", "cardDescription", plugin.description || "暂无插件说明。"));
  }
  item.append(element("p", "cardMeta", meta), actions);
  return item;
}

function drawFilters() {
  const counts = new Map([["all", state.plugins.length]]);
  for (const plugin of state.plugins) counts.set(plugin.type, (counts.get(plugin.type) || 0) + 1);
  if (!counts.has(state.category)) state.category = "all";
  const order = [...new Set(["all", "skill", "node", "tool", "ext", ...counts.keys()])];
  filters.replaceChildren(...order.filter(kind => counts.has(kind)).map(kind => {
    const button = element("button", "filter", kind === "all" ? "全部" : labels[kind] || kind);
    button.type = "button";
    button.dataset.kind = kind;
    button.setAttribute("aria-pressed", String(kind === state.category));
    button.append(element("span", "filterCount", String(counts.get(kind))));
    return button;
  }));
}

function drawCards() {
  grid.setAttribute("aria-busy", String(state.loading));
  if (state.error || state.loading) {
    result.textContent = state.loading ? "正在读取插件目录…" : "暂时无法加载";
    grid.replaceChildren(element("p", "empty", state.error || "正在整理插件目录…"));
    return;
  }
  const terms = search.value.toLocaleLowerCase().trim().split(/\s+/).filter(Boolean);
  const found = state.plugins.filter(plugin => {
    const searchable = [plugin.name, plugin.supplier, plugin.identifier, plugin.description].join(" ").toLocaleLowerCase();
    return (state.category === "all" || plugin.type === state.category)
      && (!check.checked || (isInstallable(plugin) && packageAddress(plugin))) && terms.every(term => searchable.includes(term));
  });
  result.textContent = "显示 " + found.length + " / " + state.plugins.length + " 个插件";
  grid.replaceChildren(...(found.length ? found.map(card) : [element("p", "empty", "没有匹配的插件。试试其他关键词，或清除筛选。")]));
}

async function load() {
  if (state.loading) return;
  state.loading = true;
  state.error = "";
  drawCards();
  try {
    const response = await fetch(new URL("./api/catalog.json", import.meta.url), { cache: "no-store" });
    if (!response.ok) throw new Error("目录不可用");
    const { plugins, mode } = await response.json();
    if (!Array.isArray(plugins)) throw new Error("目录格式无效");
    state.publicCatalog = mode === "public";
    const ready = new Set(plugins.filter(plugin => isInstallable(plugin) && packageAddress(plugin)));
    for (const item of document.querySelectorAll("[data-local-only]")) item.hidden = state.publicCatalog;
    for (const item of document.querySelectorAll("[data-install-only]")) item.hidden = state.publicCatalog && !ready.size;
    if (state.publicCatalog && !ready.size) check.checked = false;
    document.querySelector("#catalogMode").textContent = state.publicCatalog ? "公开目录" : "本地目录";
    document.querySelector("#checksumList").hidden = !state.publicCatalog;
    document.querySelector("#catalogFooter").textContent = state.publicCatalog
      ? "「可安装」插件可唤起维景；「开发包」仅供随应用构建。"
      : "网页仅唤起维景，安装前仍需在应用内确认。";
    state.plugins = plugins.sort((a, b) => Number(ready.has(b)) - Number(ready.has(a)) || b.id - a.id);
    document.querySelector("#totalCount").textContent = state.plugins.length;
    document.querySelector("#readyCount").textContent = ready.size;
    document.querySelector("#isolatedCount").textContent = state.plugins.filter(item => item.status === "unverified").length;
    drawFilters();
  } catch {
    state.error = "目录未就绪，请稍后重试。如果使用本地服务，请先同步插件目录。";
  } finally {
    state.loading = false;
    drawCards();
  }
}

search.addEventListener("input", drawCards);
check.addEventListener("change", drawCards);
document.querySelector("#refresh").addEventListener("click", load);
document.querySelector("#closeDetail").addEventListener("click", () => dialog.close());
filters.addEventListener("click", event => {
  const button = event.target.closest("button[data-kind]");
  if (!button || !filters.contains(button)) return;
  state.category = button.dataset.kind;
  for (const option of filters.querySelectorAll("button")) option.setAttribute("aria-pressed", String(option === button));
  drawCards();
});
load();
