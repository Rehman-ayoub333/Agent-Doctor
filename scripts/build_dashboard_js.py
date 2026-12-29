"""Build the dashboard's `static/app.js` and `static/app.css` from the prototype. $0, no API call.

**Why a generator and not hand-written files.** `docs/05b_frontend_spec.md` says to reuse the
prototype's code, and the only way to make "reuse" checkable rather than aspirational is to derive
the files mechanically and record every change as a named patch. `tests/test_dashboard.py` re-runs
this and fails if what is committed differs, so the reuse claim cannot silently rot.

**Cut by section comment, not by line number** (28 Dec, sixth version). The first version sliced
fixed line ranges out of the prototype's script; the sixth-version prototype moved every one of
them, which is the failure mode that was predicted. The script is now split on its own
`/* name */` section headers, and sections are selected **by name**. A renamed or deleted section
is an error here rather than a silently wrong slice.

The prototype lives in the git-ignored `data/exports/frontend_prototype/`, so this cannot run on a
fresh clone. That is deliberate: the generated files **are** committed, and the test skips when the
prototype is absent rather than failing a clone that never had it.

Run: `uv run python scripts/build_dashboard_js.py`
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
PROTOTYPE = REPO / "data" / "exports" / "frontend_prototype" / "index.html"
STATIC = REPO / "src" / "agentdoctor" / "dashboard" / "static"

#: The prototype's inline script, between these two markers.
SCRIPT_START = "<script>"
SCRIPT_END = "</script></body></html>"

#: **The pages that are built.** A page is in this set only when it draws REAL data; 05b §5 says
#: never show an empty page, and TASK 5 of the 28 Dec brief says never to list an unfinished one.
#: Flipping a name on here turns on its `<main>`, its sidebar link and its script section together,
#: because any one of them without the others is a crash or a dead link.
PAGES: tuple[str, ...] = (
    "overview",
    "room",
    "runs",
    "diagnosis",
    "blame",
    "router",
    "lab",
)

#: Every `/* ... */` section of the prototype's script, in order, with the page it belongs to
#: (`None` = shared code every page needs). **Order here is the prototype's order**, which the
#: build asserts — a reordered prototype is a reordered dependency graph, and this file must not
#: paper over that.
#:
#: `""` is the unnamed preamble before the first section header: the colour table, the escapes,
#: the random helper and the font helper, which everything else uses.
SECTIONS: tuple[tuple[str, str | None, str], ...] = (
    ("", None, "colours, escaping, the seeded random helper and the font helper"),
    ("a canvas that keeps its own size and context", None, "`fit`, used by every canvas"),
    ("what an agent is doing, in plain words, with a drawn sign for it", None, "`doing`"),
    ("a silk sphere: many soft closed threads that ripple harder when the agent works", None,
     "`silk`, which is also the no-WebGL fallback for the Agent room"),
    ("the stage: agents you can drag, messages that fly, a run you can scrub", None,
     "`Stage`: the time line, the scrubber and the 2D agents"),
    ("diagnosis", "diagnosis", "the Diagnosis page"),
    ("overview: the router as a living sphere", "overview", "the Overview page"),
    ("the agent room", "room", "the Agent room, including the ResearchDesk source"),
    ("runs: a sky of stars that regroups", "runs", "the Runs page"),
    ("lab: every run as a line, all joined at the real mistake", "lab", "the Lab page"),
    ("blame: who made the mistake, and who got blamed", "blame", "the Blame page"),
    ("router: drag the gate. Every number is from reports/m4_exploratory.md, sections d and g",
     "router", "the Router page"),
    ("pages and one clock", None, "the page router, the watched-run badge and the single clock"),
    ("find anything", None, "Ctrl+K search over runs and pages"),
)

#: Lines pulled out of a section that is **otherwise left out**, because a built page needs them.
#: `(section, line prefix, needed by, why)`.
#:
#: The prototype groups its code by the page it was written for, not by what depends on it, and
#: the Diagnosis page's run list is written in the Runs section. Rather than drag the whole Runs
#: page in — which would define draw functions for markup that is not there — exactly the two
#: statements are taken, by the name they start with. The prototype writes one statement per line,
#: which is what makes that safe; the build fails if a prefix matches anything but one line.
EXTRAS: tuple[tuple[str, str, str, str], ...] = (
    (
        "runs: a sky of stars that regroups",
        "const hill=",
        "diagnosis",
        "the sparkline each run shows in the Diagnosis list",
    ),
    (
        "runs: a sky of stars that regroups",
        "function pickList()",
        "diagnosis",
        "the Diagnosis run list itself — 05b §5.3b's 'list of runs on the left'",
    ),
)

#: Every difference from the prototype, each with the page it belongs to (`None` = always) and the
#: reason it exists. A patch whose page is built and which does not then apply **exactly once** is
#: an error, not a warning: a patch that silently stops matching is how a generated file drifts
#: back to the prototype's behaviour without anybody noticing.
PATCHES: tuple[tuple[str | None, str, str, str], ...] = (
    (
        None,
        "Promise.all(['runs.json','desk.json'].map(f=>fetch(f)"
        ".then(r=>{if(!r.ok)throw 0;return r.json()}))).then(async([d,k])=>{RUNS=d;DESK=k;",
        "Promise.all(['runs.json','desk.json','meta.json'].map(f=>fetch(f)"
        ".then(r=>{if(!r.ok)throw 0;return r.json()}))).then(async([d,k,m])=>{RUNS=d;DESK=k;"
        "META=m;metaReady();",
        "a third file carries the page-level figures Python computes, and the arm blocks are "
        "resolved once before anything draws",
    ),
    (
        None,
        "cur=Math.max(0,d.findIndex(r=>r.id==='ww_hc_db4fd70a-2d37-40'));",
        "cur=Math.max(0,d.findIndex(r=>r.id==='ww_hc_db4fd70a-2d37-40'));deskReady();",
        "the ResearchDesk source is shown only when Python actually wrote its data",
    ),
    (
        "diagnosis",
        "<span><b>$0.0011</b>cheap model, on average</span>",
        "<span><b>${r.cheap_usd==null?'not stored':'$'+r.cheap_usd.toFixed(4)}</b>"
        "cheap model, this run</span>"
        "<span><b>${r.router==null?'not computed':r.router.toFixed(2)}</b>"
        "${r.router==null?'router value':"
        "`router value: ${r.router<0.80?'below':'at or above'} 0.80, so this run "
        "${r.router<0.80?'went to the strong model':'kept the cheap answer'}`}</span>",
        "the prototype printed a hard-coded $0.0011 'on average' and no router value; both now "
        "come from the database, and a missing one says so instead of showing a number",
    ),
    (
        None,
        "const was=page;page=PG[h]?h:'overview';Object.keys(PG).forEach(k=>{const m=$(k);",
        "const was=page;page=(PG[h]&&$(h))?h:HOME;"
        "Object.keys(PG).filter(k=>$(k)).forEach(k=>{const m=$(k);",
        "the prototype has all seven pages and this build has only the finished ones, so the "
        "router skips a page with no <main> instead of crashing on it, and an unknown hash lands "
        "on the first page that exists rather than on a hard-coded Overview",
    ),
    (
        None,
        "pg=Object.entries(PG).filter(([k,v])=>!q||",
        "pg=Object.entries(PG).filter(([k])=>$(k)).filter(([k,v])=>!q||",
        "Ctrl+K must not offer a page that is not built — 05b §5, 'never show an empty page'",
    ),
    (
        None,
        "let RUNS=[],DESK=[],cur=0,O=null,oh=-1;",
        "let RUNS=[],DESK=[],cur=0,O=null,oh=-1;let META=null;",
        "META carries what Python computed for the page as a whole, and has to be declared "
        "beside RUNS and DESK rather than in the additions at the end: the room's before/after "
        "ring reads it, and that code runs while the file is being evaluated",
    ),
    (
        None,
        "if(h==='researchdesk'){h='room';src='desk'}",
        "if(h==='researchdesk'){h='room';if(Array.isArray(DESK)&&DESK.length)src='desk'}",
        "the #researchdesk deep link must not select a source with no data behind it — with an "
        "empty desk.json the room opened on `DESK[dq].q` and threw",
    ),
    (
        "overview",
        "const SETS=[",
        "let SETS=[",
        "the Overview's three cards come from reports/m4_results.md and "
        "reports/third_dataset.md through Python (see setsFromMeta below); the prototype's "
        "arrays, which agree with the reports, stay as the fallback",
    ),
    (
        "lab",
        "const WG=[",
        "let WG=[",
        "the Lab's 'Was it worth it' breakdown is the frozen policy's own, read out of "
        "reports/third_dataset.md rather than copied into the page",
    ),
    (
        "lab",
        "if(v==='fan')$('lsay').textContent='Each line is one real run. "
        "The free scorer’s top suspect was the real mistake in only 11 of 181.';",
        "if(v==='fan')$('lsay').textContent=fanLine();",
        "05b §5.6 says to recompute this one from the database rather than quote it, and "
        "the recomputation does not give 11",
    ),
    (
        "blame",
        "if(!h)t='WebSurfer made 33 of the 184 mistakes. The strong model blamed it for only 3 "
        "of those, and blamed the Orchestrator for 28.';",
        "if(!h)t=webSurferLine();",
        "05b 5.3c: 'Recompute every number.' The prototype's opening sentence carries the A2 "
        "full-log counts (33 / 3 / 28) and the page opens on A4, where the same three are "
        "33 / 1 / 30. A sentence that does not move with the switch above it is wrong half "
        "the time",
    ),
    (
        "room",
        "$('ans').textContent=d.a;$('gold').textContent=d.c;",
        "$('ans').textContent=d.a==null?'not stored':d.a;"
        "$('gold').textContent=d.c==null?'not stored in the ledger':d.c;shelf(d);",
        "the gold answer was never written beside a ResearchDesk run, so the field says so "
        "instead of being blank, and the paragraph shelf is hidden when there are no paragraphs "
        "rather than drawn empty — 05b §7 'Missing data is named' and §4 'never a chart that "
        "shows no real data'",
    ),
    (
        "room",
        "const FX=[[41/120,'On 24 December only 41 of 120 runs searched the paragraphs. "
        "The rest answered from memory. The ten runs above are from this day.'],"
        "[174/178,'On 25 December 174 of 178 usable runs read a paragraph before answering.']];",
        "let FX=[[0,'Counting the sittings...'],[0,'Counting the sittings...']];"
        "const fxFromMeta=()=>{const DS=META&&META.desk_search;if(!DS)return;"
        "FX=[[DS.before.total?DS.before.searched/DS.before.total:0,"
        "`Before the fix: ${DS.before.searched} of ${DS.before.total} sittings asked for a "
        "paragraph. The rest answered from memory.`],"
        "[DS.after.total?DS.after.searched/DS.after.total:0,"
        "`After the fix: ${DS.after.searched} of ${DS.after.total} sittings read a paragraph "
        "before answering. The runs above are from this day.`]]};",
        "the before/after ring was two hard-coded ratios; both are now counted from the ledger "
        "the same way reports/researchdesk_search_audit.md counted them, so the page cannot "
        "drift from the report",
    ),
    (
        "router",
        "const GT=[",
        "let GT=[",
        "the Router page's figures come from reports/m4_exploratory.md through Python (see "
        "gtFromMeta below), so the page cannot drift from the report; the prototype's arrays, "
        "which were checked against the report and agree with it exactly, stay as the fallback "
        "for a page opened without meta.json",
    ),
)

# ruff: noqa: E501 - from here down the long lines are GENERATED JAVASCRIPT and CSS inside
# string literals. Wrapping them would change the bytes written to static/, which the test
# then compares byte for byte against a fresh build. A Python line-length rule must not
# reformat another language's output.

#: Appended after the prototype's own code, inside its block scope. Everything here is a thing
#: 05b asks for that the prototype does not have.
TAIL = """
/* ---------------------------------------------------------------- AgentDoctor additions.
   Not the prototype's code. Three things 05b asks for that the prototype does not have.
   Kept at the end, inside the prototype's own block scope, so nothing above is edited. */

/* 05b 5.3b and 5.3c: the "Full log" switch. The prototype draws every diagnosis from r.p, r.pa,
   r.c, r.ex and r.usd. Python sends those five keys TWICE - once as A4 on the filtered view,
   which is the frozen pipeline, and once as A2 on the full log - so the switch copies one block
   over the five keys and redraws. No drawing code changes, and nothing is recomputed in the page.
   The default is the FILTERED view, because that is the arm every number in the paper comes
   from; the full log is a thing you turn on and are told you turned on. */
/* The page an unknown hash lands on: the first one in the prototype's own menu order that this
   build actually has. Hard-coding 'overview' would send a two-page build to a page it does not
   have, and the sixth-version build order turns pages on one at a time. */
const HOME=Object.keys(PG).find(k=>$(k))||'diagnosis';

let LOGMODE='filt';
function applyLog(){RUNS.forEach(r=>{const b=r[LOGMODE];if(b)Object.assign(r,b)});
  /* The Blame page caches its threads in BT and rebuilds only when it is empty, so an
     arm change has to empty it. `[]` and not `null`: `flow` tests `BT.length`. */
  if(typeof BT!=='undefined')BT=[]}
function setLog(v){if(v===LOGMODE)return;LOGMODE=v;applyLog();
  document.querySelectorAll('#logsw button').forEach(b=>b.setAttribute('aria-pressed',b.dataset.v===v));
  document.querySelectorAll('.logtag').forEach(e=>{e.textContent=v==='full'?'Full log (A2)':'What the model saw (A4)';e.classList.toggle('warn',v==='full')});
  if(page==='diagnosis')openRun(cur,false);if(page==='blame'){blameData();flow(0,0)}if(page==='room')openRoom(false)}
document.querySelectorAll('#logsw').forEach(el=>{el.onclick=e=>{const b=e.target.closest('button');if(b)setLog(b.dataset.v)}});

/* 05b 5.2: the ResearchDesk source exists only if Python could rebuild it from the stored calls.
   An empty desk.json means the pills stay hidden rather than offering a source that is not there,
   and 05b 7's "Missing data is named" is honoured by saying what could not be rebuilt, in the
   place the rebuilt thing would have been. */
/* Everything that has to wait for meta.json, in one place, called once by the boot. Each piece
   guards on its own page being built, because PAGES decides which of them exist at all. */
function metaReady(){applyLog();upMax();
  if(typeof fxFromMeta==='function'){fxFromMeta();if(typeof fx==='function')fx()}
  gtFromMeta();setsFromMeta();deskReady()}

/* 05b 5.3d: "All numbers are the stored ones in reports/m4_exploratory.md, sections (d) and (g)."
   Python parses them out of the report; the page draws what it is given. */
function gtFromMeta(){if(typeof GT==='undefined'||!META||!META.gt||!META.gt.length)return;
  GT=META.gt;if(typeof gate0==='function'){gg=null;gate0()}}

function deskReady(){
  const ok=Array.isArray(DESK)&&DESK.length>0,p=$('src'),g=$('deskgap');
  if(p)p.hidden=!ok;if(!ok&&src==='desk')src='run';
  const gaps=(META&&META.desk_gaps)||[];
  if(g){g.hidden=!gaps.length;g.innerHTML=gaps.map(t=>`<p>${esc(t)}</p>`).join('')}}

/* 05b 5.1 and 5.6: the Overview's cards and the Lab's breakdown are the reports' own figures,
   parsed by Python. Applied once the data has arrived, like the Router's. */
function setsFromMeta(){if(typeof SETS==='undefined'||!META)return;
  /* MERGE, not replace: every NUMBER comes from the reports, and the three verdict sentences
     stay the prototype's wording. They are prose about what the numbers mean, and rewriting
     them from a table would lose the point each one is making. */
  if(META.overview&&META.overview.length)
    SETS=META.overview.map((m,i)=>Object.assign({},SETS[i]||{},m));
  if(typeof WG!=='undefined'&&META.worth&&META.worth.length)
    WG=META.worth.map(w=>[w.label,w.n,w.c,w.say]);
  if(typeof sim==='function'&&page==='overview')sim()}

/* 05b 5.6: "Its top suspect was the real mistake in 11 of 181 runs (RECOMPUTE from the
   database)." Recomputed - and it does not come to 11. The page says what was counted. */
function fanLine(){const s=META&&META.scorer_top1;
  if(!s)return 'Each line is one real run. All of them meet at the real mistake.';
  return `Each line is one real run. The free scorer’s top suspect was the real mistake in `
    +`only ${s.hits} of ${s.runs}.`}

/* 05b 5.3c: "Recompute every number." The Blame page's opening sentence is about WebSurfer, and
   it has to be counted from whichever arm the Full log switch is on - the prototype's wording is
   the A2 count and the page opens on A4. Counted from BT, which is built from the same r.ta and
   r.pa the threads are drawn from, so the sentence and the picture cannot disagree. */
function webSurferLine(){if(typeof BT==='undefined'||!BT.length)return '';
  const WS=BG.indexOf('WebSurfer');if(WS<0)return '';
  const mine=BT.filter(d=>d.a===WS),own=mine.filter(d=>d.b===WS).length,by={};
  mine.forEach(d=>{if(d.b!==WS)by[BG[d.b]]=(by[BG[d.b]]||0)+1});
  const top=Object.entries(by).sort((x,y)=>y[1]-x[1])[0];
  const arm=LOGMODE==='full'?'reading the full log':'reading what it was shown';
  return `WebSurfer made ${mine.length} of the ${BT.length} mistakes. The strong model, ${arm}, `
    +`blamed it for ${own} of those`+(top?`, and blamed the ${top[0]} for ${top[1]}.`:'.')}

/* 05b 4 forbids "a chart that shows no real data". The paragraph shelf has no data at all when
   the corpus was never written to the ledger, so the header, the cards and the "click any
   paragraph" hint are hidden rather than drawn empty. The gap note above them says why. */
function shelf(d){const has=Array.isArray(d.p)&&d.p.length>0;
  const x=$('deskx');if(!x)return;
  [x.firstElementChild,$('cards'),$('peek')].forEach(e=>{if(e)e.hidden=!has})}

/* ---------------------------------------------------------------- 05b 5.4: Upload.
   READ IN THE BROWSER (DEC-106). DEC-103 serves this page as static files, so Streamlit never
   sees a request from it and there is no endpoint an upload could be posted to. FileReader is
   therefore not a workaround - it is the only route that does not add a second server, and it has
   a property a server route does not: THE FILE NEVER LEAVES THE LAPTOP. Nothing here writes
   anywhere; the page has no POST, no database handle and no provider client.

   EVERY STRING FROM THE FILE REACHES THE SCREEN THROUGH textContent. 05b 9 asks that HTML in an
   uploaded file does not run, and the way to be sure is to have no path by which it could. */
/* META arrives with the fetch, long after this script is parsed, so the upload block is read
   LAZILY. Reading it into a const here gave an empty object and a $0.0000 price - the page
   looked right and priced nothing, which is the worst of both. */
const UP=()=>((typeof META!=='undefined'&&META&&META.upload)||{});
let UPRUN=null;
const upTxt=(id,s)=>{const e=$(id);if(e)e.textContent=s==null?'':String(s)};
function upSay(s,bad){const e=$('upsay');if(!e)return;e.textContent=s||'';
  e.classList.toggle('mock',!!bad)}
function upClear(){UPRUN=null;const r=$('upread');if(r)r.hidden=true}
/* Called from metaReady, not at parse time, for the same reason UP is a function. */
function upMax(){upTxt('upmax',((UP().max_bytes||2097152)/1048576).toFixed(0)+' MB')}

/* Refusals, 05b 5.4 and 9. Each one says what is wrong and what to do about it, in plain words,
   and none of them throws: a file a person chose by mistake is not an error condition. */
function upCheck(obj){
  if(obj===null||obj===undefined)return 'That file is empty. Choose a file with a run in it.';
  if(Array.isArray(obj)&&!obj.length)return 'That file holds an empty list. Choose a run.';
  const r=Array.isArray(obj)?obj[0]:obj;
  if(typeof r!=='object'||r===null)return 'That file is JSON, but not a run: it holds '
    +(Array.isArray(obj)?'a list of plain values':'a single value')+' rather than an object.';
  const raw=r.s||r.steps||r.history||r.trajectory;
  if(raw===undefined)return 'No steps in that file. A run needs a "steps" list (our export) or a '
    +'"history" list (the Who&When format).';
  if(!Array.isArray(raw))return 'The steps field is a '+typeof raw+', not a list.';
  if(!raw.length)return 'That run has no steps in it.';
  for(let i=0;i<raw.length;i++){const e=raw[i];
    if(typeof e!=='object'||e===null){
      if(!Array.isArray(raw[i])&&typeof raw[i]!=='string')
        return 'Step '+(i+1)+' is a '+typeof e+', not a step.'}}
  return ''}

/* Our own export and the Who&When format, normalised to the shape the Diagnosis page already
   draws. Anything the file does not carry is left out rather than invented. */
function upNorm(obj,name){
  const r=Array.isArray(obj)?obj[0]:obj,out={id:'upload',q:'',s:[],mock:true,set:'upload'};
  const raw=r.s||r.steps||r.history||r.trajectory||[];
  out.q=String(r.q||r.question||r.task||name||'Uploaded run');
  out.s=raw.map((e,i)=>{
    if(Array.isArray(e))return [String(e[0]??'agent'),Number(e[1])||0,Number(e[2])||0,
      String(e[3]??'')];
    if(typeof e==='string')return ['agent',0,0,e];
    const who=e.name||e.agent||e.agent_id||e.role||('agent '+(i+1));
    const txt=e.content||e.output||e.text||e.message||'';
    return [String(who),Math.ceil(String(txt).length/4),0,String(txt)]});
  /* Who&When carries its own answer. Kept as the file's own claim and never as ours. */
  const step=r.t??r.mistake_step,who=r.ta??r.mistake_agent;
  if(step!==undefined&&step!==null&&isFinite(Number(step)))out.t=Math.max(1,Number(step)+ (r.t!==undefined?0:1));
  if(who)out.ta=String(who);
  if(r.tr||r.mistake_reason)out.tr=String(r.tr||r.mistake_reason);
  return out}

/* 05b 5.4: "Show the reading result before any cost: steps, agents, problems found." */
function upProblems(run){const p=[];
  const blank=run.s.filter(s=>!s[3].trim()).length;
  if(blank)p.push(blank+' of '+run.s.length+' steps have no text in them.');
  const noname=run.s.filter(s=>!s[0]||/^agent( [0-9]+)?$/.test(s[0])).length;
  if(noname)p.push(noname+' steps name no agent, so they are listed as "agent".');
  if(run.t===undefined)p.push('The file carries no answer of its own, so there is nothing to '
    +'score this against.');
  const cap=UP().prompt_cap_tokens||0,tok=run.s.reduce((a,s)=>a+s[1],0);
  if(cap&&tok>cap)p.push('About '+tok.toLocaleString()+' tokens, over the frozen '
    +cap.toLocaleString()+'-token cap: a real run would be trimmed, which changes the question.');
  return p}

function upPrice(run){
  const u=UP(),tok=run.s.reduce((a,s)=>a+s[1],0),cap=u.prompt_cap_tokens||tok,
    inTok=Math.min(tok,cap),outTok=u.output_tokens||0,
    usd=inTok/1e6*(u.input_per_1m||0)+outTok/1e6*(u.output_per_1m||0);
  return {tok:inTok,usd:usd}}

function upShow(run,name){
  UPRUN=run;
  const f=$('upfacts');if(f){f.textContent='';
    const add=(k,v)=>{const dt=document.createElement('dt'),dd=document.createElement('dd');
      dt.textContent=k;dd.textContent=v;f.append(dt,dd)};
    add('File',name);
    add('Steps',String(run.s.length));
    const who=[...new Set(run.s.map(s=>s[0]))];
    add('Agents',String(who.length));
    add('Its own answer',run.t===undefined?'none in the file'
      :'step '+run.t+(run.ta?' by '+run.ta:''));
    $('upagents').textContent='Agents read: '+who.join(', ')}
  const probs=upProblems(run),box=$('upprob');
  if(box){box.textContent='';
    if(probs.length){const h=document.createElement('p');h.className='soft';
      h.textContent='Problems found while reading it:';const ul=document.createElement('ul');
      probs.forEach(t=>{const li=document.createElement('li');li.textContent=t;ul.append(li)});
      box.append(h,ul)}
    else{const ok=document.createElement('p');ok.className='soft';
      ok.textContent='Nothing looked wrong while reading it.';box.append(ok)}}
  const pr=upPrice(run),u=UP();
  upTxt('upcost','About $'+pr.usd.toFixed(4)+' at list price — tokens times public price, '
    +pr.tok.toLocaleString()+' in'+(u.output_tokens?' and '+u.output_tokens+' out':'')
    +' on '+(u.cheap_model||'the cheap model')+'.');
  upTxt('upoff',u.frozen?('Live calls are off until '+(u.spend_freeze_until||'the freeze lifts')
    +', so this button will show an example answer and spend nothing.')
    :'Live calls are off on this page: it shows an example answer and spends nothing.');
  $('upread').hidden=false;
  upSay('Read '+run.s.length+' steps. Nothing has been sent anywhere.')}

function upFile(file){
  if(!file)return;
  const max=UP().max_bytes||2097152;
  if(file.size===0)return upSay('That file is empty (0 bytes).',true),upClear();
  if(file.size>max)return upSay('That file is '+(file.size/1048576).toFixed(1)+' MB, over the '
    +(max/1048576).toFixed(0)+' MB this page reads. Upload one run rather than a whole dataset.',
    true),upClear();
  const fr=new FileReader();
  fr.onerror=()=>{upSay('That file could not be read.',true);upClear()};
  fr.onload=()=>{let obj;
    try{obj=JSON.parse(String(fr.result))}
    catch(err){upSay('That file is not JSON. The reader stopped at: '+String(err.message||err),
      true);return upClear()}
    const bad=upCheck(obj);
    if(bad){upSay(bad,true);return upClear()}
    upShow(upNorm(obj,file.name),file.name)};
  fr.readAsText(file)}

/* The mocked answer. It blames the FIRST step, always, and says so - 05b 5.4's "mocked answers"
   with the one property that matters: a reader must not be able to mistake it for a result. */
function upDiagnose(){if(!UPRUN)return;
  const pr=upPrice(UPRUN),r=Object.assign({},UPRUN,{
    p:1,pa:UPRUN.s[0][0],c:0,usd:0,cheap_usd:0,ti:pr.tok,to:UP().output_tokens||0,
    ex:'Example answer. No model was called. This placeholder always blames the first step, so it '
      +'is not a diagnosis of anything: it exists to show where a real answer would appear.',
    labels_open:false,router:0,cheap_step:1,cheap_full_step:1});
  r.filt=r.full={p:r.p,pa:r.pa,c:r.c,ex:r.ex,usd:r.usd};
  const at=RUNS.findIndex(x=>x.id==='upload');
  if(at>=0)RUNS[at]=r;else RUNS.push(r);
  cur=RUNS.findIndex(x=>x.id==='upload');gone=0;
  location.hash='diagnosis'}

/* The banner on the Diagnosis page, shown whenever the open run is an uploaded one. Wrapped
   around the prototype's own openRun rather than edited into it. */
function upBanner(){const e=$('upmock');if(e)e.hidden=!(RUNS[cur]&&RUNS[cur].mock)}
if(typeof openRun==='function'){const _openRun=openRun;
  openRun=function(...a){_openRun(...a);upBanner()}}

if($('upload')){
  PG.upload=['Upload a run','Read a run of your own and see where a diagnosis would appear. '
    +'The file is read in this browser and goes nowhere else. No model is called: the answer is '
    +'an example, and it says so.'];
  const drop=$('updrop'),input=$('upfile');
  if(input)input.onchange=e=>upFile(e.target.files&&e.target.files[0]);
  if(drop){['dragenter','dragover'].forEach(n=>drop.addEventListener(n,e=>{e.preventDefault();
    drop.classList.add('over')}));
    ['dragleave','drop'].forEach(n=>drop.addEventListener(n,()=>drop.classList.remove('over')));
    drop.addEventListener('drop',e=>{e.preventDefault();
      upFile(e.dataTransfer&&e.dataTransfer.files&&e.dataTransfer.files[0])})}
  const go=$('upgo');if(go)go.onclick=upDiagnose}

/* 05b 9 asks for at least 30 frames per second. OFF unless the address carries `?fps=1`, so it
   draws nothing and registers nothing when it is not asked for.

   WHY IT SHOWS TWO NUMBERS. Chrome throttles requestAnimationFrame to about ONE frame a second
   whenever the browser window is occluded by another window - and it does that while
   document.hidden stays false and document.hasFocus() stays true, so a script cannot tell "this
   page is slow" from "this window is behind something". Measured on 27 Dec 2026: 1015.7 ms
   between frames, which is the 1 Hz floor and not a property of the page. So the meter reports
   the frames actually presented AND the time the page's own per-frame work takes, which is never
   throttled. With the window in front the two agree; behind, only the second is honest. */
if(/[?&]fps=1\\b/.test(location.search)){const el=document.createElement('div');el.id='fps';
  el.setAttribute('role','status');document.body.appendChild(el);el.textContent='measuring...';
  const raf=window.requestAnimationFrame.bind(window);let gaps=[],work=[],lastT=performance.now();
  window.requestAnimationFrame=cb=>raf(ts=>{const a=performance.now();gaps.push(a-lastT);lastT=a;cb(ts);work.push(performance.now()-a)});
  const mid=a=>a.length?a.slice().sort((x,y)=>x-y)[Math.floor(a.length/2)]:0;
  setInterval(()=>{if(!gaps.length)return;const g=mid(gaps),w=mid(work),f=g?1000/g:0;
    el.style.color=f<30?'var(--rose)':'var(--sage)';
    el.textContent=`${f.toFixed(1)} fps presented - ${w.toFixed(1)} ms of work a frame (${(w?1000/w:0).toFixed(0)} fps if nothing throttles it)`+(g>500?' - WINDOW IS OCCLUDED: Chrome is capping this at 1 fps':'');
    gaps=[];work=[]},2000)}
"""

HEADER = """\
/* AgentDoctor dashboard.
 *
 * GENERATED by scripts/build_dashboard_js.py from the prototype in
 * data/exports/frontend_prototype/index.html. Do not edit by hand: tests/test_dashboard.py
 * regenerates this file and fails if it differs, which is what keeps "we reused the prototype"
 * a checkable claim rather than a comment.
 *
 * Sections taken from the prototype, in its own order and unchanged:
%(kept)s *
 * Changed, and only this:
%(patched)s *
 * Then appended: the "Full log" switch and the ResearchDesk availability check, which 05b asks
 * for and the prototype does not have.
 */
"""

CSS_HEADER = """\
/* AgentDoctor dashboard styles.
 *
 * GENERATED by scripts/build_dashboard_js.py: the prototype's own <style> block, with ONE change
 * - the @font-face url gains the fonts/ prefix, because the font and its licence live in
 * static/fonts/ rather than beside index.html. 05b section 5 says that where this stylesheet and
 * the prototype differ on looks, the prototype wins, so nothing else moved.
 *
 * Hanken Grotesk is bundled under the SIL Open Font License; see static/fonts/OFL-hanken.txt.
 */
"""

#: Added after the prototype's styles. Only rules for markup the prototype does not have.
CSS_TAIL = """
/* ---------------------------------------------------------------- AgentDoctor additions. */
#logsw{display:flex;gap:4px;background:var(--lift);border-radius:999px;padding:3px}
#logsw button{min-height:34px;padding:0 14px;border-radius:999px;color:var(--soft);font-size:14px}
#logsw button[aria-pressed=true]{background:var(--ink);color:#150e12}
.logtag{font-size:13px;color:var(--soft)}
.logtag.warn{color:var(--sand)}
#deskgap{max-width:62ch;color:var(--soft);font-size:15px;padding:10px 4px;border-top:1px solid var(--line)}
#deskgap p{margin:6px 0}
#fps{position:fixed;right:10px;bottom:10px;z-index:99;padding:8px 12px;border-radius:12px;
  background:#1b1318f2;border:1px solid var(--line);color:var(--soft);font-size:14px;
  pointer-events:none}
/* 05b 5.4: Upload. No new look - the drop zone is the existing .glass card, the facts are the
   existing .facts list, and the only new rules are the dashed edge that says "drop here" and the
   colour that says "this answer is an example". */
.upwrap{max-width:70ch;display:flex;flex-direction:column;gap:14px;padding:4px}
.up{border:1px dashed var(--line);padding:18px;border-radius:16px}
.up.over{border-color:var(--ink);background:var(--lift)}
.up p{margin:6px 0}
#upfile{color:var(--soft);font:inherit}
.upnote{margin:10px 0;font-size:16px;color:var(--soft);max-width:70ch}
.upnote.mock{color:var(--sand);border-left:3px solid var(--sand);padding-left:10px;
  font-weight:420}
#upmock{margin:10px 16px}
#upprob ul{margin:6px 0 0 18px;color:var(--sand)}
#upprob li{margin:3px 0}
#upfacts{display:grid;grid-template-columns:auto 1fr;gap:4px 14px;margin:8px 0}
#upfacts dt{color:var(--soft)}
"""


def split_sections(script: str) -> list[tuple[str, str]]:
    """The script as `(section name, body)` pairs, in the prototype's own order."""
    marker = re.compile(r"^/\* (.+?) \*/\s*$", re.MULTILINE)
    out: list[tuple[str, str]] = []
    matches = list(marker.finditer(script))
    if not matches:
        raise SystemExit("the prototype's script has no /* section */ headers to cut on")
    preamble = script[: matches[0].start()].strip("\n")
    if preamble:
        out.append(("", preamble))
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(script)
        out.append((match.group(1), script[match.start() : end].rstrip("\n")))
    return out


def build_js() -> str:
    text = PROTOTYPE.read_text(encoding="utf-8")
    start = text.rindex(SCRIPT_START) + len(SCRIPT_START)
    end = text.rindex(SCRIPT_END)
    script = text[start:end].strip("\n")

    # The prototype wraps its script in one `{ ... }` block, which is what keeps its names off
    # `window`. Unwrap it, so the tail below lands inside the same scope, and put it back after.
    body = script
    opened = body.startswith("{") and body.rstrip().endswith("}")
    if opened:
        body = body[1:].rstrip()[:-1]

    found = split_sections(body)
    names = [name for name, _ in found]
    expected = [name for name, _keep, _why in SECTIONS]
    if names != expected:
        raise SystemExit(
            "the prototype's sections changed.\n"
            f"  prototype: {names}\n"
            f"  expected : {expected}\n"
            "Update SECTIONS to match, keeping its order, before rebuilding."
        )

    # `page is None` means shared code every page needs; a named page is included only when it is
    # built. Both halves matter: dropping a shared section breaks everything, and keeping an
    # unbuilt page's section leaves draw calls pointing at markup that is not there.
    wanted = {name for name, page, _why in SECTIONS if page is None or page in PAGES}
    by_name = dict(found)

    # Statements a built page needs out of a section that is otherwise left out. Taken by name,
    # and inserted before the sections, so a definition is in scope wherever it is called from.
    extras: list[str] = []
    for section, prefix, needed_by, why in EXTRAS:
        if needed_by not in PAGES or section in wanted:
            continue
        if section not in by_name:
            raise SystemExit(f"extra {why!r} names a section the prototype does not have")
        lines = [ln for ln in by_name[section].splitlines() if ln.startswith(prefix)]
        if len(lines) != 1:
            raise SystemExit(
                f"extra {why!r}: {prefix!r} matched {len(lines)} lines in {section!r}, expected 1"
            )
        extras.append(f"/* from the prototype's {section!r} section: {why} */\n{lines[0]}")

    kept = "\n".join(extras + [chunk for name, chunk in found if name in wanted])

    for page, old, new, why in PATCHES:
        if page is not None and page not in PAGES:
            continue
        if kept.count(old) != 1:
            raise SystemExit(f"patch {why!r} matched {kept.count(old)} times, expected exactly 1")
        kept = kept.replace(old, new)

    header = HEADER % {
        "kept": "".join(
            f" *   - {name or '(preamble)'}: {why}\n"
            for name, page, why in SECTIONS
            if page is None or page in PAGES
        ),
        "patched": "".join(
            f" *   - {why}\n" for page, _o, _n, why in PATCHES if page is None or page in PAGES
        ),
    }
    return header + "{\n" + kept + "\n" + TAIL + "\n}\n"


#: 05b §5.4's Upload page, written here because the prototype has no Upload page at all.
#:
#: **Every piece of text from the uploaded file reaches the screen through `textContent`**, never
#: through `innerHTML`: 05b §9 asks that HTML in an uploaded file does not run, and the way to be
#: sure of that is to have no path by which it could. The markup below is therefore empty of
#: content — the script fills the nodes it names.
UPLOAD_MAIN = (
    '<main id="upload" hidden><div class="full"><div class="upwrap">'
    '<div class="glass up" id="updrop" role="group" aria-labelledby="uplead">'
    '<p id="uplead"><strong>Drop a run here, or choose a file.</strong></p>'
    '<p class="soft">A JSON file, up to <span id="upmax"></span>. Our own export, or the '
    'Who&amp;When format. <a id="upsample" href="sample_upload.json" download>Download a small '
    "example</a> — we wrote that one, so it carries no benchmark text.</p>"
    '<p><input id="upfile" type="file" accept="application/json,.json" '
    'aria-label="Choose a JSON file"></p></div>'
    '<p class="upnote" id="upsay" role="status"></p>'
    '<div id="upread" hidden>'
    '<p class="upnote mock">Example answer. No model was called.</p>'
    '<dl class="facts" id="upfacts"></dl>'
    '<p class="soft" id="upagents"></p>'
    '<div id="upprob"></div>'
    '<p class="ctl"><button id="upgo">Diagnose with the cheap model</button> '
    '<span class="logtag" id="upcost"></span></p>'
    '<p class="soft" id="upoff"></p>'
    "</div></div></div></main>"
)

#: Markup the prototype does not have, inserted where it belongs. Each is a thing 05b asks for.
HTML_INSERTS: tuple[tuple[str, str, str], ...] = (
    (
        '<button id="mo">',
        '<div id="logsw" role="group" aria-label="Which log the model read">'
        '<button data-v="filt" aria-pressed="true">What the model saw</button>'
        '<button data-v="full" aria-pressed="false">Full log</button></div>'
        '<button id="mo">',
        '05b 5.3b and 5.3c: the "Full log" switch, in the top bar so it is the same control on '
        'every page that has two arms to choose between',
    ),
    (
        '<div id="deskx">',
        '<div id="deskgap" hidden></div><div id="deskx">',
        '05b 7: "Missing data is named." Anything Python could not rebuild from the stored calls '
        'is said here, in the place the rebuilt thing would have been',
    ),
    (
        "</nav></aside>",
        '<a href="#upload"><svg viewBox="0 0 24 24" aria-hidden="true">'
        '<path d="M12 16V4M8 8l4-4 4 4M4 16v3a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-3"/></svg>'
        "Upload</a></nav></aside>",
        "05b 5.4: the Upload page's menu link. The prototype has no Upload page at all, so its "
        "link, its <main> and its script are all additions rather than slices",
    ),
    (
        '<p id="load" class="soft">Loading runs</p>',
        UPLOAD_MAIN + '\n<p id="load" class="soft">Loading runs</p>',
        "05b 5.4: the Upload page itself. Written here because the prototype does not have it",
    ),
    (
        '<main id="diagnosis" hidden>',
        '<main id="diagnosis" hidden><p id="upmock" class="upnote mock" role="status" hidden>'
        "Example answer. No model was called.</p>",
        "05b 5.4: the banner the Diagnosis page shows while an uploaded run is open. A mocked "
        "answer must never look like a measured one",
    ),
)

#: What a page's `<main>` and its sidebar link look like, so both can be filtered by PAGES.
MAIN_RE = re.compile(r'<main id="(\w+)"[^>]*>.*?</main>', re.DOTALL)
NAVLINK_RE = re.compile(r'<a href="#(\w+)">.*?</a>', re.DOTALL)


def build_html() -> str:
    text = PROTOTYPE.read_text(encoding="utf-8")
    body = text[text.index("<body>") + len("<body>") : text.rindex('<script src="room.js">')]

    found = {m.group(1) for m in MAIN_RE.finditer(body)}
    linked = {m.group(1) for m in NAVLINK_RE.finditer(body)}
    missing = set(PAGES) - found
    if missing:
        raise SystemExit(f"PAGES names no <main> in the prototype: {sorted(missing)}")
    if found != linked:
        raise SystemExit(
            f"the prototype's <main> ids and sidebar links disagree: {sorted(found ^ linked)}"
        )

    # 05b §5 / TASK 5: an unfinished page is neither shown nor linked. Both are removed, because a
    # link to a missing <main> is a dead link and a <main> with no link is unreachable markup.
    body = MAIN_RE.sub(lambda m: m.group(0) if m.group(1) in PAGES else "", body)
    body = NAVLINK_RE.sub(lambda m: m.group(0) if m.group(1) in PAGES else "", body)

    for anchor, replacement, why in HTML_INSERTS:
        if body.count(anchor) != 1:
            raise SystemExit(f"insert {why!r} matched {body.count(anchor)} anchors, expected 1")
        body = body.replace(anchor, replacement)

    notes = "".join(f"     - {why}\n" for _a, _r, why in HTML_INSERTS)
    skipped = [name for name in sorted(found) if name not in PAGES]
    head = [
        "<!DOCTYPE html>",
        '<html lang="en"><head><meta charset="utf-8">',
        "<title>AgentDoctor</title>",
        '<link rel="icon" href="data:,">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">',
        '<link rel="stylesheet" href="app.css">',
        "</head><body>",
        "<!-- GENERATED by scripts/build_dashboard_js.py from",
        "     data/exports/frontend_prototype/index.html. Do not edit by hand.",
        "",
        f"     Pages built: {', '.join(PAGES)}.",
        f"     Pages left out of the markup AND the menu: {', '.join(skipped) or 'none'}",
        "     (05b section 5: never show an empty page).",
        "",
        "     Added to the prototype's markup:",
        notes.rstrip("\n"),
        "",
        "     The stylesheet and the script moved out of the file, which is the only other",
        "     structural change: Streamlit serves them from static/ as their own files,",
        "     which is what DEC-103 settled. -->",
    ]
    tail = [
        '<script src="room.js"></script>',
        '<script src="app.js"></script>',
        "</body></html>",
    ]
    return "\n".join(head) + "\n" + body.strip("\n") + "\n" + "\n".join(tail) + "\n"


def build_css() -> str:
    text = PROTOTYPE.read_text(encoding="utf-8")
    start = text.index("<style>") + len("<style>")
    end = text.index("</style>")
    css = text[start:end].strip("\n")
    old = 'src:url(hanken.woff2) format("woff2")'
    if css.count(old) != 1:
        raise SystemExit("could not find the single @font-face url to re-point at fonts/")
    css = css.replace(old, 'src:url(fonts/hanken.woff2) format("woff2")')
    return CSS_HEADER + css + "\n" + CSS_TAIL


def main() -> int:
    if not PROTOTYPE.exists():
        print(f"no prototype at {PROTOTYPE}; nothing to build", file=sys.stderr)
        return 1
    STATIC.mkdir(parents=True, exist_ok=True)
    built = (("index.html", build_html()), ("app.js", build_js()), ("app.css", build_css()))
    for name, text in built:
        (STATIC / name).write_text(text, encoding="utf-8", newline="\n")
        print(f"wrote {STATIC / name} ({len(text)} chars)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
