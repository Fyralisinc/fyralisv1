"""Shared offline stylesheet for the source connection product surface."""

SOURCE_ONBOARDING_CSS = """
:root{color-scheme:light;
--ink:#1c293b;
--muted:#65758b;
--line:#e1e7ef;

--accent:#4f46e5;
--canvas:#f5f7fb;
--surface:#fff}

*{box-sizing:border-box}
body{margin:0;
max-width:none;
padding:0;
background:var(--canvas);

color:var(--ink);
font:14px/1.65 ui-sans-serif,system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;

overflow-wrap:anywhere}
a{color:#4338ca;
text-underline-offset:3px}
a:hover{color:#312e81}

h1,h2,h3{color:var(--ink);
line-height:1.3;
letter-spacing:-.025em}
h1{font-size:28px;

margin:0 0 12px;
font-weight:700}
h2{font-size:18px;
margin:28px 0 12px}
h3{font-size:15px}

p{margin:0 0 16px}
ul,ol{padding-left:22px}
li{margin:7px 0}
code{font-size:12px;

background:#eef1f7;
padding:2px 5px;
border-radius:4px;
overflow-wrap:anywhere}

.brand{display:inline-flex;
align-items:center;
gap:10px;
text-decoration:none;
color:var(--ink);

font-size:20px;
font-weight:750;
letter-spacing:-.6px}
.brand-mark{display:grid;
place-items:center;

width:32px;
height:32px;
background:var(--accent);
color:white;
border-radius:9px;
font-size:19px}

.app-header{height:76px;
background:white;
border-bottom:1px solid var(--line);
display:flex;

align-items:center;
justify-content:space-between;
padding:0 max(24px,calc((100vw - 1180px)/2))}

.app-header .app-label{font-size:13px;
color:var(--muted)}
.app-main{max-width:1180px;
margin:40px auto;

padding:0 24px 64px}
.inventory{color:var(--muted);
margin-bottom:28px}

.source-grid{display:grid;
grid-template-columns:repeat(auto-fit,minmax(min(100%,320px),1fr));
gap:20px}

.card{background:white;
border:1px solid var(--line);
border-radius:14px;
padding:24px;

box-shadow:0 2px 4px #17233303;
display:flex;
flex-direction:column;
align-items:flex-start}

.card h2{margin:0 0 10px;
font-size:20px}
.card h3{font-size:12px;
letter-spacing:.04em;

text-transform:uppercase;
color:var(--muted)}
.card ul{font-size:13px;
color:var(--muted)}

.card .button{margin-top:auto}
.status,.status-pill{font-size:12px;
font-weight:650;
color:#4f46b7;

background:#eeedff;
border:1px solid #e2dfff;
border-radius:100px;
padding:4px 10px;
display:inline-block}

form{display:grid;
gap:16px;
max-width:760px;
margin:24px 0;
background:white;
border:1px solid var(--line);

border-radius:12px;
padding:24px}
label{display:grid;
gap:7px;
font-weight:600;
font-size:13px}

input:not([type=checkbox]):not([type=radio]):not([type=hidden]),select,textarea{display:block;
width:100%;

max-width:100%;
min-height:44px;
padding:10px 12px;
border:1px solid #cbd5e1;
border-radius:7px;

background:white;
color:var(--ink);
font:inherit;
font-weight:400}
textarea{min-height:110px}

input[type=checkbox],input[type=radio]{width:16px;
height:16px;
accent-color:var(--accent);
flex-shrink:0}

button,.button{display:inline-flex;
align-items:center;
justify-content:center;
width:max-content;

max-width:100%;
min-height:42px;
padding:10px 16px;
border:1px solid var(--accent);
border-radius:7px;

background:var(--accent);
color:white;
font:600 13px/1.4 ui-sans-serif,system-ui,sans-serif;

text-decoration:none;
cursor:pointer;
text-align:center;
box-shadow:0 1px 2px #14125512}

button:hover,.button:hover{background:#4338ca;
color:white}
button:disabled{opacity:.5;
cursor:default}

:focus-visible{outline:3px solid #a5b4fc;
outline-offset:3px}
.resource{display:flex;
align-items:center;

gap:10px;
font-weight:400}
.resource input{width:auto}
.error{padding:14px 16px;
background:#fff1f2;

border:1px solid #fecdd3;
border-radius:8px;
color:#9f1239}
.setup-note{background:#eef2ff;

border:1px solid #dfe4ff;
border-radius:9px;
padding:14px 18px;
color:#454478;
font-size:13px}

fieldset{min-width:0;
border:1px solid var(--line);
border-radius:9px;
padding:18px;
margin:16px 0;

background:white}
legend{padding:0 7px;
font-size:13px;
font-weight:650}
summary{cursor:pointer;

color:#4338ca;
font-weight:600;
padding:8px 0}
.grid{display:grid;

grid-template-columns:repeat(auto-fit,minmax(min(100%,240px),1fr));
gap:16px}

.onboarding-layout{min-height:100vh;
display:grid;
grid-template-columns:256px minmax(0,1fr)}

.setup-sidebar{background:white;
border-right:1px solid var(--line);
padding:28px 20px;
min-width:0}

.setup-progress{position:sticky;
top:28px}
.setup-progress .brand{margin:0 8px 30px}

.setup-progress .back-link{display:block;
font-size:12px;
color:var(--muted);
margin:0 10px 22px}

.setup-progress .eyebrow{font-size:11px;
letter-spacing:.09em;
text-transform:uppercase;

color:#8995a8;
margin:0 10px 12px;
font-weight:650}
.setup-progress ol{list-style:none;
padding:0;

margin:0 0 28px;
counter-reset:step;
display:grid;
gap:6px}
.setup-progress li{counter-increment:step;

display:flex;
align-items:center;
gap:11px;
padding:11px 10px;
margin:0;
border-radius:8px;

font-size:12px;
line-height:1.4;
color:var(--muted)}
.setup-progress li:before{content:counter(step);

width:23px;
height:23px;
flex-shrink:0;
border:1px solid #dbe2ed;
border-radius:50%;
display:grid;

place-items:center;
font-size:11px;
background:white;
color:#7c899e}
.setup-progress [aria-current=step]
{background:#eeedff;
color:#4338ca;
font-weight:650}
.setup-progress [aria-current=step]:before
{background:var(--accent);
border-color:var(--accent);
color:white}
.setup-progress li.completed
{color:#3c7668}
.setup-progress li.completed:before{background:#eff9f5;
border-color:#c6e7d9;
color:#28725d}

.setup-context{border-top:1px solid var(--line);
padding:18px 10px 0;
color:var(--muted);
font-size:12px}

.setup-context b{color:#41516b;
font-weight:600}
.setup-context p{margin-bottom:12px}

.setup-context a{font-size:12px}
.onboarding-workspace{min-width:0}
.workspace-header{height:76px;

padding:0 40px;
display:flex;
align-items:center;
justify-content:space-between;
gap:16px;

background:#ffffffbd;
border-bottom:1px solid var(--line);
font-size:12px;
color:var(--muted)}

.setup-content{max-width:1240px;
padding:36px 40px 72px;
margin:0 auto;
min-width:0}

.setup-content>main{padding:0;
border:0;
background:none}
.setup-content>p:first-child{font-size:12px}

.setup-columns{display:grid;
grid-template-columns:minmax(0,1.05fr) minmax(0,1fr);
gap:24px;

margin-top:28px;
align-items:start}
.setup-panel{background:white;
border:1px solid var(--line);

border-radius:13px;
padding:26px;
min-width:0;
box-shadow:0 2px 4px #17233303}

.setup-panel h2:first-child{margin-top:0}
.setup-panel p,.setup-panel li{font-size:13px}

.setup-panel form{padding:0;
border:0;
margin:20px 0;
background:none;
box-shadow:none}

.setup-connect{position:sticky;
top:24px}
.setup-connect>h2{font-size:17px}
.setup-connect>p{color:var(--muted)}

.setup-guide details{margin-top:20px;
border-top:1px solid var(--line);
padding-top:10px}

.setup-guide details p,.setup-guide details li{color:var(--muted);
font-size:12px}

.setup-content article,.setup-content .service{background:white;
border:1px solid var(--line);

border-radius:12px;
padding:24px;
margin-bottom:20px}

@media(min-width:1500px){.setup-content{padding-top:48px}
}

@media(max-width:1100px){.onboarding-layout{grid-template-columns:224px minmax(0,1fr)}

.setup-content{padding:28px 24px}
.workspace-header{padding:0 24px}
.setup-columns{grid-template-columns:1fr}

.setup-connect{position:static}
}

@media(max-width:700px){.onboarding-layout{display:block}
.setup-sidebar{border-right:0;

border-bottom:1px solid var(--line);
padding:18px 20px}
.setup-progress{position:static}

.setup-progress .brand{margin:0 0 12px}
.setup-progress .back-link{margin:0 0 12px}

.setup-progress .eyebrow,.setup-context{display:none}
.setup-progress ol{display:flex;

overflow-x:auto;
gap:8px;
padding:2px 0 8px;
margin:0}
.setup-progress li{flex:0 0 148px;
padding:10px;

font-size:11px}
.workspace-header{height:58px;
padding:0 20px}
.setup-content{padding:26px 20px 48px}

h1{font-size:25px}
.setup-panel{padding:20px}
.app-header{padding:0 20px}
.app-main{margin:28px auto;

padding:0 20px}
.app-header .app-label{display:none}
form{padding:20px}
}

"""
