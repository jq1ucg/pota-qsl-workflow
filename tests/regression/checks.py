"""コマンド実行では試せない関数の試験。run() は (名前, 実際の値, 正しい値, 既知の不具合の説明 or None) を返す。"""
import importlib.util
import tempfile
import threading
from pathlib import Path

SCRIPTS = ["check_jarl_membership.py"]  # このファイルが対象にするスクリプト


def load(root, name):
    spec = importlib.util.spec_from_file_location(name.replace(".py", ""), root / name)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def run(root):
    m = load(root, "check_jarl_membership.py")
    for text, want in [("○ YES", False), ("○ NO", True), ("×", True), ("", False), ("○ YES via JA1RL", False)]:
        yield f"転送不可の判定 {text!r}", m.is_nonforwardable(text), want, None
    yield "ワーカー分割", m.chunk_list(list("abcde"), 2), [["a", "b"], ["c", "d", "e"]], None
    yield "ワーカー数が件数より多い", m.chunk_list(["a"], 4), [["a"]], None

    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "calls.txt"
        p.write_text("JA1AAA\nja1aaa/1\n\nJA2BBB\n", encoding="utf-8")
        yield "一覧の重複除去", m.load_callsigns(p, None), ["JA1AAA", "JA2BBB"], None
        p.write_text("HL1/JK1MGC\n", encoding="utf-8")
        yield ("海外プレフィックス付きの局", m.load_callsigns(p, None), ["JK1MGC"], None)

    # ブラウザの代役: JA1AAA は1回失敗して再試行で成功、JA2BBB は常に失敗
    class Fail(Exception):
        pass

    class Driver:
        def get(self, url): pass
        def quit(self): pass

    tried = set()

    def search_one(driver, call):
        if call == "JA2BBB" or call not in tried:
            tried.add(call)
            raise Fail()
        return "×"

    m.TimeoutException = m.WebDriverException = Fail
    m.build_driver = lambda *a: Driver()
    m.search_one = search_one
    m.time.sleep = lambda s: None
    got = m.worker(1, ["JA1AAA", "JA2BBB"], True, None, 0, 1, False, 1, 2, threading.Lock(), {"done": 0})
    yield "検索が続けて失敗した局", got[1], ("JA2BBB", "", "ERROR(Fail)"), None
    yield ("再試行で成功した局", got[0], ("JA1AAA", "×", "OK"), None)

    def broken(*a):
        raise RuntimeError()

    m.build_driver = broken
    got = m.worker(1, ["JA1AAA"], True, None, 0, 1, False, 1, 1, threading.Lock(), {"done": 0})
    yield "ワーカーの異常終了でも局を残す", got, [("JA1AAA", "", "ERROR(RuntimeError)")], None

    # 前の局の結果が画面に残っていても、今の局の結果を返す
    m = load(root, "check_jarl_membership.py")

    class Page:
        def __init__(self): self.shown, self.text, self.next = True, "前の局の結果", ""
        def clear(self): pass
        def send_keys(self, call): self.next = f"{call}の結果"
        def click(self): self.updating = True
        def find_element(self, by, id): return self
        def find_elements(self, by, id): return [self] if self.shown else []
        def execute_script(self, js, el): self.shown = False

    class Wait:
        def __init__(self, page, timeout): self.page = page
        def until(self, id):
            if id == m.RESULT_ELEMENT_ID and not self.page.shown:  # 古い結果が無ければ更新を待てる
                self.page.shown, self.page.text = True, self.page.next
            return self.page

    m.WebDriverWait = Wait
    m.EC = type("EC", (), {"presence_of_element_located": staticmethod(lambda x: x[1])})
    m.By = type("By", (), {"ID": "id"})
    m.StaleElementReferenceException = Fail
    page = Page()
    yield "前の局の結果を読まない", [m.search_one(page, c) for c in ("JA1AAA", "JA2BBB")], ["JA1AAAの結果", "JA2BBBの結果"], None
