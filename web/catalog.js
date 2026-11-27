const labels = { node: "节点", tool: "工具", skill: "技能", ext: "文件扩展", agent: "团队", provider: "供应商" };
const statusLabels = { ready: "可安装", legacy: "格式不兼容", unverified: "校验隔离", missing: "文件不可用" };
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

function installControl(plugin) {
  const kind = plugin.type;
  const path = plugin.packagePath || "";
  if (plugin.status !== "ready" || !Object.hasOwn(labels, kind) || !/^\/packages\/\d+\/[a-f0-9]{64}\/[^/?#]+$/.test(path)) {
    const disabled = element("button", "installButton", "不可安装");
    disabled.disabled = true;
    disabled.title = plugin.hint || "";
    return disabled;
  }
  const address = new URL(path, location.origin);
  if (address.origin !== location.origin) throw new Error("安装链接无效");
  const scheme = new URL("jynco://install");
  scheme.searchParams.set("type", kind);
  scheme.searchParams.set("url", address.href);
  const link = element("a", "installButton", "＋ 安装到景初");
  link.href = scheme.href;
  link.setAttribute("aria-label", "安装 " + plugin.name + " 到景初");
  link.addEventListener("click", () => {
    notice.className = "launchNotice";
    notice.textContent = "请在景初中确认安装。若未唤起，请先安装并打开景初桌面端，再回来点击。";
    clearTimeout(noticeTimer);
    noticeTimer = setTimeout(() => { notice.className = "srOnly"; notice.textContent = ""; }, 9000);
  });
  return link;
}

function details(plugin) {
  document.querySelector("#detailType").textContent = labels[plugin.type] || plugin.type;
  document.querySelector("#detailTitle").textContent = plugin.name;
  document.querySelector("#detailMeta").textContent = [plugin.identifier, plugin.version && "v" + plugin.version.replace(/^v/i, ""), plugin.supplier].filter(Boolean).join("  ·  ");
  document.querySelector("#detailDescription").textContent = plugin.description
    || (state.publicCatalog ? "公开目录仅提供基础信息。" : "暂无插件说明。");
  document.querySelector("#detailHint").textContent = plugin.hint || "";
  const actions = document.querySelector("#detailActions");
  if (state.publicCatalog) actions.replaceChildren();
  else actions.replaceChildren(installControl(plugin));
  dialog.showModal();
}

function card(plugin) {
  const item = element("article", "card");
  const top = element("div", "cardTop");
  top.append(icon(plugin.type));
  if (!state.publicCatalog) {
    const badge = element("span", "badge", statusLabels[plugin.status] || "文件不可用");
    badge.dataset.status = plugin.status;
    badge.title = plugin.hint || "";
    top.append(badge);
  }
  const heading = element("h3", "", plugin.name || plugin.identifier || "未命名插件");
  const meta = [labels[plugin.type] || plugin.type, plugin.version && "v" + plugin.version.replace(/^v/i, ""), plugin.supplier].filter(Boolean).join("  ·  ");
  const actions = element("div", "cardActions");
  const button = element("button", "detailsButton", "查看详情");
  button.type = "button";
  button.setAttribute("aria-label", "查看 " + plugin.name + " 的详情");
  button.addEventListener("click", () => details(plugin));
  actions.append(button);
  if (!state.publicCatalog) actions.append(installControl(plugin));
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
      && (state.publicCatalog || !check.checked || plugin.status === "ready") && terms.every(term => searchable.includes(term));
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
    for (const item of document.querySelectorAll("[data-local-only]")) item.hidden = state.publicCatalog;
    document.querySelector("#catalogMode").textContent = state.publicCatalog ? "公开目录" : "本地目录";
    document.querySelector("#catalogFooter").textContent = state.publicCatalog
      ? "公开目录仅供浏览，不提供安装包。"
      : "网页仅唤起景初，安装前仍需在应用内确认。";
    state.plugins = plugins.sort((a, b) => Number(b.status === "ready") - Number(a.status === "ready") || b.id - a.id);
    document.querySelector("#totalCount").textContent = state.plugins.length;
    document.querySelector("#readyCount").textContent = state.plugins.filter(item => item.status === "ready").length;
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
