"""Self-contained final-turn explorer for the village report."""
import json


def history_panel(v):
    history = v.history
    days = history.window // history.ticks_per_day
    title = f'<h2 id="last-days">Final {days} days</h2>'
    missing = sum(p["died"] is not None for p in v.people) - len(history.deaths)
    note = (f" Recording began in year {history.start_tick // v.TPY + 1}. "
            f"{missing} earlier deaths have no turn history." if missing else "")
    if not history.deaths:
        return title + f"<p>No deaths since recording began.{note}</p>"

    # Store field names once. Keep the report portable even when opened from disk.
    keys = ("tick year day turn place destination action mode hunger cold energy stomach bag berries "
            "ripe house wood stone gold granary bag_after_trade eaten given received milk bag_after "
            "hunger_after energy_after best scores amount sound offer accept habit plan_depth confidence "
            "emergency intention path_offset forecast").split()
    people = []
    for pid in reversed(history.deaths):
        p = v.people[pid]
        rows = [[r.get(k) for k in keys] for r in history.records(v, pid)]
        if rows:
            people.append(dict(label=f'Year {p["died"] // v.TPY + 1} · {p["name"]} · '
                                     f'age {p["age_at_death"]:.1f} · {p["cause"]}', rows=rows))
    if not people:
        return title + "<p>No turns recorded.</p>"
    data = json.dumps(dict(keys=keys, people=people, capacity=v.cfg.BAG_CAPACITY),
                      allow_nan=False, separators=(",", ":")).replace("<", "\\u003c")
    return (title + f'<p>Up to {history.window} turns per death, most recent first.{note} '
            f'<a href="death_history_seed{v.seed}.json">Full JSON history</a></p>'
            + PANEL.replace("HISTORY_DATA", data))


PANEL = """
<style>
#history{padding:16px}
#history select{max-width:100%;padding:7px;border-radius:6px;border:1px solid var(--axis);
 background:var(--surface);color:inherit;font:inherit}
#history .tools{display:flex;gap:8px;flex-wrap:wrap}
#history td,#history th{padding:6px 7px}
#history .inspect{cursor:pointer;color:var(--s1);font:inherit;background:none;border:none;padding:0}
#history tr.selected{background:var(--grid)}
#history .detail{padding:10px 0;font-size:13px;border-top:1px solid var(--border);margin-top:12px}
#history .scores{display:flex;flex-wrap:wrap;gap:4px 14px;font-size:13px;font-variant-numeric:tabular-nums}
#history .help{font-size:13px;color:var(--ink2);margin:.6em 0}
#history .danger{color:var(--bad);font-weight:600}
</style>
<section class="box" id="history">
<div class="tools"><select aria-label="Person and cause of death" id="person"></select>
<select aria-label="Which turns to show" id="filter">
<option value="all">All turns</option><option value="hungry">Hungry with food</option>
<option value="opportunity">Hungry with food and able to eat</option>
<option value="skip">Could eat but chose something else</option>
<option value="meal">Ate or received food</option><option value="away">Away from the village</option>
<option value="change">Explored or copied</option><option value="plan">Planning changed the decision</option>
<option value="forecast">Imagined a sequence</option><option value="intent">Followed an intention</option>
<option value="emergency">Emergency planning</option></select></div>
<p id="overview"></p>
<p id="opportunities"></p>
<p class="help">Choose an action to inspect it. Hunger, cold and bag contents are measured before the turn.
Food in counts meals eaten, parental feeding and milk. Dates show year, day and turn.</p>
<div class="tablewrap"><table><thead><tr><th>Date</th><th>Place</th><th>Action</th><th>Choice</th>
<th>Hunger</th><th>Cold</th><th>Bag</th><th>Food in</th></tr></thead><tbody id="turns"></tbody></table></div>
<div aria-live="polite"><div class="detail" id="detail"></div><div class="scores" id="scores"></div></div>
<div id="future" aria-live="polite"></div>
<p class="help">Scores are the brain’s estimates for available main actions. Higher is better.
Greedy uses the highest score. Plan means a forecast changed the winner.
Intent follows a previously imagined step. Explore samples an option. Copy follows a parent or guardian.
Dependent means the child was too young to choose. Offers and acceptances are choices and can fall through.</p>
</section>
<script>
(function(){
const data=HISTORY_DATA;
const el=id=>document.getElementById(id), person=el('person'), filter=el('filter'), body=el('turns');
const num=n=>n.toFixed(2), pct=n=>Math.round(n*100)+'%', intake=t=>t.eaten+t.received+t.milk;
data.people.forEach((p,i)=>person.add(new Option(p.label,i)));
function inspect(t,row,byTick){
  for(const other of body.rows)other.classList.toggle('selected',other===row);
  const items=['Tick '+t.tick+' · '+t.place+' → '+t.destination,
    'Hunger '+pct(t.hunger)+' → '+pct(t.hunger_after),'Energy '+num(t.energy)+' → '+num(t.energy_after),
    'Stomach '+num(t.stomach),'Bag '+num(t.bag)+' (berries '+num(t.berries)+') → '+num(t.bag_after_trade)+' after trade → '+num(t.bag_after)+' at end',
    'Ripe crop '+num(t.ripe),'Granary '+num(t.granary),'House '+pct(t.house),
    'Wood '+t.wood,'Stone '+t.stone,'Gold '+num(t.gold)];
  for(const field of ['eaten','received','milk','given'])if(t[field])items.push(field+' '+num(t[field]));
  if(t.amount)items.push('Granary limit '+t.amount);
  if(t.sound)items.push('Said '+t.sound);
  if(t.offer)items.push('Offered '+t.offer);
  if(t.accept)items.push('Accepted offer');
  if(t.emergency)items.push('Emergency');
  if(t.intention!=='none')items.push('Intention · '+t.intention);
  if(t.plan_depth)items.push('Habit favoured '+t.habit,'Looked ahead up to '+t.plan_depth+' turns',
    'Mean first-step confidence '+pct(t.confidence));
  el('detail').textContent=items.join(' · ');
  const future=el('future');future.replaceChildren();
  if(t.forecast){
    const heading=document.createElement('h3');
    heading.textContent='Forecast from tick '+(t.tick-t.path_offset)+' · '+t.intention;
    future.append(heading);
    const wrap=document.createElement('div');wrap.className='tablewrap';
    const table=document.createElement('table');wrap.append(table);future.append(wrap);
    const head=table.createTHead().insertRow();
    for(const text of ['Step','Imagined','Actual','Predicted hunger','Actual hunger','Predicted bag',
                       'Actual bag','Reserves','Cold','Relief','Confidence']){
      const th=document.createElement('th');th.textContent=text;head.append(th);
    }
    const body=table.createTBody();
    t.forecast.forEach((s,i)=>{
      const a=byTick.get(t.tick+i), r=body.insertRow();
      const actual=a?a.action:'–';
      for(const value of [t.path_offset+i+1,s.action,actual,pct(s.hunger),a?pct(a.hunger_after):'–',
          num(s.bag_fraction*data.capacity),a?num(a.bag_after):'–',pct(s.reserves),pct(s.cold),
          num(s.relief),pct(s.confidence)])r.insertCell().textContent=value;
      if(a&&s.action!==actual)r.cells[2].className='danger';
    });
  }
  const scores=el('scores'); scores.replaceChildren();
  for(const [name,q] of Object.entries(t.scores).sort((a,b)=>b[1]-a[1])){
    const tag=document.createElement(name===t.action?'strong':'span');
    tag.textContent=(name===t.best?'★ ':'')+name+' '+(q===null?'–':q.toFixed(4));
    scores.append(tag);
  }
}
function draw(){
  const turns=data.people[person.selectedIndex].rows.map(r=>Object.fromEntries(data.keys.map((k,i)=>[k,r[i]]))).reverse();
  const hungry=t=>t.hunger>=.5&&t.bag>=.5;
  const match={all:()=>true,hungry,opportunity:t=>hungry(t)&&'eat' in t.scores,
    skip:t=>'eat' in t.scores&&t.action!=='eat',meal:t=>intake(t)>0,away:t=>t.place!=='village',
    change:t=>t.mode==='explore'||t.mode==='copy',plan:t=>t.mode==='plan',
    forecast:t=>t.plan_depth>0,intent:t=>t.mode==='intent',emergency:t=>t.emergency};
  const byTick=new Map(turns.map(t=>[t.tick,t]));
  const visible=turns.filter(match[filter.value]), first=turns[0];
  const chances=turns.filter(match.opportunity);
  el('opportunities').textContent='Across the full record, '+chances.length+
    ' turns had at least 50% hunger, half a meal or more, and the option to eat. Eating ranked first on '+
    chances.filter(t=>t.best==='eat').length+' of them. The villager ate on '+
    chances.filter(t=>t.eaten>0).length+'.';
  el('overview').textContent=visible.length+' of '+turns.length+' turns shown · '+
    turns.filter(t=>t.place==='village').length+' in the village · '+
    turns.filter(t=>'eat' in t.scores).length+' with eating available · '+num(first.bag_after)+' meals left at death';
  body.replaceChildren(); el('detail').textContent='No matching turns.'; el('scores').replaceChildren();
  el('future').replaceChildren();
  for(const t of visible){
    const row=body.insertRow();
    row.insertCell().textContent=[t.year,t.day,t.turn].join(' / ');
    row.insertCell().textContent=t.place;
    const button=document.createElement('button'); button.className='inspect';
    button.textContent=t.action||'No decision'; button.onclick=()=>inspect(t,row,byTick);
    row.insertCell().append(button); row.insertCell().textContent=t.mode;
    const hunger=row.insertCell(); hunger.textContent=pct(t.hunger);
    if(t.hunger>=.75)hunger.className='danger';
    row.insertCell().textContent=pct(t.cold); row.insertCell().textContent=num(t.bag);
    row.insertCell().textContent=intake(t)>0?num(intake(t)):'–';
  }
  body.parentElement.parentElement.scrollTop=0;
  if(visible.length)inspect(visible[0],body.rows[0],byTick);
}
person.onchange=()=>{filter.value='all';draw()};filter.onchange=draw;draw();
})();
</script>
"""
