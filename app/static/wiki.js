"use strict";
const $ = id => document.getElementById(id);
const roles = {admin: "Администратор", editor: "Редактор", reader: "Читатель"};
let me, current, tag = "", dirty = false, view = "", generation = 0;
let messageTimer, queryTimer, previewTimer, previewVersion = 0;
const date = value => new Date(value.replace(" ", "T")+"Z").toLocaleDateString("ru-RU", {
  day: "numeric", month: "long", year: "numeric"
});

function node(el, text, cls) {
  const part = document.createElement(el);
  part.textContent = text;
  if (cls) part.className = cls;
  return part;
}
function notice(text) {
  clearTimeout(messageTimer);
  $("notice").textContent = text;
  $("notice").hidden = false;
  messageTimer = setTimeout(() => { $("notice").hidden = true; }, 4000);
}
function report(error) {
  if (error.status !== 401) notice(error.message);
}
function signIn() {
  me = current = null;
  previewVersion++;
  clearTimeout(previewTimer);
  $("editor").reset();
  $("invite").reset();
  $("query").value = "";
  for (const id of ["preview","content","results","tree","tags","people","labels","title"]) $(id).replaceChildren();
  dirty = false;
  generation++;
  $("workspace").hidden = true;
  $("login").hidden = false;
  $("signin").reset();
  $("signin").elements.username.focus();
}
async function request(path, method = "GET", data) {
  const response = await fetch("/api/" + path, {
    method, headers: {"Content-Type":"application/json","X-Wiki":"1"},
    body: data ? JSON.stringify(data) : undefined
  });
  if (response.status === 204) return;
  const result = await response.json();
  if (!response.ok) {
    if (response.status === 401 && me) signIn();
    const error = new Error(result.detail || "Запрос не выполнен");
    error.status = response.status;
    throw error;
  }
  return result;
}
function show(next, label) {
  generation++;
  clearTimeout(queryTimer);
  $("sidebar").classList.remove("open");
  view = next;
  for (const id of ["editor","article","browse","accounts"]) $(id).hidden = next !== id;
  $("home").classList.toggle("active", next === "browse" && !tag);
  $("users").classList.toggle("active", next === "accounts");
  $("crumb").textContent = label;
  $("query").disabled = next === "editor";
  document.title = label + " · MiniWiki";
  window.scrollTo(0,0);
  document.querySelectorAll("nav a").forEach(a =>
    a.classList.toggle("active", next === "article" && a.pathname === location.pathname));
  return generation;
}
function leave() {
  if (dirty && !confirm("Закрыть редактор без сохранения?")) return false;
  dirty = false;
  return true;
}
function link(path, title, cls) {
  const a = node("a",title,cls);
  a.href = path;
  return a;
}
function drawTree(items, parent) {
  for (const item of Object.values(items)) {
    if (item.path) parent.append(link(item.path,item.title));
    if (Object.keys(item.children).length) {
      const group = document.createElement("details");
      group.open = true;
      group.append(node("summary", item.path ? "Вложенные страницы" : item.title));
      drawTree(item.children, group);
      parent.append(group);
    }
  }
}
function drawTags(values, parent) {
  parent.replaceChildren();
  for (const value of values) {
    const button = node("button",value,value === "public" ? "public" : "");
    button.dataset.tag = value;
    button.onclick = () => navigate("/",value === tag ? "" : value);
    parent.append(button);
  }
}
async function side() {
  const [tree,tags] = await Promise.all([request("tree"), request("tags")]);
  $("tree").replaceChildren();
  drawTree(tree,$("tree"));
  drawTags(tags,$("tags"));
}
async function browse() {
  const stamp = show("browse","Библиотека");
  current = null;
  const q = $("query").value.trim();
  $("heading").textContent = q ? "Результаты поиска" : tag ? "#"+tag : "Все страницы";
  $("reset").hidden = !q && !tag;
  $("counter").textContent = "ПОИСК…";
  $("results").replaceChildren();
  const list = await request("pages?" + new URLSearchParams({q,tag}));
  if (generation !== stamp) return;
  $("counter").textContent = "СТРАНИЦ В ПОДБОРКЕ · " + list.length;
  if (!list.length) $("results").append(node("p",q || tag ? "Совпадений нет. Измените запрос или сбросьте фильтры." : "Пока нет доступных страниц."));
  for (const item of list) {
    const row = link(item.path,"","result");
    const foot = node("footer","");
    foot.append(node("span",item.path+"  ·  "+date(item.updated)));
    for (const value of item.tags) foot.append(node("span",value,"pill"));
    row.append(node("h2",item.title),node("p",item.excerpt.replace(/[#*`>]/g,"")),foot);
    $("results").append(row);
  }
}
async function openPage(path) {
  const stamp = ++generation;
  clearTimeout(queryTimer);
  try {
    const data = await request("pages"+path);
    if (generation !== stamp) return;
    current = data;
    show("article",data.path);
    $("title").textContent = data.title;
    $("updated").textContent = "ОБНОВЛЕНО · "+date(data.updated);
    drawTags(data.tags,$("labels"));
    $("content").innerHTML = data.html;
  } catch (error) {
    if (generation !== stamp) return;
    if (error.status === 404) {
      notice("Страница недоступна или удалена");
      history.replaceState(null,"","/");
      return browse();
    }
    throw error;
  }
}
function navigate(path, filter = "", push = true) {
  if (!leave()) return;
  tag = filter;
  if (push && location.pathname !== path) history.pushState(null,"",path);
  if (path !== "/") $("query").value = "";
  document.querySelectorAll("#tags button").forEach(b=>b.classList.toggle("active",b.dataset.tag===tag));
  return (path === "/" ? browse() : openPage(path)).catch(report);
}
document.addEventListener("click", event => {
  const a = event.target.closest("a");
  if (!a || a.hasAttribute("download") || a.origin !== location.origin ||
      event.ctrlKey || event.metaKey || event.shiftKey || a.hash || a.pathname.startsWith("/api/")) return;
  event.preventDefault();
  $("query").value = "";
  navigate(a.pathname);
});
window.onpopstate = () => {
  if (!leave()) history.pushState(null,"",current?.path || "/");
  else navigate(location.pathname,"",false);
};
window.onbeforeunload = event => {
  if (dirty) {event.preventDefault(); event.returnValue = true;}
};
$("menu").onclick = () => $("sidebar").classList.add("open");
$("closemenu").onclick = () => $("sidebar").classList.remove("open");
$("reset").onclick = $("home").onclick = () => { $("query").value=""; navigate("/"); };
$("query").oninput = () => {
  clearTimeout(queryTimer);
  queryTimer = setTimeout(()=>navigate("/",tag),180);
};
document.onkeydown = event => {
  if (event.key === "Escape") $("sidebar").classList.remove("open");
  if (event.key.toLowerCase() === "k" && (event.ctrlKey || event.metaKey) && me) {
    event.preventDefault();
    $("query").focus();
  }
};
function preview() {
  const version = ++previewVersion;
  clearTimeout(previewTimer);
  previewTimer = setTimeout(async () => {
    try {
      const output = await request("preview","POST",{body:$("body").value});
      if (version === previewVersion) $("preview").innerHTML = output.html;
    } catch (error) {report(error);}
  },220);
}
function editor(data) {
  if (!leave()) return;
  current = data;
  show("editor", data?.path || "Новая страница");
  $("editorTitle").textContent = data ? "Редактирование" : "Новая страница";
  $("caption").value = data?.title || "";
  $("path").value = data?.path || "/";
  $("keywords").value = data?.tags.join(", ") || "";
  $("body").value = data?.body || "";
  $("preview").replaceChildren();
  $("caption").focus();
  preview();
}
$("new").onclick = () => editor(null);
$("edit").onclick = () => editor(current);
$("cancel").onclick = () => navigate(location.pathname);
$("editor").oninput = () => {dirty=true;preview();};
$("format").onclick = event => {
  const marker = event.target.closest("button")?.dataset.wrap;
  if (!marker) return;
  const area = $("body");
  const part = area.value.slice(area.selectionStart,area.selectionEnd) || "текст";
  area.setRangeText(marker+part+(marker==="## "?"":marker),area.selectionStart,area.selectionEnd,"end");
  area.focus();
  dirty = true;
  preview();
};
$("editor").onsubmit = async event => {
  event.preventDefault();
  const payload = {title:$("caption").value,path:$("path").value,body:$("body").value,
    tags:$("keywords").value.split(",").map(x=>x.trim()).filter(Boolean),version:current?.version};
  const submit = $("editor").querySelector(".primary");
  submit.disabled = true;
  try {
    const saved = await request(current ? "pages/"+current.id : "pages", current ? "PUT" : "POST",payload);
    dirty=false;
    await side();
    await navigate(saved.path);
    notice("Страница сохранена");
  } catch(error) {report(error);} finally {submit.disabled=false;}
};
$("remove").onclick = async () => {
  if (!current || !confirm("Удалить «"+current.title+"»? Вложенные статьи сохранятся.")) return;
  try {
    await request("pages/"+current.id,"DELETE");
    await side();
    navigate("/");
    notice("Страница удалена");
  } catch(error) {report(error);}
};
async function accounts() {
  if (!leave()) return;
  const stamp = show("accounts","Управление доступом");
  const users = await request("users");
  if (stamp !== generation) return;
  $("people").replaceChildren();
  for (const user of users) {
    const row = node("div","","row");
    row.append(node("strong",user.username),node("span",roles[user.role],"pill"));
    $("people").append(row);
  }
}
$("users").onclick = () => accounts().catch(report);
$("invite").onsubmit = async event => {
  event.preventDefault();
  try {
    await request("users","POST",Object.fromEntries(new FormData(event.target)));
    event.target.reset();
    await accounts();
    notice("Пользователь добавлен");
  } catch(error) {report(error);}
};
async function start(user) {
  me=user;
  $("login").hidden = true;
  $("workspace").hidden = false;
  $("avatar").textContent = me.username[0].toUpperCase();
  $("name").textContent = me.username;
  $("role").textContent = roles[me.role];
  for (const id of ["new","edit"]) $(id).hidden = user.role==="reader";
  for (const id of ["users","export","remove"]) $(id).hidden = user.role!=="admin";
  await side();
  await navigate(location.pathname,"",false);
}
$("signin").onsubmit = async event => {
  event.preventDefault();
  $("loginerror").textContent = "";
  try {
    const data = await request("login","POST",Object.fromEntries(new FormData(event.target)));
    event.target.reset();
    await start(data);
  } catch(error) { $("loginerror").textContent = error.message; }
};
$("logout").onclick = async () => {
  if (!leave()) return;
  try {await request("logout","POST");location.replace("/");} catch(error) {report(error);}
};
request("me").then(start).catch(error=>{signIn();report(error);});
