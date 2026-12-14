"use strict";
const $ = s => document.querySelector(s);
const $$ = s => Array.from(document.querySelectorAll(s));
const esc = text => String(text ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const views = {agent:"排障助手", ask:"设备问答", replay:"指令回放", evaluate:"检索评测", library:"资料库"};
const modes = {bm25:"BM25", bge:"BGE 向量", hybrid:"混合检索"};
const choices = [
 ["双超限报警","从正常状态切到 SET 27 60，为什么蜂鸣器只响三声？"],
 ["指示灯颜色","原本正常，发 SET 27 55 后六盏灯什么颜色，响几声？"],
 ["亮度计算","光照 ADC 有效，读到 512。彩灯亮度百分比是多少？"],
 ["需要追问","我想退出手动模式，用哪个命令？"],
 ["资料不足","报警记录能从哪个云端网址下载？"]
];
const offline=window.TRACE_DEMO;
let info, doc="device", current, tableData, flash, report, ticket=0;
let mode, lines, split="all", lastView="";
function toast(message){
  clearTimeout(flash); $("#toast").hidden=false; $("#toast").textContent=message;
  flash=setTimeout(()=>$("#toast").hidden=true,3800);
}
function dialog(html){
  $("#modal").innerHTML=html; $("#detail").showModal();
}
function save(name,data){
  const link=document.createElement("a");
  link.href=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:"application/json"}));
  link.download=name+".json"; link.click(); setTimeout(()=>URL.revokeObjectURL(link.href),800);
}
async function api(path,body,method) {
  if(offline){
    if(path==="info") return offline.info;
    if(path==="notes/device") return offline.notes;
    if(path==="ask"){
      if(body.example) {
        const example=offline.answers.find(a=>a.question===body.question);
        if(example) return {...example, engine:example.engine+" · 本地运行记录"};
      }
      return previewSearch(body.question,offline);
    }
    if(path==="replay") return offline.replay;
    if(path.startsWith("evaluate")) return offline.reports[split];
    throw Error("请在本地服务中使用此功能");
  }
  const config={method:method || (body ? "POST":"GET")};
  if(body instanceof FormData) config.body=body;
  else if(body){config.headers={"Content-Type":"application/json"};config.body=JSON.stringify(body);}
  const res=await fetch("/api/"+path,config);
  const data=await res.json();
  if(!res.ok)throw Error(typeof data.detail==="string"?data.detail:"输入格式有误，请检查后重试");
  return data;
}
const action=(kind,label)=>`<span class="tag ${kind==="answer"?"":kind==="clarify"?"warn":"no"}">${esc(label)}</span>`;
function selectDoc(){
  return `<select aria-label="选择资料" id="docs">${info.documents.map(d=>`<option value="${d.id}" ${d.id===doc?"selected":""}>${esc(d.name)} · ${d.n} 段</option>`).join("")}</select>`;
}
function section(name,desc,right=""){
  return `<div class="section"><div><h1>${views[name]}</h1><p>${desc}</p></div><div class="actions">${right}</div></div>`;
}
function board(row){
  const [t,h]=row?.reading||["--","--"];
  const paints={red:"#ff765a",yellow:"#ffcd72",green:"#76f5b1",off:"#92aaa9"};
  const colors=row?.colors||["off","off"];
  const dots=Array.from({length:6},(_,i)=>{
    const col=paints[colors[i>2?1:0]];
    return `<g transform="translate(${70+i*42+(i>2?10:0)} 41)"><circle r="12" fill="#132e31" stroke="#5b8580"/><circle r="9" fill="${col}" opacity=".55" filter="url(#glow)"/><circle r="6.6" fill="${col}"/><ellipse rx="3.5" ry="2.2" cy="-2.5" fill="#fff" opacity=".66"/></g>`;
  }).join("");
  const pins=Array.from({length:16},(_,i)=>`<rect x="${83+i*13}" y="201" rx="1.5" width="7" height="14" fill="url(#pins)"/>`).join("");
  const screws=[[31,30],[329,30],[31,181],[329,181]].map(([x,y])=>`<circle cx="${x}" cy="${y}" r="7" fill="#163d3d" stroke="#89aaa2" stroke-width="2"/><path d="M${x-3} ${y+3}l6 -6" stroke="#aec8bd" stroke-width="2"/>`).join("");
  const vents=Array.from({length:5},(_,i)=>`<rect x="${265+i*8}" y="81" width="4" height="30" rx="2" fill="#244f56"/>`).join("");
  return `<svg class="device" viewBox="0 0 360 228" role="img" aria-label="设备模拟面板，温度 ${t}，湿度 ${h}，${esc(row?.state||"未输入读数")}">
    <defs>
      <linearGradient id="pcb" x2="1" y2="1"><stop stop-color="#347267"/><stop offset="1" stop-color="#1c504e"/></linearGradient>
      <linearGradient id="pins"><stop stop-color="#b98e50"/><stop offset=".45" stop-color="#efdc96"/><stop offset="1" stop-color="#b79252"/></linearGradient>
      <filter id="glow" x="-100%" y="-100%" width="300%" height="300%"><feGaussianBlur stdDeviation="5"/></filter>
    </defs>
    ${pins}<rect x="13" y="17" width="334" height="189" rx="18" fill="#0a2229" stroke="#407972"/>
    <rect x="13" y="11" width="334" height="188" rx="18" fill="url(#pcb)" stroke="#73a79b" stroke-width="1.6"/>
    <path d="M29 43v21l10 10v70l-9 9v14M329 43v19l-9 9v75l10 10v10M46 181h151l9-9h37l9 9h61M51 26h256M82 55h178" fill="none" stroke="#86b7a7" opacity=".42"/>
    ${dots}${screws}<rect x="51" y="66" width="191" height="99" rx="9" fill="#12343b" stroke="#77938d"/>
    <rect x="57" y="72" width="179" height="87" rx="6" fill="#0a242c" stroke="#031e24" stroke-width="2"/>
    <path d="M146 85v59" stroke="#335058"/>
    <g font-family="Consolas,monospace" fill="#8cbab8" font-size="11" letter-spacing="1"><text x="70" y="96">TEMP</text><text x="160" y="96">HUMI</text></g>
    <g font-family="Consolas,monospace" fill="#c7fff2" font-size="${Math.max(String(t).length,String(h).length)>3?18:30}" font-weight="bold"><text x="69" y="134">${t}</text><text x="158" y="134">${h}</text></g>
    <g fill="#a2ded3" font-size="11"><text x="123" y="112">°C</text><text x="214" y="112">%</text></g>
    <rect x="256" y="71" width="53" height="49" rx="5" fill="#6ca9ad" stroke="#96caca"/>${vents}
    <circle cx="283" cy="150" r="21" fill="#19383c" stroke="#849f95" stroke-width="2"/><circle cx="283" cy="150" r="14" fill="#10282c"/><circle cx="283" cy="150" r="6" fill="#4a6a64"/>
    <text x="144" y="193" fill="#b3d8ca" letter-spacing="2.3" font-family="monospace" font-size="9">TB-06</text>
  </svg>`;
}
function preview(row,isLog=false){
  const summary=row?[[isLog?"本步鸣响":"初次进入",row.beeps+" 声"],["灯色 · 前 / 后",row.colors.map(x=>({red:"红",green:"绿",yellow:"黄"}[x])).join(" / ")],[isLog?"灯光亮度":"温湿度源",isLog?row.brightness+"%":row.th]]:[];
  return `<article class="dark"><div class="row"><h2>设备模拟</h2><span class="eyebrow">SIMULATOR</span></div>
  ${board(row)}${row?`<div class="stat">${summary.map(([k,v])=>`<div><small>${k}</small><b>${v}</b></div>`).join("")}</div>`:'<p class="muted">提供 SET 指令或温湿度读数后，可查看模拟状态。</p>'}</article>`;
}
function rules(){
  return `<article class="card"><div class="row"><h2>手册速查</h2><button class="textbtn" data-go="library">查看原文 ↗</button></div>
  <div class="spec"><span>温度报警</span><b>≥ 27 ℃</b><span>湿度报警</span><b>≥ 60% RH</b><span>实测数据失效</span><b>超过 6.5 秒</b><span>日志容量</span><b>16 条事件</b></div>
  <p class="help divider">模拟基于手册中的设备规则，未连接真实硬件。</p></article>`;
}
function renderAnswer(data){
  current=data;
  const refs=data.evidence.map((p,i)=>`<button class="ref" data-ref="${i}">
  <div class="row"><span><span class="code">${esc(p.id)}</span>${esc(p.title)}</span><small>§ ${esc(p.section)}　↗</small></div>
  <p>${esc(p.text.slice(0,68))}${p.text.length>68?"…":""}</p></button>`).join("");
  $("#response").innerHTML=`<div class="row"><div class="actions"><h2>回答</h2>${action(data.action,data.label)}<small>${data.engine}</small></div><button class="textbtn" id="export">导出 JSON ↓</button></div>
  <p class="answer">${esc(data.text)}</p>${data.warning?`<p class="help">${esc(data.warning)}</p>`:""}
  ${refs?`<div class="row divider"><h3>依据片段 · ${data.evidence.length}</h3><small>${modes[data.method]}　/　点击查看全文</small></div>${refs}`:""}
  <details class="divider"><summary class="muted">检索过程</summary><p class="help">原始前三项　${data.ranking.join(" · ")||"无命中"}<br>回答引用　${data.evidence.map(p=>p.id).join(" · ")||"无"}<br>规则计算所需的章节会优先加入引用。普通检索默认直接显示原文。</p></details>`;
  if(doc==="device")$("#aside").innerHTML=preview(data.snapshot)+rules();
  $("#export").onclick=()=>save("tracebench-answer",data);
  $$("[data-ref]").forEach(el=>el.onclick=()=>{
    const p=data.evidence[+el.dataset.ref];
    dialog(`<h2>${esc(p.title)}</h2><small>${esc(p.id)} · ${esc(p.section)}</small><p>${esc(p.text)}</p>`);
  });
}
function askPage(){
  const device=doc==="device";
  const prompt=device?choices[0][1]:"";
  $("#root").innerHTML=section("ask",offline?"改动读数或搜索手册可实时计算。下方示例展示本地运行记录。":"用中文提问，核对引用原文与设备状态。",selectDoc())+
  `<div class="grid"><div class="stack"><form class="card" id="askform"><div class="askbox">
  <textarea id="question" rows="2" required maxlength="320" placeholder="输入与所选资料相关的问题" aria-label="问题">${esc(prompt)}</textarea>
  <div class="askline"><div class="actions"><select id="mode" aria-label="检索策略" ${offline?"disabled":""}>${Object.entries(modes).filter(([k])=>info.bge||k==="bm25").map(([k,v])=>`<option value="${k}" ${k===mode?"selected":""}>${v}</option>`).join("")}</select>
  ${info.generator&&!offline?'<label class="muted"><input type="checkbox" id="gen"> 本地生成</label>':'<small class="muted">'+(offline?'自定义问题使用 BM25':'Ctrl + Enter 提问')+'</small>'}</div>
  <button class="btn primary" id="send">提问　↗</button></div></div>
  ${device?`<div class="subrow"><small>试一试</small>${choices.map(([name],i)=>`<button type="button" class="chip" data-q="${i}">${name}</button>`).join("")}</div>`:""}
  </form><article class="card" id="response"><p class="muted">输入问题后，将在此显示回答和出处。</p></article></div>
  <aside class="stack" id="aside">${device?rules():'<article class="card"><h2>独立文档检索</h2><p class="help">当前仅检索所选文档。自定义文档不使用设备指令和阈值规则。文件及索引保留在本机。</p></article>'}</aside></div>`;
  bindDoc();
  $("#mode").onchange=()=>{mode=$("#mode").value;if($("#question").value.trim())run()};
  async function run(example=false){
    const q=$("#question").value.trim();
    if(!q)return toast("请输入问题");
    const id=++ticket;
    $("#send").disabled=true;
    $("#response").innerHTML='<p class="loading">正在查找依据…</p>';
    try{
      if(offline)$("#mode").value=example?"hybrid":"bm25";
      const data=await api("ask",{question:q,doc,mode,generate:!!$("#gen")?.checked,...(offline?{example}:{})});
      if(id===ticket)renderAnswer(data);
    }catch(e){if(id===ticket)$("#response").textContent=e.message}
    finally{if(id===ticket)$("#send").disabled=false}
  }
  $("#askform").onsubmit=e=>{e.preventDefault();run()};
  $("#question").onkeydown=e=>{if((e.ctrlKey||e.metaKey)&&e.key==="Enter")run()};
  $$("[data-q]").forEach(el=>el.onclick=()=>{$("#question").value=choices[el.dataset.q][1];run(true)});
  if(offline)$("#question").oninput=()=>{$("#mode").value="bm25"};
  if(prompt)run(true);
}
function bindDoc(){
  $("#docs").onchange=()=>{doc=$("#docs").value;render()};
}
