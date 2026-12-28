"""Portable HTML for compare_survival.py. No server or network access required."""
import json


def report(history):
    data = json.dumps(history, allow_nan=False, separators=(",", ":")).replace("<", "\\u003c")
    return PAGE.replace("__HISTORY__", data)


PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Neural Village · Matched survival</title>
<style>
:root{color-scheme:light;--bg:#f4f6f5;--paper:#fff;--fg:#192c2c;--soft:#516461;--line:#d3deda;--a:#9a4f0e;--b:#007165}
@media(prefers-color-scheme:dark){
:root{color-scheme:dark;--bg:#101918;--paper:#182421;--fg:#ecf4f2;--soft:#b1c8c0;--line:#374d47;--a:#ffb97a;--b:#6edecb}}
*{box-sizing:border-box}body{margin:0;color:var(--fg);background:var(--bg);font:16px/1.5 system-ui,sans-serif}
main{max-width:1020px;margin:auto;padding:2.5rem 4% 4rem}small{font-weight:700;color:var(--b);letter-spacing:.11em}
h1{font-size:clamp(2rem,4vw,2.65rem);letter-spacing:-.04em;margin:.2rem 0}h2{font-size:1.2rem;margin:0 0 .7rem}
p{color:var(--soft);margin:.4rem 0 .8rem}.card{padding:1.2rem;background:var(--paper);border:1px solid var(--line);border-radius:14px}
.row{display:flex;align-items:center;gap:1em;flex-wrap:wrap}.row>label{font-weight:650}input{flex:1;accent-color:var(--b);min-width:120px}
select{font:inherit;border:1px solid var(--line);color:inherit;background:var(--paper);padding:.25em .5em;border-radius:6px;max-width:100%}
output{display:inline-block;min-width:2ch;font-variant-numeric:tabular-nums}svg{display:block;width:100%;margin-top:.7rem;overflow:visible}
svg text{font:15px system-ui;fill:var(--soft)}.key{font-size:.9rem;font-weight:650;display:flex;gap:1em;flex-wrap:wrap;margin:.6em 0}
.a,.key span:first-child{color:var(--a)}.b,.key span:last-child{color:var(--b)}.key span:before{content:"";display:inline-block;
width:1.5rem;border-top:3px solid;margin:0 .4rem .24rem 0}.key span:first-child:before{border-top-style:dashed}
.tables{display:grid;grid-template-columns:1.2fr 1fr;gap:1rem;margin:1rem 0}.card{min-width:0;overflow:auto}
table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums;font-size:.94rem}
th,td{text-align:right;padding:.46em .3em}thead tr:first-child th:first-child,tbody th{text-align:left}tbody th{font-weight:450}
th[colspan]{text-align:center}
td,tbody th{border-top:1px solid var(--line)}.note{font-size:.9rem;margin:1rem 0 0}
@media(max-width:800px){.tables{grid-template-columns:1fr}.card{padding:.9rem}main{padding-top:1rem}svg text{font-size:20px}}
</style></head>
<body><main>
<small>NEURAL VILLAGE · MATCHED SEEDS</small>
<h1>Survival over time</h1>
<p id="coverage"></p>
<section class="card">
<div class="row"><label for="metric">Trend</label><select id="metric"></select>
<label for="year">Year <output id="current" for="year"></output></label>
<input type="range" min="1" id="year" step="1"></div>
<div class="key"><span id="before"></span><span id="after"></span></div>
<svg viewBox="0 0 790 245" role="img" aria-label="Comparison across simulated years" id="chart"></svg>
<p class="note">Move the slider to compare both groups through the selected year. The vertical line marks that year on the chart.</p>
</section>
<div class="tables"><section class="card"><h2 id="heading"></h2>
<table><thead><tr><th>Measure</th><th class="a">Baseline</th><th class="b">Candidate</th></tr></thead>
<tbody id="metrics"></tbody></table></section>
<section class="card"><h2>Individual villages</h2>
<table><thead><tr><th rowspan="2">Seed</th><th colspan="2">Alive</th><th colspan="2">Starved</th></tr>
<tr><th class="a">Base</th><th class="b">New</th><th class="a">Base</th><th class="b">New</th></tr></thead>
<tbody id="pairs"></tbody></table>
<p class="note">Extinct villages stay in the comparison with zero people alive. They accumulate no further deaths or person-years.</p>
<p class="note">Starvation is measured per 1,000 person-years of exposure across all ages. Severe hunger counts decisions at 75% hunger or higher per 1,000 decisions.</p>
<p class="note">Matching the initial seed gives villagers the same start. Different choices can change the sequence of later random events.</p>
</section></div></main>
<script>
const runs=__HISTORY__, el=id=>document.getElementById(id), last=runs[runs.length-1];
const fields=[
 ["alive","Population",0],["extinct","Extinct villages",0],["births","Births",0],["came_of_age","Reached adulthood",0],
 ["starved","Starved",0],["starved_child","Children starved",0],["starved_adult","Adults starved",0],
 ["old_age","Other deaths",0],["person_years","Person-years",1],["starvation_per_1000","Starved per 1,000 person-years",2],
 ["severe_per_1000","Severe hunger per 1,000 decisions",2],["meals_per_trip","Net meals per food trip",2],
 ["skipped_share","Skipped eating opportunities",1,true],["loop_share","Repeated travel",2,true]];
function fmt(x,d=0,p=false){
 return x===null?"–":(x*(p?100:1)).toLocaleString("en-US",{minimumFractionDigits:d,maximumFractionDigits:d})+(p?"%":"");
}
const range=el("year"), select=el("metric");
range.max=runs.length;
range.value=runs.length;
fields.forEach(([key,label])=>select.add(new Option(label,key)));
el("coverage").textContent=last.pairs.length+" matched seed pair"+(last.pairs.length===1?"":"s")+
 " · "+runs.length+" simulated year"+(runs.length===1?"":"s");
function axis(values,decimals,percent){
 // Choose whole ticks for count data. A 0–1 chart needs only two labels.
 const unit=10**(-decimals)/(percent?100:1);
 const low=Math.min(0,...values), high=Math.max(0,...values);
 const rough=Math.max(unit,(high-low)/4);
 const mag=10**Math.floor(Math.log10(rough));
 const step=mag*[1,2,5,10].find(n=>n*mag>=rough);
 const first=Math.floor(low/step), end=Math.max(first+1,Math.ceil(high/step));
 return Array.from({length:end-first+1},(_,i)=>(i+first)*step);
}
function render(){
 const y=Number(range.value), row=runs[y-1], [key,label,d,p]=fields[select.selectedIndex];
 el("current").textContent=y;
 el("heading").textContent="Through year "+y;
 el("before").textContent="Baseline · phase "+row.baseline.phase+" · "+fmt(row.baseline[key],d,p);
 el("after").textContent="Candidate · phase "+row.candidate.phase+" · "+fmt(row.candidate[key],d,p);
 el("metrics").innerHTML=fields.map(([k,l,n,r])=>'<tr><th scope="row">'+l+'</th><td>'+fmt(row.baseline[k],n,r)+'</td><td>'+fmt(row.candidate[k],n,r)+'</td></tr>').join("");
 el("pairs").innerHTML=row.pairs.map(([s,...v])=>'<tr><th scope="row">'+s+'</th>'+v.map(x=>'<td>'+x+'</td>').join("")+'</tr>').join("");
 const values=runs.flatMap(r=>[r.baseline[key],r.candidate[key]]).filter(v=>v!==null);
 const ticks=axis(values,d,p), min=ticks[0], max=ticks[ticks.length-1];
 const X=i=>runs.length===1?415:85+680*(i-1)/(runs.length-1), Y=v=>205-178*(v-min)/(max-min);
 let svg='<title>'+label+' by year</title>';
 for(const v of ticks){
  svg+='<path stroke="var(--line)" d="M85 '+Y(v)+'H765"/><text x="75" y="'+(Y(v)+5)+'" text-anchor="end">'+fmt(v,d,p)+'</text>';
 }
 for(const i of new Set([1,Math.ceil(runs.length/2),runs.length])){
  svg+='<text x="'+X(i)+'" y="235" text-anchor="middle">'+i+'</text>';
 }
 svg+='<path stroke="var(--soft)" stroke-dasharray="3 4" d="M'+X(y)+' 15V210"/>';
 for(const [which,color,dash] of [["candidate","var(--b)","none"],["baseline","var(--a)","7 5"]]){
  let path="",move=true;
  for(const entry of runs){
   const v=entry[which][key];
   if(v===null){move=true;continue}
   path+=(move?"M":"L")+X(entry.year)+" "+Y(v);move=false;
  }
  svg+='<path stroke="'+color+'" stroke-dasharray="'+dash+'" stroke-width="3" fill="none" d="'+path+'"/>';
  if(row[which][key]!==null)svg+='<circle fill="'+color+'" cx="'+X(y)+'" cy="'+Y(row[which][key])+'" r="5"/>';
 }
 el("chart").innerHTML=svg;
 el("chart").setAttribute("aria-label",label+" in year "+y+". "+el("before").textContent+". "+el("after").textContent);
}
range.addEventListener("input",render);select.addEventListener("change",render);render();
</script></body></html>"""
