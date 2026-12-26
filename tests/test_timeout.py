from valetd.bot import make_llm
from valetd.config import Config


def test_llm_client_times_out_without_retrying():
    client = make_llm(Config.from_env({"LLM_TIMEOUT": "12"}))
    assert (client.timeout, client.max_retries) == (12.0, 0)
