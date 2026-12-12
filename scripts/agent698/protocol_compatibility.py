"""Read-only compatibility resolver for local ETHPQ research, not claim admission.

Keep the reviewed checker executable pinned. A rolling official protocol revision
may be used as context only when the complete ratchet tree, build inputs and
policy are byte-identical. Unknown or changed inputs fail closed.
"""
import json
import re
from .sources import get_json

ANCHOR="2721681181c33ead8a4f251b5c167d7055a16a0c"
PROTOCOL="MuncleUscles/pnp.fun"
TRACK="MuncleUscles/pq-ratchets"
POLICY="8f4edd4e8703549f8a25c23c5c75227e9e5bfccd456765f7288f408e7987a078"
POLICY_BLOB="36384732cbf484cd66e8088ef2cca0ee90c1cfda"
LEDGER="0xb8b9102Db3777C43113046E4470e33e5fa358A53"
INTAKE="0x6d9A06877068E63AaC42915d2D18Fa30109a7EfD"
CODE_HASH="8a843bb389bb19dfe9eab000a132934428b01ea2eeeeb9ea4e9d0c96bb347370"
IMAGE="ghcr.io/muncleuscles/open-math-ratchet-v1@sha256:71dc4879cd4f5615ee540b8b24b3653e59b26a71decb982d15d7528c8ccdaf10"
SHA=re.compile(r"[0-9a-f]{40}")
API="https://api.github.com/repos/"
RAW="https://raw.githubusercontent.com/"
class ReviewRequired(ValueError):pass

def require(condition,reason):
    if not condition:raise ReviewRequired(reason)
def sha(value):
    require(isinstance(value,str) and SHA.fullmatch(value),"invalid immutable Git object")
    return value
def tree(read,repo,tree_sha):
    obj=read(API+repo+"/git/trees/"+sha(tree_sha))
    require(isinstance(obj,dict) and obj.get("sha")==tree_sha and obj.get("truncated") is False,"incomplete Git tree")
    rows=obj.get("tree")
    require(isinstance(rows,list),"invalid tree entries")
    out={}
    for row in rows:
        require(isinstance(row,dict) and isinstance(row.get("path"),str) and row["path"] not in out,"ambiguous tree")
        out[row["path"]]=row
    return out
def entry(rows,name,kind,mode):
    row=rows.get(name,{})
    require(row.get("type")==kind and row.get("mode")==mode,"missing or nonregular protected path: "+name)
    return sha(row.get("sha"))
def root(read,repo,commit):
    obj=read(API+repo+"/git/commits/"+sha(commit))
    require(isinstance(obj,dict) and obj.get("sha")==commit,"unresolved pinned commit")
    return tree(read,repo,sha(obj.get("tree",{}).get("sha")))
def fingerprint(read,revision):
    rows=root(read,PROTOCOL,revision)
    github=tree(read,PROTOCOL,entry(rows,"github","tree","040000"))
    scripts=tree(read,PROTOCOL,entry(rows,"scripts","tree","040000"))
    # Protect the entire ratchet implementation, every target/reference,
    # container definition, build script and verifier entry point.
    return {"ratchet_tree":entry(rows,"ratchet","tree","040000"),
            "dockerfile":entry(github,"RatchetV1.Dockerfile","blob","100644"),
            "builder":entry(github,"build-ratchet-v1.sh","blob",github.get("build-ratchet-v1.sh",{}).get("mode") if github.get("build-ratchet-v1.sh",{}).get("mode") in ("100644","100755") else "100755"),
            "verifier":entry(scripts,"verify_ratchet.py","blob",scripts.get("verify_ratchet.py",{}).get("mode") if scripts.get("verify_ratchet.py",{}).get("mode") in ("100644","100755") else "100755")}

def resolve(read=get_json):
    # Fetch one immutable configuration snapshot; avoid mixed main revisions.
    ref=read(API+TRACK+"/git/ref/heads/main")
    require(ref.get("ref")=="refs/heads/main" and ref.get("object",{}).get("type")=="commit","invalid official configuration ref")
    config=sha(ref["object"]["sha"])
    rows=root(read,TRACK,config)
    meta=tree(read,TRACK,entry(rows,".open-math","tree","040000"))
    require(entry(meta,"open-policy.json","blob","100644")==POLICY_BLOB,"policy file changed; manual review required")
    prefix=RAW+TRACK+"/"+config+"/.open-math/"
    opened=read(prefix+"open.json");intake=read(prefix+"wallet-intake.json")
    p=opened.get("protocol",{});c=intake.get("config",{})
    observed=sha(p.get("commit"))
    require(opened.get("schemaVersion")==5 and opened.get("id")=="pq-ratchets" and opened.get("repository")==TRACK and opened.get("branch")=="research" and opened.get("configBranch")=="main" and opened.get("requireLicense") is True,"track configuration changed")
    require(p.get("repository")==PROTOCOL and intake.get("clientCommit")==observed,"protocol descriptors disagree")
    require(opened.get("policy")=={"path":".open-math/open-policy.json","sha256":POLICY},"policy descriptor changed")
    require(type(intake.get("chainId")) is int and intake["chainId"]==61999 and intake.get("contract")==INTAKE and intake.get("codeHash")==CODE_HASH and c=={"version":"wallet-intake-v1","problem":"pq-ratchets","repository":TRACK,"ledger":LEDGER,"policy":POLICY},"intake identity changed")
    baseline=fingerprint(read,ANCHOR)
    live=baseline if observed==ANCHOR else fingerprint(read,observed)
    require(live==baseline,"checker, target or build inputs changed; manual review required")
    return {"status":"compatible_local_research","config_commit":config,"official_protocol":observed,"executed_checker":ANCHOR,"checker_fingerprint":live,"image":IMAGE,"policy":POLICY,"official_acceptance":False,"claim_authorized":False}
def main():
    print(json.dumps(resolve(),sort_keys=True))
if __name__=="__main__":main()
