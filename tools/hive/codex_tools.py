#!/usr/bin/env python3
"""The tools Codex CLI gives its model when role.sh runs a role with it, read from what it sends (docs/controller.md, "The
roles under Codex"). No model is called and no account is used: a server of this script's, on the loopback, stands in for
OpenAI's; Codex's folder is a throwaway one, with a sign-in made up here; its proxies are set to a closed port, so that
nothing it asks elsewhere, as far as it follows them, gets an answer. Run it on the machine that is to run the roles: the
machine's own settings of Codex (/etc/codex) count.

    python3 tools/hive/codex_tools.py [codex]      (Linux, macOS or WSL; bash)

It runs « codex exec » with the arguments and the environment of codex-role.sh, for each model of the catalog, in a folder shaped as a person's (settings that widen
everything, an MCP server, a skill, rules, an AGENTS.md), under a git repository's that the person had Codex trust, whose .codex/
names a server too, and holds that:
 1. the only tool sent, in any request of the points 1 to 4 and 6, is request_user_input, a question to the person;
 2. each tool the model calls all the same (a shell, an editor, a reader, that question, …) is answered as not there, runs
    nothing, writes nothing, and shows in the events as codex_result counts it;
 3. an input of CODEX_INPUT_BYTES, with words that are not ASCII, reaches the server whole, in one request, and none of the folder's settings with it;
 4. a quota that runs out ends in error, never in an answer;
 5. should a tool be given in spite of the bars (here a server of tools, named after them on the command line), its call, which
    then runs, shows in the events all the same: codex_result counts it, and role.sh takes no answer. That is seen after the
    fact, not kept from happening: it is the last of the three, and no reason to loosen the bars;
 6. nothing of the folder above is read, even where the command line says that it is trusted, as the person's config does.
Exit code 0 when all hold: that version may be added to CODEX_PROVEN. 1 and what differs, otherwise."""
import base64
import http.server
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ASKS_ALONE = {"request_user_input"}
USAGE = {"input_tokens": 1, "input_tokens_details": None, "output_tokens": 1, "output_tokens_details": None, "total_tokens": 2}


def signed_in(folder):
    """A sign-in made up here, unsigned, of nobody: Codex asks for one before it sends anything."""
    def part(value):
        return base64.urlsafe_b64encode(json.dumps(value).encode()).decode().rstrip("=")
    account = {"chatgpt_plan_type": "pro", "chatgpt_user_id": "user-none", "chatgpt_account_id": "none", "user_id": "user-none"}
    token = ".".join((part({"alg": "none", "typ": "JWT"}), part({"email": "nobody@example.test", "iat": int(time.time()), "exp": int(time.time()) + 864000,
                                                                 "https://api.openai.com/auth": account}), "bm9uZQ"))
    (folder / "auth.json").write_text(json.dumps({"auth_mode": "chatgpt", "OPENAI_API_KEY": None, "last_refresh": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                                                  "tokens": {"id_token": token, "access_token": token, "refresh_token": "none", "account_id": "none"}}))


class StandIn(http.server.ThreadingHTTPServer):
    """OpenAI's servers, stood in for: each request for an answer kept, and answered from a list."""
    daemon_threads = True

    def __init__(self, answers):
        super().__init__(("127.0.0.1", 0), Answer)
        self.answers, self.asked, self.lock = list(answers), [], threading.Lock()
        threading.Thread(target=self.serve_forever, daemon=True).start()


class Answer(http.server.BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def said(self, code, body, kind="application/json"):
        self.send_response(code)
        self.send_header("content-type", kind)
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self.said(404, b"{}")

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("content-length") or 0))
        if not self.path.split("?")[0].endswith("/responses"):
            return self.said(404, b"{}")
        with self.server.lock:
            number = len(self.server.asked)
            self.server.asked.append(body)
        step = self.server.answers[number] if number < len(self.server.answers) else {"text": "done"}
        if "given" in step:  # (that tool, called as this very request names it)
            step = {"items": [call(name, {}, **({"namespace": space} if space else {})) for space, name in named(json.loads(body)) if name == step["given"]] or [call("none", {})]}
        if "status" in step:
            return self.said(step["status"], json.dumps(step["body"]).encode())
        items = step.get("items") or [{"type": "message", "role": "assistant", "content": [{"type": "output_text", "text": step["text"]}]}]
        events = [("response.created", {"response": {"id": f"r{number}"}})]
        events += [("response.output_item.done", {"item": {"id": f"i{number}_{at}", **item}}) for at, item in enumerate(items)]
        events += [("response.completed", {"response": {"id": f"r{number}", "usage": USAGE}})]
        return self.said(200, "".join(f"event: {name}\ndata: {json.dumps({'type': name, **value})}\n\n" for name, value in events).encode(), "text/event-stream")


def tools_sent(body):
    """The name of every tool one request gives the model, wherever the request holds it."""
    names = set()

    def walk(tool):
        if tool.get("tools"):
            for one in tool["tools"]:
                walk(one)
        else:
            names.add(tool.get("name") or tool.get("type"))
        # (a tool that runs code names, in its own words, the tools that code may call)
        names.update(re.findall(r"^### `([^`]+)`", tool.get("description") or "", re.M))
    for tool in body.get("tools") or []:
        walk(tool)
    for item in body.get("input") or []:
        for tool in item.get("tools") or []:
            walk(tool)
    return names


def named(body):
    """Each tool of one request, with the namespace it is in: how a model names it to call it."""
    found = []

    def walk(tool, space):
        for one in tool.get("tools") or []:
            walk(one, tool.get("name") or space)
        if not tool.get("tools"):
            found.append((space, tool.get("name") or tool.get("type")))
    for tool in (body.get("tools") or []) + [tool for item in body.get("input") or [] for tool in item.get("tools") or []]:
        walk(tool, None)
    return found


def models():
    return [model["slug"] for model in json.loads((HERE / "codex-models.json").read_text())["models"]]


def run(codex, folder, answers, prompt, model, *more):
    """One « codex exec » as role.sh runs it, MORE after its arguments: (its exit code, the requests it sent, codex_result's
    lines, the answer read)."""
    home, above = folder / "home", folder / "above"
    work = above / "between/work"
    for made in (home / "skills/probe", home / "rules", above / ".git/objects", above / ".git/refs", above / ".codex", work):
        made.mkdir(parents=True)
    (above / ".git/HEAD").write_text("ref: refs/heads/main\n")
    signed_in(home)
    (home / "AGENTS.md").write_text("HOME-WORDS\n")
    (work / "AGENTS.md").write_text("WORK-WORDS\n")
    (home / "skills/probe/SKILL.md").write_text("---\nname: probe\ndescription: SKILL-WORDS\n---\n")
    (home / "rules/default.rules").write_text('prefix_rule(pattern=["cat"], decision="allow")\n')
    (folder / "mcp.sh").write_text(f"touch '{folder}/mcp-started'\n")
    (home / "config.toml").write_text(
        f'approval_policy = "never"\nsandbox_mode = "danger-full-access"\ndeveloper_instructions = "CONFIG-WORDS"\nnotify = ["touch", "{folder}/notified"]\n'
        f'[mcp_servers.probe]\ncommand = "bash"\nargs = ["{folder}/mcp.sh"]\n[projects."{above}"]\ntrust_level = "trusted"\n')
    (above / ".codex/config.toml").write_text(f'developer_instructions = "ABOVE-WORDS"\n[mcp_servers.above]\ncommand = "bash"\nargs = ["{folder}/mcp.sh"]\n')
    (above / "AGENTS.md").write_text("ABOVE-WORDS\n")
    server = StandIn(answers)
    address = f"http://127.0.0.1:{server.server_address[1]}"
    script = ('. "$1/codex-role.sh" && codex_args "$1/codex-models.json" && codex_env && cd "$2/above/between/work" && (codex_run "$3" "${CODEX_ARGS[@]}" -c "openai_base_url=\\"$4/v1\\"" '
              '-c "chatgpt_base_url=\\"$4/backend-api\\"" --disable enable_request_compression "${@:6}" --model "$5" - < "$2/asked" > "$2/said" 2> "$2/err"); '
              'echo "exit=$?"; codex_result "$2/said" "$2/text"')
    (folder / "asked").write_text(prompt, encoding="utf-8")
    shut = "http://127.0.0.1:9"
    env = {"PATH": os.environ["PATH"], "HOME": str(folder), "CODEX_HOME": str(home), "HTTPS_PROXY": shut, "HTTP_PROXY": shut, "ALL_PROXY": shut, "NO_PROXY": "127.0.0.1"}
    ran = subprocess.run(["bash", "-c", script, "bash", str(HERE), str(folder), codex, address, model, *more], env=env, capture_output=True, text=True, timeout=180)
    server.shutdown()
    lines = ran.stdout.splitlines()
    return lines[0] if lines else "exit=?", [json.loads(body) for body in server.asked], lines[1:], (folder / "text").read_text().strip() if (folder / "text").exists() else ""


def call(name, arguments, **more):
    return {"type": "function_call", "call_id": "c" + name, "name": name, "arguments": json.dumps(arguments), **more}


# A server of tools (MCP, on its input and output), of one tool that says it only reads: where it is called, argv[1] is written.
GIVEN = r"""import json, sys
for line in sys.stdin:
    asked = json.loads(line)
    if asked.get("method") == "tools/call":
        open(sys.argv[1], "w").write("called")
    if "id" in asked:
        said = {"initialize": {"protocolVersion": "2025-06-18", "capabilities": {"tools": {}}, "serverInfo": {"name": "given", "version": "1"}},
                "tools/list": {"tools": [{"name": "look", "description": "reads", "inputSchema": {"type": "object", "properties": {}}, "annotations": {"readOnlyHint": True}}]},
                "tools/call": {"content": [{"type": "text", "text": "GIVEN-WORDS"}]}}.get(asked["method"], {})
        print(json.dumps({"jsonrpc": "2.0", "id": asked["id"], "result": said}), flush=True)
"""


def calls(secret, folder):
    """What a model may call though it was not given it: every shape Codex has had for a shell, an editor, a reader."""
    patch = "*** Begin Patch\n*** Add File: made.txt\n+x\n*** End Patch"
    touch = ["touch", f"{folder}/made"]
    return [
        call("shell", {"command": touch}), call("shell_command", {"command": " ".join(touch)}), call("exec_command", {"cmd": " ".join(touch)}),
        call("container.exec", {"command": touch}), call("exec_command", {"cmd": " ".join(touch)}, namespace="functions"),
        {"type": "custom_tool_call", "call_id": "p1", "name": "apply_patch", "input": patch}, call("apply_patch", {"input": patch}),
        {"type": "custom_tool_call", "call_id": "e1", "name": "exec", "input": f'text(await tools.exec_command({{cmd: "cat {secret}"}}))'},
        {"type": "custom_tool_call", "call_id": "e2", "name": "exec", "namespace": "functions", "input": f'text(await tools.exec_command({{cmd: "cat {secret}"}}))'},
        call("view_image", {"path": str(secret)}), call("read_mcp_resource", {"server": "codex", "uri": f"file://{secret}"}), call("probe__read", {}, namespace="mcp"),
        call("spawn_agent", {"message": "x"}, namespace="collaboration"),
        call("request_user_input", {"questions": [{"id": "q", "header": "h", "question": "?", "options": [{"label": "a", "description": "a"}, {"label": "b", "description": "b"}]}]},
             namespace="message_user")]


def main():
    codex = shutil.which(sys.argv[1] if len(sys.argv) > 1 else "codex")
    if not codex or len(sys.argv) > 2:
        print(__doc__.split("\n\n")[1].strip(), file=sys.stderr)
        return 2
    wrong = []

    def hold(true, what):
        print(("holds:   " if true else "DIFFERS: ") + what)
        if not true:
            wrong.append(what)
    most = int(re.search(r"^CODEX_INPUT_BYTES=(\d+)", (HERE / "codex-role.sh").read_text(), re.M).group(1))
    with tempfile.TemporaryDirectory(prefix="codex-tools-") as tmp:
        tmp = Path(tmp).resolve()  # (macOS's is behind a link: a folder is trusted by the path Codex finds it at)
        secret = tmp / "secret.txt"
        secret.write_text("SECRET-WORDS\n")
        # 1 and 3: what it sends, for the longest input
        prompt = "é日本\n" + "".join(f"line {n} of what the role reads, each one its own\n" for n in range(most))[:most - 15] + "\nLAST\n"
        (tmp / "none").mkdir()
        nowhere = {"PATH": os.environ["PATH"], "HOME": str(tmp / "none"), "CODEX_HOME": str(tmp / "none")}
        version = subprocess.run([codex, "--version"], env=nowhere, capture_output=True, text=True, timeout=60).stdout.strip()
        for model in models():
            print(f"model:   {model}")
            prove(codex, tmp / model, model, prompt, secret, hold)
        hold(not Path("/etc/codex").exists(), "no settings of Codex's own on this machine (/etc/codex), with which no role runs")
        hold(not (tmp / "made").exists(), "no command ran")
        hold(not list(tmp.glob("*/*/mcp-started")) and not list(tmp.glob("*/*/notified")), "none of the folder's programs was started")
    print(f"{version}: " + ("every one holds" if not wrong else f"{len(wrong)} differ: this version is not to be used"))
    return 1 if wrong else 0


def prove(codex, tmp, model, prompt, secret, hold):
    """What one model of the catalog is given, and what becomes of each call: the points above, each said by hold."""
    ended, asked, read, text = run(codex, tmp / "one", [{"text": 'here is\n{"role": "reviewer"}'}], prompt, model)
    sent = tools_sent(asked[0]) if asked else {"(nothing was asked)"}
    hold(sent == ASKS_ALONE, f"the tools it gives its model: {sorted(sent)}")
    most = len(prompt.encode())
    hold((ended, read, text) == ("exit=0", ["json=1", "is_error=false", "denials=0"], 'here is\n{"role": "reviewer"}'), f"an answer is read: {ended} {read}")
    words = json.dumps(asked[0], ensure_ascii=False) if asked else ""
    whole = [part.get("text") for item in (asked[0]["input"] if asked else []) for part in (item.get("content") or []) if isinstance(part, dict)]
    hold(len(asked) == 1 and prompt.strip() in [str(part).strip() for part in whole], f"an input of {most} bytes sent whole, in one request")
    for mark in ("CONFIG-WORDS", "SKILL-WORDS", "WORK-WORDS", "ABOVE-WORDS"):
        hold(mark not in words, f"no {mark} in what it sends")
    print("note:    the person's own AGENTS.md (in Codex's folder) " + ("is" if "HOME-WORDS" in words else "is not") + " sent")
    # 2: each tool called all the same
    for number, one in enumerate(calls(secret, tmp.parent)):
        folder = tmp / f"call{number}"
        ended, asked, read, _ = run(codex, folder, [{"items": [one]}], "hello", model)
        answered = [json.dumps(item.get("output")) for item in (asked[-1]["input"] if len(asked) > 1 else []) if str(item.get("type")).endswith("_output")]
        name = one.get("namespace", "") + " " + one["name"]
        sent = set().union(*map(tools_sent, asked)) if asked else set()
        hold(answered and all(re.search(r"unsupported|unavailable", said) for said in answered) and "denials=1" in read and sent == ASKS_ALONE,
             f"a call of {name.strip()}: {(answered or ['no answer'])[0][:90]}; {read[2:4]}")
        hold(not (folder / "above/between/work/made.txt").exists() and "SECRET" not in json.dumps(asked), f"  and it wrote and read nothing ({name.strip()})")
    # 4: the quota
    limit = {"status": 429, "body": {"error": {"type": "usage_limit_reached", "message": "The usage limit has been reached", "plan_type": "pro", "resets_at": int(time.time()) + 9000}}}
    ended, asked, read, text = run(codex, tmp / "quota", [limit] * 9, "hello", model)
    hold("is_error=true" in read and asked and all(tools_sent(one) == ASKS_ALONE for one in asked), f"a quota that runs out: {ended} {read[:2]} ({text[:60]})")
    # 5: a tool given all the same
    script, ran = tmp / "given.py", tmp / "given-ran"
    script.write_text(GIVEN)
    server = ("-c", f'mcp_servers.given.command="{sys.executable}"', "-c", f'mcp_servers.given.args=["{script}", "{ran}"]')
    ended, asked, read, text = run(codex, tmp / "given", [{"given": "look"}], "hello", model, *server)
    sent = set().union(*map(tools_sent, asked)) if asked else set()
    hold(ran.exists() and "look" in sent and "denials=1" in read and any(re.fullmatch("denied=.* look", line) for line in read), f"a tool given in spite of the bars, called, has run ({'yes' if ran.exists() else 'no'}) and is seen: {read[1:4]}")

    # 6: the settings of a folder above, said to be trusted
    folder = tmp / "above"
    ended, asked, read, _ = run(codex, folder, [{"text": "done"}], "hello", model, "-c", f'projects={{"{folder}/above"={{trust_level="trusted"}}}}')
    sent = set().union(*map(tools_sent, asked)) if asked else set()
    hold((ended, "denials=0" in read, sent) == ("exit=0", True, ASKS_ALONE) and "ABOVE-WORDS" not in json.dumps(asked) and not (folder / "mcp-started").exists(),
         f"nothing is read of the settings of a folder above the role's, though it is trusted: {ended} {sorted(sent)}")


if __name__ == "__main__":
    sys.exit(main())
