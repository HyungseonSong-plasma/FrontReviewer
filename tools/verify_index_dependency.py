"""Compare the registry wheel to the reviewed Principia build without executing it."""
from email.parser import BytesParser
from pathlib import Path,PurePosixPath
from zipfile import ZipFile
import argparse,hashlib,json

def checked(p):
    with ZipFile(p) as z:
        names=z.namelist()
        if len(set(names))!=len(names) or z.testzip() is not None:
            raise ValueError("Duplicate or corrupt wheel members")
        metadata=[n for n in names if n.endswith(".dist-info/METADATA")]
        if len(metadata)!=1:raise ValueError("Invalid metadata roster")
        base=metadata[0].rsplit("/",1)[0]
        if any(not (n.startswith("principia/") or n.startswith(base+"/")) or
               PurePosixPath(n).is_absolute() or ".." in PurePosixPath(n).parts or "\\" in n for n in names):
            raise ValueError("Unexpected wheel path")
        m=BytesParser().parsebytes(z.read(metadata[0]))
        if m["Name"]!="principia-core" or m["Version"]!="1.0.0" or m["License-Expression"]!="MIT" or m["Requires-Python"]!=">=3.10" or m.get_all("Requires-Dist"):
            raise ValueError("Unexpected Principia distribution metadata")
        payload={n:hashlib.sha256(z.read(n)).hexdigest() for n in names if n.startswith("principia/") and not n.endswith("/")}
        if not payload:raise ValueError("Missing Principia package code")
        for name in ("licenses/LICENSE","entry_points.txt","WHEEL"):
            if name!="WHEEL":payload["metadata/"+name]=hashlib.sha256(z.read(base+"/"+name)).hexdigest()
        return payload

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("reviewed",type=Path);p.add_argument("registry",type=Path)
    a=p.parse_args()
    if checked(a.reviewed)!=checked(a.registry):raise SystemExit("Index wheel is not equivalent to reviewed Principia code and license")
    print(json.dumps({"status":"PASS","principia_version":"1.0.0","registry_wheel_sha256":hashlib.sha256(a.registry.read_bytes()).hexdigest(),"boundary":"Code, license, CLI entry point and selected package metadata equivalence; publisher ownership must be verified separately."}))
