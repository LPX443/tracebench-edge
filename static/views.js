function replayPage(){
  $("#root").innerHTML=section("replay",offline?"点击记录查看各步状态。自定义输入需启动本地服务。":"逐行模拟串口输入，定位首次异常与状态切换。",'<button class="btn" id="saveLog">导出回放 ↓</button>')+
  `<div class="grid"><div class="stack"><article class="card"><div class="row"><h2>执行记录</h2><small id="totals"></small></div><div id="history" class="table"></div></article>
  <article class="card"><h2>报警事件</h2><div class="table" id="events"></div><p class="help">按 WAIT 推进模拟时钟，事件时间按本步观测点记录。仅保留最近 16 条。</p></article></div>
  <aside class="stack"><div id="live"></div>
  <article class="card"><div class="row"><h2>回放输入</h2>${offline?"":'<button class="textbtn" id="reset">恢复样例</button>'}</div>
  <textarea id="log" aria-label="串口输入" rows="12" ${offline?"readonly":""}>${esc(lines)}</textarea>
  ${offline?"":'<button class="btn primary" id="runLog">运行回放　↗</button>'}
  <p class="help">真实指令包括 SET、LIGHT、AUTO、LOG。SAMPLE、ADC、WAIT 是模拟器的测试输入。最多 200 行。</p></article></aside></div>`;
  function choose(i){
    const r=tableData.steps[i];
    $$("[data-i]").forEach(el=>el.classList.toggle("active",+el.dataset.i===i));
    $("#live").innerHTML=preview(r,true)+`<div class="note"><b>#${i+1}　${esc(r.command)}</b><br>${esc(r.info)} · 屏幕 ${r.display} · ${r.event_count} 条事件</div>`;
  }
  async function run(){
    const id=++ticket;
    try{
      lines=$("#log").value;
      const data=await api("replay",{text:lines});
      if(id!==ticket)return;
      tableData=data;
      const invalid=data.steps.filter(r=>!r.valid).length;
      $("#totals").textContent=data.steps.length+" 步 · "+invalid+" 条输入无效";
      $("#history").innerHTML=`<table><thead><tr><th>步骤</th><th>输入</th><th>设备状态</th><th>响声</th><th>亮度</th></tr></thead>
      <tbody>${data.steps.map((r,i)=>`<tr data-i="${i}"><td>${i+1}</td><td><button class="textbtn mono">${esc(r.command)}</button></td>
      <td>${r.valid?esc(r.state):action("insufficient","无效 · 保留原值")}</td><td>${r.beeps}</td><td>${r.brightness}%</td></tr>`).join("")}</tbody></table>`;
      $("#events").innerHTML=data.events.length?`<table><thead><tr><th>时刻</th><th>事件</th><th>状态</th><th>时长</th></tr></thead>
      <tbody>${data.events.map(r=>`<tr><td>${r.at}s</td><td>${r.kind}</td><td>${r.state}</td><td>${r.duration==null?"—":r.duration+"s"}</td></tr>`).join("")}</tbody></table>`:'<p class="help">本次回放没有报警事件。</p>';
      $$("[data-i]").forEach(el=>el.onclick=()=>choose(+el.dataset.i));
      choose(Math.max(0,data.steps.findIndex(r=>!r.valid)));
    }catch(e){if(id===ticket)toast(e.message)}
  }
  if(!offline){
    $("#runLog").onclick=run;
    $("#reset").onclick=()=>{$("#log").value=info.serial;run()};
  }
  $("#saveLog").onclick=()=>{if(tableData)save("tracebench-log",tableData)};
  run();
}
function evaluatePage(){
  const sets={all:"全部",dev:"开发组",test:"回归组"};
  const names={answer:"回答",clarify:"追问",insufficient:"资料不足"};
  $("#root").innerHTML=section("evaluate","检查前 3 条结果是否包含全部必需证据，单独统计回答、追问与拒答。",`
  <div class="tabs">${Object.entries(sets).map(([k,v])=>`<button class="tab ${split===k?"on":""}" data-split="${k}">${v}</button>`).join("")}</div>
  ${offline?"":'<button class="btn" id="again">重新评测</button>'}<button class="btn primary" id="saveReport">导出报告 ↓</button>`)+
  '<div id="metrics" class="loading">正在计算各方法的证据覆盖…</div>';
  $$("[data-split]").forEach(b=>b.onclick=()=>{split=b.dataset.split;evaluatePage()});
  if(!offline)$("#again").onclick=evaluatePage;
  $("#saveReport").disabled=true;
  const id=++ticket;
  api("evaluate?split="+split).then(data=>{
    if(id!==ticket)return;
    report=data;
    $("#saveReport").disabled=false;
    $("#saveReport").onclick=()=>save("tracebench-"+split,data);
    const main=data.model?"hybrid":"bm25";
    const misses=data.rows.filter(r=>r.checks[main]&&!r.checks[main].complete);
    $("#metrics").className="";
    $("#metrics").innerHTML=`<div class="bigrow"><article class="card"><div class="row"><h2>完整证据覆盖 @3</h2><small>仅可回答题 · ${data.metrics[0].total} 道</small></div>
      <div>${data.metrics.map(r=>`<div class="metric"><span>${r.title}</span><div class="track"><div style="width:${100*r.hits/r.total}%"></div></div><b class="mono">${r.hits}/${r.total}</b></div>`).join("")}</div></article>
      <article class="card"><div class="row"><h2>回答动作匹配</h2><span class="tag">${sets[split]} · ${data.total} 题</span></div>
      <div class="kpi">${data.routes} / ${data.total}</div>
      <p class="help">题目来自人工设计的回归集，开发时已查看。结果衡量证据和动作，不能代表生成答案正确率或真实用户表现。</p>
      <div class="note">${modes[main]}漏检 ${misses.length} 道${misses.length?"　"+misses.map(r=>r.id).join(" · "):""}</div></article></div>
      <article class="card"><div class="row"><h2>逐题核对</h2><div class="actions"><small>点击题号查看引用与参考答案</small>
      <select id="filter" aria-label="题目筛选"><option value="all">全部题目</option><option value="miss">仅看漏检</option><option value="other">仅看追问和拒答</option></select></div></div><div id="rows" class="table"></div></article>`;
    function rows(){
      const filtered=data.rows.filter(r=>$("#filter").value==="all"||($("#filter").value==="miss"?misses.includes(r):!r.checks[main]));
      $("#rows").innerHTML=filtered.length?`<table><thead><tr><th>编号</th><th>问题</th><th>${modes[main]}</th><th>加入规则</th><th>动作</th></tr></thead>
      <tbody>${filtered.map(r=>`<tr data-i="${data.rows.indexOf(r)}"><td><button class="textbtn">${r.id} ↗</button></td><td>${esc(r.question)}</td>
      ${[main,"pipeline"].map(k=>`<td class="mono ${r.checks[k]?.missing.length?"failure":""}">${r.checks[k]?(r.checks[k].complete?"齐全":"缺 "+r.checks[k].missing.join("/")):"—"}</td>`).join("")}
      <td>${action(r.action,names[r.action])}</td></tr>`).join("")}</tbody></table>`:'<p class="help">当前筛选没有匹配项。</p>';
      $$("[data-i]").forEach(el=>el.onclick=()=>{
        const r=data.rows[+el.dataset.i];
        dialog(`<h2>${r.id} · ${esc(r.question)}</h2><p>预期动作　${names[r.expected_action]}　　实际动作　${names[r.action]}</p>
        ${r.checks[main]?`<p>必需证据　${r.required_sections.join(" / ")}</p><table>${data.metrics.map(m=>`<tr><td>${m.title}</td><td>${r.checks[m.key].top.join(" · ")}</td><td>${r.checks[m.key].complete?"齐全":"缺 "+r.checks[m.key].missing.join("/")}</td></tr>`).join("")}</table>`:""}
        <p><b>参考答案</b><br>${esc(r.expected)}</p><p><b>系统输出</b><br>${esc(r.text)}</p>`);
      });
    }
    $("#filter").onchange=rows;rows();
  }).catch(e=>{if(id===ticket)$("#metrics").textContent=e.message});
}
async function libraryPage(){
  const id=++ticket;
  $("#root").innerHTML=section("library",offline?"设备手册节选 · 自定义文档导入需在本地运行。":"资料按文档隔离，选择一份资料后返回问答页。",selectDoc()+`
    <button class="btn primary" data-go="ask">用此资料提问 ↗</button>`)+
    (offline?"":`<div class="card row" style="margin-bottom:20px"><div><h3>导入本机文档</h3><small>UTF-8 文本、Markdown 或文本型 PDF · 3 MB 以内 · 只在本机保存抽取的文本</small></div>
    <div class="actions"><input id="file" type="file" accept=".pdf,.md,.txt" hidden><button class="btn" id="import">＋ 选择文件</button>
    ${doc!=="device"?'<button class="textbtn" id="remove">移除此文档</button>':""}</div></div>`)+
    '<div class="stack" id="notes"></div>';
  bindDoc();
  if(!offline){
    $("#import").onclick=()=>$("#file").click();
    $("#file").onchange=async e=>{
      const file=e.target.files[0];if(!file)return;
      if(file.size>3145728)return toast("文件超过 3 MB");
      try{
        const fd=new FormData();fd.append("file",file);
        $("#import").disabled=true;
        const uploaded=await api("upload",fd);info=await api("info");
        if(id===ticket){doc=uploaded.id;render();toast("文档已导入本机")}
      }catch(e){toast(e.message);if($("#import"))$("#import").disabled=false}
    };
    if($("#remove"))$("#remove").onclick=async()=>{
      if(!confirm("确认移除本机数据库中该文档的文字？原文件会保留。"))return;
      try{await api("notes/"+doc,null,"DELETE");info=await api("info");doc="device";render()}catch(e){toast(e.message)}
    };
  }
  const notes=await api("notes/"+doc);
  if(id===ticket)$("#notes").innerHTML=notes.map(p=>`<article class="card"><div class="row"><h3><span class="code">${p.id}</span>${esc(p.title)}</h3><small>§ ${esc(p.section)}</small></div><p>${esc(p.text)}</p></article>`).join("");
}
function render(){
  ++ticket;
  const hash=location.hash.slice(1);
  const view=Object.hasOwn(views,hash)?hash:"agent";
  document.title="TraceBench · "+views[view];
  $("#nav").innerHTML=Object.entries(views).map(([k,v])=>`<a href="#${k}" class="${k===view?"on":""}" ${k===view?'aria-current="page"':""}>${v}</a>`).join("");
  if(view!==lastView)window.scrollTo(0,0);
  lastView=view;
  const show={agent:agentPage,ask:askPage,replay:replayPage,evaluate:evaluatePage,library:libraryPage}[view];
  Promise.resolve(show()).catch(e=>toast(e.message));
}
async function init(){
  try{
    info=await api("info");
    mode=info.bge?"hybrid":"bm25";lines=info.serial;
    $("#status").textContent=offline?"浏览器演示":info.bge?"BGE · 本地运行":"BM25 · 本地运行";
    if(offline)$("#status").insertAdjacentHTML("beforeend",'　<a class="textbtn" target="_blank" rel="noopener noreferrer" href="https://github.com/LPX443/tracebench-edge">源码 ↗</a>');
    window.addEventListener("hashchange",render);
    document.addEventListener("click",e=>{const button=e.target.closest("[data-go]");if(button)location.hash=button.dataset.go});
    render();
  }catch(e){$("#root").textContent="加载失败，请检查本地服务。"+e.message}
}
init();
