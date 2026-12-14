/* Only included in docs/demo.html. BM25 weights are exported by the Python index. */
function previewSearch(q, dataset) {
  const terms = new Set();
  for (const part of q.toLowerCase().match(/[a-z][a-z_0-9]*|\d+(?:\.\d+)?|[\u4e00-\u9fff]+/g) || []) {
    if (/^[\u4e00-\u9fff]/.test(part)) {
      for (let i=1; i<part.length; i++) terms.add(part.slice(i-1,i+1));
    } else terms.add(part);
  }
  const scores = new Map();
  for (const term of [...terms].sort()) {
    if (!Object.hasOwn(dataset.weights, term)) continue;
    for (const [key,weight] of Object.entries(dataset.weights[term])) {
      scores.set(key,(scores.get(key)||0)+weight);
    }
  }
  const ranking=[...scores.keys()].sort((a,b)=>scores.get(b)-scores.get(a)||a.localeCompare(b)).slice(0,3);
  const find=id=>dataset.notes.find(p=>p.id===id);
  const response={question:q,ranking,method:"bm25",engine:"浏览器检索",snapshot:null,
                  action:"answer",label:"原文摘录",evidence:ranking.slice(0,2).map(find)};
  const vals=[...q.matchAll(/(?:^|[^a-z0-9])SET\s+(-?\d+(?:\.\d+)?)\s+(-?\d+(?:\.\d+)?)(?![\d.])/gi)];
  const direct=q.match(/温度\s*[为是:=：]?\s*(-?\d+(?:\.\d+)?)\s*(?:℃|°C|度)?[，,、\s和]*湿度\s*[为是:=：]?\s*(-?\d+(?:\.\d+)?)/);
  if (/保修|售后|耗电|云端|网址|全班|天气|电费|价格|电话|密码/.test(q)) {
    response.evidence=[];
  } else if (vals.length===1 || (!vals.length && direct)) {
    const [,temp,humidity]=vals[0]||direct;
    const t=Number(temp),h=Number(humidity);
    response.engine="浏览器计算";
    response.label="规则计算";
    if (t<0 || t>60 || h<0 || h>100) {
      response.text="超出 SET 允许范围。温度应在 0–60 ℃，湿度应在 0–100% RH。无效指令保留原设定。";
      response.evidence=[find("S7")];
    } else {
      const n=Number(t>=27)+2*Number(h>=60);
      const state=["正常","仅温度超限","仅湿度超限","温湿度双超限"][n];
      const colors=[t>=27?"red":"green",h>=60?"red":"green"];
      response.snapshot={reading:[t,h],colors,beeps:n,th:"手动",state};
      response.text=state+"。以正常状态为起点，温度 "+t+" ℃，湿度 "+h+"% RH。"+
        "前 3 颗温度灯为"+(t>=27?"红":"绿")+"色，后 3 颗湿度灯为"+(h>=60?"红":"绿")+"色。"+
        (n?"进入此状态时响 "+n+" 声，状态不变时不会重复鸣响。":"无需鸣响。");
      response.evidence=["S2","S5","S6"].map(find);
    }
  } else if (vals.length>1) {
    response.text="浏览器演示每次模拟一组读数。请在本地工作台的指令回放中输入多条命令。";
    response.action="clarify";response.label="多条指令";response.evidence=[find("S7")];
  } else {
    const adc=q.match(/(?:ADC|光照|LIGHT)[^\d-]{0,8}(\d{1,4})(?![\d.])/i);
    if(adc && Number(adc[1])<=1023){
      response.engine="浏览器计算";response.label="规则计算";response.evidence=[find("S3")];
      response.text="光照值 "+adc[1]+" 对应亮度 "+(1+Math.floor(9*Number(adc[1])/1023))+"%。";
    }
  }
  if (!response.evidence.length) {
    response.text="未找到足够相关的手册片段。可以试试“DHT11 的采样周期”或“SET 27 45 会响几声”。";
    response.label="资料不足";response.action="insufficient";
  } else if (!response.text) {
    response.text=response.evidence[0].text;
  }
  return response;
}
