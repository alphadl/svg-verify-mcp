"""Exercise the five nodes via a local ComfyUI queue. No models are downloaded."""
import argparse
import hashlib
import json
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request


TANGO = {
    "tango_applications_graphics.svg": "3b65ea7b6890dec6cbea5b32df73930e6942390705ad428f48e2ee14bf30ebf5",
    "tango_face_smile.svg": "887eeda5dcd81239c19278e426507b388f91f2d49aa545b06ce9194d0a9c8c25",
    "tango_weather_few_clouds.svg": "b37e0f987453f362b74e4b667d3494a0e20ef685d4d2460c2f618e99b2735a30",
}
TANGO_URL = ("https://raw.githubusercontent.com/gulucaptain/ComfyUI-Unlimited-SVG/"
             "f14fd19eaea7e8920f9bd6aa71d601d5f6469b2d/examples/real/")


def exercise(base, tango=False):
    with tempfile.TemporaryDirectory() as tmp:
        inputs = Path(tmp)
        if tango:
            for name, digest in TANGO.items():
                with urllib.request.urlopen(TANGO_URL+name, timeout=30) as response:
                    data = response.read(20000)
                if hashlib.sha256(data).hexdigest() != digest:
                    raise ValueError(f"Upstream sample differs from the recorded digest: {name}")
                (inputs/name).write_bytes(data)
        examples = Path(__file__).resolve().parents[2] / "examples"
        (inputs / "shared.svg").write_bytes((examples / "shared.svg").read_bytes())
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        proc = subprocess.Popen(
            [sys.executable, "main.py", "--cpu", "--offline", "--listen", "127.0.0.1",
             "--port", str(port), "--input-directory", str(inputs), "--disable-all-custom-nodes",
             "--whitelist-custom-nodes", "ComfyUI-SVG-Verify"],
            cwd=base,
        )
        try:
            run(proc, port, tango)
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=12)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()


def run(proc, port, tango):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def request(route, data=None):
        body = None if data is None else json.dumps(data).encode("utf-8")
        req = urllib.request.Request(f"http://127.0.0.1:{port}/{route}", data=body,
                                     headers={"Content-Type":"application/json"})
        try:
            with opener.open(req, timeout=10) as result:
                return json.load(result)
        except urllib.error.HTTPError as exc:
            raise RuntimeError(exc.read(2000)) from exc

    for _ in range(100):
        if proc.poll() is not None:
            raise RuntimeError("ComfyUI stopped before accepting requests.")
        try:
            request("object_info/SVGVerifyExport")
            break
        except urllib.error.URLError:
            time.sleep(1)
    else:
        raise TimeoutError("ComfyUI did not start.")

    box = "226,46,254,74"
    graph = {
        "1": {"class_type": "SVGVerifyLoad", "inputs": {"filename": "demo:bolts"}},
        "2": {"class_type": "SVGVerifyCheck", "inputs": {"svg": ["1",0]}},
        "3": {"class_type": "SVGVerifyProbe", "inputs": {
            "svg": ["1",0], "target": "target", "op": "fill", "value": "#0568ff",
            "box": box, "cross": True, "from_color": "#ad7d44"}},
        "4": {"class_type": "SVGVerifyCompare", "inputs": {
            "before": ["1",0], "after": ["3",2], "box": box, "cross": True}},
        "5": {"class_type": "SVGVerifyExport", "inputs": {"svg": ["3",2], "cross": True}},
        "6": {"class_type": "SVGVerifyLoad", "inputs": {"filename": "shared.svg"}},
        "7": {"class_type": "SVGVerifyCompare", "inputs": {
            "before": ["1",0], "after": ["6",0], "box": box, "cross": True}},
        "8": {"class_type": "SVGVerifyProbe", "inputs": {
            "svg": ["1",0], "target": "absent", "op": "fill", "value": "#0568ff",
            "box": box, "cross": False, "from_color": "#ad7d44"}},
        "9": {"class_type": "SVGVerifyCheck", "inputs": {"svg": ["8",2]}},
    }
    graph["16"] = {"class_type": "PreviewAny", "inputs": {"source": ["4", 0]}}
    tango_nodes = {}
    if tango:
        for idx, name in enumerate(TANGO):
            source = str(10+idx*2)
            exported = str(11+idx*2)
            graph[source] = {"class_type":"SVGVerifyLoad", "inputs":{"filename":name}}
            graph[exported] = {"class_type":"SVGVerifyExport",
                               "inputs":{"svg":[source,0], "cross":True}}
            tango_nodes[exported] = name
    job = request("prompt", {"prompt": graph})["prompt_id"]
    for _ in range(120):
        entry = request(f"history/{job}").get(job)
        if entry:
            break
        time.sleep(1)
    else:
        raise TimeoutError("ComfyUI prompt did not complete.")
    assert entry["status"]["status_str"] == "success", str(entry["status"])[:1500]
    outputs = entry["outputs"]
    reports = {key:json.loads(outputs[key]["text"][0]) for key in ("2","3","4","5","7","8")}
    assert all(reports[key]["status"]=="ready" for key in ("2","3","4","5")), reports
    assert json.loads(outputs["16"]["text"][0]) == reports["4"]
    assert reports["5"]["export_verified"] is True
    assert reports["7"]["status"]=="failed" and reports["8"]["status"]=="failed"
    assert all(v["outside"]>0 for v in reports["7"]["engines"].values())
    assert not outputs.get("9",{}).get("text"), "Blocked candidate reached downstream node"
    for key, name in tango_nodes.items():
        report = json.loads(outputs[key]["text"][0])
        print(name, report["status"], report["reasons"], report["engines"])
        assert report["status"] == "ready" and report["export_verified"] is True
        assert set(report["engines"]) == {"librsvg", "inkscape"}
    print("ComfyUI CPU queue completed:", {key:report["status"] for key,report in reports.items()})


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--comfy", type=Path, required=True)
    parser.add_argument("--tango", action="store_true", help="Include three hash-pinned Unlimited-SVG outputs")
    args = parser.parse_args()
    exercise(args.comfy.resolve(strict=True), args.tango)
