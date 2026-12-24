"""TQSLの代役。引数を記録し、FAKE_TQSL_RC で指定した終了コードを返す。
実機で確認した挙動だけを真似る: 署名できたときは -o に .tq8 を作り、8 のときは作らない。"""
import json
import os
import sys

args = sys.argv[1:]
with open(os.environ["FAKE_TQSL_LOG"], "a", encoding="utf-8") as f:
    f.write(json.dumps(args) + "\n")
rc = int(os.environ.get("FAKE_TQSL_RC", "0"))
if "-o" in args and rc in (0, 9) and not os.environ.get("FAKE_TQSL_NO_TQ8"):
    open(args[args.index("-o") + 1], "w").close()
print("fake tqsl: rc", rc, file=sys.stderr)
sys.exit(rc)
