#!/usr/bin/env python3
"""自動の入れ替え係の記録を読み、版が変わったアプリだけを表の受け口（Apps Script）へ送る。AI は使わない。"""
import json
import os
import sys
import urllib.request

HISTORY = os.environ.get("SHEET_SYNC_HISTORY", "/var/log/auto-deploy/history.jsonl")
CONFIG = os.environ.get("SHEET_SYNC_CONFIG", "/etc/sheet-sync/config.json")
STATE = os.environ.get("SHEET_SYNC_STATE", "/var/lib/sheet-sync/state.json")
ERROR_ROOM = os.environ.get("CHATWORK_ERROR_ROOM_ID", "450349792")
FAIL_NOTICE_AT = 6  # 10分おきなので、1時間続けて失敗したら知らせる


def read_latest(path):
    """アプリごとの今の版と、入れた日時（直近の「入れた」「戻した」記録）。"""
    latest = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if d.get("result") not in ("deployed", "rolled_back") or d.get("drill"):
                continue
            if d.get("app") and d.get("version") and d.get("at"):
                latest[d["app"]] = {"version": str(d["version"]), "at": str(d["at"])}
    return latest


def load_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def save_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    os.replace(tmp, path)


def post(url, payload):
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "text/plain; charset=utf-8"}, method="POST")
    with urllib.request.urlopen(req, timeout=60) as res:
        return json.loads(res.read().decode("utf-8"))


def notify_error(cfg, text):
    token = cfg.get("chatwork_token")
    if not token:
        return
    req = urllib.request.Request(
        "https://api.chatwork.com/v2/rooms/%s/messages" % ERROR_ROOM,
        data=("body=" + urllib.request.quote(text)).encode("utf-8"),
        headers={"X-ChatWorkToken": token}, method="POST")
    try:
        urllib.request.urlopen(req, timeout=30).read()
    except OSError:
        pass


def main():
    cfg = load_json(CONFIG, None)
    if not cfg or not cfg.get("url") or not cfg.get("token"):
        print("設定が読めません: " + CONFIG, file=sys.stderr)
        return 2
    state = load_json(STATE, {"sent": {}, "fails": 0})
    latest = read_latest(HISTORY)
    changed = [{"key": k, "version": v["version"], "at": v["at"]}
               for k, v in sorted(latest.items()) if state["sent"].get(k) != v]
    if not changed:
        return 0
    payload = {"token": cfg["token"], "updates": changed,
               "latest": max(v["at"] for v in latest.values())}
    try:
        res = post(cfg["url"], payload)
        if not res.get("ok"):
            raise RuntimeError(res.get("error", "不明"))
    except Exception as e:  # noqa: BLE001 受け口の不調はどんな形でも数えて知らせる
        state["fails"] = state.get("fails", 0) + 1
        save_json(STATE, state)
        print("送れませんでした: %s（%d回目）" % (e, state["fails"]), file=sys.stderr)
        if state["fails"] == FAIL_NOTICE_AT:
            notify_error(cfg, "[info][title]アプリのアドレス一覧の自動更新が止まっています[/title]"
                              "表への書き込みが1時間続けて失敗しました。原因: %s[/info]" % e)
        return 1
    for k in res.get("updated", []):
        state["sent"][k] = latest[k]
    for k in res.get("missing", []):  # 表に行が無いアプリ。毎回送らないよう送り済みにして知らせる
        state["sent"][k] = latest[k]
        print("表に行がありません: " + k, file=sys.stderr)
    state["fails"] = 0
    save_json(STATE, state)
    print("更新: %s" % ", ".join(res.get("updated", [])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
