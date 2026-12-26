from valetd import bot
from valetd.sanitize import defuse_mentions


def test_mass_mentions_are_defused():
    text = "<!channel> <!here|here> <!everyone> <!subteam^S123|@dev> <@U1>"
    got = defuse_mentions(text)
    assert "<!" not in got
    assert got.endswith("<@U1>")


def test_completion_is_sanitized(env):
    env.llm.content = "<!channel> hi"
    assert "<!" not in bot.complete([{"role": "user", "content": "q"}], "t")
