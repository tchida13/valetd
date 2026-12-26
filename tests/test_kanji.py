from valetd.kanji import CHAR_MAP, WORD_MAP, to_japanese


def _in_jis(c: str) -> bool:
    try:
        c.encode("cp932")
        return True
    except UnicodeEncodeError:
        return False


def test_char_map_sources_never_occur_in_japanese():
    # A source char inside Shift_JIS could be legitimate Japanese and must not be rewritten.
    assert [c for c in CHAR_MAP if _in_jis(c)] == []


def test_char_map_targets_are_japanese():
    assert [v for v in CHAR_MAP.values() if not _in_jis(v)] == []


def test_word_map_targets_are_japanese():
    assert [v for v in WORD_MAP.values() if not all(_in_jis(c) for c in v)] == []


def test_known_drift_examples():
    cases = {
        "银行家丸めと商业的な丸め": "銀行家丸めと商業的な丸め",
        "有給や远程勤務が使えるか": "有給やリモート勤務が使えるか",
        "公司以外のことは知らない": "会社以外のことは知らない",
        "Python は1990年前後に诞生した最も广泛に使う语言": None,
        "浮动小数の计算": "浮動小数点の計算",
    }
    for src, want in cases.items():
        got, n = to_japanese(src)
        assert n > 0
        if want:
            assert got == want
        assert not any(c in CHAR_MAP for c in got)


def test_valid_japanese_is_unchanged():
    text = "机の上に会社の資料がある。気温が下がると体温を逃がしたくない本能が働く。皇后陛下。"
    assert to_japanese(text) == (text, 0)


def test_code_is_left_untouched():
    text = "说明:\n```python\nprint('数据')  # 数据\n```\nインライン `数据` と 数据"
    got, n = to_japanese(text)
    assert got == "説明:\n```python\nprint('数据')  # 数据\n```\nインライン `数据` と データ"
    assert n == 2


def test_words_straddling_japanese_words_are_unchanged():
    for text in [
        "国内存在する企業",
        "社内存続",
        "件数据え置き",
        "過程序盤",
        "主人公司令官",
    ]:
        assert to_japanese(text) == (text, 0)


def test_ambiguous_words_are_still_replaced_without_preceding_kanji():
    assert to_japanese("公司の内存と数据")[0] == "会社のメモリとデータ"
