import contextlib
import io
#!/usr/bin/env python3
"""Tests for the harness's pure parts: config and step checks, log parsing, gate verdicts, the keep rule, the
edit check, the nonce and the growth corpus. No server, no GPU, standard library only.

  python3 bench/test_bench.py

With BENCH_EVIDENCE set to a folder holding a window's saved logs/ and gates-*.jsonl, it also checks the parsers
against those files.
"""
import itertools, json, math, os, re, statistics, subprocess, sys, tempfile, time, unittest, warnings
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
RESULTS = tempfile.TemporaryDirectory()  # the results folder for this run and the bench.py it starts
os.environ["BENCH_OUT"] = RESULTS.name
import bench as b  # noqa: E402
import corpus  # noqa: E402

# A production boot, cut from a server log: the drafter loads and --warmup-full times its rounds.
BOOT_OK = """\
mlx-serve 26.11.4-dev-final5 (MLX 0.32.5)
[args] drafter: <none>
[preflight] drafter ~0.49 GB at ~/.mlx-serve/models/local/pack-df2/drafter
[inkling2-dflash2] loaded ~/.mlx-serve/models/local/pack-df2/drafter: layers=5 block=8 tree_w1=8 window=2048 bits=8
[plugin] inkling2: the drafter at ~/.mlx-serve/models/local/pack-df2/drafter needs the plugin's trunk_weight and layer capture: served without it
Warmup complete (2335 ms).
  spec=dspark (stochastic; inkling2_loop native draft stages, block=8)
[rounds] plain step 19.4 ms; a round by its drafts: copied 21.0/35.1; drafted 27.4/41.6
Model ready (loaded on inference thread).
Hot prefix cache: ENABLED (capacity=32, mem-cap=9200.1 MB) [hybrid: SSM checkpoints]
  [spec-stats] mode=dspark attempts=1 accepts=0 avg_per_round=0.00 stage_rounds=1 copy_rounds=0 copy_drafted=0 copy_accepted=0 group_rounds=0
  [spec-stats] dspark rounds: plain_ticks=0 plain_ms=19.37 acc=0.90 acc_pos= rows_hist=1:1
  [spec-stats] mode=dspark attempts=87 accepts=219 avg_per_round=2.52 stage_rounds=87 copy_rounds=0 copy_drafted=0 copy_accepted=0 group_rounds=0
  [spec-stats] dspark rounds: plain_ticks=72 plain_ms=19.37 acc=0.88 acc_pos=0.82/0.80 rows_hist=1:9,8:34
"""
# The void window's boot: the drafter's folder is found, but it never loads and no round is timed.
BOOT_NODRAFT = """\
mlx-serve 26.11.4-dev-namp4s3 (MLX 0.32.5)
[args] drafter: <none>
[preflight] drafter ~0.49 GB at ~/.mlx-serve/models/local/pack-df2/drafter
[plugin] inkling2: the drafter at ~/.mlx-serve/models/local/pack-df2/drafter needs the plugin's trunk_weight and layer capture: served without it
Warmup complete (1105 ms).
Model ready (loaded on inference thread).
Hot prefix cache: ENABLED (capacity=32, mem-cap=16384.0 MB) [hybrid: SSM checkpoints]
"""


class Logs(unittest.TestCase):
    def test_drafting_on(self):
        self.assertEqual(b.drafting_problems(BOOT_OK, warmup_full=True), [])

    def test_no_drafter_fails(self):
        p = b.drafting_problems(BOOT_NODRAFT, warmup_full=True)
        self.assertEqual(len(p), 2)
        self.assertIn("drafter did not load", p[0])
        self.assertIn("round timing", p[1])

    def test_rounds_only_with_warmup_full(self):
        no_rounds = "\n".join(l for l in BOOT_OK.splitlines() if not l.startswith("[rounds]"))
        self.assertEqual(b.drafting_problems(no_rounds, warmup_full=False), [])
        self.assertEqual(len(b.drafting_problems(no_rounds, warmup_full=True)), 1)

    def test_server_stats(self):
        s = b.server_stats(BOOT_OK)
        self.assertEqual(s["plain_step_ms"], 19.4)
        self.assertEqual(s["hot_cache_mb"], 9200.1)
        self.assertEqual(s["spec"]["requests"], 2)
        self.assertEqual((s["spec"]["rounds"], s["spec"]["accepted"]), (88, 219))
        self.assertEqual(s["spec"]["accepted_per_round"], 2.49)
        self.assertEqual(s["spec"]["plain_ticks"], 72)
        self.assertEqual(s["spec"]["modes"], ["dspark"])
        self.assertEqual(b.scores({"server": s}), {"plain_step_ms": 19.4, "drafted_per_round": 2.489, "plain_share": 0.45})

    def test_mechanism_without_rounds_line(self):
        """Without --warmup-full's [rounds] line, the plain step is the median of the requests' plain_ms."""
        no_rounds = "\n".join(l for l in BOOT_OK.splitlines() if not l.startswith("[rounds]"))
        self.assertEqual(b.scores({"server": b.server_stats(no_rounds)})["plain_step_ms"], 19.37)

    def test_a_run_without_the_sampler_prints(self):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            b.show_one({"name": "x", "flags": [], "mem_peak": {"sampler": "off"}})
        self.assertIn("peak=off", out.getvalue())

    def test_memory_parsers(self):
        vm = ("Mach Virtual Memory Statistics: (page size of 16384 bytes)\nPages free: 342180.\n"
              "Pages wired down:                            1693418.\nPages occupied by compressor:   86499.\n")
        self.assertAlmostEqual(b.parse_vm_stat(vm), (1693418 + 86499) * 16384 / 2**30, places=2)
        self.assertEqual(b.parse_swapouts(vm + "Swapouts:                                    1171383.\n"), 1171383 / 64)
        self.assertEqual(b.parse_swap("vm.swapusage: total = 3072.00M  used = 2279.81M  free = 792.19M  (encrypted)"), 2.23)
        self.assertEqual(b.parse_footprint("zsh [56581]: 64-bit    Footprint: 1936 KB (16384 bytes per page)"), 0.0)
        self.assertEqual(b.parse_footprint("mlx-serve [1]: 64-bit    Footprint: 17 GB (16384 bytes per page)"), 17.0)
        self.assertEqual(b.parse_ioreg('"Alloc system memory"=28035940352,"In use system memory"=24794710016'), 23.09)
        self.assertIsNone(b.parse_ioreg(""))
        disks = ('"Statistics" = {"Operations (Write)"=0,"Bytes (Read)"=0,"Bytes (Write)"=0}\n'
                 '"Statistics" = {"Bytes (Read)"=17776174972928,"Errors (Write)"=0,"Bytes (Write)"=2916232654848}\n')
        self.assertEqual(b.parse_disk_bytes(disks), 17776174972928 + 2916232654848)
        self.assertIsNone(b.parse_disk_bytes(""))

    def test_disturbed(self):
        quiet = {"ac": True, "video_cpu": 0.0, "backup_cpu": 0.0}
        self.assertEqual(b.disturbed(quiet, quiet, 12.0, []), set())
        self.assertEqual(b.disturbed(quiet, quiet, None, []), set())
        self.assertEqual(b.disturbed(quiet, {**quiet, "ac": False}, 51.0, ["gpuEvent-x.ips"]),
                         {"ON_BATTERY", "IO_BUSY", "GPU_FAULT"})

    def test_run_scans_gpu_reports_from_its_wall_clock_start(self):
        """run() asks for reports since its start in epoch seconds, set once: a monotonic clock, as the concurrency
        timer uses, would match every report the machine ever wrote."""
        import ast, inspect, textwrap
        tree = ast.parse(textwrap.dedent(inspect.getsource(b.run)))
        call = next(n for n in ast.walk(tree) if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "gpu_events_since")
        sets = [n.value for n in ast.walk(tree) if isinstance(n, ast.Assign)
                and any(isinstance(t, ast.Name) and t.id == call.args[0].id for t in n.targets)]
        self.assertEqual([ast.unparse(v) for v in sets], ["time.time()"])

    def test_gpu_events_since(self):
        with tempfile.TemporaryDirectory() as t:
            saved, b.GPU_EVENTS = b.GPU_EVENTS, Path(t)
            try:
                for name, age in (("gpuEvent-a-old.ips", 600), ("gpuEvent-b-new.ips", 0), ("other-new.ips", 0)):
                    p = Path(t) / name
                    p.write_text("{}")
                    os.utime(p, (time.time() - age,) * 2)
                self.assertEqual(b.gpu_events_since(time.time() - 60), ["gpuEvent-b-new.ips"])
                b.GPU_EVENTS = Path(t) / "absent"
                self.assertEqual(b.gpu_events_since(0), [])
            finally:
                b.GPU_EVENTS = saved

    @unittest.skipUnless(os.environ.get("BENCH_EVIDENCE"), "set BENCH_EVIDENCE to a window's folder")
    def test_saved_logs(self):
        """Every boot of a window run with --warmup-full and DFlash 2 passes; every boot of the void no-drafter
        window (b3-nodraft) fails. Logs append boot after boot, each opening with the version line."""
        logs = Path(os.environ["BENCH_EVIDENCE"]) / "logs"
        seen = 0
        for name, good in (("final5.log", True), ("f5-ctl.log", True), ("lc720.log", True), ("b3-nodraft.log", False)):
            if not (logs / name).exists():
                continue
            boots = re.split(r"(?m)^(?=mlx-serve \d)", (logs / name).read_text(errors="replace"))[1:]
            for i, boot in enumerate(boots):
                with self.subTest(log=name, boot=i):
                    seen += 1
                    self.assertEqual(b.drafting_problems(boot, warmup_full=True) == [], good)
                    if good:
                        s = b.server_stats(boot)
                        self.assertTrue(s["plain_step_ms"] and s["hot_cache_mb"] and s["spec"]["rounds"])
                        sp = s["spec"]
                        self.assertEqual(sp["rounds"], sp["drafted_rounds"] + sp["copy_rounds"])
                        if sp["requests"] == 46:  # a full speed panel: every mechanism metric, in its range
                            m = b.scores({"server": s})
                            self.assertTrue(15 < m["plain_step_ms"] < 25 and 2.3 < m["drafted_per_round"] < 2.9
                                            and 13 < m["copy_per_round"] < 15 and 0.5 < m["plain_share"] < 0.8, m)
        self.assertGreater(seen, 0)
        if (logs / "f5-ctl.log").exists():  # ledger B row 15, the first f5-ctl panel
            boot = re.split(r"(?m)^(?=mlx-serve \d)", (logs / "f5-ctl.log").read_text(errors="replace"))[1]
            self.assertEqual(b.scores({"server": b.server_stats(boot)}),
                             {"plain_step_ms": 19.2, "drafted_per_round": 2.553, "copy_per_round": 14.099,
                              "plain_share": 0.616})


class Steps(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)
        (self.d / "good.json").write_text('{"set": {"--kv-quant": "4"}, "workloads": ["greedy"]}')
        (self.d / "typo.json").write_text('{"sett": {"--kv-quant": "4"}}')
        (self.d / "badbin.json").write_text('{"bin": "/nonexistent/mlx-serve"}')
        (self.d / "badwl.json").write_text('{"workloads": ["greedy", "decode"], "set": {"kv-quant": "4"}}')
        (self.d / "notjson.json").write_text('{"set": ')

    def tearDown(self):
        self.tmp.cleanup()

    def test_configs(self):
        self.assertEqual(b.check_config(self.d / "good.json"), [])
        self.assertIn("unknown key 'sett'", b.check_config(self.d / "typo.json")[0])
        self.assertIn("does not exist", b.check_config(self.d / "badbin.json")[0])
        errs = b.check_config(self.d / "badwl.json")
        self.assertTrue(any("unknown workload 'decode'" in e for e in errs))
        self.assertTrue(any("name flags" in e for e in errs))
        self.assertEqual(len(b.check_config(self.d / "notjson.json")), 1)
        (self.d / "target.json").write_text('{"targets": ["plain_step_ms", "speed"]}')
        self.assertEqual(b.check_config(self.d / "target.json"),
                         [f"{self.d / 'target.json'}: unknown target 'speed' (known: {', '.join(b.TARGETS)})"])

    def test_env_null_removes(self):
        """A null in env removes the LaunchAgent's variable; a number fails the check."""
        import plistlib
        pl = self.d / "agent.plist"
        pl.write_bytes(plistlib.dumps({"ProgramArguments": ["/bin/sh", "-c", "s", "k", "/bin/true", "--port", "8000"],
                                       "EnvironmentVariables": {"MLX_MAX_OPS_PER_BUFFER": "100", "KEEP": "1"}}))
        (self.d / "unset.json").write_text('{"name": "u", "env": {"MLX_MAX_OPS_PER_BUFFER": null}}')
        (self.d / "envnum.json").write_text('{"name": "n", "env": {"X": 1}}')
        self.assertEqual(b.check_config(self.d / "unset.json"), [])
        self.assertIn("null to remove it", b.check_config(self.d / "envnum.json")[0])
        old, b.PLIST = b.PLIST, pl
        try:
            self.assertEqual(b.load(self.d / "unset.json")["env_all"], {"KEEP": "1"})
        finally:
            b.PLIST = old

    def test_parse_step(self):
        self.assertEqual(b.parse_step("configs/control.json"), ("run", "configs/control.json", []))
        self.assertEqual(b.parse_step("gates:c.json"), ("gates", "c.json", []))
        self.assertEqual(b.parse_step("grow:c.json:720k:restart"), ("grow", "c.json", ["720k", "restart"]))
        self.assertEqual(b.parse_step("kldref"), ("kldref", None, []))
        self.assertEqual(b.parse_target("720k"), 720000)
        self.assertIsNone(b.parse_target("big"))

    def test_resolution(self):
        """A path resolves against the caller's folder first, then bench/."""
        s, errs = b.check_step("good.json", [self.d, HERE])
        self.assertEqual((s, errs), (f"run:{(self.d / 'good.json').resolve()}", []))
        s, errs = b.check_step("warm:configs/control.json", [self.d, HERE])
        self.assertEqual((s, errs), (f"warm:{HERE / 'configs' / 'control.json'}", []))
        self.assertIn("no config", b.check_step("gates:missing.json", [self.d, HERE])[1][0])

    def test_step_arguments(self):
        ok = lambda s: b.check_step(s, [self.d])[1] == []
        self.assertTrue(ok("grow:good.json:720000"))
        self.assertTrue(ok("grow:good.json:720k:restart"))
        self.assertFalse(ok("grow:good.json"))
        self.assertFalse(ok("grow:good.json:720k:reboot"))
        self.assertTrue(ok("odd:good.json:12"))
        self.assertTrue(ok("seedcheck:good.json"))
        self.assertFalse(ok("seedcheck:good.json:3"))
        self.assertFalse(ok("odd:good.json:x"))
        self.assertFalse(ok("gates:good.json:extra"))
        self.assertFalse(ok("gates:typo.json"))
        self.assertTrue(ok("instrument:good.json") and ok("instrument:good.json:128"))
        self.assertFalse(ok("instrument:good.json:256"))  # at the echo prefill's cap: it would measure nothing

    def test_unmigrated(self):
        """A checkout whose own bench/out is a folder refuses what reads the shared ledger or writes a result there,
        even when BENCH_OUT names that folder; a BENCH_OUT of its own, stop and --ledger reads always run."""
        with tempfile.TemporaryDirectory() as t:
            saved = b.LEGACY_OUT, b.OUT, b.SHARED_OUT
            b.LEGACY_OUT, b.SHARED_OUT = Path(t) / "out", Path(t) / "shared"
            b.OUT = b.SHARED_OUT
            try:
                self.assertIsNone(b.unmigrated("run", []))  # no bench/out of its own
                b.LEGACY_OUT.mkdir()
                self.assertIn("migrate-out.sh", b.unmigrated("run", []))
                self.assertIn("migrate-out.sh", b.unmigrated("show", []))
                self.assertIn("migrate-out.sh", b.unmigrated("compare", ["-1", "vs", "--ledger", "x", "-2"]))
                for cmd, args in (("stop", []), ("plan", ["3%"]), ("compare", ["--ledger", "x", "1", "vs", "2"])):
                    self.assertIsNone(b.unmigrated(cmd, args), cmd)
                b.OUT = Path(t) / "own"
                self.assertIsNone(b.unmigrated("run", []))
                b.OUT = b.SHARED_OUT
                (Path(t) / "link").symlink_to(t)
                b.LEGACY_OUT = Path(t) / "link"
                self.assertIsNone(b.unmigrated("run", []))
            finally:
                b.LEGACY_OUT, b.OUT, b.SHARED_OUT = saved

    def test_check_command(self):
        """`bench.py check` prints the resolved steps, or fails with every problem and prints none."""
        run = lambda *a: subprocess.run([sys.executable, str(HERE / "bench.py"), "check", "--from", str(self.d), *a],
                                        capture_output=True, text=True)
        good = (self.d / "good.json").resolve()
        r = run("good.json", "kldref", "gates:good.json")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(f"warning: {good} changes production and declares no `targets`", r.stderr)
        self.assertEqual(r.stdout.splitlines(), [f"warm:{good}", f"run:{good}", "kldref", f"gates:{good}"])
        (self.d / "aimed.json").write_text('{"set": {"--kv-quant": "4"}, "targets": ["thinkdef_med"]}')
        r = run("configs/control.json", "aimed.json")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("warning", r.stderr)
        r = run("warm:good.json", "good.json")
        self.assertEqual(r.stdout.splitlines(), [f"warm:{good}", f"run:{good}"])
        r = run("kld:good.json", "gates:good.json")
        self.assertEqual(r.stdout.splitlines(), [f"kld:{good}", f"gates:{good}"])
        self.assertNotIn("warning", r.stderr)
        r = run("good.json", "typo.json", "missing.json")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(r.stdout, "")
        self.assertIn("unknown key 'sett'", r.stderr)
        self.assertIn("no config missing.json", r.stderr)

    def test_tracked_configs_pass(self):
        for f in sorted((HERE / "configs").glob("*.json")):
            with self.subTest(config=f.name):
                self.assertEqual(b.check_config(f), [])


class Prompts(unittest.TestCase):
    def test_nonce_opens_each_prompt(self):
        a, c = b.fresh("same text"), b.fresh("same text")
        self.assertNotEqual(a[:24], c[:24])
        self.assertTrue(a.startswith("Session ") and a.endswith(". same text"))

    def test_plant(self):
        body = "\n".join(f"line {i}" for i in range(1000))
        codes = ["AAAA1111", "BBBB2222", "CCCC3333"]
        out = b.plant(body, codes)
        at = [out.index(f"The secret code number {i + 1} is {c}.") / len(out) for i, c in enumerate(codes)]
        self.assertEqual(at, sorted(at))
        self.assertTrue(0.05 < at[0] < 0.15 and 0.45 < at[1] < 0.55 and 0.85 < at[2] < 0.95)

    def test_edit_check(self):
        want = "#!/bin/sh\nhalt_job() { :; }\n"
        one = f"```sh\n{want}```"
        self.assertTrue(b.edit_ok(one, want))
        self.assertTrue(b.edit_ok(f"Here it is:\n\n{one}\n", want))
        self.assertFalse(b.edit_ok(one + "\n\n" + one, want))  # a doubled reply
        self.assertFalse(b.edit_ok(f"```sh\n{want}extra\n```", want))
        self.assertFalse(b.edit_ok(want, want))

    def test_odd_characters(self):
        self.assertEqual(b.ODD.findall("def f(x):\n    return x  # O(1), naïve, café, — “quoted” → ok"), [])
        self.assertEqual(len(b.ODD.findall("return 结果 or значение or λ")), 2 + 8 + 1)

    def test_growth_corpus(self):
        """grow.txt holds tracked source only: no dot folder such as .zig-cache, sorted, each file once."""
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            for p, s in {".zig-cache/o/x.zig": "cached", "src/b.zig": "const b = 1;", "a.md": "# A",
                         "src/c.txt": "skip", "src/.hidden/d.py": "hidden", "lib/e.h": "int e;"}.items():
                (t / p).parent.mkdir(parents=True, exist_ok=True)
                (t / p).write_text(s)
            text = corpus.source_text(t)
            self.assertEqual(re.findall(r"=== (.*) ===", text), ["a.md", "lib/e.h", "src/b.zig"])
            self.assertNotIn("cached", text)


# A stand-in for mlx-serve: it prints a boot log, answers /health, and streams one canned reply whose shape the
# MODE argument picks. It listens on the port it is given, never 8000 or 8001.
FAKE = r"""
import json, random, sys
from http.server import BaseHTTPRequestHandler, HTTPServer
port, mode, boot = int(sys.argv[1]), sys.argv[2], sys.argv[3]
print(open(boot).read(), flush=True)
if mode == "crash":
    sys.exit(3)
EVENTS = {"ok": [{"choices": [{"delta": {"content": "Hi"}}]}, {"choices": [{"delta": {}, "finish_reason": "length"}]}],
          "error-event": [{"choices": [{"delta": {"content": "Hi"}}]}, {"error": {"message": "GenerationOutOfMemory"}}],
          "no-finish": [{"choices": [{"delta": {"content": "Hi"}}]}],
          "finish-error": [{"choices": [{"delta": {"content": "Hi"}}]}, {"choices": [{"delta": {}, "finish_reason": "error"}]}]}
class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass
    def do_GET(self):
        self.send_response(200); self.end_headers(); self.wfile.write(b"ok")
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if mode == "404":
            self.send_response(404); self.end_headers(); return
        self.send_response(200); self.send_header("Content-Type", "text/event-stream"); self.end_headers()
        sampled = random.Random(body["seed"]) if mode == "seed" and "seed" in body else random
        events = EVENTS.get(mode, EVENTS["ok"])
        if mode.startswith("seed"):  # a sampled answer: the same under one seed only where the mode honours it
            events = [{"choices": [{"delta": {"content": str(sampled.random())}}]}, EVENTS["ok"][1]]
        for e in events:
            self.wfile.write(b"data: " + json.dumps(e).encode() + b"\n\n")
        self.wfile.write(b"data: [DONE]\n\n")
HTTPServer(("127.0.0.1", port), H).serve_forever()
"""


class Clock:
    """time, with every wait cut to 50 ms."""
    monotonic, strftime = time.monotonic, time.strftime
    sleep = staticmethod(lambda s: time.sleep(min(s, 0.05)))


class FakeTok:
    def count(self, s):
        return len(s.split())


class Lock(unittest.TestCase):
    """The GPU lock's protocol, which needs no macOS tool: serve() refuses before it starts anything."""
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)
        self.saved = {k: getattr(b, k) for k in ("LOCK", "PIDFILE", "OUT", "LEGACY_OUT")}
        b.LOCK, b.PIDFILE, b.OUT = self.d / "window.lock", self.d / "server.pid", self.d
        b.LEGACY_OUT = self.d / "checkout" / "bench" / "out"
        self.held = os.environ.pop("BENCH_LOCK_HELD", None)

    def tearDown(self):
        for k, v in self.saved.items():
            setattr(b, k, v)
        if self.held is not None:
            os.environ["BENCH_LOCK_HELD"] = self.held
        self.tmp.cleanup()

    def serve(self, mode, boot):
        return b.serve({"name": f"fake-{mode}", "argv": [], "env_all": {}})

    def test_lock_held_elsewhere(self):
        b.LOCK.mkdir()
        with self.assertRaises(SystemExit) as e:
            self.serve("ok", BOOT_OK)
        self.assertIn("holds", str(e.exception))
        self.assertFalse(b.PIDFILE.exists())
        self.assertTrue(b.LOCK.is_dir())


    def test_stop_frees_own_stale_lock(self):
        """A lock left by this checkout's serve() with no server running is freed by stop(); another's is kept."""
        b.LOCK.mkdir(); (b.LOCK / "bench.py").write_text(str(b.PIDFILE))
        b.stop()
        self.assertFalse(b.LOCK.exists())
        b.LOCK.mkdir(); (b.LOCK / "bench.py").write_text("/elsewhere/server.pid")
        b.stop()
        self.assertTrue(b.LOCK.is_dir())


    def test_marker_names_the_checkout(self):
        """Every checkout shares OUT's pidfile, so the marker also names the checkout, and the refusal names it."""
        b.take_lock()
        self.assertEqual(b.lock_marker(), (str(b.PIDFILE), os.getpid(), str(b.REPO)))
        (b.LOCK / "bench.py").write_text(f"{b.PIDFILE}\n{os.getppid()}\n/another/checkout\n")
        self.assertIn("in /another/checkout", b.held())
        b.stop()
        self.assertTrue(b.LOCK.is_dir())  # a live holder is never ours
        (b.LOCK / "bench.py").unlink(); b.LOCK.rmdir()

    def test_stop_finds_a_server_started_before_migration(self):
        """In a checkout not yet migrated, stop() stops the server its bench/out records, and frees that lock."""
        import subprocess as sp
        p = sp.Popen([sys.executable, "-c", "import time; time.sleep(60)"], start_new_session=True)
        b.LEGACY_OUT.mkdir(parents=True)
        (b.LEGACY_OUT / "server.pid").write_text(str(p.pid))
        b.LOCK.mkdir(); (b.LOCK / "bench.py").write_text(str(b.LEGACY_OUT / "server.pid"))
        b.stop()
        self.assertIsNotNone(p.poll())
        self.assertFalse((b.LEGACY_OUT / "server.pid").exists())
        self.assertFalse(b.LOCK.exists())

    def test_held_lock_kills_nothing(self):
        """Another job's lock refuses before stop(), so the server this checkout started keeps running."""
        b.PIDFILE.write_text("999999999")
        b.LOCK.mkdir(); (b.LOCK / "bench.py").write_text("/elsewhere/server.pid")
        with self.assertRaises(SystemExit) as e:
            self.serve("ok", BOOT_OK)
        self.assertIn("holds", str(e.exception))
        self.assertIn("/elsewhere/server.pid", str(e.exception))
        self.assertTrue(b.PIDFILE.exists())
        b.PIDFILE.unlink()


    def test_live_holder_in_this_checkout_is_not_ours(self):
        """A lock a running kldref, or a serve still booting, holds in this checkout survives stop() and refuses
        serve(); once its holder has exited, stop() frees it."""
        import subprocess as sp
        b.LOCK.mkdir(); (b.LOCK / "bench.py").write_text(f"{b.PIDFILE}\n{os.getppid()}\n")
        b.stop()
        self.assertTrue(b.LOCK.is_dir())
        with self.assertRaises(SystemExit) as e:
            self.serve("ok", "")
        self.assertIn(f"pid {os.getppid()}", str(e.exception))
        done = sp.run([sys.executable, "-c", "import os; print(os.getpid())"], capture_output=True, text=True)
        (b.LOCK / "bench.py").write_text(f"{b.PIDFILE}\n{done.stdout.strip()}\n")
        b.stop()
        self.assertFalse(b.LOCK.exists())

    def test_kldref_term_stops_its_child(self):
        """A TERM to kldref's bench.py alone stops mlx-lm before the lock is freed, not after."""
        import signal
        (self.d / "mlxlm_collect.py").write_text(
            "import os, sys, time\nopen(sys.argv[-1] + '.pid', 'w').write(str(os.getpid()))\ntime.sleep(60)\n")
        driver = (f"import sys; sys.path.insert(0, {str(HERE)!r}); import bench as b; from pathlib import Path\n"
                  f"d = Path({str(self.d)!r}); b.LOCK, b.PIDFILE, b.OUT, b.HERE = d / 'window.lock', d / 'server.pid', d, d\n"
                  f"b.MLXLM_PY = Path(sys.executable); b.kldref()\n")
        p = subprocess.Popen([sys.executable, "-c", driver])
        pidfile = self.d / "kld" / "release.short.json.pid"
        for _ in range(100):
            if pidfile.exists() and pidfile.read_text():
                break
            time.sleep(0.05)
        child = int(pidfile.read_text())
        self.assertTrue(b.LOCK.is_dir())
        p.send_signal(signal.SIGTERM)
        p.wait(10)
        time.sleep(0.2)
        self.assertFalse(b.LOCK.exists())
        with self.assertRaises(ProcessLookupError):
            os.kill(child, 0)

    def test_kldref_takes_lock(self):
        """kldref runs the release on the GPU, so it holds the lock while it runs and refuses another job's."""
        seen = []
        class Sub:
            @staticmethod
            def run(c, check):
                seen.append(b.LOCK.is_dir())
        saved = b.subprocess
        b.subprocess = Sub
        try:
            b.kldref()
            self.assertEqual(seen, [True, True])
            self.assertFalse(b.LOCK.exists())
            b.LOCK.mkdir()
            with self.assertRaises(SystemExit):
                b.kldref()
            self.assertEqual(len(seen), 2)
            self.assertTrue(b.LOCK.is_dir())
        finally:
            b.subprocess = saved


@unittest.skipUnless(sys.platform == "darwin", "serve() and the sampler read macOS tools")
class Server(unittest.TestCase):
    """serve() and chat() against the stand-in: what a boot or a stream must show before a number counts."""
    def setUp(self):
        import socket
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)
        (self.d / "fake.py").write_text(FAKE)
        with socket.socket() as sk:
            sk.bind(("127.0.0.1", 0)); self.port = sk.getsockname()[1]
        self.saved = {k: getattr(b, k) for k in ("PORT", "BASE", "OUT", "PIDFILE", "REPO", "key", "Tok", "MAX_LOAD1", "time")}
        b.PORT, b.BASE = self.port, f"http://127.0.0.1:{self.port}"
        b.OUT = b.REPO = self.d
        b.PIDFILE = self.d / "server.pid"
        self.saved["LOCK"], b.LOCK = b.LOCK, self.d / "window.lock"
        self.held = os.environ.pop("BENCH_LOCK_HELD", None)
        b.key, b.Tok, b.MAX_LOAD1 = (lambda: "test"), (lambda model: FakeTok()), 1e9
        b.TOK = FakeTok()
        b.time = Clock


    def tearDown(self):
        b.stop()
        for k, v in self.saved.items():
            setattr(b, k, v)
        os.environ.pop("BENCH_LOCK_HELD", None)
        if self.held is not None:
            os.environ["BENCH_LOCK_HELD"] = self.held
        self.tmp.cleanup()

    def serve(self, mode, boot):
        (self.d / "boot.txt").write_text(boot)
        cfg = {"name": f"fake-{mode}", "argv": [sys.executable, "-I", str(self.d / "fake.py"), str(self.port), mode,
                                                str(self.d / "boot.txt"), "--model", str(self.d), "--warmup-full"],
               "env_all": {}}
        return b.serve(cfg)

    def test_ready(self):
        self.assertLess(self.serve("ok", BOOT_OK), 30)
        r = b.chat([{"role": "user", "content": "x"}], 4)
        self.assertEqual((r["text"], r["finish"]), ("Hi", "length"))

    def test_lock_held_for_the_server(self):
        """A server takes the GPU lock and stop() gives it back; a 4xx boot gives it back too."""
        self.serve("ok", BOOT_OK)
        self.assertTrue(b.LOCK.is_dir())
        b.stop()
        self.assertFalse(b.LOCK.exists())
        with self.assertRaises(SystemExit):
            self.serve("404", BOOT_OK)
        self.assertFalse(b.LOCK.exists())

    def test_lock_given_back_before_boot(self):
        """An exit before the server starts (port taken, load too high) gives the lock back."""
        import socket
        with socket.socket() as sk:
            sk.bind(("127.0.0.1", self.port)); sk.listen()
            with self.assertRaises(SystemExit) as e:
                self.serve("ok", BOOT_OK)
        self.assertIn("is taken", str(e.exception))
        self.assertFalse(b.LOCK.exists())

    def test_crash_at_boot_gives_lock_back(self):
        with self.assertRaises(SystemExit) as e:
            self.serve("crash", BOOT_OK)
        self.assertIn("server exited 3", str(e.exception))
        self.assertFalse(b.PIDFILE.exists())
        self.assertFalse(b.LOCK.exists())

    def test_window_holds_lock(self):
        os.environ["BENCH_LOCK_HELD"] = "1"
        self.serve("ok", BOOT_OK)
        self.assertFalse(b.LOCK.exists())

    def test_4xx_stops_at_once(self):
        with self.assertRaises(SystemExit) as e:
            self.serve("404", BOOT_OK)
        self.assertIn("HTTP 404", str(e.exception))
        self.assertFalse(b.PIDFILE.exists())

    def test_failed_generation_stops_at_once(self):
        with self.assertRaises(SystemExit) as e:
            self.serve("finish-error", BOOT_OK)
        self.assertIn("the first request failed", str(e.exception))

    def test_no_drafter_stops(self):
        with self.assertRaises(SystemExit) as e:
            self.serve("ok", BOOT_NODRAFT)
        self.assertIn("the drafter did not load", str(e.exception))

    def test_stream_errors_raise(self):
        """An error event, a stream with no finish, and a finish of "error" each raise, so no run scores them."""
        self.serve("ok", BOOT_OK)
        for mode in ("error-event", "no-finish", "finish-error"):
            with self.subTest(mode=mode):
                b.stop()
                p = subprocess.Popen([sys.executable, "-I", str(self.d / "fake.py"), str(self.port), mode,
                                      str(self.d / "boot.txt")], stdout=subprocess.DEVNULL, start_new_session=True)
                b.PIDFILE.write_text(str(p.pid))
                while b.health() != 200:
                    b.time.sleep(0.05)
                with self.assertRaises(b.StreamError):
                    b.chat([{"role": "user", "content": "x"}], 4)


    def test_seedcheck(self):
        """seedcheck reports honoured from a server whose sampling follows `seed`, and ignored from one whose
        sampling does not."""
        (self.d / "boot.txt").write_text(BOOT_OK)
        for mode, want in (("seed", "honoured"), ("seed-ignored", "ignored")):
            with self.subTest(mode=mode):
                cfg = {"name": f"fake-{mode}", "argv": [sys.executable, "-I", str(self.d / "fake.py"), str(self.port),
                                                       mode, str(self.d / "boot.txt"), "--model", str(self.d),
                                                       "--warmup-full"], "env_all": {}}
                b.seedcheck(cfg)
                out = rows((self.d / f"seedcheck-fake-{mode}.jsonl").read_text())
                self.assertEqual([r.get("seed") for r in out[:4]], [b.SEED, b.SEED, None, None])
                self.assertEqual(out[-1]["verdict"], want)
        self.assertEqual(b.seed_verdict(["a", "a"], ["b", "b"]), "inconclusive")

    def test_gate_step_fails_loudly(self):
        """A gate step prints a verdict line per gate, records the run's provenance, server stats and memory peak,
        and exits non-zero when a gate fails."""
        (self.d / "boot.txt").write_text(BOOT_OK)
        (self.d / "config.json").write_text("{}")
        cfg = {"name": "fake", "argv": [sys.executable, "-I", str(self.d / "fake.py"), str(self.port), "ok",
                                        str(self.d / "boot.txt"), "--model", str(self.d), "--warmup-full"], "env_all": {}}
        path = self.d / "gates-fake.jsonl"
        bad = {"gate": "needle", "prompt_tokens": 1000, "found": [True, False, True], "followup_ttft_s": 1.0,
               "followup": "X", "followup_ok": True, "followup_cached": 990}
        with self.assertRaises(SystemExit) as e:
            b.gate_step(cfg, path, [("needle", lambda: b.emit(path, b.judged(dict(bad))))])
        self.assertIn("a gate failed", str(e.exception))
        last = rows(path.read_text())[-1]
        self.assertEqual(last["gate"], "run")
        self.assertEqual(last["prov"]["bin_sha256"], b.sha256(sys.executable))
        self.assertEqual(last["prov"]["pack_config_sha256"], b.sha256(self.d / "config.json"))
        self.assertEqual(last["server"]["plain_step_ms"], 19.4)
        self.assertGreater(last["mem_peak"]["samples"], 0)
        self.assertGreater(last["mem_peak"]["wired_compressed_gib"], 0)


def rows(text):
    return [json.loads(l) for l in text.strip().splitlines()]


# Gate rows as window final5 and lc720m4 wrote them, with the fields the new harness adds (cold_prompt).
FINAL5 = rows("""
{"gate": "graded", "passed": 16, "of": 16}
{"gate": "followtools", "size": "p30k", "cold_s": 80.9, "prompt_tokens": 38557, "follow1_s": 0.55, "follow1_cached": 38526, "follow1_prompt": 38567, "follow2_s": 1.18, "follow2_cached": 38536, "follow2_prompt": 38797}
{"gate": "longctx", "session": 0, "prompt_tokens": 128679, "cached": 0, "cold_s": 370.1}
{"gate": "longctx", "session": 0, "followup_ttft_s": 1.02, "cached": 128648, "prompt_tokens": 128701, "cold_prompt": 128679}
{"gate": "needle", "tokens": 215000, "prompt_tokens": 241670, "found": [true, true, true], "followup_ttft_s": 6.52, "followup": "TR7BZYZL", "followup_ok": true, "followup_cached": 241639}
""")
LC720M4 = rows("""
{"gate": "longctx", "session": 0, "prompt_tokens": 128679, "cached": 35686, "cold_s": 300.8}
{"gate": "longctx", "session": 0, "followup_ttft_s": 298.64, "cached": 35686, "prompt_tokens": 128717, "cold_prompt": 128679}
{"gate": "longctx", "session": 1, "followup_ttft_s": 311.21, "cached": 0, "prompt_tokens": 111455, "cold_prompt": 111438}
""")
LCSMOKE = rows("""
{"gate": "needle", "tokens": 115000, "prompt_tokens": 128743, "found": [false, false, false], "followup_ttft_s": 1.1, "followup": "", "followup_ok": false, "followup_cached": 128712}
{"gate": "odd", "total": true, "answers": 20, "tokens": 30000, "odd_chars": 9, "answers_with_odd": 4}
""")


class Gates(unittest.TestCase):
    def summary(self, rs):
        return {label: ok for label, ok, _ in b.gate_summary([b.judged(dict(r)) for r in rs])}

    def test_final5_passes(self):
        self.assertEqual(self.summary(FINAL5), {"graded": True, "followtools": True, "longctx": True, "needle": True})

    def test_uncached_follow_up_fails(self):
        """lc720m4's follow-ups re-read 129K and 111K tokens, and the old harness logged no verdict."""
        self.assertEqual(self.summary(LC720M4), {"longctx": False})
        why = b.judged(dict(LC720M4[1]))["why"]
        self.assertIn("reused 35686 of the previous 128679", why)
        self.assertIn("298.64 s", why)
        self.assertIn("cold session reused 35686", b.judged(dict(LC720M4[0]))["why"])

    def test_failed_needles_and_odd_fail(self):
        self.assertEqual(self.summary(LCSMOKE), {"needle": False, "odd": False})

    def test_summary_lines(self):
        lines = [line for _, _, line in b.gate_summary([b.judged(dict(r)) for r in FINAL5 + LC720M4])]
        self.assertIn("PASS graded: 1 of 1 rows", lines)
        self.assertTrue(any(l.startswith("FAIL longctx: 2 of 5 rows") for l in lines))

    def test_swap_during_a_gate_fails(self):
        """Swap in use can predate a gate; what the gate wrote to swap is what fails it."""
        quiet = {"gate": "mem", "of": "needle 242K", "swap_gib": 2.18, "swapped_out_mib": 0}
        busy = {**quiet, "of": "needle 255K", "swapped_out_mib": 900}
        self.assertEqual(self.summary([quiet]), {"mem": True})
        self.assertEqual(self.summary([quiet, busy]), {"mem": False})
        self.assertIn("900 MiB went to swap during needle 255K", b.judged(dict(busy))["why"])

    def test_full_window_needle_fits_the_window(self):
        """The largest needle stays under --ctx-size with room for its answer and follow-up."""
        ctx = 262144
        target = int((ctx - 6000) / b.NEEDLE_TOKENS_PER_TARGET)
        prompt = target * 241680 / 215000  # the measured prompt tokens per target on the pinned corpus
        self.assertLess(prompt + 128 + b.NEEDLE_REPLY, ctx)  # 128: the first answer and the follow-up's question
        self.assertGreater(prompt, 0.95 * ctx)

    def test_needle_turns_share_one_effort(self):
        """Both needle turns go at the default effort: the effort heads the prompt, so a follow-up at another effort
        would miss the first turn's cache."""
        calls = []

        def chat(msgs, n, **kw):
            calls.append(kw)
            return {"text": "1: A\n2: B\n3: C", "reasoning": "", "prompt_tokens": 100, "cached": 0, "ttft": 1.0,
                    "wall": 1.0, "finish": "stop", "server_tokens": 9}
        saved = b.chat, b.corpus
        b.chat, b.corpus = chat, lambda name="gate.txt": "line\n" * 1000
        try:
            with tempfile.TemporaryDirectory() as t:
                b.needle(Path(t) / "needle.jsonl", 100)
        finally:
            b.chat, b.corpus = saved
        self.assertEqual([kw.get("effort") for kw in calls], [None, None])

    def test_graded_cases_carry_no_second_verdict(self):
        case = {"gate": "graded", "effort": "none", "chat": "x", "pass": False}
        self.assertEqual(b.gate_summary([case]), [])

    @unittest.skipUnless(os.environ.get("BENCH_EVIDENCE"), "set BENCH_EVIDENCE to a window's folder")
    def test_saved_gates(self):
        """Every saved needle, followtools and graded row gets a verdict, and the lc720m4 window's longctx fails."""
        for f in sorted(Path(os.environ["BENCH_EVIDENCE"]).glob("gates-*.jsonl")):
            for r in rows(f.read_text()):
                if r["gate"] in ("needle", "followtools") or "passed" in r:
                    with self.subTest(file=f.name, row=r):
                        self.assertIsNotNone(b.judge(r))


# A row inside both NOISE_SERIES keys: the pack, a 26.11.4 engine, the minimal panel and the first window's harness.
IN_SERIES = {"cfg": {"argv": ["mlx-serve", "--model", "models/Inkling-2-Mini-Uncensored-8bit"]},
             "prov": {"engine": "26.11.4", "harness": "090883b3fb18"}, "panel_effort": "minimal"}


def row(name, flags=(), load=1.5, **scores):
    return {"name": name, "t": "-", "flags": list(flags), "env0": {"load1": load}, **IN_SERIES, **scores}


# Ledger B row 12's six thinkdef rates, the shape of a sampled workload.
THINKDEF_RATES = [53.3, 53.2, 55.1, 76.1, 57.5, 55.6]
# Ten runs whose speeds spread as thinkdef's do: the normal quantiles of 5%, 15% ... 95%, times its noise.
Z10 = [-1.645, -1.036, -0.674, -0.385, -0.126, 0.126, 0.385, 0.674, 1.036, 1.645]


def thinkdef_row(name, scale):
    rates = [round(v * scale, 2) for v in THINKDEF_RATES]
    return row(name, thinkdef_med=statistics.median(rates), thinkdef=[{"decode": v} for v in rates])


def mech_row(name, plain, **kw):
    return {**row(name, **kw), "server": {"plain_step_ms": plain, "spec": {"drafted_per_round": 2.57}}}


BOTH = lambda v: {"short": v, "long": v}
CAPS = {"a": {"short": "instrument/a.short.json", "long": "instrument/a.long.json"}}
INSTRUMENT = lambda e, **kw: {"engine": e, "t": "2026-12-07 10:00:00",
                              "kld": {"aa": BOTH(0.0), "band": BOTH(0.004), "chunk": 128, "captures": CAPS, **kw},
                              "ppl": {"a": BOTH(math.exp(0.7)), "chunk": BOTH(math.exp(0.7) * 1.005)},
                              "greedy_repeat": {"config": "ctl", "runs": 2, "prompts": 6, "identical": 6, "differ": []}}
# upstream's kl(), as in tests/inkling2_kld.py: KL(ref || cand) over two top-K dicts
KL_PY = ("import math\ndef kl(ref, cand):\n    if not ref or not cand:\n        return None\n"
         "    p = {k: math.exp(v) for k, v in ref.items()}\n    q = {k: math.exp(cand[k]) for k in ref}\n"
         "    return sum(p[k] * math.log(p[k] / q[k]) for k in p)\n")


def capture(ps, lp=-0.7):
    """A KLD capture of one document: a two-token top-K at each position, and each token's own logprob."""
    top = lambda p: {"x": math.log(p), "y": math.log(1 - p)}
    return {"docs": [{"file": "d0", "tokens": ["s"] + ["t"] * len(ps), "top": [{}] + [top(p) for p in ps],
                      "logprob": [None] + [lp] * len(ps)}]}


def run_compare(ledger, *args, instrumented=("26.11.4", "26.12.1")):
    """compare on a ledger, with an instrument check beside it for each engine in instrumented, when the ledger is
    a test's own, in a temporary folder: never in a real results folder."""
    folder = Path(ledger).resolve().parent
    if folder.is_relative_to(Path(tempfile.gettempdir()).resolve()):
        for e in instrumented:
            (folder / "instrument").mkdir(exist_ok=True)
            (folder / "instrument" / f"{e}.json").write_text(json.dumps(INSTRUMENT(e)))
            for c in CAPS["a"].values():
                (folder / c).write_text(json.dumps(capture([0.5])))
    return subprocess.run([sys.executable, str(HERE / "bench.py"), "compare", "--ledger", str(ledger), *args],
                          capture_output=True, text=True)


class KeepRule(unittest.TestCase):
    # Ledger values from the 2026-11-28 decode window: ctl-dec3 three times, h100 and h090 twice each.
    CTRL = [row("ctl-dec3", greedy_med=53.8, t1_med=52.3), row("ctl-dec3", greedy_med=52.8, t1_med=51.9),
            row("ctl-dec3", greedy_med=53.0, t1_med=51.0)]
    H100 = [row("h100", greedy_med=54.4, t1_med=53.3), row("h100", greedy_med=54.5, t1_med=53.5)]
    H090 = [row("h090", greedy_med=53.0, t1_med=50.2), row("h090", greedy_med=53.5, t1_med=49.6)]

    def verdicts(self, ctrl, cand, targets=()):
        lines, verdict = b.keep_rule(ctrl, cand, targets)
        return {l.split()[0]: l.split()[1] for l in lines if not l.startswith("no targets")}, verdict

    def line(self, ctrl, cand, metric):
        return next(l for l in b.keep_rule(ctrl, cand)[0] if l.startswith(metric + " "))

    def test_gain_counts_on_a_declared_target(self):
        """h100 beat every control on both. t1's interval lies above 1 at its 1.6% MDE; greedy's 2.7% stays inside
        its 3.3% MDE at 2 v 3. Only a declared target's gain counts."""
        both = ["greedy_med", "t1_med"]
        self.assertEqual(self.verdicts(self.CTRL, self.H100, both), ({"greedy_med": "-", "t1_med": "GAIN"}, "KEEP"))
        lines, verdict = b.keep_rule(self.CTRL, self.H100)
        self.assertEqual(verdict, "NEUTRAL")
        self.assertIn("no targets declared: no gain can count", lines)
        self.assertTrue(self.line(self.CTRL, self.H100, "t1_med").endswith("(not a target)"))

    def test_gain_on_both(self):
        """A greedy gain of 5% clears its 3.3% MDE at 2 v 3 beside h100's t1 gain: both targets gain."""
        cand = [row("x", greedy_med=55.6, t1_med=53.3), row("x", greedy_med=55.8, t1_med=53.5)]
        self.assertEqual(self.verdicts(self.CTRL, cand, ["greedy_med", "t1_med"]),
                         ({"greedy_med": "GAIN", "t1_med": "GAIN"}, "KEEP"))

    def test_loss_over_the_bar(self):
        """h090's sampled decode lost 3.9% of the median, over max(3%, its 1.6% MDE), and its interval reached
        0.984. On its target that counts; as the one loss on another metric, inside 1.5 bars, it asks for a
        rerun sized to resolve its 0.9% past the bar."""
        self.assertEqual(self.verdicts(self.CTRL, self.H090, ["t1_med"]),
                         ({"greedy_med": "-", "t1_med": "LOSS"}, "REJECT"))
        self.assertEqual(self.verdicts(self.CTRL, self.H090, ["greedy_med"])[1],
                         "CONFIRM: rerun t1_med with 7 runs an arm, for its 3.9% loss")

    def test_trade(self):
        """A 5.1% loss passes 1.5 bars, so it counts on a metric that is not a target."""
        cand = [row("x", greedy_med=55.6, t1_med=49.0), row("x", greedy_med=55.8, t1_med=49.5)]
        self.assertEqual(self.verdicts(self.CTRL, cand, ["greedy_med"])[1], "TRADE")

    def test_two_weak_losses_count(self):
        ctrl = [row("c", t1_med=52.3, thinkdef_med=56.0), row("c", t1_med=51.9, thinkdef_med=55.2),
                row("c", t1_med=51.0, thinkdef_med=56.0)]
        cand = [row("x", t1_med=50.2, thinkdef_med=52.5), row("x", t1_med=49.6, thinkdef_med=52.8)]
        self.assertEqual(self.verdicts(ctrl, cand, ["greedy_med"]), ({"t1_med": "LOSS", "thinkdef_med": "LOSS"}, "REJECT"))

    def test_gain_with_a_lone_loss_asks_for_a_rerun(self):
        ctrl = [row("c", greedy_med=v, t1_med=w) for v, w in ((53.8, 52.3), (52.8, 51.9), (53.0, 51.0))]
        cand = [row("x", greedy_med=v, t1_med=w) for v, w in ((55.6, 50.2), (55.8, 49.6))]
        v, verdict = self.verdicts(ctrl, cand, ["greedy_med"])
        self.assertEqual((v["greedy_med"], v["t1_med"]), ("GAIN", "LOSS"))
        self.assertTrue(verdict.startswith("CONFIRM: rerun t1_med"))

    def test_td_loss(self):
        """td-1.0's reasoning ran 6% under its controls. The old rule's 10% bar (the range of 13 panels) let it
        pass; thinkdef's noise is 2.9% a run, so at 2 v 3 runs the bar is max(3%, 5.3% MDE). On its target it
        counts; alone elsewhere it asks for 8 runs an arm."""
        ctrl = [row("ctl-td", thinkdef_med=v) for v in (55.2, 56.0, 56.0)]
        cand = [row("td-1.0", thinkdef_med=v) for v in (52.5, 52.8)]
        self.assertEqual(self.verdicts(ctrl, cand, ["thinkdef_med"]), ({"thinkdef_med": "LOSS"}, "REJECT"))
        self.assertEqual(self.verdicts(ctrl, cand)[1], "CONFIRM: rerun thinkdef_med with 8 runs an arm, for its 6.0% loss")
        self.assertIn("loss bar 5.3%", self.line(ctrl, cand, "thinkdef_med"))

    def test_lower_is_better(self):
        """A follow-up 0.18 s slower is a loss on any metric: past its bar and its interval below 0.97."""
        ctrl = [row("c", follow_p3k_s=0.46), row("c", follow_p3k_s=0.47)]
        cand = [row("x", follow_p3k_s=0.28), row("x", follow_p3k_s=0.29)]
        self.assertEqual(self.verdicts(ctrl, cand, ["follow_p3k_s"]), ({"follow_p3k_s": "GAIN"}, "KEEP"))
        self.assertEqual(self.verdicts(cand, ctrl), ({"follow_p3k_s": "LOSS"}, "REJECT"))

    def test_one_rounding_step_is_no_loss(self):
        """Follow-ups are recorded to 10 ms: 0.28 s to 0.29 s is one step, 3.6%, and not a loss."""
        ctrl = [row("c", follow_p3k_s=0.28) for _ in range(3)]
        cand = [row("x", follow_p3k_s=0.29) for _ in range(3)]
        self.assertEqual(self.verdicts(ctrl, cand), ({"follow_p3k_s": "-"}, "NEUTRAL"))

    def test_one_run_an_arm_decides_nothing(self):
        lines, verdict = b.keep_rule(self.CTRL, self.H100[:1], ["greedy_med"])
        self.assertTrue(all("too few runs" in l for l in lines))
        self.assertIn("MDE 4.2% at 1 v 3; 3% needs 3 an arm", lines[0])
        self.assertEqual(verdict, "NEUTRAL")

    def test_thinkdef_gain_at_two_runs_is_neutral(self):
        """A real 3% thinkdef gain at 2 runs an arm cannot show: the MDE is 5.8%, and compare says 8 would do."""
        ctrl = [thinkdef_row("c", s) for s in (0.98, 1.02)]
        cand = [thinkdef_row("x", 1.03 * s) for s in (0.98, 1.02)]
        v, verdict = self.verdicts(ctrl, cand, ["thinkdef_med"])
        self.assertEqual((v["thinkdef_med"], verdict), ("-", "NEUTRAL"))
        line = self.line(ctrl, cand, "thinkdef_med")
        self.assertIn("ratio 1.030", line)
        self.assertIn("paired by prompt", line)
        self.assertIn("MDE 5.8% at 2 v 2; 3% needs 8 an arm", line)

    def test_thinkdef_gain_at_ten_runs(self):
        """The same 3% gain at 10 runs an arm, each arm spread by thinkdef's noise: its interval clears 1."""
        ctrl = [thinkdef_row("c", 1 + b.NOISE["thinkdef_med"] * z) for z in Z10]
        cand = [thinkdef_row("x", 1.03 * (1 + b.NOISE["thinkdef_med"] * z)) for z in Z10]
        v, verdict = self.verdicts(ctrl, cand, ["thinkdef_med"])
        self.assertEqual((v["thinkdef_med"], verdict), ("GAIN", "KEEP"))
        self.assertIn("MDE 2.6% at 10 v 10", self.line(ctrl, cand, "thinkdef_med"))

    def test_targeted_mechanism(self):
        """A 2.6% faster plain step clears its 1.4% MDE at 2 v 2: a gain only when the change targets it. A
        mechanism gain with a tok/s loss is a trade."""
        ctrl = [mech_row("c", 19.3), mech_row("c", 19.4)]
        cand = [mech_row("x", 18.8), mech_row("x", 18.9)]
        self.assertEqual(self.verdicts(ctrl, cand, ["plain_step_ms"]),
                         ({"plain_step_ms": "GAIN", "drafted_per_round": "info"}, "KEEP"))
        self.assertEqual(self.verdicts(ctrl, cand)[1], "NEUTRAL")
        ctrl = [mech_row("c", 19.3, t1_med=51.9), mech_row("c", 19.4, t1_med=52.3)]
        cand = [mech_row("x", 18.8, t1_med=49.0), mech_row("x", 18.9, t1_med=49.5)]
        self.assertEqual(self.verdicts(ctrl, cand, ["plain_step_ms"])[1], "TRADE")

    def test_zero_mechanism_has_no_ratio(self):
        """A sampled-only panel can run no copy round: copy_per_round reads 0 and gets no ratio, not a crash."""
        mk = lambda name, plain, cp: {**row(name), "server": {"plain_step_ms": plain, "spec": {"copy_per_round": cp}}}
        ctrl = [mk("c", 18.8, 0), mk("c", 18.7, 7.0)]
        cand = [mk("x", 18.8, 0), mk("x", 18.8, 0)]
        lines, _ = b.keep_rule(ctrl, cand, ["plain_step_ms"])
        self.assertIn("a run reads 0", next(l for l in lines if l.startswith("copy_per_round ")))

    def test_mechanism_needs_the_same_workloads(self):
        ctrl = [{**mech_row("c", 19.3), "cfg": {}} for _ in range(2)]
        cand = [{**mech_row("x", 18.8), "cfg": {"workloads": ["greedy"]}} for _ in range(2)]
        lines, verdict = b.keep_rule(ctrl, cand, ["plain_step_ms"])
        self.assertTrue(all("not comparable" in l for l in lines))
        self.assertEqual(verdict, "NEUTRAL")

    def test_depth_and_totals(self):
        ctrl = [{**row("c", thinkdef_tot=50.0), "depth": [{"decode": 41.0}, {"decode": 36.0}]} for _ in range(2)]
        cand = [{**row("x", thinkdef_tot=56.0), "depth": [{"decode": d}, {"decode": 30.0}]} for d in (41.2, 40.8)]
        v, verdict = self.verdicts(ctrl, cand, ["thinkdef_tot"])
        self.assertEqual((v["thinkdef_tot"], v["depth_0"], v["depth_1"], verdict), ("GAIN", "-", "LOSS", "TRADE"))

    def test_tot_from_requests(self):
        """A row from before KEY_tot scores it from its requests: every token after the first over every second."""
        r = row("old", t1=[{"n": 385, "decode": 48.0}, {"n": 193, "decode": 64.0, "gen_s": 3.0}])
        self.assertEqual(b.scores(r)["t1_tot"], round((384 + 192) / (8.0 + 3.0), 1))

    def test_startup_decides_nothing(self):
        ctrl = [row("c", greedy_med=53.0, startup_s=2.2), row("c", greedy_med=53.1, startup_s=3.3)]
        cand = [row("x", greedy_med=53.0, startup_s=12.3), row("x", greedy_med=53.2, startup_s=12.3)]
        self.assertEqual(self.verdicts(ctrl, cand), ({"greedy_med": "-", "startup_s": "info"}, "NEUTRAL"))

    def test_void_rows(self):
        self.assertIsNone(b.void(row("c")))
        self.assertIn("BACKUP_RUNNING", b.void(row("c", flags=["BACKUP_RUNNING", "LOOP:edit"])))
        self.assertIn("load 11.8", b.void(row("final-think", load=11.8)))
        self.assertEqual(b.void(row("c", flags=["IO_BUSY", "GPU_FAULT"])), "GPU_FAULT, IO_BUSY")

    def test_compare_command(self):
        with tempfile.TemporaryDirectory() as t:
            ledger = Path(t) / "ledger.jsonl"
            ledger.write_text("".join(json.dumps(r) + "\n" for r in
                                      [self.CTRL[0], self.H090[0], self.CTRL[1], self.H090[1], self.CTRL[2],
                                       row("ctl-dec3", ["BACKUP_RUNNING"], greedy_med=40.0, t1_med=40.0)]))
            r = run_compare(ledger, "1", "3", "-2", "-1", "vs", "h090")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("row 6 ctl-dec3 -: VOID, BACKUP_RUNNING", r.stdout)
            self.assertNotIn("seed:", r.stdout)
            self.assertIn("VERDICT CONFIRM: rerun t1_med", r.stdout)
            aimed = [{**x, "cfg": {**x["cfg"], "targets": ["t1_med"]}} for x in self.H090]
            ledger.write_text(ledger.read_text() + "".join(json.dumps(x) + "\n" for x in aimed))
            r = run_compare(ledger, "1", "3", "5", "vs", "7", "8")
            self.assertIn("targets: t1_med", r.stdout)
            self.assertTrue(r.stdout.rstrip().endswith("VERDICT REJECT"), r.stdout)
            r = run_compare(ledger, "--effect", "1%", "1", "3", "vs", "h090")
            self.assertIn("1% needs 26 an arm", r.stdout)
            (Path(t) / "seedcheck-control.jsonl").write_text(
                json.dumps({"gate": "seedcheck", "seed": 1234, "sha256": "x"}) + "\n" +
                json.dumps({"gate": "seedcheck", "name": "control", "t": "2026-11-30 10:00:00", "verdict": "honoured"}) + "\n")
            self.assertIn("can use the paired interval", run_compare(ledger, "1", "3", "vs", "h090").stdout)

    def test_compare_leaves_out_metrics_of_mixed_panel_efforts(self):
        """Rows from before PANEL_EFFORT ran the low-effort workloads at `none`, which times other text on a build
        with upstream's #1400: across efforts compare drops those workloads' metrics and judges the rest."""
        ctrl = [{**x, "thinkdef_med": v} for x, v in zip(self.CTRL, (55.0, 55.5, 56.0))]
        for x in ctrl:
            del x["panel_effort"]
        new = [{**x, "panel_effort": b.PANEL_EFFORT, "thinkdef_med": v} for x, v in zip(self.H090, (55.2, 55.8))]
        with tempfile.TemporaryDirectory() as t:
            ledger = Path(t) / "ledger.jsonl"
            ledger.write_text("".join(json.dumps(r) + "\n" for r in ctrl + new))
            r = run_compare(ledger, "1", "2", "3", "vs", "h090")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("panel at minimal: h090", r.stdout)
            self.assertIn("panel at none: ctl-dec3", r.stdout)
            self.assertRegex(r.stdout, r"greedy_med +- +not comparable: the arms asked it at different efforts")
            self.assertRegex(r.stdout, r"thinkdef_med +- +candidate 55.2-55.8")
            lines, _ = b.keep_rule(ctrl, new, ["greedy_med", "thinkdef_med"], skip={"greedy_med": "not comparable"})
            self.assertIn("targets not judged: greedy_med", lines)
            self.assertNotIn("not comparable", run_compare(ledger, "4", "vs", "5").stdout)
            self.assertNotIn("OUT OF SERIES", run_compare(ledger, "4", "vs", "5").stdout)
            self.assertRegex(run_compare(ledger, "1", "2", "vs", "3").stdout,
                             r"greedy_med +- +NOISE OUT OF SERIES: ctl-dec3: panel effort none, not minimal")
            n = subprocess.run([sys.executable, str(HERE / "bench.py"), "noise", "--ledger", str(ledger), "1", "4"],
                               capture_output=True, text=True)
            self.assertNotEqual(n.returncode, 0)
            self.assertIn("different efforts", n.stderr)

    def test_compare_refuses_rows_outside_the_noise_series(self):
        """A metric's noise is judged only on rows of its series: another pack, an engine it was not measured on or a
        harness before its window leave that metric without a verdict."""
        other = [{**x, "prov": {"engine": "26.12.1", "harness": "090883b3fb18"}} for x in self.H090]
        with tempfile.TemporaryDirectory() as t:
            ledger = Path(t) / "ledger.jsonl"
            ledger.write_text("".join(json.dumps(r) + "\n" for r in self.CTRL + other))
            out = run_compare(ledger, "1", "2", "3", "vs", "h090").stdout
            self.assertRegex(out, r"greedy_med +- +NOISE OUT OF SERIES: h090: engine 26.12.1, not 26.11.4 or 26.12.2; "
                                  r"candidate 53.25 vs control 53 \(\+0.5%\)")
            self.assertTrue(out.rstrip().endswith("VERDICT NONE: all 2 metrics left out, above"), out)
            # one candidate run: too few runs judges nothing either
            ledger.write_text("".join(json.dumps(r) + "\n" for r in self.CTRL + self.H090[:1]))
            out = run_compare(ledger, "1", "2", "3", "vs", "h090").stdout
            self.assertIn("too few runs", out)
            self.assertTrue(out.rstrip().endswith("metrics left out, above"), out)
        r = row("x")
        self.assertIsNone(b.outside_series(r, b.SERIES_OF["greedy_med"]))
        self.assertIn("pack Other", b.outside_series({**r, "cfg": {"argv": ["s", "--model", "m/Other"]}},
                                                     b.SERIES_OF["think_med"]))
        self.assertIn("harness 34e46b8", b.outside_series({**r, "prov": {"engine": "26.11.4", "harness": "34e46b8"}},
                                                          b.SERIES_OF["greedy_med"]))  # #80, before #81
        self.assertIsNone(b.outside_series({**r, "prov": {"engine": "26.11.4", "harness": "600c78a"}},
                                           b.SERIES_OF["greedy_med"]))  # #82, after #81
        self.assertIn("engine unknown", b.outside_series({**r, "prov": {}}, b.SERIES_OF["think_med"]))

    def test_windows(self):
        at = lambda t, **kw: {"t": t, **kw}
        self.assertEqual(b.windows([at("2026-12-05 23:47:02"), at("2026-12-06 00:22:54")]), 1)
        self.assertEqual(b.windows([at("2026-12-05 23:47:02"), at("2026-12-06 14:13:57")]), 2)
        self.assertEqual(b.windows([at("-", window="a"), at("-", window="a"), at("-", window="b")]), 2)
        with tempfile.TemporaryDirectory() as t:
            ledger = Path(t) / "ledger.jsonl"
            ledger.write_text("".join(json.dumps({**r, "t": "2026-12-06 10:00:00"}) + "\n" for r in self.CTRL))
            n = subprocess.run([sys.executable, str(HERE / "bench.py"), "noise", "--ledger", str(ledger), "1", "2", "3"],
                               capture_output=True, text=True)
            self.assertIn("1 window: NOT ENOUGH for NOISE", n.stdout)

    def test_compare_gives_no_verdict_without_an_instrument_check(self):
        with tempfile.TemporaryDirectory() as t:
            ledger = Path(t) / "ledger.jsonl"
            ledger.write_text("".join(json.dumps(r) + "\n" for r in self.CTRL + self.H090))
            r = run_compare(ledger, "1", "2", "3", "vs", "h090", instrumented=())
            self.assertIn("no verdict: no instrument check for 26.11.4", r.stdout)
            self.assertTrue(r.stdout.rstrip().endswith("VERDICT NONE: a build has no instrument check"), r.stdout)
            self.assertIn("t1_med", r.stdout)  # the lines still print, for reading
            r = run_compare(ledger, "1", "2", "3", "vs", "h090").stdout
            self.assertRegex(r, r"VERDICT CONFIRM")
            self.assertIn("instrument 26.11.4 (2026-12-07 10:00:00): A/A KLD 0.00e+00 short, 0.00e+00 long; band (prefill "
                          "chunk 128 alone changed) KLD 4.00e-03 short, 4.00e-03 long; greedy 6/6 prompts repeat over 2 "
                          "runs (reported, not gated)", r)

    def kld_dir(self, t):
        d = Path(t)
        saved = b.OUT, b.SRC
        b.OUT, b.SRC = d / "out", d / "src"
        (b.SRC / "tests").mkdir(parents=True)
        (b.SRC / "tests" / "inkling2_kld.py").write_text(KL_PY)
        (b.OUT / "kld").mkdir(parents=True)
        (b.OUT / "instrument").mkdir()
        self.addCleanup(lambda: setattr(b, "OUT", saved[0]) or setattr(b, "SRC", saved[1]))
        return b.OUT

    def kldcompare(self, *args):
        """Why kldcompare gives no verdict, or None."""
        with contextlib.redirect_stdout(io.StringIO()):
            return b.kld_compare(*args)

    def test_kldcompare_gives_no_verdict_without_an_instrument_check(self):
        with tempfile.TemporaryDirectory() as t:
            out = self.kld_dir(t)
            self.assertIn("no capture", self.kldcompare("x"))
            for part in b.PARTS:
                (out / "kld" / f"x.{part}.json").write_text(json.dumps(capture([0.5])))
            self.assertIn("no instrument check for engine unknown", self.kldcompare("x"))
            (out / "kld" / "x.engine").write_text("26.12.2\n")
            self.assertIn("no instrument check for 26.12.2", self.kldcompare("x"))
            for c in CAPS["a"].values():
                (out / c).write_text(json.dumps(capture([0.5])))
            for bad in ({}, INSTRUMENT("26.12.1"), {**INSTRUMENT("26.12.2"), "ppl": {}},  # another engine, no ppl
                        {**INSTRUMENT("26.12.2"), "greedy_repeat": {"prompts": 6}},  # what instrument_line reads
                        INSTRUMENT("26.12.2", band=BOTH(0.0)),  # a band of 0 measured nothing
                        INSTRUMENT("26.12.2", captures={"a": {"short": "gone", "long": "gone"}})):
                (out / "instrument" / "26.12.2.json").write_text(json.dumps(bad))
                self.assertIn("the instrument check for 26.12.2 is incomplete", self.kldcompare("x"))
            (out / "instrument" / "26.12.2.json").write_text(json.dumps(INSTRUMENT("26.12.2")))
            self.assertIsNone(self.kldcompare("x"))

    def test_kldcompare_holds_movement_to_the_band(self):
        """The movement from the build's capture a, in KLD and perplexity, passes within the band and is a TRADE past
        it; a better perplexity always passes; the reference build is NAME's engine unless one is named."""
        with tempfile.TemporaryDirectory() as t:
            out = self.kld_dir(t)
            for c in CAPS["a"].values():
                (out / c).write_text(json.dumps(capture([0.5, 0.5])))
            (out / "instrument" / "26.12.2.json").write_text(json.dumps(INSTRUMENT("26.12.2")))
            (out / "kld" / "x.engine").write_text("26.12.2\n")

            def cand(ps, lp=-0.7):
                for part in b.PARTS:
                    (out / "kld" / f"x.{part}.json").write_text(json.dumps(capture(ps, lp)))
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    self.assertIsNone(b.kld_compare("x"))
                return buf.getvalue()
            r = cand([0.5, 0.51])
            self.assertIn("instrument 26.12.2 (2026-12-07 10:00:00): A/A KLD", r)
            self.assertRegex(r, r"short: movement KLD 1\.00e-04, band 4\.00e-03; perplexity 2\.0138 to 2\.0138 \(\+0\.0000%\), "
                                r"band 0\.5000%")
            self.assertTrue(r.rstrip().endswith("\nPASS-band"), r)
            self.assertTrue(cand([0.5, 0.7]).rstrip().endswith(
                "TRADE: movement 4.36e-02 over band 4.00e-03 (short); the user decides"))
            self.assertTrue(cand([0.5, 0.5], lp=-0.8).rstrip().endswith(
                "TRADE: perplexity +10.5171% over band 0.5000% (short); the user decides"))
            self.assertTrue(cand([0.5, 0.5], lp=-0.6).rstrip().endswith("PASS-band"))  # better perplexity
            self.assertNotIn("loss", cand([0.5, 0.7]).lower())
            self.assertIn("no instrument check for 26.11.4", self.kldcompare("x", "26.11.4"))  # an upgrade's old build
            for part in b.PARTS:  # another tokenizer, or another corpus
                (out / "kld" / f"x.{part}.json").write_text(json.dumps(capture([0.5, 0.5]) | {"docs": [
                    {**capture([0.5, 0.5])["docs"][0], "tokens": ["s", "u", "t"]}]}))
            self.assertIn("do not score the same text in the same tokens", self.kldcompare("x"))
            (out / "kld" / "x.short.json").write_text("{\"docs\": [")  # a truncated capture
            self.assertIn("cannot score x", self.kldcompare("x"))

    def instrument_fakes(self, ps):
        booted, asked = [], iter(range(100))
        boot = iter(["a", "b", "chunk"])
        fakes = {"serve": lambda c: booted.append((next(boot), c["argv"])), "stop": lambda: None,
                 "engine_of": lambda p: "26.12.2", "provenance": lambda c: {"bin_sha256": "f" * 64, "harness": "abc"},
                 "kld_collect": lambda o, extra: Path(o).write_text(json.dumps(capture(ps[booted[-1][0]]))),
                 "chat": lambda *a, **k: {"text": "t", "reasoning": str(next(asked)) if booted[-1][0] == "b" else "r"}}
        saved = {k: getattr(b, k) for k in fakes}
        self.addCleanup(lambda: [setattr(b, k, v) for k, v in saved.items()])
        for k, v in fakes.items():
            setattr(b, k, v)
        return booted

    def test_instrument_records_the_band(self):
        """Three boots, a, b and a --prefill-chunk one: aa is a against b, the band a against the chunk boot; greedy
        repeat is counted and gates nothing."""
        with tempfile.TemporaryDirectory() as t:
            out = self.kld_dir(t)
            booted = self.instrument_fakes({"a": [0.5, 0.5], "b": [0.5, 0.5], "chunk": [0.5, 0.52]})
            b.instrument({"name": "ctl", "argv": ["/bin/mlx-serve", "--prefill-chunk", "8192"]}, 128)
            self.assertEqual([x[1] for x in booted], [["/bin/mlx-serve", "--prefill-chunk", "8192"]] * 2 +
                             [["/bin/mlx-serve", "--prefill-chunk", "128"]])
            r = json.loads((out / "instrument" / "26.12.2.json").read_text())
            self.assertIsNone(b.instrument_note("26.12.2", out))
            self.assertEqual(r["kld"]["aa"], {"short": 0.0, "long": 0.0})
            self.assertTrue(0 < r["kld"]["band"]["short"] < 1e-3)
            self.assertEqual((r["kld"]["chunk"], r["kld"]["builds_recorded"]), (128, True))
            self.assertEqual(r["kld"]["captures"]["a"]["short"], "instrument/ctl.26.12.2.a.short.json")
            self.assertEqual(r["greedy_repeat"]["differ"], list(range(len(b.GREEDY))))
            self.assertEqual(r["greedy_repeat"]["identical"], 0)

    def test_instrument_refuses_a_band_that_measures_nothing(self):
        """A CHUNK at or over the echo prefill's cap, or the config's own width, changes nothing, so it is refused
        before any boot; a chunk capture equal to a writes no file."""
        with tempfile.TemporaryDirectory() as t:
            out = self.kld_dir(t)
            booted = self.instrument_fakes({"a": [0.5, 0.5], "b": [0.5, 0.5], "chunk": [0.5, 0.5]})
            for argv, chunk in ((["/bin/mlx-serve"], 256), (["/bin/mlx-serve"], 512),
                                (["/bin/mlx-serve", "--prefill-chunk", "128"], 128)):
                with self.assertRaises(SystemExit) as e:
                    b.instrument({"name": "ctl", "argv": argv}, chunk)
                self.assertIn("does not change a KLD capture's prefill", str(e.exception))
            self.assertEqual(booted, [])
            with self.assertRaises(SystemExit) as e:
                b.instrument({"name": "ctl", "argv": ["/bin/mlx-serve"]}, 128)
            self.assertIn("measured no band; no file written", str(e.exception))
            self.assertFalse((out / "instrument" / "26.12.2.json").exists())

    def test_kld_step_goes_on_without_an_instrument_check(self):
        """A kld: step with no instrument file prints NO VERDICT and returns, so a window runs its next step."""
        with tempfile.TemporaryDirectory() as t:
            out = self.kld_dir(t)
            self.instrument_fakes({"a": [0.5]})
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                b.kld({"name": "x", "argv": ["/bin/mlx-serve"]})
            self.assertIn("NO VERDICT: no instrument check for 26.12.2", buf.getvalue())
            self.assertEqual((out / "kld" / "x.engine").read_text(), "26.12.2\n")

    def test_kld_mean_at_full_precision(self):
        """Two captures that differ at one position in 1e-6 read as such, not as upstream's printed 0.0000."""
        with tempfile.TemporaryDirectory() as t:
            d = self.kld_dir(t)
            (d / "a.json").write_text(json.dumps(capture([0.5, 0.5, 0.5])))
            (d / "b.json").write_text(json.dumps(capture([0.5, 0.5, 0.501])))
            mean, n = b.kld_mean(d / "a.json", d / "b.json")
            self.assertEqual(n, 1)
            self.assertTrue(0 < mean < 1e-5, mean)

    def test_engine_of(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "mlx-serve"
            p.write_bytes(b"\0lib 1.2.3-x\0mlx-serve %s\x0026.12.2-dev-v26122i\0 (fast)\0")
            self.assertEqual(b.engine_of(p), "26.12.2")
            p.write_bytes(b"\x0026.11.4-inkling2-m1-0d116a86\0" b"26.12.2-stock\0")
            self.assertIsNone(b.engine_of(p))  # two releases named: no answer
            self.assertIsNone(b.engine_of(Path(t) / "absent"))

    def test_compare_refuses_different_text(self):
        """r5 reasons at `none` and a 26.12.1 build does not (#1400): their greedy timings are of different text, so
        greedy, the concurrency metrics, which send its prompts, and the other metrics the panel effort moves get
        DIFFERENT TEXT. With greedy's text the same, t1 is judged."""
        reasons = lambda k: [{"reasoning_chars": k, "n": 384}] * 6
        ctrl = [{**x, "greedy": reasons(900), "t1": reasons(800)} for x in self.CTRL]
        new = [{**x, "greedy": reasons(0), "t1": reasons(820), "c2_aggregate": 90.0} for x in self.H090]
        ctrl = [{**x, "c2_aggregate": 92.0} for x in ctrl]
        with tempfile.TemporaryDirectory() as t:
            ledger = Path(t) / "ledger.jsonl"
            ledger.write_text("".join(json.dumps(r) + "\n" for r in ctrl + new))
            r = run_compare(ledger, "1", "2", "3", "vs", "h090")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertRegex(r.stdout, r"greedy_med +- +DIFFERENT TEXT: greedy's median reasoning_chars 0 candidate "
                                       r"vs 900 control, past its 35% bar")
            self.assertRegex(r.stdout, r"c2_aggregate +- +DIFFERENT TEXT")
            self.assertRegex(r.stdout, r"t1_med +- +DIFFERENT TEXT: greedy's")  # the panel effort reads differently
            self.assertIn("VERDICT NONE: all 3 metrics left out, above", r.stdout)  # #91: nothing judged
            same = [{**x, "greedy": reasons(900)} for x in new]
            ledger.write_text("".join(json.dumps(x) + "\n" for x in ctrl + same))
            r = run_compare(ledger, "1", "2", "3", "vs", "h090")
            self.assertRegex(r.stdout, r"t1_med +LOSS +candidate")
            self.assertNotIn("not judged", r.stdout)

    def test_text_bar_edges(self):
        rows_ = lambda k, n=384: [{"thinkdef": [{"reasoning_chars": k, "n": n}]}]
        self.assertEqual(b.different_text(rows_(1000), rows_(2070)), {})  # 1.07: at the bar, not past it
        self.assertIn("reasoning_chars 2080", b.different_text(rows_(1000), rows_(2080))["thinkdef"])
        self.assertIn("median n 300", b.different_text(rows_(1000, 384), rows_(1000, 300))["thinkdef"])
        self.assertEqual(b.different_text(rows_(0), rows_(0)), {})
        self.assertEqual(b.different_text([{}], rows_(5)), {})  # a row that did not run the workload decides nothing

    def test_plan(self):
        r = subprocess.run([sys.executable, str(HERE / "bench.py"), "plan", "3%", "thinkdef", "edit_chars_med"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        need = {l.split()[0]: int(l.split()[2]) for l in r.stdout.splitlines()[1:-1]}
        self.assertEqual(need, {"thinkdef_med": 8, "thinkdef_tot": 7, "edit_chars_med": 2})
        self.assertIn("8 runs an arm", r.stdout)
        self.assertEqual(b.runs_for("t1_med", 0.03), b.MIN_RUNS)

    def test_noise_of(self):
        rows_ = [row("c", greedy_med=v) for v in (52.0, 53.0, 54.0)]
        self.assertEqual(b.noise_of(rows_), {"greedy_med": (round(1 / 53, 3), 3)})

    def test_noise_rows_are_known(self):
        self.assertEqual(set(b.NOISE), {m for m, _ in b.METRICS})

    @unittest.skipUnless(os.environ.get("BENCH_EVIDENCE"), "set BENCH_EVIDENCE to a window's folder")
    def test_saved_ledger(self):
        """On ledger B's own rows, paired by prompt: td-1.0 loses to ctl-td, and two arms of the r1 code
        (f5-ctl, row 18 void for load) come out neutral."""
        ledger = Path(os.environ["BENCH_EVIDENCE"]) / "ledger.jsonl"
        rows_ = [json.loads(l) for l in ledger.read_text().splitlines()]
        pick = lambda name: [r for r in rows_ if r["name"] == name and not b.void(r)]
        lines, verdict = b.keep_rule(pick("ctl-td"), pick("td-1.0"))
        self.assertEqual(verdict, "REJECT")
        self.assertTrue(any("paired by prompt" in l for l in lines))
        lines, verdict = b.keep_rule([rows_[n - 1] for n in (15, 17, 19)], [rows_[n - 1] for n in (21, 23)])
        self.assertEqual(verdict, "NEUTRAL")
        r = run_compare(ledger, "15", "17", "18", "19", "vs", "21", "23")
        self.assertIn("row 18 f5-ctl", r.stdout)
        # Their binaries are gone and they predate prov.engine, so compare cannot place them in any noise series.
        self.assertRegex(r.stdout, r"thinkdef_med +- +NOISE OUT OF SERIES: f5-ctl: engine unknown")
        self.assertIn("VERDICT NONE: a build has no instrument check", r.stdout)

    @unittest.skipUnless(os.environ.get("BENCH_EVIDENCE") and
                         (Path(os.environ.get("BENCH_EVIDENCE", "/")).parent / "ledger.jsonl").exists(),
                         "set BENCH_EVIDENCE to ledger B's folder, beside ledger A")
    def test_text_bar_from_the_ledger(self):
        """TEXT_BAR is the largest split of two 2-run arms of one setup in ledger A's first 219 rows, rounded up."""
        ev = Path(os.environ["BENCH_EVIDENCE"])
        rows_ = [json.loads(l) for l in (ev.parent / "ledger.jsonl").read_text().splitlines()[:219]]
        setups = {}
        for r in rows_:
            if not b.void(r):
                key = (r["name"], r.get("panel_effort", "none"), (r.get("prov") or {}).get("bin_sha256") or r["cfg"]["argv"][0])
                setups.setdefault(key, []).append(r)
        got = {w: {f: 0.0 for f in bars} for w, bars in b.TEXT_BAR.items()}
        for g in (g for g in setups.values() if len(g) >= 4):
            for one in itertools.combinations(range(len(g)), 2):
                for two in itertools.combinations([j for j in range(len(g)) if j not in one], 2):
                    for w, bars in got.items():
                        for f in bars:
                            x, y = (b.text_median([g[j] for j in arm], w, f) for arm in (one, two))
                            if x is not None and y is not None:
                                bars[f] = max(bars[f], b.text_split(x, y))
        self.assertEqual({w: {f: math.ceil(v * 100) / 100 for f, v in bars.items()} for w, bars in got.items()},
                         b.TEXT_BAR)

    @unittest.skipUnless(os.environ.get("BENCH_EVIDENCE") and
                         (Path(os.environ.get("BENCH_EVIDENCE", "/")).parent / "ledger.jsonl").exists(),
                         "set BENCH_EVIDENCE to ledger B's folder, beside ledger A")
    def test_noise_from_the_ledgers(self):
        """NOISE is noise_of() over the rows it cites: AT_PANEL_EFFORT metrics and the plain step the larger of r5's
        and v26122i's six panels at PANEL_EFFORT, the rest the 14 admitted r1 panels."""
        ev = Path(os.environ["BENCH_EVIDENCE"])
        pick = lambda path, ns: [json.loads(l) for i, l in enumerate(path.read_text().splitlines(), 1) if i in ns]
        rows_ = pick(ev.parent / "ledger.jsonl", {74, 75, 77, 79}) + \
            pick(ev / "ledger.jsonl", {12, 15, 17, 19, 21, 23, 24, 26, 27, 29})
        r5 = pick(ev.parent / "ledger.jsonl", {204, 205, 209, 213, 214, 218})
        v26122i = pick(ev.parent / "ledger.jsonl", {202, 206, 210, 212, 216, 217})
        for rows in (rows_, r5, v26122i):
            self.assertFalse(any(b.void(r) for r in rows))
        # Each series' rows lie inside its key and span two windows. The minimal rows' binaries still match their
        # sha256, so their engines are read; the r1 rows' binaries are gone, so only their pack can be checked.
        for r in r5 + v26122i:
            self.assertIsNone(b.outside_series(r, b.SERIES_OF["greedy_med"]), (r["name"], r["t"]))
        for r in rows_:
            self.assertIn("engine unknown", b.outside_series(r, b.SERIES_OF["think_med"]), (r["name"], r["t"]))
        for rows in (r5, v26122i, rows_):
            self.assertGreaterEqual(b.windows(rows), b.MIN_WINDOWS)
        for name, rows in (("r5", r5), ("v26122i", v26122i)):
            self.assertEqual({r["name"] for r in rows}, {name})
            self.assertEqual({r.get("panel_effort") for r in rows}, {b.PANEL_EFFORT})
        low = b.AT_PANEL_EFFORT | {"plain_step_ms"}
        got = {m: cv for m, (cv, n) in b.noise_of(rows_).items() if m not in low}
        two = [b.noise_of(r5), b.noise_of(v26122i)]
        got.update({m: max(s[m][0] for s in two) for m in low})
        self.assertEqual(got, b.NOISE)


if __name__ == "__main__":
    # serve() leaves its server's Popen and log file to the process's end, as a window does.
    warnings.simplefilter("ignore", ResourceWarning)
    unittest.main(verbosity=1)
