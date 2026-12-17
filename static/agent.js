"use strict";
// Browser playback contains only synthetic, precomputed turns. Local sessions use the API.
const agentPage = (() => {
  const names={event:"查询事件日志",manual:"检索手册",replay:"模拟指令",draft:"准备草稿",clarify:"追问信息",unsupported:"超出范围"};
  const menu=["E102 · 亮度不变","E101 · 重复报警","E103 · 屏幕 OLD","E104 · 报警时长","E105 · 亮度回落","E106 · 恢复后鸣响","模拟 · 连续输入","手册 · 日志容量","追问 · 信息不足","边界 · 真实设备"];
  const empty=()=>({turns:[],pending:[],tickets:[]});
  const key="tracebench.chats.v2";
  const route=()=> "agent/chats/"+sid;
  const stringify=v=>esc(JSON.stringify(v,null,2));
  let sid,config,history=empty(),saved=[],busy=false,useModel=true,pick=0,position=-1,step=-1,order=0,ready;
  function remember(){
    saved=[sid,...saved.filter(id=>id!==sid)].slice(0,12);
    try{localStorage.setItem(key,JSON.stringify(saved))}catch{}
  }
  async function loadChat(id){
    if(!id)id=(await api("agent/chats",{})).id;
    history=await api("agent/chats/"+id);
    sid=id; remember(); position=-1; step=-1;
  }
  function choose(i){
    pick=i;position=-1;step=-1;
    history.turns=[offline.scenarios[i]];
    history.pending=[];
  }
  async function init(){
    if(offline){choose(0);return}
    config=await api("agent/info");
    useModel=!!config.model;
    try{
      const ids=JSON.parse(localStorage.getItem(key)||"[]");
      saved=ids.filter(x=>/^[\da-f]{32}$/.test(x));
    }catch{}
    try{await loadChat(saved[0])}catch{saved=[];await loadChat()}
  }
  const shown=()=>history.turns.at(position);
  async function run(work){
    if(busy)return;
    busy=true;
    const form=$("#agentBox"),input=$("#agentQ");
    const original=input?.value;
    if(form){
      form.setAttribute("aria-busy","true");
      $$("#agentBox button,#agentBox select,#agentBox textarea").forEach(b=>b.disabled=true);
      $("#agentProgress").hidden=false;
    }
    let failed=false;
    try{await work()}
    catch(e){toast(e.message);failed=true}
    finally{
      busy=false;draw();
      if(failed && $("#agentQ") && original)$("#agentQ").value=original;
    }
  }
  async function send(q){
    if(!q.trim()){toast("请先输入事件编号或问题");return}
    if(offline)return;
    await api(route()+"/ask",{question:q,use_model:useModel});
    history=await api(route());
    position=-1;step=-1;
  }
  function controls(){
    if(offline)return `<section class="card a-source">
      <div class="row"><h3>选择演示场景</h3><button class="textbtn" data-act="more">全部 10 组 ›</button></div>
      <div class="a-pills">${menu.slice(0,3).map((v,i)=>`<button class="chip ${pick===i?"current":""}" data-scene="${i}">${v}</button>`).join("")}${pick>2?`<span class="tag">${menu[pick]}</span>`:""}</div>
      <div class="a-query">${esc(shown().question)}</div></section>`;
    return `<form class="card a-source" id="agentForm">
      <div class="askbox"><textarea rows="2" id="agentQ" maxlength="320" aria-label="排障问题" placeholder="输入事件编号、模拟指令或手册问题…" required>${history.turns.length?"":"帮我查一下 E102，为什么亮度没有变化？给出处理建议。"}</textarea>
      <div class="askline"><select id="agentMode" aria-label="选择推理方式">
      ${config.model?`<option value="model" ${useModel?"selected":""}>${esc(config.model==="qwen3-4b-local"?"Qwen3 4B":config.model)}</option>`:""}
      <option value="rule" ${!useModel?"selected":""}>本地规则</option></select>
      <small class="muted">Enter 发送，Shift + Enter 换行</small>
      <button class="btn primary" type="submit">${history.turns.length?"发送":"开始排查"} ↗</button></div></div>
      <div class="a-pills">${menu.slice(0,3).map(v=>`<button type="button" class="chip" data-query="分析 ${v.slice(0,4)}，给出处理建议">${v}</button>`).join("")}
      <button type="button" class="textbtn" data-act="more">更多样例</button></div>
      </form>`
  }
  function findings(t,latest){
    if(!t)return `<section class="card"><h2>从一条异常记录开始</h2><p class="note">试试上面的 E102，看看两条光照指令为什么只生效了一条。也可以直接输入 SET 27 60、SET 27 60，核对重复报警。</p>
      <div class="divider"><h3>当前支持</h3><p class="help">查询 E101 至 E106 的合成日志、回放最多 16 步指令、检索内置手册。生成的草稿需要单独确认，工单只保存在本机。</p></div></section>`;
    const a=t.advice;
    const d=t.diagnosis;
    return `<section class="card a-result">
      ${offline?"":`<div class="a-asked">${esc(t.question)}</div>`}
      <div class="row"><h2>${esc(t.draft_id&&!a?"已准备工单草稿":d?.title||names[t.status]||"资料不足")}</h2>
      ${t.simulation?action("answer","回放已核对"):action(t.status,t.status==="answer"?"有依据":t.status==="clarify"?"需补充":"未执行")}</div>
      <div class="answer">${esc(t.text)}</div>
      ${a?`<div class="a-tip"><div class="row"><h3>处理建议</h3><small>${esc(a.source)} · ${esc(a.ids.join(" / "))}</small></div>
        <p>${esc(a.text)}</p></div>`:""}
      ${t.evidence.length?`<div class="a-pills"><small>查看依据</small>${t.evidence.map((e,i)=>`<button class="chip" data-evidence="${i}">${esc(e.id)}　${esc(e.title)} ↗</button>`).join("")}</div>`:""}
      <div class="row divider"><div class="actions">
      ${latest&&d&&!history.pending.length?'<button class="btn primary" data-act="draft">生成工单草稿</button>':""}
      ${!latest?'<button class="btn" data-act="latest">返回最新一轮</button>':""}
      <button class="btn" data-act="export">导出记录</button></div>
      <small>${offline?"仅在本页演练":"本机会话 · "+history.turns.length+" 轮可见"}</small></div>
    </section>`
  }
  function monitor(t){
    const rows=t?.simulation?.steps;
    if(!rows)return `<section class="dark"><div class="eyebrow">TRACEBENCH / TOOLS</div><h2 style="margin:14px 0">设备排查工具</h2>
      <p class="muted">先确定问题需要哪些证据，再选择工具。未提供的指令不会自动补全。</p>
      <div class="stat" style="margin-top:20px"><div><small>合成事件</small><b>6 条</b></div><div><small>手册</small><b>9 节</b></div><div><small>工具</small><b>4 个</b></div></div></section>`;
    const ix=step<0?rows.length-1:step;
    const r=rows[ix],light=rows.some(x=>/^(LIGHT|ADC)/.test(x.command));
    return `<section class="dark a-screen">
      <div class="row"><span class="eyebrow">${esc(t.event?.device||"SIM")} / ${esc(t.event?.id||"REPLAY")}</span><small>模拟回放　${ix+1} / ${rows.length}</small></div>
      <div class="a-meter"><div><small>${light?"灯光亮度":"本步鸣响"}</small><div class="a-num">${light?r.brightness:r.beeps}<span>${light?"%":" 声"}</span></div></div>
      <div class="a-bars" aria-hidden="true">${Array.from({length:light?10:6},(_,i)=>`<i class="${light?(i<r.brightness?"lit":""):r.colors[Math.floor(i/3)]}" style="height:${light?12+4*i:32}px"></i>`).join("")}</div></div>
      <div class="stat">${(light?[["有效光照",r.adc??"无"],["数据源",r.light],["输入",r.valid?"已接受":"无效"]]:[["温度",r.reading?r.reading[0]+" ℃":"—"],["湿度",r.reading?r.reading[1]+"%":"—"],["屏幕",r.display]]).map(([k,v])=>`<div><small>${k}</small><b>${esc(v)}</b></div>`).join("")}</div>
      <div class="a-ops" aria-label="逐条查看指令">${rows.map((x,i)=>`<button aria-pressed="${ix===i}" data-step="${i}" class="${x.valid?"":"bad"}">${esc(x.command)}</button>`).join("")}</div>
      <p class="muted">${esc(r.info)}</p></section>`;
  }
  function timeline(t){
    if(!t)return "";
    return `<section class="card a-timeline">
    <div class="row"><h2>工具调用</h2><small>${offline?"实测 ":""}${t.elapsed_ms} ms</small></div>
    ${t.workflow?.length?'<p class="help" style="overflow-wrap:anywhere">LangGraph　'+esc(t.workflow.join(" → "))+'</p>':""}
    ${t.trace.map((x,i)=>`<details><summary><b>${i+1}</b><span>${esc(names[x.tool])}<small>${esc(x.result)}</small></span></summary><pre>${stringify(x.args)}</pre></details>`).join("")}
    ${t.trace.length?"":'<p class="help">本轮未执行工具。</p>'}
    <div class="divider row"><small>${esc(t.plan.model?(t.plan.warning?"已校验并修正计划":"已校验模型计划"):"规则规划")}</small><button class="textbtn" data-act="plan">查看决策 ↗</button></div>
    ${t.advice?.fallback?`<small>${esc(t.advice.fallback)}</small>`:""}</section>`;
  }
  function workOrders(){
    const d=history.pending[0];
    return `${d?`<section class="card a-draft" id="pendingDraft">
    <div class="row"><h2>确认工单内容</h2><span class="tag warn">尚未提交</span></div>
    <p class="note"><strong>${esc(d.source)}　${esc(d.title)}</strong><br>${esc(d.facts)}<br>${esc(d.suggestion)}<br>依据　${esc(d.citations.join("、"))}</p>
    <p class="help">${offline?"演练工单只保留到页面刷新。":"仅保存到本机 SQLite。"} 继续提问或切换场景会使草稿过期。</p>
    <div class="subrow"><button data-act="submit" class="btn primary">${offline?"确认演练":"确认创建"}</button><button data-act="cancel" class="btn">取消草稿</button></div></section>`:""}
    ${history.tickets.length?`<section class="card" id="workOrders"><h2>${offline?"演练工单":"本次会话的工单"}</h2>
    ${history.tickets.map((x,i)=>`<div class="divider row"><div><small>${esc(x.id)}　${x.state==="resolved"?"已解决":"处理中"}</small><h3>${esc(x.title)}</h3></div>
    <div class="actions"><button class="textbtn" data-order="${i}">详情</button><button class="btn" data-state="${i}">${x.state==="resolved"?"重新打开":"标记解决"}</button></div></div>`).join("")}</section>`:""}`;
  }

  function planView(p){
    return `<p class="help">${esc(p.warning||"本轮计划通过校验。")}</p>
      <h3>${esc(p.model||"本地规则")}　${p.ms} ms</h3><pre>${stringify(p.proposed||"未使用模型提案")}</pre>
      <h3>最终执行</h3><pre>${stringify(p.selected)}</pre>`;
  }
  async function showReport(){
    const r=offline?offline.agentReport:await api("agent/report"), m=r.metrics;
    const correction=r.cases.filter(x=>x.plan.warning);
    dialog(`<h2>Agent 评测 · 本地运行记录</h2><p class="help">${esc(r.model||"规则")} · ${esc(modes[r.retrieval])} · ${m.count} 道自建单轮题。参数按工具名、全量参数、指令顺序和重复次数精确匹配。</p>
      <table><thead><tr><th>检查项</th><th>模型提案</th><th>校验后</th></tr></thead>
      <tbody><tr><td>动作选择</td><td>${m.proposed?.action??"—"} / ${m.count}</td><td>${m.selected.action} / ${m.count}</td></tr>
      <tr><td>参数匹配</td><td>${m.proposed?.parameters??"—"} / ${m.parameter_cases}</td><td>${m.selected.parameters} / ${m.parameter_cases}</td></tr></tbody></table>
      <div class="note">单轮任务完成 ${m.completed}/${m.count}　多轮流程 ${m.workflows_passed}/${m.workflows}　P95 ${m.p95_ms} ms</div>
      <p class="help">任务完成检查执行路径、状态、关键事实和证据有无，不评价建议的语义质量。以下为固定合成用例，结果仅适用于本次运行。</p>
      <h3 class="divider">模型计划修正 · ${correction.length} 题</h3>
      ${correction.map(x=>`<details class="a-case"><summary>${esc(x.id)}　${esc(x.question)}</summary>${planView(x.plan)}<p>${esc(x.reason)}</p></details>`).join("")}
      <h3 class="divider">多轮流程</h3>
      ${r.workflows.map(x=>`<details class="a-case"><summary>${x.passed?"✓":"×"}　${esc(x.name)}</summary>${x.conversation.map(v=>`<p><b>${esc(v.question)}</b><br>${esc(v.answer)}</p>`).join("")}</details>`).join("")}
      <button class="btn" id="saveReport">下载逐题结果</button>`);
    $("#saveReport").onclick=()=>save("agent-report",r);
  }
  function options(){
    const examples=offline?offline.scenarios.map(x=>x.question):[
      ...["E102","E101","E103","E104","E105","E106"].map(k=>k+" "+config.incidents.find(v=>v.id===k).title+"，请分析并给出建议。"),
      "依次输入 SET 30 66、SET 23 45、SET 30 66，最后还会响吗？","报警日志能保存多少条？",
      "我的灯突然变色了，哪里坏了？","请直接替我把现场设备恢复成出厂设置。"
    ];
    dialog(`<h2>${offline?"实测回放":"选择一个问题"}</h2><p class="help">${offline?"选取 Qwen3 4B 和 BGE 的本机运行记录。切换场景会清空未确认的演练草稿。":"选择后立即查询，全部事件均为合成样例。"}</p>${examples.map((x,i)=>`<button class="ref" data-example="${i}"><strong>${menu[i]}</strong><br><small>${esc(x)}</small></button>`).join("")}`);
    $$("[data-example]").forEach((b,i)=>b.onclick=()=>{
      $("#detail").close();
      run(()=>offline?choose(i):send(examples[i]));
    });
  }
  function sessions(){
    dialog(`<h2>对话记录</h2><p class="help">本浏览器保留最近 12 个会话的入口。每个会话展示最近 30 轮，只有最新诊断可以生成新草稿。</p>
    ${history.turns.map((x,i)=>`<button class="ref" data-turn="${i}">${i+1}　${esc(x.question)}</button>`).reverse().join("")||"<p>当前为新对话</p>"}
    ${saved.length>1?'<h3 class="divider">其他会话</h3>':""}
    ${saved.slice(1).map((x,i)=>`<button class="chip" data-session="${i}">会话 ${esc(x.slice(0,6))}</button>`).join(" ")}`);
    $$("[data-turn]").forEach(b=>b.onclick=()=>{
      $("#detail").close();step=-1;position=Number(b.dataset.turn);draw();
    });
    $$("[data-session]").forEach(b=>b.onclick=()=>{
      $("#detail").close();run(()=>loadChat(saved[Number(b.dataset.session)+1]));
    });
  }
  async function ticketAction(act){
    if(act==="draft"){
      if(offline)history.pending=[shown().diagnosis];
      else await send("请根据上一次排查结果生成工单草稿");
    }else{
      const d=history.pending[0];
      if(offline){
        if(act==="submit")history.tickets.unshift({...d,id:"DEMO-"+(++order),state:"open"});
        history.pending=[];
      }else{
        await api(route()+"/drafts/"+d.id,{decision:act});
        history=await api(route());
      }
      toast(act==="cancel"?"已取消，未创建工单":offline?"已生成本页演练工单":"工单已保存在本机");
    }
    requestAnimationFrame(()=>$("#pendingDraft, #workOrders")?.scrollIntoView({block:"nearest"}));
  }
  async function click(b){
    const d=b.dataset,a=d.act,t=shown();
    if(b.type==="submit"&&b.form)return;
    if(a==="more")return options();
    if(a==="report")return showReport();
    if(a==="plan")return dialog("<h2>模型提案与校验</h2>"+planView(t.plan));
    if(a==="sessions")return sessions();
    if(a==="latest"){position=-1;step=-1;draw();return}
    if(a==="new")return run(()=>loadChat());
    if(a==="export")return save("tracebench-turn",t);
    if(["draft","cancel","submit"].includes(a))return run(()=>ticketAction(a));
    if(d.query)return run(()=>send(d.query));
    if(d.scene!==undefined){choose(+d.scene);draw();return}
    if(d.step!==undefined){step=+d.step;draw();$("#agentBox [data-step][aria-pressed=true]")?.focus({preventScroll:true});return}
    if(d.evidence!==undefined){
      const x=t.evidence[d.evidence];
      return dialog(`<h2>${esc(x.id)} · ${esc(x.title)}</h2><p class="help">设备手册　第 ${esc(x.section)} 节</p><p class="answer">${esc(x.text)}</p>`);
    }
    if(d.order!==undefined){
      const x=history.tickets[d.order];
      return dialog(`<h2>${esc(x.id)}　${esc(x.title)}</h2><p class="answer">${esc(x.facts)}</p><p class="note">${esc(x.suggestion)}</p><p class="help">依据　${esc(x.citations.join(" / "))}</p>`)
    }
    if(d.state!==undefined)return run(async()=>{
      const x=history.tickets[d.state];
      const state=x.state==="resolved"?"open":"resolved";
      if(offline)x.state=state;
      else{
        await api(route()+"/tickets/"+x.id,{state},"PATCH");
        history=await api(route());
      }
    });
  }
  function draw(){
    if(lastView!=="agent")return;
    const t=shown(),latest=t===history.turns.at(-1);
    $("#root").innerHTML=`<div id="agentBox">
      <div class="section"><div><h1>设备排障助手</h1>
        <p>${offline?"Qwen3 4B + BGE 实测回放 · 合成日志 · 自由提问需启动本地版":"检索手册、回放合成日志并跟进工单。不会操作真实设备。"}</p></div>
        <div class="actions"><button class="btn" data-act="report">Agent 评测 ↗</button>
          ${offline?'<a class="btn a-link" href="https://github.com/LPX443/tracebench-edge#本地运行" target="_blank" rel="noopener noreferrer">运行本地版 ↗</a>':'<button class="btn" data-act="sessions">对话记录</button><button class="btn" data-act="new">＋ 新对话</button>'}</div>
      </div>
      <div class="grid"><div class="stack">${controls()}<div role="status" id="agentProgress" hidden>正在核对请求，请稍候…</div>
      ${workOrders()}${findings(t,latest)}</div>
      <div class="stack">${monitor(t)}${timeline(t)}</div></div></div>`;
    $("#agentBox").onclick=e=>{
      const b=e.target.closest("button");
      if(b&&!busy)click(b).catch(e=>toast(e.message));
    };
    if(!offline){
      $("#agentMode").onchange=e=>useModel=e.target.value==="model";
      $("#agentForm").onsubmit=e=>{e.preventDefault();run(()=>send($("#agentQ").value))};
      $("#agentQ").onkeydown=e=>{
        if(e.key==="Enter"&&!e.shiftKey&&!e.isComposing){e.preventDefault();$("#agentForm").requestSubmit()}
      };
    }
    if(busy){
      $$("#agentBox button,#agentBox textarea,#agentBox select").forEach(b=>b.disabled=true);
      $("#agentProgress").hidden=false;
    }
  }
  return async function page(){
    $("#root").innerHTML='<p class="loading">正在打开排障工作台…</p>';
    try{await (ready??=init());draw()}
    catch(e){ready=null;if(lastView==="agent")$("#root").textContent="无法打开工作台。"+e.message}
  }
})();
