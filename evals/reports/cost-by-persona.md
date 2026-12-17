# Cost and tokens per persona

6 model calls through the LiteLLM proxy.

## Per persona

| | Calls | Prompt tokens | Completion tokens | Cost (USD) | Avg s/call |
|---|---:|---:|---:|---:|---:|
| analyst-client | 4 | 5411 | 129 | 0.000113 | 44.0 |
| supervisor-client | 2 | 3487 | 175 | 0.000077 | 65.1 |

## Per model alias (provider model)

| | Calls | Prompt tokens | Completion tokens | Cost (USD) | Avg s/call |
|---|---:|---:|---:|---:|---:|
| local-small (ollama_chat/qwen2.5:3b) | 6 | 8898 | 304 | 0.000190 | 51.1 |
