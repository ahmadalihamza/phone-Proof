export const byId = id => document.getElementById(id);
export function el(tag, text, cls) {
  const node = document.createElement(tag);
  if (text !== undefined && text !== null) node.textContent = text;
  if (cls) node.className = cls;
  return node;
}
export function notice(text = "", error = false) {
  const n = byId("notice");
  n.className = error ? "error" : "success";
  n.textContent = text;
}
export async function request(path, body) {
  const response = await fetch(path.startsWith("/web/") ? path : "/api/v1/" + path, {
    method: body === undefined ? "GET" : "POST",
    credentials: "same-origin", cache: "no-store",
    headers: {"X-PhoneProof-Request": "dashboard", ...(body === undefined ? {} : {"Content-Type":"application/json"})},
    body: body === undefined ? undefined : JSON.stringify(body)
  });
  if (!response.ok) {
    const detail = (await response.json().catch(() => ({}))).detail;
    const message = Array.isArray(detail) ? detail.map(x => x.loc.slice(1).join(".") + " " + x.msg).join(". ")
      : typeof detail === "string" ? detail : detail?.message || detail?.reason || ("Request failed (" + response.status + ")");
    throw Object.assign(new Error(message), {status: response.status, detail});
  }
  return response.json();
}
export function handle(fn) {
  return async event => {
    event?.preventDefault();
    const target = event?.currentTarget;
    const button = target?.tagName === "BUTTON" ? target : target?.querySelector?.("button[type=submit]");
    if (button?.disabled) return;
    if (button) button.disabled = true;
    try { await fn(event); }
    catch (error) {
      if (byId("dialog").open) {
        let n = byId("dialog-body").querySelector("[role=alert]");
        if (!n) { n = el("p", "", "error"); n.setAttribute("role","alert"); byId("dialog-body").append(n); }
        n.textContent = error.message;
      } else notice(error.message, true);
    } finally { if (button) button.disabled = button.dataset.locked === "true"; }
  };
}
export function button(label, fn, cls = "quiet") {
  const b = el("button", label, cls); b.type = "button"; b.onclick = handle(fn); return b;
}
export function link(label, href, cls) {
  const a = el("a", label, cls); a.href = href; return a;
}
export function group(...nodes) {
  const g = el("div", null, "buttons"); g.append(...nodes); return g;
}
export function panel(title, ...nodes) {
  const p = el("section", null, "card"); if (title) p.append(el("h2", title)); p.append(...nodes); return p;
}
export function stats(items) {
  const wrap = el("div", null, "stats");
  for (const [label,value] of items) {
    const s = el("div",null,"stat"); s.append(el("span",label),el("b",value ?? "—")); wrap.append(s);
  }
  return wrap;
}
export function activityChart(rows) {
  const wrap=el("div",null,"bars");
  if(!rows.some(item=>item.inspections>0)) return el("p","No inspections in this period.","empty");
  const max=Math.max(...rows.map(x=>x.inspections));
  for (const item of rows) {
    const row=el("div",null,"bar"), meter=el("meter");
    meter.min=0;meter.max=max;meter.value=item.inspections;
    meter.setAttribute("aria-label",item.day+" inspections");
    row.append(el("span",item.day),meter,el("b",item.inspections));
    wrap.append(row);
  }
  return wrap;
}
export async function activityPanel(path) {
  const chart=el("div");
  chart.append(activityChart(await request(path+"?days=30")));
  const days=field("days","Period",{value:"30",choices:[["7","Last 7 days"],["30","Last 30 days"],["90","Last 90 days"]]});
  return panel("Inspection activity",form([days],"Apply",async data=>{
    chart.replaceChildren(activityChart(await request(path+"?days="+data.days)));
  }),chart);
}
export function when(value) {
  if (!value) return "—";
  const d = new Date(/[zZ]|[+-]\d\d:\d\d$/.test(value) ? value : value + "Z");
  return d.toLocaleString(undefined,{dateStyle:"medium", timeStyle:"short"});
}
export const label = value => String(value || "—").toLowerCase().replaceAll("_"," ").replace(/^./,c=>c.toUpperCase());
export const badge = value => el("span",label(value),"badge");
export const money = (minor, currency = "PKR") => new Intl.NumberFormat("en-PK",{style:"currency",currency,maximumFractionDigits:2}).format(minor / 100);
export function table(headings, rows, empty = "No records yet.") {
  if (!rows.length) return el("p",empty,"empty");
  const wrap = el("div",null,"scroll"), t = el("table"), hr = t.createTHead().insertRow();
  headings.forEach(h => { const th=el("th",h); th.scope="col"; hr.append(th); });
  const body=t.createTBody();
  rows.forEach(row => {
    const tr=body.insertRow();
    row.forEach((value,index) => {
      const td=tr.insertCell();
      if(headings[index]) td.dataset.label=headings[index];
      td.append(value instanceof Node ? value : String(value ?? "—"));
    });
  });
  wrap.tabIndex=0;
  wrap.setAttribute("role","region");
  wrap.setAttribute("aria-label",headings.filter(Boolean).join(", "));
  wrap.append(t); return wrap;
}
export function field(name, caption, options = {}) {
  const wrapper=el("label",caption);
  const input=el(options.choices ? "select" : options.type === "textarea" ? "textarea" : "input");
  if (input.tagName==="INPUT") input.type=options.type || "text";
  if (options.choices) {
    for (const [value,text] of options.choices) { const op=el("option",text); op.value=value; input.append(op); }
  }
  input.name=name; input.required = options.required ?? true;
  for (const key of ["placeholder","autocomplete","min","max","minLength","maxLength","value","step","pattern","inputMode"])
    if (options[key] !== undefined) input[key]=options[key];
  wrapper.append(input); return wrapper;
}
export function form(fields, submit, fn, cls="filters") {
  const f=el("form", null,cls), b=el("button",submit); b.type="submit";
  f.append(...fields,b); f.onsubmit=handle(() => fn(Object.fromEntries(new FormData(f)), f)); return f;
}
export function dialog(title, ...content) {
  const heading=el("h2",title);
  heading.id="dialog-title";
  byId("dialog-body").replaceChildren(heading,...content);
  if (!byId("dialog").open) byId("dialog").showModal();
}
export const close = () => byId("dialog").close();
export function decide(title, caption, fn, reason = false) {
  dialog(title, el("p",caption),form(reason ? [field("reason","Reason",{minLength:5,maxLength:300})] : [],title,async data=>{
    await fn(data.reason || ""); close(); await refresh();
  }));
}
export const refresh = () => window.portalRefresh();
export function paged(root, opts) {
  const box=panel(opts.title || ""), list=el("div");
  const range=el("p", "", "muted");
  range.setAttribute("role","status");
  range.tabIndex=-1;
  let sequence=0;
  async function apply(offset, filters) {
    const turn=++sequence;
    list.setAttribute("aria-busy","true");
    try {
      const rows=await opts.fetch(new URLSearchParams({...filters,offset}));
      if (sequence!==turn) return;
      // Do not discard the last page when an exact multiple fills its final batch.
      if(offset && !rows.length) {
        range.textContent="No more results.";
        list.querySelector(".next-page")?.remove();
        range.focus();
        return;
      }
      const result=table(opts.headings,rows.map(opts.row),opts.empty);
      range.textContent=rows.length ? ("Showing "+(offset+1)+"–"+(offset+rows.length)) : "";
      list.replaceChildren(result);
      const controls=[];
      if(offset) controls.push(button("Previous",()=>apply(Math.max(0,offset-opts.limit),filters)));
      if(rows.length===opts.limit) controls.push(button("Next",()=>apply(offset+opts.limit,filters),"quiet next-page"));
      if(controls.length) list.append(group(...controls));
      if(turn>1 && rows.length)range.focus();
    } catch(error) {
      if(turn===sequence) throw error;
    } finally {
      if(turn===sequence)list.setAttribute("aria-busy","false");
    }
  }
  if(opts.fields?.length) {
    // An empty option means "All" on a list filter and is valid on submission.
    for(const wrapper of opts.fields) {
      const select=wrapper.querySelector("select");
      if(select?.querySelector('option[value=""]'))select.required=false;
    }
    const filters=form(opts.fields,"Filter",data=>apply(0,Object.fromEntries(Object.entries(data).filter(([,v])=>v))));
    filters.append(button("Clear filters",()=>{filters.reset();return apply(0,{});}));
    box.append(filters);
  }
  box.append(range,list);root.append(box);return apply(0,{});
}
export async function showInspection(path, shop, userMode = false) {
  const data=await request(path), score=data.score;
  const items=[badge(data.state || data.status),el("p", data.model || "Awaiting customer")];
  if(data.shared_shop) items.push(el("p","Shared with shop: "+data.shared_shop,"muted"));
  if(score) {
    const limited=score.coverage_percent < data.condition_min_coverage;
    items.push(stats([["Coverage",score.coverage_percent+"%"],[limited ? "Observed score" : "Functional score",score.functional_score ?? "—"]]));
    items.push(el("p",limited ? "Insufficient evidence" : "Scoring rule v"+score.rule_version,"muted"));
    if(score.critical_failures.length)items.push(el("p","Critical issues · "+score.critical_failures.length,"error"));
  }
  if(data.checks?.length || score) {
    const checks=(data.checks || []).map(c=>{
      const name=el("div",c.title || c.id);
      if(c.title && c.title!==c.id) name.append(el("small",c.id,"check-id"));
      return [name,badge(c.status)];
    });
    const results=el("div");
    const search=field("query","Find a check",{type:"search",required:false});
    const input=search.querySelector("input");
    const show=()=>{
      const q=input.value.trim().toLowerCase();
      const filtered=checks.filter(row=>row.some(cell=>cell.textContent.toLowerCase().includes(q)));
      results.replaceChildren(table(["Check","Result"],filtered,q?"No matching checks.":"No results have synced yet."));
    };
    input.addEventListener("input",show);
    show();
    if(checks.length>5)items.push(search);
    items.push(results);
  }
  if (data.report) {
    items.push(el("p","Report "+data.report.id));
    if(shop || userMode) {
      const verify=new URL(data.report.verification_url);
      const pdfUrl=shop ? "/api/v1/"+path+"/pdf" : "/api/v1/reports/"+data.report.id+"/pdf";
      const actions=group(link("Download PDF",pdfUrl,"button"));
      if (["https:","http:"].includes(verify.protocol)) {
        actions.append(link("Verify report",verify.href,"button quiet"));
        if(navigator.clipboard) {
          const copied=el("span",null,"muted");
          copied.setAttribute("role","status");
          actions.append(button("Copy verification link",async()=>{
            await navigator.clipboard.writeText(verify.href);
            copied.textContent="Link copied.";
          }),copied);
        }
      }
      items.push(actions);
    } else {
      items.push(badge(data.report.status));
      if(data.report.status==="VALID") {
        items.push(button("Revoke report",()=>decide("Revoke report","Public verification will show the revocation.",reason=>request("admin/reports/"+data.report.id+"/revoke",{reason}),true),"danger"));
        items.push(button("Supersede report",()=>dialog("Supersede report",form([
          field("replacement_id","Newer report ID"),field("reason","Reason",{minLength:5,maxLength:300})
        ],"Supersede report",async body=>{
          await request("admin/reports/"+data.report.id+"/supersede",body);
          close();await refresh();
        }))));
      }
    }
  } else if(shop && data.report_blocker) {
    items.push(el("p",data.report_blocker,"muted"));
  } else if(shop && data.inspection_id && data.state!=="CANCELLED") {
    items.push(button("Issue report",()=>decide("Issue report","Issuing this report uses one shop credit.",()=>request(path+"/finalize",{}))));
  } else if(shop && data.guest && ["INVITED","CONNECTED"].includes(data.state)) {
    items.push(link("Manage guest session","/shop#invite","button"));
  } else if(shop && data.state==="INVITED") {
    items.push(button("Cancel invitation",()=>decide("Cancel invitation","This code will stop working.",()=>request(path+"/cancel",{}))));
  }
  items.push(button("Refresh results",()=>showInspection(path,shop,userMode)));
  dialog("Inspection details",...items);
}
