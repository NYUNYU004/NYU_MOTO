"use strict";
const $ = (selector) => document.querySelector(selector);
const names = {all:"전체",KTM:"KTM",DUCATI:"DUCATI",BMW:"BMW Motorrad",enduro:"HEWC",motogp:"MotoGP"};
// Brand identification only. Artwork sources: Wikimedia Commons, manufacturer marks.
const brandLogos = {
  KTM:"./assets/brand-ktm-mark.svg",
  DUCATI:"https://upload.wikimedia.org/wikipedia/commons/3/36/Ducati_red_logo.svg",
  BMW:"https://upload.wikimedia.org/wikipedia/commons/4/44/BMW.svg",
  enduro:"./assets/hewc.svg",motogp:"./assets/motogp.svg"
};
const pages = {home:"홈",articles:"소식",videos:"영상",saved:"저장"};
const icons = {
  home:'<path d="m3 10 9-7 9 7v10h-6v-7H9v7H3z"/>', clock:'<circle cx="12" cy="12" r="8"/><path d="M12 7v5l3 2"/>',
  article:'<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M7 8h4v4H7zM14 8h3M14 12h3M7 16h10"/>',
  video:'<rect x="3" y="5" width="18" height="14" rx="3"/><path d="m10 9 5 3-5 3z"/>', play:'<path d="m9 5 11 7-11 7z" fill="currentColor" stroke="none"/>',
  bookmark:'<path d="M6 4h12v16l-6-4-6 4z"/>', search:'<circle cx="10.5" cy="10.5" r="6"/><path d="m15 15 5 5"/>',
  settings:'<circle cx="12" cy="12" r="3"/><path d="m9 4 1-2h4l1 2 2 1 2-.2 2 3-1 2v3l1 2-2 3-2-.2-2 1-1 2h-4l-1-2-2-1-2 .2-2-3 1-2v-3l-1-2 2-3L7 5z"/>',
  refresh:'<path d="M20 6v5h-5m5 0a8 8 0 1 0-.9 6"/>', arrow:'<path d="m9 5 7 7-7 7"/>',
  bolt:'<path d="m13 2-8 12h6l-1 8 9-12h-6z" fill="currentColor" stroke="none"/>',
  instagram:'<rect x="3" y="3" width="18" height="18" rx="5"/><circle cx="12" cy="12" r="4"/><circle cx="17.2" cy="6.8" r=".8" fill="currentColor" stroke="none"/>',
  globe:'<circle cx="12" cy="12" r="9"/><ellipse cx="12" cy="12" rx="4" ry="9"/><path d="M3 12h18"/>', like:'<path d="M7 10v10H3V10zm0 8 4 2h6l3-9-2-2h-4l1-4-2-2-5 7"/>'
};
function icon(name) {
  return '<i data-icon="' + name + '" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round">' + icons[name] + '</svg></i>';
}
document.querySelectorAll("i[data-icon]").forEach(node => { node.outerHTML = icon(node.dataset.icon); });
const escapeHtml = value => String(value ?? "").replace(/[&<>"']/g, char => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"})[char]);
function secureUrl(value) {
  try { const url = new URL(value); return url.protocol === "https:" && !url.username && !url.password ? escapeHtml(url.href) : ""; }
  catch { return ""; }
}
function readLocal(key, fallback) {
  try { return JSON.parse(localStorage.getItem("nyumoto." + key)) ?? fallback; } catch { return fallback; }
}
function writeLocal(key, value) {
  try { localStorage.setItem("nyumoto." + key, JSON.stringify(value)); } catch {}
}
const filter = {brand:"all",region:"all",source:"all",sort:"new",query:"",...readLocal("filters",{})};
if (!Object.hasOwn(names,filter.brand) && !["brands","racing"].includes(filter.brand)) filter.brand="all";
delete filter.event;
const prefs = {theme:"dark",size:"100",...readLocal("preferences",{})};
const bookmarks = new Set(readLocal("bookmarks",[]));
const read = new Set(readLocal("read",[]));
const system = matchMedia("(prefers-color-scheme: light)");
const splitHome = matchMedia("(min-width: 681px)");
const mobileView = matchMedia("(max-width: 950px)");
const viewPrefs = readLocal("layouts",{});
function viewMode(kind) {
  const mode=viewPrefs[(mobileView.matches?"mobile":"desktop")+"-"+kind];
  return ["large","grid","compact"].includes(mode)?mode:(kind==="articles"?"compact":mobileView.matches?"large":"grid");
}
const viewIcons={large:'<rect x="4" y="4" width="16" height="16" rx="2"/>',grid:'<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/>',compact:'<path d="M3 5h18M3 12h18M3 19h18"/>'};
function viewControls(kind) {
  return '<div class="view-controls" role="group" aria-label="보기 방식">'+[["large","크게 보기"],["grid","바둑판 보기"],["compact","목록 보기"]].map(([mode,label])=>'<button type="button" data-view="'+mode+'" data-kind="'+kind+'" aria-label="'+label+'" title="'+label+'" aria-pressed="'+(viewMode(kind)===mode)+'"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round">'+viewIcons[mode]+'</svg></button>').join("")+'</div>';
}
let page, limit = 20, items = [], byId = new Map(), loaded = false, loading = false, problem = false;
let coverage = new Map();
const timeOpts = {timeZone:"Asia/Seoul"};
const clock = new Intl.DateTimeFormat("ko-KR",{...timeOpts,year:"numeric",month:"long",day:"numeric"});
const weekday = new Intl.DateTimeFormat("ko-KR",{...timeOpts,weekday:"long"});
const moment = new Intl.DateTimeFormat("ko-KR",{...timeOpts,hour:"numeric",minute:"2-digit",hour12:true});
const number = new Intl.NumberFormat("ko-KR",{notation:"compact",maximumFractionDigits:1});
function tick() {
  const now = new Date();
  $("#now").dateTime = now.toISOString();
  $("#now").textContent = clock.format(now)+" "+weekday.format(now)+" "+moment.format(now);
}
tick();
setInterval(tick,10000);

function preferences() {
  const light = prefs.theme === "light" || (prefs.theme === "system" && system.matches);
  document.documentElement.dataset.theme = light ? "light" : "dark";
  const size = ["90","100","115","130"].includes(prefs.size) ? Number(prefs.size) : 100;
  document.documentElement.style.fontSize = size+"%";
  document.documentElement.toggleAttribute("data-large",size>=115);
  $(".logo img").src = light ? "./assets/logo-light.png" : "./assets/logo.png";
  $("meta[name=theme-color]").content = light ? "#fff9f5" : "#130d10";
  for (const input of document.querySelectorAll("#settings input")) input.checked = prefs[input.name] === input.value;
}
if (system.addEventListener) system.addEventListener("change",preferences);
else system.addListener(preferences);
preferences();
for (const [id,label] of Object.entries(names)) {
  if(id==="all") continue;
  const button = document.createElement("button");
  button.type = "button";
  button.dataset.brand = id;
  button.setAttribute("aria-label",label);
  const asset = brandLogos[id];
  if (asset) {
    button.title = label;
    button.classList.add("brand-with-logo");
    const logo = document.createElement("img");
    logo.alt = "";
    logo.className = "brand-logo";
    logo.decoding = "async";
    logo.referrerPolicy = "no-referrer";
    logo.hidden = true;
    logo.addEventListener("load", () => { logo.hidden = false; button.classList.add("brand-logo-ready"); });
    logo.addEventListener("error", () => { logo.hidden = true; button.classList.remove("brand-logo-ready"); });
    button.append(logo);
    logo.src = asset;
  }
  const name = document.createElement("span");
  name.className = "brand-label";
  name.textContent = id==="BMW" ? "BMW" : label;
  button.append(name);
  $(["enduro","motogp"].includes(id)?"#racing":"#brands").append(button);
}
$("#region").value = filter.region;
$("#query").value = filter.query;
if (filter.query) setSearch(true);

const domainLabels = {official:"공식",media:"미디어·기타"};
function options(el, choices, state) {
  el.replaceChildren(...choices.map(([value,label]) => new Option(label,value)));
  el.value = choices.some(([value]) => value === filter[state]) ? filter[state] : choices[0][0];
}
function epoch(item) { return Date.parse(item.publishedAt || item.firstSeenAt) || 0; }
function newest(a,b) { return Number(Boolean(b.publishedAt))-Number(Boolean(a.publishedAt)) || epoch(b)-epoch(a); }
function topics(item) {
  const raw = (item.titleOriginal+" "+(item.titleKo||"")).toUpperCase();
  const matches = raw.match(/\b(?:EICMA\s*20\d{2}|MOTOGP|[A-Z]{1,6}(?:[ -]\d{2,4}|\d{2,4})[A-Z0-9-]{0,6})\b/g) || [];
  return [...new Set(matches.map(t=>item.brand+" "+t.replace(/\s+/g,"").replace(/-/g,"")))];
}
function indexCoverage(rows) {
  const indexed = new Map();
  for (const item of rows) {
    if (!item.publishedAt || Date.now()-epoch(item)>30*86400000) continue;
    for (const topic of topics(item)) {
      if (!indexed.has(topic)) indexed.set(topic,new Set());
      indexed.get(topic).add(item.sourceType==="official" ? item.brand+"-official" : item.sourceId);
    }
  }
  return indexed;
}
function notable(item) {
  const age = Math.max(0,(Date.now()-epoch(item))/86400000);
  const editorial = (item.tags || []).reduce((score,tag)=>score+({신차:3,리콜:3,기술:2,레이싱:1.5,행사:1}[tag]||0),0);
  const attention = Math.max(0,...topics(item).map(topic=>(coverage.get(topic)?.size||0)-1));
  return (item.sourceType==="official" ? 3 : 0) + Math.min(4,editorial) +
    Math.min(5,attention*2) + (item.publishedAt ? 15/(1+age/8) : 0);
}
// Keep distinct local launches and saved records. Collapse only the same
// release, including official language editions, in the visible feed.
function storyText(value) {
  return (value || "").normalize("NFKC").toLocaleLowerCase("ko").replace(/[^\p{L}\p{N}]+/gu,"");
}
function storyUrl(value) {
  try {
    const u = new URL(value);
    for (const k of ["lang","language","country","utm_source","utm_medium","utm_campaign"]) u.searchParams.delete(k);
    return u.hostname.replace(/^www\./,"")+u.pathname.replace(/\/$/,"")+u.search;
  } catch { return ""; }
}
function photoKey(value) {
  try { const u = new URL(value); return u.hostname+u.pathname; } catch { return ""; }
}
function distinctTerms(item) {
  const stop = new Set(["ducati","yamaha","honda","motorrad","racing","official","motorcycle","global","world","team","press","media","house","news","2026","2027","2028","2025"]);
  return new Set(((item.titleOriginal||"").toLowerCase().match(/[a-z0-9]{4,}/g)||[]).filter(t=>!stop.has(t)));
}
function sameStory(a,b) {
  if (a.id===b.id) return true;
  if (a.type!=="article" || b.type!=="article" || a.brand!==b.brand || a.region!==b.region) return false;
  if (a.storyKey && a.storyKey===b.storyKey) return true;
  const ua=storyUrl(a.url), ub=storyUrl(b.url);
  if (ua && ua===ub) return true;
  const ta=storyText(a.titleKo||a.titleOriginal), tb=storyText(b.titleKo||b.titleOriginal);
  if (ta.length>=14 && ta===tb && Math.abs(epoch(a)-epoch(b))<=3*86400000) return true;
  if (a.sourceType!=="official" || b.sourceType!=="official" || a.language===b.language ||
      !a.publishedAt || !b.publishedAt || Math.abs(epoch(a)-epoch(b))>2*86400000) return false;
  const ia=photoKey(a.image), ib=photoKey(b.image);
  if (!ia || ia!==ib) return false;
  const at=distinctTerms(a), bt=distinctTerms(b);
  return [...at].filter(t=>bt.has(t)).length>=2;
}
function storyPreference(i) {
  return (i.translationMethod==="reviewed"?8:0)+(i.titleKo?4:0)+(i.summaryKo?2:0)+(i.sourceType==="official"?1:0)+(i.language==="ko"?.5:0);
}
function uniqueStories(list) {
  const result=[];
  for (const item of list) {
    const n=result.findIndex(other=>sameStory(item,other));
    if(n<0) result.push(item);
    else if(storyPreference(item)>storyPreference(result[n])) result[n]=item;
  }
  return result;
}

function filtered() {
  const tokens = filter.query.toLocaleLowerCase("ko").trim().split(/\s+/).filter(Boolean);
  const source = $("#source").value || "all";
  return items.filter(item =>
    (filter.brand === "all" || (filter.brand === "brands" && ["KTM","DUCATI","BMW"].includes(item.brand)) || (filter.brand === "racing" && ["enduro","motogp"].includes(item.sport)) || item.brand === filter.brand || item.sport === filter.brand) &&
    (filter.region === "all" || item.region === filter.region) &&
    (source === "all" || (source === "instagram" ? item.channel === "instagram" : item.sourceType === source)) &&
    (page !== "saved" || bookmarks.has(item.id)) &&
    (!tokens.length || tokens.every(t => [item.titleKo,item.titleOriginal,item.summaryKo,item.brand,names[item.brand],item.source,...(item.tags || [])].join(" ").toLocaleLowerCase("ko").includes(t)))
  );
}
function setFilters() {
  for (const el of document.querySelectorAll("[data-brand]")) el.setAttribute("aria-pressed",el.dataset.brand === filter.brand);
  options($("#source"),[["all","전체 출처"],["official",page === "videos" ? "공식 영상" : page === "articles" ? "공식 홈페이지" : "공식 출처"],["instagram","공식 인스타그램"],["media",domainLabels.media]],"source");
  const scope = filtered().filter(isVideoItem);
  const choices = [["new","최신순"]];
  if (page !== "videos") choices.push(["notable","주목도순"]);
  if (page === "videos") {
    choices.push(["popular","인기순"]);
    if (scope.some(item => Number.isFinite(item.views))) choices.push(["views","조회수순"]);
    if (scope.some(item => Number.isFinite(item.likes))) choices.push(["likes","좋아요순"]);
  }
  options($("#sort"),choices,"sort");
}
function timestamp(item) {
  const raw = item.publishedAt || item.firstSeenAt;
  if (!raw) return "";
  if (/^\d{4}-\d{2}-\d{2}$/.test(raw)) return '<time class="date" datetime="'+raw+'">'+clock.format(new Date(raw+"T00:00:00+09:00"))+'</time>';
  const date = new Date(raw);
  if (!Number.isFinite(date.getTime())) return "";
  const minutes = Math.max(0,Math.floor((Date.now()-date.getTime())/60000));
  const exact = clock.format(date)+" "+moment.format(date)+" KST";
  const relative = minutes < 1 ? "방금 전" : minutes < 60 ? minutes+"분 전" : minutes < 1440 ? Math.floor(minutes/60)+"시간 전" : minutes < 10080 ? Math.floor(minutes/1440)+"일 전" : clock.format(date);
  return '<time class="date" datetime="'+escapeHtml(raw)+'" title="'+exact+'">'+(item.publishedAt ? "" : "최초 확인 · ")+relative+'</time>';
}
function meta(item) {
  const label = names[item.brand] || (item.sport==="enduro" ? ({hewc:"HEWC",erzbergrodeo:"Erzbergrodeo",romaniacs:"Romaniacs"}[item.event]||"HARD ENDURO") : item.sport==="motogp" ? ({moto2:"Moto2",moto3:"Moto3"}[item.event]||"MotoGP") : "");
  const source = item.source || "";
  const key = s=>s.toLowerCase().replace(/[\s._-]/g,"");
  const duplicate=label && key(label)===key(source);
  return '<p class="meta"><strong class="brand-name">'+escapeHtml(label)+'</strong><span class="region-tag '+(item.region==="kr"?"region-kr":"region-overseas")+'">'+(item.region==="kr"?"국내":"국외")+'</span>'+(duplicate?"":'<span>'+escapeHtml(source)+'</span>')+'</p>';
}
function save(item) {
  return '<button class="save" type="button" aria-label="저장" aria-pressed="'+bookmarks.has(item.id)+'" data-save="'+escapeHtml(item.id)+'">'+icon("bookmark")+'</button>';
}
function image(item, priority=false) {
  const src = secureUrl(item.image);
  return src ? '<img src="'+src+'" alt="" '+(priority ? 'fetchpriority="high"' : 'loading="lazy"')+' decoding="async">' : "";
}
function videoSummary(item) {
  const raw = (item.summaryKo || "").trim();
  if (!raw) return "";
  const key = s => (s || "").normalize("NFKC").toLocaleLowerCase("ko").replace(/[^\p{L}\p{N}]+/gu,"");
  const titleKey = key(item.titleKo || item.titleOriginal);
  if (key(raw) === titleKey) return "";
  // Defensive display cleanup for older published snapshots.
  const cleaned = raw.replace(/(?:[-_–—=]\s*){4,}/g," ").split(/(?:소셜\s*(?:채널|미디어)[^\n]{0,40}(?:따라라|따르|팔로우)|follow\s+us\s+on|(?:Instagram|TikTok|Facebook|LinkedIn)\s*[:：])/i)[0].trim();
  return cleaned && key(cleaned) !== titleKey ? '<p class="summary">'+escapeHtml(cleaned)+'</p>' : "";
}
function summary(item) {
  return item.summaryKo ? '<p class="summary">'+escapeHtml(item.summaryKo)+'</p>' : "";
}
function title(item) { return escapeHtml(item.titleKo || item.titleOriginal); }
function dot(item) { return read.has(item.id) ? "" : '<span class="dot" aria-label="읽지 않음"></span>'; }
function link(item) { return 'href="'+secureUrl(item.url)+'" data-open="'+escapeHtml(item.id)+'"'; }
function isReel(item) { return item.channel === "instagram" && item.mediaType === "reel"; }
function isVideoItem(item) { return item.type === "video" || isReel(item); }
function instagramEmbedUrl(item) {
  try {
    const url = new URL(item.url);
    const match = url.pathname.match(/^\/(p|reel)\/([A-Za-z0-9_-]+)\/?$/);
    if (url.protocol !== "https:" || !["instagram.com","www.instagram.com"].includes(url.hostname) || !match) return "";
    return "https://www.instagram.com/"+match[1]+"/"+match[2]+"/embed/";
  } catch { return ""; }
}
// Fast path: show the collected thumbnail image immediately (skeleton shimmer
// while it loads). Reel embeds preload behind the thumbnail when the card
// nears the viewport (small concurrency cap), then the thumbnail overlay is
// removed so a single click lands on the embed's own play button. Items
// without a thumbnail keep the lazy-embed fallback.
function igSkeleton() {
  return '<span class="ig-skeleton" aria-hidden="true"><span class="ig-spinner"></span></span>';
}
function instagramPreview(item, interactive=false) {
  const embed = instagramEmbedUrl(item);
  const thumb = secureUrl(item.image);
  const brand = escapeHtml(item.brand||"");
  if (thumb) {
    const img = '<img class="ig-thumb" src="'+thumb+'" alt="" loading="lazy" decoding="async" referrerpolicy="no-referrer">';
    if (interactive) {
      return '<span class="ig-preview ig-preview-interactive" data-brand="'+brand+'" data-ig-embed-url="'+embed+'">'+igSkeleton()+img+'<button type="button" class="ig-play-btn" aria-label="'+title(item)+' 재생">'+icon("play")+'</button></span>';
    }
    return '<span class="ig-preview" data-brand="'+brand+'" data-ig-embed-url="'+embed+'">'+igSkeleton()+img+(isReel(item) ? '<span class="ig-play" aria-hidden="true">'+icon("play")+'</span>' : "")+'<a class="ig-preview-link" '+link(item)+' aria-label="'+title(item)+' 원본 보기"></a></span>';
  }
  if (!embed) return '<span class="ig-preview ig-preview-fallback" data-brand="'+brand+'">'+igSkeleton()+'</span>';
  return '<span class="ig-preview'+(interactive ? " ig-preview-interactive" : "")+'" data-brand="'+brand+'" data-ig-embed="'+embed+'">'+igSkeleton()+(isReel(item) && !interactive ? '<span class="ig-play" aria-hidden="true">'+icon("play")+'</span>' : "")+(interactive ? "" : '<a class="ig-preview-link" '+link(item)+' aria-label="'+title(item)+' 원본 보기"></a>')+'</span>';
}
function layoutInstagramPreview(node) {
  const width = node.clientWidth;
  if (width) node.style.setProperty("--ig-scale",String(width/326));
}
function markInstagramLoaded(node) {
  node.classList.add("ig-loaded");
  node.classList.remove("ig-loading","ig-preloading");
  node.querySelector(".ig-skeleton")?.remove();
  node.querySelector(".ig-thumb")?.remove();
  node.querySelector(".ig-play-btn")?.remove();
}
// Cap concurrent embed preloads so a screenful of reels does not stall scroll.
let igEmbedActive = 0;
const igEmbedQueue = [];
function pumpInstagramQueue() {
  while (igEmbedActive < 3 && igEmbedQueue.length) {
    const next = igEmbedQueue.shift();
    if (!next.isConnected || next.querySelector("iframe")) continue;
    startInstagramEmbed(next,true);
  }
}
function loadInstagramEmbed(node,preload=false) {
  if (!node || node.querySelector("iframe") || node.dataset.igQueued) return;
  if (preload && igEmbedActive >= 3) {
    node.dataset.igQueued = "1";
    igEmbedQueue.push(node);
    return;
  }
  startInstagramEmbed(node,preload);
}
function startInstagramEmbed(node,preload=false) {
  const src = node.dataset.igEmbed || node.dataset.igEmbedUrl;
  if (!src || node.querySelector("iframe")) return;
  delete node.dataset.igQueued;
  layoutInstagramPreview(node);
  // Preloading behind a visible thumbnail only gets a corner spinner;
  // a user-initiated load (or no thumbnail) gets the full loading motion.
  const behindThumb = preload && node.querySelector(".ig-thumb");
  node.classList.add(behindThumb ? "ig-preloading" : "ig-loading");
  if (!node.querySelector(".ig-skeleton")) node.insertAdjacentHTML("afterbegin",igSkeleton());
  igEmbedActive++;
  let released = false;
  const release = () => { if (!released) { released = true; igEmbedActive--; pumpInstagramQueue(); } };
  const frame = document.createElement("iframe");
  frame.src = src;
  frame.title = "인스타그램 게시물 미리보기";
  frame.loading = "lazy";
  frame.referrerPolicy = "no-referrer-when-downgrade";
  frame.allow = "autoplay; encrypted-media; picture-in-picture; web-share";
  frame.allowFullscreen = true;
  frame.addEventListener("load",() => { markInstagramLoaded(node); release(); },{once:true});
  frame.addEventListener("error",release,{once:true});
  setTimeout(release,20000);
  node.prepend(frame);
}
const instagramObserver = "IntersectionObserver" in window ? new IntersectionObserver(entries => {
  for (const entry of entries) {
    if (!entry.isIntersecting) continue;
    instagramObserver.unobserve(entry.target);
    loadInstagramEmbed(entry.target);
  }
},{rootMargin:"500px 0px"}) : null;
// Reel cards preload their embed a bit before they scroll into view so the
// first click plays instead of merely loading the embed.
const instagramReelObserver = "IntersectionObserver" in window ? new IntersectionObserver(entries => {
  for (const entry of entries) {
    if (!entry.isIntersecting) continue;
    instagramReelObserver.unobserve(entry.target);
    loadInstagramEmbed(entry.target,true);
  }
},{rootMargin:"350px 0px"}) : null;
function observeInstagramEmbeds() {
  document.querySelectorAll(".ig-preview").forEach(node => {
    layoutInstagramPreview(node);
    const img = node.querySelector(".ig-thumb");
    if (img && !img.dataset.igBound) {
      img.dataset.igBound = "1";
      const done = () => { img.classList.add("ig-thumb-loaded"); if (!node.classList.contains("ig-preloading") && !node.classList.contains("ig-loading")) node.querySelector(".ig-skeleton")?.remove(); };
      if (img.complete && img.naturalWidth) done();
      else {
        img.addEventListener("load",done,{once:true});
        img.addEventListener("error",() => {
          // Expired thumbnail URL: fall back to the lazy embed.
          img.remove();
          if (node.dataset.igEmbedUrl) {
            node.dataset.igEmbed = node.dataset.igEmbedUrl;
            if (instagramObserver) instagramObserver.observe(node);
            else loadInstagramEmbed(node);
          }
        },{once:true});
      }
    }
    const playBtn = node.querySelector(".ig-play-btn");
    if (playBtn && !playBtn.dataset.igBound) {
      playBtn.dataset.igBound = "1";
      playBtn.addEventListener("click",() => {
        if (node.querySelector("iframe")) {
          // Embed still preloading: switch to the full loading motion.
          node.classList.remove("ig-preloading");
          node.classList.add("ig-loading");
          if (!node.querySelector(".ig-skeleton")) node.insertAdjacentHTML("afterbegin",igSkeleton());
        } else {
          // Not preloaded yet (queued or observer missed): load now.
          const queuedAt = igEmbedQueue.indexOf(node);
          if (queuedAt >= 0) igEmbedQueue.splice(queuedAt,1);
          delete node.dataset.igQueued;
          startInstagramEmbed(node);
        }
      });
      if (instagramReelObserver) instagramReelObserver.observe(node);
      else loadInstagramEmbed(node,true);
    }
    if (node.dataset.igEmbed) {
      if (instagramObserver) instagramObserver.observe(node);
      else loadInstagramEmbed(node);
    }
  });
}
let instagramResizeQueued = false;
window.addEventListener("resize",() => {
  if (instagramResizeQueued) return;
  instagramResizeQueued = true;
  requestAnimationFrame(() => {
    instagramResizeQueued = false;
    document.querySelectorAll(".ig-preview").forEach(layoutInstagramPreview);
  });
});
function row(item) {
  if (item.channel === "instagram") {
    return '<article class="article-row instagram-row'+(read.has(item.id) ? " read" : "")+'" data-brand="'+escapeHtml(item.brand||"")+'"><div class="article-link ig-link">'+instagramPreview(item)+'<div class="article-copy"><a class="ig-copy-link" '+link(item)+'>'+meta(item)+'<h3>'+dot(item)+title(item)+'</h3>'+summary(item)+timestamp(item)+'</a></div></div>'+save(item)+'</article>';
  }
  return '<article class="article-row'+(read.has(item.id) ? " read" : "")+'"><a class="article-link'+(secureUrl(item.image) ? " with-image" : "")+'" '+link(item)+'>'+image(item)+'<div class="article-copy">'+meta(item)+'<h3>'+dot(item)+title(item)+'</h3>'+summary(item)+timestamp(item)+'</div></a>'+save(item)+'</article>';
}
function featured(item) {
  return '<article class="hero'+(read.has(item.id) ? " read" : "")+'"><a '+link(item)+'>'+image(item,true)+'<span class="scrim"></span><div class="hero-copy">'+meta(item)+'<h2>'+dot(item)+title(item)+'</h2>'+summary(item)+timestamp(item)+'</div></a><span class="flag">주요 소식</span>'+save(item)+'</article>';
}
function duration(value) {
  if (!Number.isFinite(value) || value <= 0) return "";
  const minutes = Math.floor(value/60);
  const text = (minutes>=60 ? Math.floor(minutes/60)+":"+String(minutes%60).padStart(2,"0") : minutes)+":"+String(value%60).padStart(2,"0");
  return '<time datetime="PT'+value+'S">'+text+'</time>';
}
function video(item) {
  const views = Number.isFinite(item.views) ? '<span>'+icon("play")+'<span title="조회수 '+item.views.toLocaleString("ko-KR")+'">조회 '+number.format(item.views)+'</span></span>' : "";
  const likes = Number.isFinite(item.likes) ? '<span>'+icon("like")+'<span title="좋아요 '+item.likes.toLocaleString("ko-KR")+'">'+number.format(item.likes)+'</span></span>' : "";
  if (isReel(item)) {
    return '<article class="video-card instagram-video-card'+(read.has(item.id) ? " read" : "")+'" data-brand="'+escapeHtml(item.brand||"")+'"><div class="video-poster ig-video-poster">'+instagramPreview(item,true)+'</div><div class="video-body"><a '+link(item)+'><h3>'+dot(item)+title(item)+'</h3></a>'+save(item)+meta(item)+videoSummary(item)+timestamp(item)+'</div></article>';
  }
  return '<article class="video-card'+(read.has(item.id) ? " read" : "")+'"><a class="video-poster'+(item.vertical ? " vertical" : "")+'" '+link(item)+' aria-label="'+title(item)+'">'+image(item)+'<span class="play">'+icon("play")+'</span>'+duration(item.duration)+'</a><div class="video-body"><a '+link(item)+'><h3>'+dot(item)+title(item)+'</h3></a>'+save(item)+meta(item)+videoSummary(item)+(views||likes ? '<p class="meta stats">'+views+likes+'</p>' : "")+timestamp(item)+'</div></article>';
}
function section(label,symbol,entries,extra="",more="",preview=entries.length) {
  if (!entries.length) return "";
  const videos = extra.startsWith("film");
  const count=Math.min(entries.length,preview);
  const cards=entries.map((item,i)=>{
    const html=videos?video(item):row(item);
    return i<count?html:html.replace("<article ",'<article hidden data-section-extra="true" ');
  }).join("");
  const remaining=entries.length-count;
  return '<section class="section '+extra+'"><div class="section-head"><h2>'+icon(symbol)+label+'</h2>'+viewControls(videos?"videos":"articles")+(more ? '<a class="more" href="#'+more+'">전체보기 '+icon("arrow")+'</a>' : '')+'</div><div class="'+(videos?"video-grid":"article-section-list")+'">'+cards+'</div>'+(remaining>0?'<button type="button" class="section-more" data-action="section-more" aria-expanded="false" data-remaining="'+remaining+'">더보기 ('+remaining+') <span aria-hidden="true">⌄</span></button>':"")+'</section>';
}
let rankings={};
let rankMode='season';
const selectedRace={};
const selectedRaceSeason={};
let rankingPollBusy=false;
async function pollRankings(){
  if(document.hidden||rankingPollBusy)return;
  rankingPollBusy=true;
  try{
    const response=await fetch("./data/rankings.json",{cache:"no-store"});
    if(!response.ok)return;
    const next=await response.json();
    if(!next||typeof next!=="object"||Array.isArray(next))return;
    const key=filter.brand==="motogp"?"riders":"hewc";
    const before=JSON.stringify([rankings[key],rankings.constructors,rankings.raceResults]);
    for(const k of ["riders","constructors","hewc"]){if(Array.isArray(next[k]?.rows)&&next[k].rows.length)rankings[k]=next[k];}
    if(next.raceResults&&typeof next.raceResults==="object")rankings.raceResults=next.raceResults;
    if(before===JSON.stringify([rankings[key],rankings.constructors,rankings.raceResults]))return;
    const panel=document.querySelector(".race-ranking");
    if(!panel||page!=="home"||!["motogp","enduro"].includes(filter.brand))return;
    const open=panel.querySelector('[data-action="rank-more"]')?.getAttribute("aria-expanded")==="true";
    const makerOpen=panel.querySelector(".rank-expand")?.open;
    panel.outerHTML=raceRankings();
    const live=document.querySelector(".race-live");if(live){const wasOpen=live.querySelector("details")?.open;live.outerHTML=livePanel();const details=document.querySelector(".race-live details");if(details&&wasOpen!==undefined)details.open=wasOpen;}
    const replacement=document.querySelector(".race-ranking");
    if(open)replacement?.querySelector('[data-action="rank-more"]')?.click();
    if(makerOpen&&replacement?.querySelector(".rank-expand"))replacement.querySelector(".rank-expand").open=true;
  }catch{}finally{rankingPollBusy=false;}
}
setInterval(pollRankings,60000);
document.addEventListener("visibilitychange",()=>{if(!document.hidden)pollRankings();});

function rankTable(rows,riders,preview=false,race=false) {
  const line=(r,i)=>'<tr'+(preview&&i>=5?' hidden data-rank-extra="true" style="display:none"':'')+'><td>'+escapeHtml(r.rank)+'</td>'+(riders?'<td>'+escapeHtml(r.rider)+'</td>':"")+'<td>'+escapeHtml(r.bike||"—")+'</td><td>'+escapeHtml(r.points??"—")+'</td>'+(race?'<td>'+escapeHtml([r.time,r.gap].filter(Boolean).join(" · ")||"—")+'</td>':"")+'</tr>';
  return '<div class="rank-scroll"><table class="rank-table"><thead><tr><th>순위</th>'+(riders?"<th>선수</th>":"")+'<th>바이크</th><th>포인트</th>'+(race?'<th>기록 / 격차</th>':"")+'</tr></thead><tbody>'+rows.map(line).join("")+'</tbody></table></div>'+(preview&&rows.length>5?'<button type="button" class="load-more" data-action="rank-more" aria-expanded="false" data-count="'+(rows.length-5)+'" style="margin:10px auto 4px;min-height:36px;font-size:.84rem">더보기 ('+(rows.length-5)+'명) '+icon("arrow")+'</button>':"");
}
function livePanel(){
  const gp=filter.brand==="motogp";
  const data=rankings[gp?"riders":"hewc"];
  const now=new Date();
  // The 2026 championship finales have concluded. This is not a live feed.
  const end=gp?Date.UTC(2026,10,30):Date.UTC(2026,9,26);
  const closed=now.getTime()>=end&&now.getUTCFullYear()===2026;
  const url=gp?"https://www.motogp.com/en/timingpass/about":"https://fim-hardenduro.com/results";
  const status=closed?"현재 진행 중인 시즌 경기가 없습니다.":"실시간 경기 상태 확인 불가";
  return '<section class="section race-live"><details class="live-details"'+(mobileView.matches?"":" open")+'><summary><span class="live-title"><span class="live-indicator" aria-hidden="true"></span>LIVE 경기 순위</span><span class="live-status">'+status+'</span></summary><div class="live-body"><p class="live-caption">무료 실시간 순위 데이터 미연동 · 공식 기록 페이지에서 확인</p><a class="more" href="'+url+'" target="_blank" rel="noopener">공식 '+(gp?"라이브":"경기 결과")+' ↗</a></div></details></section>';
}
function raceRankPanels(){return raceRankings();}
function raceRankings(){
  const gp=filter.brand==="motogp", sport=gp?"motogp":"hewc";
  const official=gp?"https://stats.motogp.com/en/world-standing":"https://fim-hardenduro.com/standings";
  const resultUrl=gp?"https://stats.motogp.com/en/gp-results":"https://fim-hardenduro.com/results";
  const data=rankings[gp?"riders":"hewc"];
  const allRaces=(rankings.raceResults?.[sport]||[]).filter(r=>r.verifiedRace&&r.rows?.length);
  const seasons=[...new Set(allRaces.map(r=>r.season))].sort((a,b)=>b-a);
  const season=seasons.includes(selectedRaceSeason[sport])?selectedRaceSeason[sport]:seasons[0];
  const races=allRaces.filter(r=>r.season===season);
  const selected=races.find(r=>r.id===selectedRace[sport])||races[0];
  const active=rankMode==="race"?selected:data;
  const rows=rankMode==="live"?[]:active?.rows||[];
  const prefix=rankMode==="race"?"공식 경기 결과":"공식 랭킹";
  const tabs='<div class="rank-tabs" role="group" aria-label="순위 종류">'+[["season","시즌 누적"],["race","경기별 결과"],["live","LIVE"]].map(([id,label])=>'<button type="button" data-rank-mode="'+id+'" aria-pressed="'+(rankMode===id)+'">'+label+'</button>').join("")+'</div>';
  let body="";
  if(rankMode==="live"){
    body=livePanel();
  }else{
    if(rankMode==="race"&&races.length){
      body+='<label class="race-select">시즌 선택 <select data-race-season>'+seasons.map(y=>'<option value="'+y+'"'+(y===season?" selected":"")+'>'+y+' 시즌</option>').join("")+'</select></label>';
      body+='<label class="race-select">경기 선택 <select data-race-select>'+races.map(r=>'<option value="'+escapeHtml(r.id)+'"'+(r.id===selected?.id?" selected":"")+'>'+escapeHtml((r.round?"R"+r.round+" · ":"")+r.name)+'</option>').join("")+'</select></label>';
    }
    if(rows.length){
      body+='<p class="rank-note">'+escapeHtml(active.season)+' 시즌 · '+(rankMode==="race"?"공식 경기 결과":active.final?"최종 순위":"공식 집계")+' · '+escapeHtml(new Date(active.updatedAt).toLocaleString("ko-KR",{timeZone:"Asia/Seoul"}))+' 확인</p>'+rankTable(rows,true,true,rankMode==="race");
    }else body+='<p class="rank-note">공식 데이터 수집 확인 필요</p>';
    if(rankMode==="season"&&gp&&rankings.constructors?.rows?.length)body+='<details class="rank-expand"><summary>제조사 랭킹</summary>'+rankTable(rankings.constructors.rows,false)+'</details>';
    if(rankMode==="race")body+='<div class="rank-links"><a href="'+escapeHtml(selected?.source||resultUrl)+'" target="_blank" rel="noopener">공식 경기 결과 ↗</a><span>공개된 경기만 표시 · 미제공 점수는 —</span></div>';
    else body+='<div class="rank-links"><a href="'+official+'">공식 전체 순위 ↗</a><span>공식 집계 자동 갱신 · 실시간 경기 순위 아님</span></div>';
  }
  return '<section class="section race-ranking"><div class="section-head"><h2>'+icon("bolt")+'<span data-rank-heading data-prefix="'+prefix+'" data-total="'+rows.length+'">'+(rankMode==="live"?"공식 라이브":prefix+(rows.length?" TOP "+Math.min(5,rows.length):""))+'</span></h2></div>'+tabs+body+'</section>';
}
document.addEventListener("change",event=>{
  if(!event.target.matches("[data-race-select],[data-race-season]"))return;
  const sport=filter.brand==="motogp"?"motogp":"hewc";
  if(event.target.matches("[data-race-season]")){selectedRaceSeason[sport]=Number(event.target.value);delete selectedRace[sport];}else selectedRace[sport]=event.target.value;
  const panel=document.querySelector(".race-ranking");if(panel)panel.outerHTML=raceRankings();
});
function home(list) {
  const small=mobileView.matches;
  const counts={recentVideo:small?4:6,popularVideo:small?2:4,recentNews:small?3:5,popularNews:small?3:4};
  const taken=new Set();
  function take(candidates,count) {
    const selected=[];
    for(const item of candidates){
      if(selected.length>=count)break;
      if(taken.has(item.id))continue;
      selected.push(item);taken.add(item.id);
    }
    return selected;
  }
  const articles=list.filter(i=>i.type==="article");
  const videos=list.filter(isVideoItem);
  const byNews=[...articles].sort(newest);
  const byVideo=[...videos].sort(newest);
  const byImportance=(a,b)=>notable(b)-notable(a)||newest(a,b);
  const byPopularity=(a,b)=>notable(b)-notable(a)||(b.views||0)-(a.views||0)||newest(a,b);
  function extend(initial,candidates,extra=6){return initial.concat(take(candidates,extra));}
  if(["enduro","motogp","racing"].includes(filter.brand)){
    const sort=$("#sort").value;
    const news=sort==="notable"?[...articles].sort(byImportance):byNews;
    const clips=sort==="notable"||sort==="popular"?[...videos].sort(byPopularity):byVideo;
    return (filter.brand==="racing"?"":raceRankPanels())+'<div class="race-dashboard"><div class="race-news-column">'+section("대회 소식","article",news.slice(0,counts.recentNews+6),"","articles",counts.recentNews)+'</div><div class="race-video-column">'+section("대회 영상","video",clips.slice(0,counts.recentVideo+6),"film race-film","videos",counts.recentVideo)+'</div></div>';
  }
  const official=articles.filter(i=>i.sourceType==="official"&&i.channel!=="instagram").sort(newest);
  const instagram=articles.filter(i=>i.channel==="instagram").sort(newest);
  const instagramPosts=instagram.filter(i=>!isReel(i));
  const instagramReels=instagram.filter(isReel);
  const scored=[...(official.length?official:articles)].sort(byImportance);
  const localCandidates=articles.filter(i=>i.region==="kr"&&i.sourceType==="official"&&i.channel!=="instagram").sort(newest);
  const mediaCandidates=articles.filter(i=>i.sourceType==="media").sort(newest);
  const videoCandidates=[...videos].sort((a,b)=>Number(Boolean(b.sport))-Number(Boolean(a.sport))||newest(a,b));
  const lead=take([...scored.filter(i=>i.image),...scored.filter(i=>!i.image)],1)[0];
  const top=splitHome.matches?take(scored,Math.min(counts.popularNews,Math.max(0,scored.length-3))):[];
  const local=take(localCandidates,3);
  const recent=take(official,counts.recentNews);
  const instagramPostPool=instagramPosts;
  const instagramReelPool=instagramReels;
  const latestVideos=take(videoCandidates,counts.recentVideo);
  const media=take(mediaCandidates,small?3:4);
  const topPool=top.length?extend(top,scored):[],localPool=local.length?extend(local,localCandidates):[],recentPool=recent.length?extend(recent,official):[],videoPool=extend(latestVideos,videoCandidates),mediaPool=media.length?extend(media,mediaCandidates):[];
  return (lead?'<div class="lead">'+featured(lead)+section("지금 주목할 소식","bolt",topPool,"trending","articles",top.length)+'</div>':"")+
    '<div class="middle">'+section("공식 홈페이지 최신 소식","article",recentPool,"","articles",recent.length)+section("최신 영상","video",videoPool,"film","videos",latestVideos.length)+'</div>'+
    (instagramPostPool.length||instagramReelPool.length?'<div class="lower instagram-band">'+section("인스타그램 글","instagram",instagramPostPool,"instagram instagram-posts","articles",Math.min(instagramPostPool.length,4))+section("인스타그램 영상","video",instagramReelPool,"film instagram instagram-reels","videos",Math.min(instagramReelPool.length,small?2:4))+'</div>':"")+
    '<div class="lower">'+section("국내 라이더 소식","globe",localPool,"","articles",local.length)+section("미디어·기타 소식","article",mediaPool,"","articles",media.length)+'</div>';
}

// Infinite scroll: 더보기 buttons fire automatically near the viewport so
// collected items keep flowing until the collection is exhausted.
const infiniteObserver = "IntersectionObserver" in window ? new IntersectionObserver(entries => {
  for (const entry of entries) {
    if (!entry.isIntersecting || !entry.target.isConnected) continue;
    const button = entry.target;
    if (button.dataset.action === "more") { limit += 20; render(); }
    else if (button.dataset.action === "section-more") {
      const section = button.closest(".section");
      if (section?.querySelector("[data-section-extra][hidden]")) button.click();
    }
  }
},{rootMargin:"600px 0px"}) : null;
function observeInfinite() {
  if (!infiniteObserver) return;
  document.querySelectorAll('[data-action="more"],[data-action="section-more"]').forEach(button => infiniteObserver.observe(button));
}
function render() {
  setFilters();
  $("#content").dataset.videoView=viewMode("videos");
  $("#content").dataset.articleView=viewMode("articles");
  if (!loaded) {
    $("#content").innerHTML = '<p class="empty">'+(problem ? "데이터를 불러오지 못했습니다. 새로고침으로 다시 시도하세요." : "공식 소식을 불러오는 중입니다.")+'</p>';
    return;
  }
  const sort = $("#sort").value;
  const filteredList = filtered().filter(i => (page !== "articles" || i.type === "article") && (page !== "videos" || isVideoItem(i)));
  const list = page==="saved" ? filteredList : uniqueStories(filteredList);
  const metric = {notable,popular:notable,views:i=>i.views??-1,likes:i=>i.likes??-1}[sort];
  list.sort(metric ? (a,b)=>metric(b)-metric(a)||newest(a,b) : newest);
  const shown = list.slice(0,limit);
  const empty = page === "saved" && !bookmarks.size ? "저장한 소식이 없습니다." : "조건에 맞는 소식이 없습니다.";
  if (!shown.length && page==="home" && ["enduro","motogp"].includes(filter.brand)) $("#content").innerHTML=raceRankPanels()+'<p class="empty">수집된 콘텐츠가 없습니다.</p>';
  else if (!shown.length) $("#content").innerHTML = '<p class="empty">'+empty+'</p>';
  else if (page === "home") $("#content").innerHTML = home(list);
  else {
    const type = page==="videos" ? "video-grid video-gallery" : page==="articles" ? "feed-list" : "feed-list mixed";
    $("#content").innerHTML = '<div class="feed-toolbar"><h1 class="feed-title">'+pages[page]+'</h1>'+ (["videos","articles"].includes(page)?viewControls(page):"")+'</div><div class="'+type+'">'+shown.map(i=>i.type==="video"||(page==="videos"&&isReel(i))?video(i):row(i)).join("")+'</div>'+
      (shown.length<list.length ? '<button type="button" class="load-more" data-action="more">더보기</button>' : "");
  }
  observeInstagramEmbeds();
  observeInfinite();
  $("#status").textContent = list.length+"건의 소식";
}
function route() {
  const value = location.hash.slice(1);
  const next = Object.hasOwn(pages,value) ? value : "home";
  if (next===page) return;
  page=next;
  limit=20;
  document.querySelectorAll("[data-page]").forEach(node => {
    if (node.dataset.page===page) node.setAttribute("aria-current","page");
    else node.removeAttribute("aria-current");
  });
  render();
  window.scrollTo(0,0);
}
function setSearch(open) {
  $("#search-panel").hidden=!open;
  $("[data-action=search]").setAttribute("aria-expanded",open);
}
document.addEventListener("error",event=>{
  if (!(event.target instanceof HTMLImageElement) || event.target.closest(".logo")) return;
  event.target.closest(".brand-with-logo")?.classList.remove("brand-with-logo");
  event.target.closest(".article-link")?.classList.remove("with-image");
  event.target.hidden=true;
},true);
function apply() {
  limit=20;
  writeLocal("filters",filter);
  render();
}
async function refresh(manual=false) {
  if (loading) return;
  loading=true;
  $("[data-action=refresh]").disabled=true;
  try {
    const response = await fetch("./data/feed.json",{cache:"no-store"});
    if (!response.ok) throw new Error("feed");
    const data = await response.json();
    try {const responseRank=await fetch("./data/rankings.json",{cache:"no-store"});if(responseRank.ok)rankings=await responseRank.json();}catch{}
    let instagramData=null;
    try {const responseIg=await fetch("./data/instagram.json",{cache:"no-store"});if(responseIg.ok)instagramData=await responseIg.json();}catch{}
    const expiry = Date.now()-29*86400000;
    const feedItems=data.items.filter(i=>i.id&&secureUrl(i.url)&&["article","video"].includes(i.type)
      && (["KTM","DUCATI","BMW"].includes(i.brand)||["enduro","motogp"].includes(i.sport))
      && !(i.apiDerived && Date.parse(i.apiCheckedAt)<expiry));
    const instagramItems=(instagramData?.items||[]).filter(i=>i.id&&secureUrl(i.url)&&i.channel==="instagram"&&["KTM","DUCATI","BMW"].includes(i.brand));
    const seen=new Set(feedItems.map(i=>i.id));
    items=feedItems.concat(instagramItems.filter(i=>!seen.has(i.id)));
    coverage=indexCoverage(items);
    byId=new Map(items.map(i=>[String(i.id),i]));
    $("#health").innerHTML=[...(data.sources||[]),...(instagramData?.sources||[])].map(s=>'<li>'+escapeHtml(s.name)+" · "+escapeHtml(({ok:"수집 확인",empty:"게시물 확인 필요",error:"수집 실패",pending:"검증 대기",key_required:"YouTube API 키 필요"})[s.status] || "확인 대기")+(Number.isInteger(s.count) ? " ("+s.count+"건)" : "")+'</li>').join("");
    const stamp=$("#updated");
    const update = new Date(data.updatedAt || NaN);
    if (Number.isFinite(update.valueOf())) {
      stamp.dateTime=update.toISOString();
      stamp.textContent=moment.format(update)+" 갱신";
      stamp.title=clock.format(update)+" "+moment.format(update)+" KST";
    } else stamp.textContent="갱신 기록 없음";
    loaded=true;
    problem=false;
    render();
    if (manual) $("#status").textContent="공개 데이터를 다시 불러왔습니다.";
  } catch {
    problem=true;
    if (!loaded) render();
    $("#status").textContent="공개 데이터를 불러오지 못했습니다.";
  } finally {
    loading=false;
    $("[data-action=refresh]").disabled=false;
  }
}
document.addEventListener("click",event => {
  if (event.target.closest(".skip")) {
    event.preventDefault();
    $("#feed").focus();
    return;
  }
  const homeLink=event.target.closest('[data-page="home"],.logo');
  if(homeLink){filter.brand="all";apply();}
  const button=event.target.closest("button");
  const anchor=event.target.closest("a[data-open]");
  if (anchor && byId.has(anchor.dataset.open)) {
    const id=anchor.dataset.open;
    read.add(id);
    writeLocal("read",[...read]);
    document.querySelectorAll("[data-open]").forEach(node=>{
      if(node.dataset.open!==id) return;
      node.closest("article")?.classList.add("read");
      node.querySelector(".dot")?.remove();
    });
  }
  if (!button) return;
  if(button.dataset.rankMode){rankMode=button.dataset.rankMode;const panel=document.querySelector(".race-ranking");if(panel)panel.outerHTML=raceRankings();return;}
  if(button.dataset.action==="section-more"){
    const section=button.closest(".section");
    const hiddenCards=[...section.querySelectorAll("[data-section-extra][hidden]")];
    if(!hiddenCards.length){
      // Everything is shown: collapse back to the preview.
      section.querySelectorAll("[data-section-extra]").forEach(card=>{card.hidden=true;});
      button.setAttribute("aria-expanded","false");
      button.innerHTML="더보기 ("+escapeHtml(button.dataset.remaining)+') <span aria-hidden="true">⌄</span>';
      if(button.getBoundingClientRect().top<0)section.scrollIntoView({block:"start"});
      return;
    }
    hiddenCards.slice(0,12).forEach(card=>{card.hidden=false;});
    observeInstagramEmbeds();
    const left=hiddenCards.length-Math.min(12,hiddenCards.length);
    button.setAttribute("aria-expanded","true");
    button.innerHTML=left>0?"더보기 ("+left+') <span aria-hidden="true">⌄</span>':'접기 <span aria-hidden="true">⌃</span>';
    return;
  }
  if(button.dataset.action==="rank-more"){
    const expanded=button.getAttribute("aria-expanded")==="true";
    button.closest(".race-ranking").querySelectorAll("[data-rank-extra]").forEach(row=>{row.hidden=expanded;row.style.display=expanded?"none":"";});
    button.setAttribute("aria-expanded",String(!expanded));
    const heading=button.closest(".race-ranking").querySelector("[data-rank-heading]");
    if(heading){const total=Number(heading.dataset.total);heading.textContent=(heading.dataset.prefix||"공식 랭킹")+" TOP "+(expanded?Math.min(5,total):total);}
    button.innerHTML=expanded?"더보기 ("+escapeHtml(button.dataset.count)+"명) "+icon("arrow"):"접기";
    return;
  }
  if(button.dataset.view){viewPrefs[(mobileView.matches?"mobile":"desktop")+"-"+button.dataset.kind]=button.dataset.view;writeLocal("layouts",viewPrefs);render();return;}
  if (button.dataset.save && byId.has(button.dataset.save)) {
    const id=button.dataset.save;
    if (bookmarks.has(id)) bookmarks.delete(id); else bookmarks.add(id);
    writeLocal("bookmarks",[...bookmarks]);
    if (page==="saved"&&!bookmarks.has(id)) render();
    else document.querySelectorAll("[data-save]").forEach(node=>{if(node.dataset.save===id) node.setAttribute("aria-pressed",bookmarks.has(id));});
    $("#status").textContent=bookmarks.has(id)?"저장했습니다.":"저장을 해제했습니다.";
  }
  if (button.dataset.brand) { filter.brand=button.dataset.brand; apply(); }
  switch(button.dataset.action) {
    case "search": setSearch($("#search-panel").hidden); if(!$("#search-panel").hidden) $("#query").focus(); break;
    case "search-close": setSearch(false); $("[data-action=search]").focus(); break;
    case "settings": $("#settings").showModal(); break;
    case "refresh": refresh(true); break;
    case "more": limit+=20; render(); break;
  }
});
for (const id of ["region","source","sort"]) $("#"+id).addEventListener("change",event=>{filter[id]=event.target.value;apply();});
$("#query").addEventListener("input",event=>{filter.query=event.target.value;apply();});
$("#settings").addEventListener("change",event=>{
  if(!["theme","size"].includes(event.target.name)) return;
  prefs[event.target.name]=event.target.value;
  writeLocal("preferences",prefs);
  preferences();
});
window.addEventListener("hashchange",route);
mobileView.addEventListener("change",render);
if (splitHome.addEventListener) splitHome.addEventListener("change",()=>{ if(page==="home") render(); });
else splitHome.addListener(()=>{ if(page==="home") render(); });
route();
refresh();
