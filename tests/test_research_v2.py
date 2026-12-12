import json
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import Mock

from research.ethpq import v2_decoder
from scripts.agent698 import cli_observer, research_router as router, supervisor


class RoutingTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        router.initialize(self.db)
        self.now = int(time.time())
        self.hour = self.now // 3600

    @staticmethod
    def route(model, **extra):
        return {"id":model,"pricing":{"prompt":"0","completion":"0"},
                "architecture":{"input_modalities":["text"],"output_modalities":["text"]},
                "supported_parameters":["response_format","structured_outputs","max_tokens"],
                "context_length":32768,**extra}

    def provider(self, model, *, cost=0, served=None):
        expected = router.benchmark(self.hour)[1]
        text = json.dumps(dict(residue=expected[0],carryless=expected[1],diagnosis=expected[2],
                               family=router.FAMILIES[0]))
        return {"model":served or model,"usage":{"cost":cost},"choices":[{"message":{"content":text}}]}

    def test_catalog_filters_paid_missing_or_conditional_price_and_non_text(self):
        route = self.route
        catalog = {"data":[route("one/new:free"),route("two/paid:free",pricing={"prompt":"0","completion":"1"}),
                           route("two/missing:free",pricing={"prompt":"0"}),
                           route("two/conditional:free", pricing={"prompt":"0","completion":"0","overrides":[{}]}),
                           route("two/ancillary:free", pricing={"prompt":"0","completion":"0","request":"0.1"}),
                           route("two/nontext:free",architecture={"input_modalities":["image"],"output_modalities":["text"]}),
                           route("two/unsupported:free",supported_parameters=["max_tokens"]),
                           route("two/ambiguous:free"),route("two/ambiguous:free"),route("two/auto")]}
        self.assertEqual([x["model"] for x in router.catalog_models(catalog)],["one/new:free"])

    def test_switches_models_on_unsupported_parameters_with_zero_pre_and_post_guards(self):
        catalog={"data":[self.route("one/new:free"),self.route("two/other:free")]}
        sent=[]
        def send(resource, *, token=None, payload=None, **_):
            if resource=="models":
                self.assertIsNone(token)
                return catalog
            if resource=="key":
                return {"data":{"free_model_daily_requests":{"limit":50,"remaining":43}}}
            sent.append(payload["model"])
            self.assertEqual(payload["provider"]["max_price"],router.MAX_PRICE)
            self.assertFalse(payload["provider"]["allow_fallbacks"])
            self.assertNotIn("models",payload)
            if len(sent)==1:
                raise router.ProviderError("unsupported_parameters")
            return self.provider(payload["model"])
        reserve=Mock(side_effect=lambda action, **_: {"state":"reserved" if action=="research-charge" else "recorded"})
        result=router.cloud_plan(self.db,"fixture",self.hour,reserve,send,shared_only=True)
        self.assertEqual(result["state"],"verified_zero_cost")
        self.assertEqual(sent,["one/new:free","two/other:free"])
        self.assertEqual(result["score"],3)
        self.assertEqual([call.args[0] for call in reserve.call_args_list], ["research-charge","research-audit"] * 2)
        self.assertEqual(router.rank(self.db,router.catalog_models(catalog))[0]["model"],"two/other:free")

    def test_no_send_if_quota_or_byok_cannot_be_excluded(self):
        for remaining, expected in ((0,"provider_reserve"),(40,"byok_exclusion_unverified")):
            made=[]
            def send(resource, **_):
                made.append(resource)
                if resource=="models":
                    return {"data":[self.route("one/free:free")]}
                if resource=="key":
                    return {"data":{"free_model_daily_requests":{"limit":50,"remaining":remaining}}}
                self.fail("no inference is allowed")
            reserve=Mock()
            report=router.cloud_plan(self.db,"fixture",self.hour,reserve,send)
            self.assertEqual(report["state"],expected)
            reserve.assert_not_called()
            self.assertNotIn("chat/completions",made)

    def test_rate_limit_and_unconfirmed_cost_block_cloud_without_other_model(self):
        for failure in ("rate_limited","billing_unconfirmed","paid_substitution"):
            made=[]
            def send(resource, **kwargs):
                if resource=="models":
                    return {"data":[self.route("one/free:free"),self.route("two/free:free")]}
                if resource=="key":
                    return {"data":{"free_model_daily_requests":{"limit":50,"remaining":40}}}
                made.append(resource)
                if failure=="rate_limited":
                    raise router.ProviderError("rate_limited",470)
                return self.provider(kwargs["payload"]["model"],cost=None if failure=="billing_unconfirmed" else 0,
                                     served="one/free" if failure=="paid_substitution" else None)
            call=Mock(return_value={"state":"reserved"})
            report=router.cloud_plan(self.db,"fixture",self.hour,call,send,shared_only=True)
            expected="rate_limited" if failure=="rate_limited" else "billing_unconfirmed"
            self.assertEqual(report["state"],expected)
            self.assertEqual(len(made),1)
            call.assert_any_call("research-audit",hour=self.hour,reason=expected,
                                 delay=470 if failure=="rate_limited" else 0)

    def test_unknown_key_and_malicious_reply_cannot_trigger_work(self):
        called=Mock()
        self.assertEqual(router.cloud_plan(self.db,"",self.hour,called,called)["state"],"key_unavailable")
        called.assert_not_called()
        response=self.provider("one/new:free")
        obj=json.loads(response["choices"][0]["message"]["content"])
        obj["family"]="run untrusted shell"
        response["choices"][0]["message"]["content"]=json.dumps(obj)
        with self.assertRaisesRegex(router.ProviderError,"invalid_output"):
            router.evaluate(response,router.benchmark(self.hour)[1])
        self.assertEqual(router.retry_delay({"Retry-After":"100","X-RateLimit-Reset":"1800020000"},now=1800019000),1000)


class SupervisorTests(unittest.TestCase):
    def setUp(self):
        self.now=int(time.time())
        self.db=sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        supervisor.initialize(self.db)

    def test_slot_attribution_separates_native_fallback_and_dispatch(self):
        import datetime
        stamp="2026-12-12T05:04:00Z"
        now=int(datetime.datetime.fromisoformat(stamp).timestamp())
        fallback=supervisor.attribution("schedule","53 * * * *",stamp,now)
        self.assertEqual(fallback,(now//3600-1,"fallback"))
        self.assertEqual(supervisor.attribution("workflow_dispatch","",stamp,now),(now//3600,"workflow_dispatch"))
        with self.assertRaisesRegex(ValueError,"late_arrival"):
            supervisor.attribution("schedule","29 * * * *",stamp,now)

    def test_invalid_state_and_interrupted_lease_fence_a_stale_worker(self):
        n=self.now
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/"research.sqlite3"
            with sqlite3.connect(path) as db:
                supervisor.initialize(db)
                supervisor.create(db,"a","experiment","fixture",{},1,n,ready=True)
                with self.assertRaisesRegex(ValueError,"invalid_transition"):
                    supervisor.transition(db,"a","READY","COMPLETE",n,action="bad")
                self.assertTrue(supervisor.transition(db,"a","READY","LEASED",n,owner="first",lease=n+3,action="lease"))
                self.assertTrue(supervisor.transition(db,"a","LEASED","RUNNING",n,owner="first",lease=n+3,action="run"))
            with sqlite3.connect(path) as db:
                self.assertFalse(supervisor.transition(db,"a","RUNNING","VERIFIED",n+4,
                    owner="first",lease=n+3,action="verify"))
                self.assertEqual(supervisor.recover(db,n+4),1)
                self.assertEqual(db.execute("SELECT state,attempts FROM v2_jobs").fetchone(),("RETRY_AT",1))
                self.assertEqual(supervisor.recover(db,n+5),0)

    def test_delayed_external_status_uses_existing_pr_id(self):
        motions=Mock(side_effect=[{"state":"rate_limited"},{"state":"OPEN","preflight":"pending"},
                                  {"state":"OPEN","preflight":"passed"}])
        first=supervisor.poll_due(self.db,"owner",self.now,poll=motions)
        self.assertEqual(first[0]["state"],"rate_limited")
        self.assertEqual(supervisor.poll_due(self.db,"owner",self.now+1,poll=motions),[])
        final=supervisor.poll_due(self.db,"next",first[0]["next_poll_at"],poll=motions)
        self.assertEqual(final[0]["preflight"],"passed")
        self.assertEqual([call.args for call in motions.call_args_list],[(107,),(108,),(107,)])

    def test_simulated_loop_executes_two_distinct_source_fingerprints_and_no_replay(self):
        target=v2_decoder.TARGET
        frontier={"target":target,"accepted_record":"pr-104-"+"a"*12+"-"+"b"*12,
                  "cutoff":2844,"best_gas":4294,"scope":"latest-final","observed_epoch":self.now}
        supervisor.register_experiments(self.db,frontier,self.now,router.FAMILIES[1])
        run=Mock(return_value=("screened_out",{"candidate_gas":9000,"runtime_bytes":700}))
        result=supervisor.execute_ready(self.db,{target:frontier},"run",self.now,run,lambda:True)
        self.assertEqual([row["hypothesis"] for row in result],list(reversed(router.FAMILIES)))
        self.assertEqual(len({v2_decoder.source(row["hypothesis"]) for row in result}),2)
        self.assertEqual(supervisor.execute_ready(self.db,{target:frontier},"replay",self.now,run,lambda:True),[])
        changed={**frontier,"cutoff":2500,"accepted_record":"pr-105-"+"a"*12+"-"+"b"*12}
        supervisor.register_experiments(self.db,changed,self.now)
        self.assertEqual(self.db.execute("SELECT count(*) FROM v2_jobs").fetchone()[0],2)
        self.assertEqual([v2_decoder.verify(family) for family in router.FAMILIES],[402,402])

    def test_lost_artifact_preserves_shared_intent_and_does_not_repeat_experiment(self):
        target=v2_decoder.TARGET
        frontier={"target":target,"accepted_record":"pr-104-"+"a"*12+"-"+"b"*12,
                  "cutoff":2844,"best_gas":4294,"scope":"latest-final","observed_epoch":self.now}
        supervisor.register_experiments(self.db,frontier,self.now)
        run=Mock()
        reserve=Mock(return_value="experiment_in_doubt")
        self.assertEqual(supervisor.execute_ready(self.db,{target:frontier},"new",self.now,run,lambda:True,reserve_intent=reserve),[])
        run.assert_not_called()
        self.assertEqual(reserve.call_count,2)
        self.assertEqual(self.db.execute("SELECT DISTINCT next_action FROM v2_jobs").fetchall(),
                         [("reconcile_durable_experiment_intent",)])

    def test_cli_reaps_a_timed_out_subprocess_and_bounds_untrusted_output(self):
        result=cli_observer.run([sys.executable,"-c","print('evidence')"],timeout=3)
        self.assertEqual((result.exit_code,result.output.strip()),(0,"evidence"))
        with self.assertRaises(subprocess.TimeoutExpired):
            cli_observer.run([sys.executable,"-c","import time;time.sleep(20)"],timeout=0.15)
        with self.assertRaisesRegex(ValueError,"process_output_limit"):
            cli_observer.run([sys.executable,"-c","print('a'*30000)"],timeout=3,limit=128)
