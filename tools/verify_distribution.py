"""Validate public wheel/sdist and actually install each into new out-of-tree venvs."""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile

VERSION="1.0.0rc1"
ROOT=Path(__file__).resolve().parents[1]
REQUIRED={"frontreviewer/cli.py","frontreviewer/assets.py","frontreviewer/js/parse_static.cjs",
          "frontreviewer/js/package.json","frontreviewer/web/contract_probe.js",
          "frontreviewer/web/state_adapter_runner.js","frontreviewer/web/value_validation.js"}

def run(args, *, cwd=None, env=None):
    subprocess.run([str(x) for x in args],cwd=cwd,env=env,check=True,timeout=300)

def verify_names(wheel,sdist):
    with zipfile.ZipFile(wheel) as z:
        if z.testzip() is not None:
            raise ValueError("Wheel integrity check failed")
        names=set(z.namelist())
        if not REQUIRED<=names: raise ValueError("Missing wheel assets: "+str(REQUIRED-names))
        if any(not n.startswith(("frontreviewer/","frontreviewer-"+VERSION+".dist-info/")) for n in names):
            raise ValueError("Unexpected wheel member")
        for n in names:
            if n.startswith("frontreviewer/") and (n.endswith(".html") or "node_modules/" in n or "__pycache__/" in n):
                raise ValueError("Unexpected package source")
    with tarfile.open(sdist,"r:gz") as t:
        allowed={"frontreviewer","frontreviewer.egg-info","web","examples","tests","integration_tests","tools",
                 "README.md","CHANGELOG.md","LICENSE","MANIFEST.in","pyproject.toml","requirements.txt",
                 "requirements-browser.txt","PKG-INFO","setup.cfg"}
        for m in t.getmembers():
            parts=PurePosixPath(m.name).parts
            if not parts or parts[0]!="frontreviewer-"+VERSION or ".." in parts or m.issym() or m.islnk():
                raise ValueError("Unexpected sdist path")
            if len(parts)>1 and parts[1] not in allowed and not (parts[1].startswith("docs-") and parts[1].endswith(".md")):
                raise ValueError("Unexpected sdist member: "+m.name)
            if m.name.endswith(".html") or "node_modules/" in m.name or "__pycache__/" in m.name:
                raise ValueError("Unexpected sdist source")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dist",type=Path,required=True)
    p.add_argument("--principia-wheel",type=Path,required=True)
    p.add_argument("--no-build-isolation",action="store_true")
    a=p.parse_args()
    wheel=a.dist.resolve()/f"frontreviewer-{VERSION}-py3-none-any.whl"
    sdist=a.dist.resolve()/f"frontreviewer-{VERSION}.tar.gz"
    verify_names(wheel,sdist)
    env=os.environ.copy();env.pop("PYTHONPATH",None);env["PYTHONUTF8"]="1"
    with tempfile.TemporaryDirectory(prefix="frontreviewer-distribution-") as tmp:
        tmp=Path(tmp)
        rebuilt=tmp/"rebuilt";rebuilt.mkdir()
        args=[sys.executable,"-m","pip","wheel","--no-deps","--wheel-dir",rebuilt,sdist]
        if a.no_build_isolation:args.insert(4,"--no-build-isolation")
        run(args,cwd=tmp,env=env)
        candidate=rebuilt/wheel.name
        verify_names(candidate,sdist)
        for label,artifact in (("wheel",wheel),("sdist-rebuilt",candidate)):
            work=tmp/label;work.mkdir()
            venv=work/"venv"
            run([sys.executable,"-m","venv",venv],cwd=work,env=env)
            py=venv/("Scripts/python.exe" if os.name=="nt" else "bin/python")
            run([py,"-m","pip","install","--no-index",a.principia_wheel.resolve(),artifact],cwd=work,env=env)
            run([py,"-m","pip","check"],cwd=work,env=env)
            smoke=work/"smoke.py";shutil.copyfile(ROOT/"integration_tests/installed_package_smoke.py",smoke)
            run([py,smoke],cwd=work,env=env)
    print(json.dumps({"status":"PASS","tested":["wheel","sdist-rebuilt"],"version":VERSION,
                     "sha256":{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (wheel,sdist)}}))
if __name__=="__main__":main()
