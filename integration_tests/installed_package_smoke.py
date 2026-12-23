"""Out-of-tree smoke of an installed distribution (public mock only)."""
import importlib.metadata as md
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import sysconfig

import frontreviewer
from frontreviewer.assets import web_asset
from frontreviewer.dependency_discovery import discover_dependencies
from frontreviewer.runtime_probe import run_probes
from frontreviewer.adapter_binding import compile_state_adapter,state_driver

def require(x, message):
    if not x:
        raise RuntimeError(message)

version = "1.0.0rc1"
pkg = Path(frontreviewer.__file__).resolve().parent
require(pkg.is_relative_to(Path(sys.prefix).resolve()), "not imported from installed environment")
require(frontreviewer.__version__ == md.version("frontreviewer") == version, "version drift")
require(md.version("principia-core") == "1.0.0rc1", "inference dependency version")
for asset in ("contract_probe.js","state_adapter_runner.js","value_validation.js"):
    require(web_asset(asset).parent == pkg / "web", "unbundled or wrong web asset")
require((pkg/"js"/"parse_static.cjs").is_file(), "missing static parser")
cli = Path(sysconfig.get_path("scripts")) / ("frontreviewer.exe" if os.name=="nt" else "frontreviewer")
def run(*args, codes=(0,)):
    result = subprocess.run([str(cli),*args], text=True, capture_output=True,
                            encoding="utf8", errors="replace", timeout=60)
    require(result.returncode in codes, f"{args}: code {result.returncode}: {result.stdout} {result.stderr}")
    return result.stdout
require(run("--version").strip()==version, "console version")
for command in ("specify","review","refine","browser","contract","dependencies","parity"):
    require("usage:" in run(command,"--help").lower(), f"missing {command} help")
brief=Path("brief.txt");brief.write_text("Build a page to approve or reject expense claims.",encoding="utf8")
html=Path("draft.html")
html.write_text('<main><h1>Record review</h1><button id="select">Select</button></main><script>let active=0;document.getElementById("select").onclick=()=>{active=1}</script>',encoding="utf8")
run("specify","--brief",str(brief),"--out","specification.json")
require("generation_handoff" in json.loads(Path("specification.json").read_text(encoding="utf8")), "missing generation handoff")
run("review",str(html),"--brief",str(brief),"--out","review.json","--dependency-parser","off",codes=(1,2))
require("release_gate" in json.loads(Path("review.json").read_text(encoding="utf8")), "missing review gate")
run("refine","start","--brief-file",str(brief),"--out","session.json","--request","request.json")
require("request_sha256" in json.loads(Path("request.json").read_text(encoding="utf8")), "missing host request")
require(shutil.which("node"), "Node required for distribution JS smoke")
dep=discover_dependencies(html.read_text(encoding="utf8"),parser_mode="node_internal")
require(dep["scripts"][0]["status"]=="PARSED", f"installed AST helper did not parse: {dep['parser_status']}")
cases=[{"kind":"value","name":"integer","value":"3","schema":{"kind":"number","integer":True,"min":2}},
       {"kind":"value","name":"invalid","value":"1","schema":{"kind":"number","integer":True,"min":2}}]
require(run_probes(cases)["mismatch_count"]==0,"installed JS parity failed")
script='<script id="core">const Core={make:()=>{const rows=[{key:"a",n:2}];let draft={n:2};return {view(){return {rows,selected:"a",draft}},edit(k,v){draft[k]=v},save(){rows[0].n=draft.n}}}};</script>'
request={"schema":"frontreviewer.state-adapter/0.1","script_ids":["core"],"factory":{"path":["Core","make"],"args":[]},"reader":"view",
         "actions":{"edit":{"method":"edit","args":[{"step":"field"},{"step":"value"}]},"commit":{"method":"save","args":[]}},
         "projection":{"selected":["selected"],"records":{"path":["rows"],"key":["key"]},"draft":["draft"]}}
driver=state_driver(script,compile_state_adapter(script,request),trusted=True)
trace=driver([{"op":"edit","field":"n","value":7},{"op":"commit"}])
require([x["records"]["a"]["n"] for x in trace]==[2,2,7],"installed state runner failed")
print(json.dumps({"status":"PASS","version":version,"python":sys.version.split()[0],"node_parser":dep.get("parser_version"),
                  "cli_commands":7,"installed_assets":4,"static_review":True,"host_handoff":True,
                  "js_parity":2,"trusted_state_runner":True,"browser":"separate actual Chromium CI"}))
