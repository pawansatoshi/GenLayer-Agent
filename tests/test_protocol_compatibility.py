"""Regression tests for protocol compatibility, no network."""
import copy
import unittest
from scripts.agent698 import protocol_compatibility as M

def fixture():
    a,b,config="1"*40,"2"*40,"3"*40
    d={}
    def put(repo,path,val):d[M.API+repo+path]=val
    def entry(name,h,kind="blob",mode="100644"):return {"path":name,"sha":h,"type":kind,"mode":mode}
    def tree(repo,h,rows):put(repo,"/git/trees/"+h,{"sha":h,"truncated":False,"tree":rows})
    def root(repo,commit,h,rows):
        put(repo,"/git/commits/"+commit,{"sha":commit,"tree":{"sha":h}});tree(repo,h,rows)
    put(M.TRACK,"/git/ref/heads/main",{"ref":"refs/heads/main","object":{"type":"commit","sha":config}})
    root(M.TRACK,config,"4"*40,[entry(".open-math","5"*40,"tree","040000")])
    tree(M.TRACK,"5"*40,[entry("open-policy.json",M.POLICY_BLOB)])
    url=M.RAW+M.TRACK+"/"+config+"/.open-math/"
    d[url+"open.json"]={"schemaVersion":5,"id":"pq-ratchets","repository":M.TRACK,"branch":"research","configBranch":"main","requireLicense":True,"protocol":{"repository":M.PROTOCOL,"commit":b},"policy":{"path":".open-math/open-policy.json","sha256":M.POLICY}}
    d[url+"wallet-intake.json"]={"chainId":61999,"contract":M.INTAKE,"codeHash":M.CODE_HASH,"clientCommit":b,"config":{"version":"wallet-intake-v1","problem":"pq-ratchets","repository":M.TRACK,"ledger":M.LEDGER,"policy":M.POLICY}}
    for rev,h,g,s in ((M.ANCHOR,"6"*40,"7"*40,"8"*40),(b,"9"*40,"a"*40,"b"*40)):
        root(M.PROTOCOL,rev,h,[entry("ratchet","c"*40,"tree","040000"),entry("github",g,"tree","040000"),entry("scripts",s,"tree","040000")])
        tree(M.PROTOCOL,g,[entry("RatchetV1.Dockerfile","d"*40),entry("build-ratchet-v1.sh","e"*40,mode="100755")])
        tree(M.PROTOCOL,s,[entry("verify_ratchet.py","f"*40)])
    return d,url,b

class ProtocolCompatibility(unittest.TestCase):
    def setUp(self):self.d,self.url,self.rev=fixture()
    def resolve(self):return M.resolve(lambda url:copy.deepcopy(self.d[url]))
    def reject(self):self.assertRaises(M.ReviewRequired,self.resolve)
    def test_new_revision_same_checker(self):
        r=self.resolve()
        self.assertEqual(r["official_protocol"],self.rev)
        self.assertEqual(r["executed_checker"],M.ANCHOR)
        self.assertFalse(r["claim_authorized"])
        self.assertFalse(r["official_acceptance"])
    def test_policy(self):
        self.d[self.url+"open.json"]["policy"]["sha256"]="0"*64;self.reject()
    def test_policy_blob(self):
        self.d[M.API+M.TRACK+"/git/trees/"+"5"*40]["tree"][0]["sha"]="0"*40;self.reject()
    def test_mixed_revisions(self):
        self.d[self.url+"wallet-intake.json"]["clientCommit"]=M.ANCHOR;self.reject()
    def test_ledger(self):
        self.d[self.url+"wallet-intake.json"]["config"]["ledger"]="0x"+"0"*40;self.reject()
    def test_chain(self):
        self.d[self.url+"wallet-intake.json"]["chainId"]=1;self.reject()
    def test_checker_tree(self):
        self.d[M.API+M.PROTOCOL+"/git/trees/"+"9"*40]["tree"][0]["sha"]="0"*40;self.reject()
    def test_build_file(self):
        self.d[M.API+M.PROTOCOL+"/git/trees/"+"a"*40]["tree"][0]["sha"]="0"*40;self.reject()
    def test_verifier_file(self):
        self.d[M.API+M.PROTOCOL+"/git/trees/"+"b"*40]["tree"][0]["sha"]="0"*40;self.reject()
    def test_mode(self):
        self.d[M.API+M.PROTOCOL+"/git/trees/"+"a"*40]["tree"][1]["mode"]="100644";self.reject()
    def test_truncated(self):
        self.d[M.API+M.PROTOCOL+"/git/trees/"+"9"*40]["truncated"]=True;self.reject()
    def test_unknown_repository(self):
        self.d[self.url+"open.json"]["protocol"]["repository"]="unreviewed/fork";self.reject()
    def test_nonregular_policy(self):
        self.d[M.API+M.TRACK+"/git/trees/"+"5"*40]["tree"][0]["mode"]="120000";self.reject()
    def test_code_hash(self):
        self.d[self.url+"wallet-intake.json"]["codeHash"]="0"*64;self.reject()
    def test_track_changed(self):
        self.d[self.url+"open.json"]["branch"]="other";self.reject()

if __name__=="__main__":unittest.main()
