"""Replace stray Simplified Chinese in Japanese replies with Japanese wording.

Qwen sometimes drifts into Simplified Chinese mid-answer (语言, 远程, 公司...).
Two passes, both skipping code blocks and inline code:

1. WORD_MAP: Chinese words -> natural Japanese words (longest match first).
   Words that could also appear across Japanese words are skipped after a kanji.
2. CHAR_MAP: single characters that never appear in Japanese -> Japanese kanji.
   Every source char is outside Shift_JIS (cp932) and every target inside it;
   tests enforce this so valid Japanese text is never altered.
"""

import re

WORD_MAP: dict[str, str] = {
    "浮动小数点": "浮動小数点",
    "浮动小数": "浮動小数点",
    "计算机": "コンピューター",
    "服务器": "サーバー",
    "数据": "データ",
    "公司": "会社",
    "信息": "情報",
    "远程": "リモート",
    "软件": "ソフトウェア",
    "硬件": "ハードウェア",
    "网络": "ネットワーク",
    "网站": "ウェブサイト",
    "网页": "ウェブページ",
    "默认": "デフォルト",
    "视频": "動画",
    "用户": "ユーザー",
    "代码": "コード",
    "函数": "関数",
    "变量": "変数",
    "程序": "プログラム",
    "内存": "メモリ",
    "质量": "品質",
    "广泛": "広範",
    "广告": "広告",
    "之后": "後",
    "以后": "以後",
    "最后": "最後",
    "然后": "その後",
    "前后": "前後",
    "后续": "後続",
    "后端": "バックエンド",
    "后台": "バックグラウンド",
}

_PAIRS = (
    "语語计計认認识識说説话話读読请請让譲论論设設词詞试試详詳误誤调調谈談议議记記讲講"
    "证証评評译訳课課谁誰该該询詢访訪许許诉訴诊診订訂训訓讯訊"
    "发発开開关関门門问問间間闭閉闻聞阅閲阶階际際陆陸队隊阳陽阴陰"
    "动動务務劳労势勢杂雑权権东東车車转転轮輪软軟较較辑輯输輸边辺过過这這还還进進远遠"
    "连連运運选選递逓违違适適迟遅达達"
    "们們优優传伝伤傷侧側债債仅僅众衆侦偵储儲"
    "时時显顕历歴现現环環应応库庫废廃异異"
    "统統结結给給绝絶继継续続线線练練组組细細终終经経级級纪紀约約红紅纳納纯純绍紹编編"
    "缩縮维維综綜缓緩绩績络絡"
    "银銀钱銭铁鉄钟鐘锁鎖错錯键鍵镜鏡针針铜銅"
    "业業产産亲親义義乐楽习習书書买買卖売实実宁寧对対导導寻尋层層岁歳带帯归帰录録彻徹"
    "总総恶悪惯慣战戦扩拡执執护護报報换換损損摄摂构構标標样様树樹极極查査检検毕畢汉漢"
    "沟溝济済测測满満热熱爱愛电電盘盤码碼础礎确確种種积積简簡类類紧緊罗羅职職联聯脑脳"
    "节節获獲营営药薬虑慮补補见見观観规規视視览覧觉覚负負贝貝财財责責败敗货貨质質购購"
    "贵貴费費贴貼资資赞賛跃躍轻軽释釈鉴鑑长長难難项項顺順须須顾顧预預领領频頻题題额額"
    "风風飞飛饭飯馆館验験齐斉龄齢处処备備复複头頭夺奪奋奮妇婦孙孫宽寛审審宪憲岛島师師"
    "帐帳张張忆憶态態怀懐悬懸惊驚戏戯举挙拥擁择択敌敵术術杀殺栏欄桥橋欢歓毁毀泽沢洁潔"
    "涉渉渐漸灵霊灾災烦煩烧焼疗療监監盐塩矿鉱离離竞競笔筆纸紙绘絵罚罰肠腸肤膚胜勝脏臓"
    "艺芸袭襲谢謝谱譜贡貢贫貧趋趨轨軌迁遷钢鋼闲閑陈陳隐隠雾霧页頁顶頂饮飲驱駆驾駕鱼魚"
    "鲜鮮鸟鳥齿歯龙竜变変图図赖頼华華单単别別压圧卫衛诞誕"
)
CHAR_MAP: dict[str, str] = {_PAIRS[i]: _PAIRS[i + 1] for i in range(0, len(_PAIRS), 2)}

_KANJI = "[々一-鿿]"


def _in_shift_jis(word: str) -> bool:
    try:
        word.encode("cp932")
        return True
    except UnicodeEncodeError:
        return False


def _word_pattern(word: str) -> str:
    # A word spelled only with characters Japanese also uses can straddle two Japanese words
    # (国内|存在 contains 内存), so it is replaced only when no kanji precedes it.
    return f"(?<!{_KANJI}){re.escape(word)}" if _in_shift_jis(word) else re.escape(word)


_WORD_RE = re.compile("|".join(map(_word_pattern, sorted(WORD_MAP, key=len, reverse=True))))
_CHAR_RE = re.compile("[" + "".join(CHAR_MAP) + "]")
# Fenced code blocks and inline code are left untouched.
_CODE_RE = re.compile(r"```.*?(?:```|\Z)|`[^`\n]*`", re.DOTALL)


def _fix_prose(text: str) -> tuple[str, int]:
    text, n_words = _WORD_RE.subn(lambda m: WORD_MAP[m.group()], text)
    text, n_chars = _CHAR_RE.subn(lambda m: CHAR_MAP[m.group()], text)
    return text, n_words + n_chars


def to_japanese(text: str) -> tuple[str, int]:
    """Return (fixed text, number of replacements), leaving code untouched."""
    out, count, pos = [], 0, 0
    for m in _CODE_RE.finditer(text):
        fixed, n = _fix_prose(text[pos : m.start()])
        out += [fixed, m.group()]
        count += n
        pos = m.end()
    fixed, n = _fix_prose(text[pos:])
    out.append(fixed)
    return "".join(out), count + n
