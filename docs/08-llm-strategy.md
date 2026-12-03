# 08 LLM provider strategy

## Where LLMs are used (and where they are not)

| Task | LLM? | Why |
|---|---|---|
| Fetch, parse, dedup, alias match, time handling, burst statistics, scoring arithmetic, exposure propagation | No | Must be repeatable, testable, free |
| Entity disambiguation (low-confidence band, gated events only) | Yes, from a fixed candidate list | Needs context understanding; constrained output |
| Event classification (until a supervised classifier has enough labels) | Yes, from a fixed label set | Bootstraps the training data |
| Claim extraction from prose | Yes, quote-anchored | Long, varied text |
| Translation of gated documents | Yes, or a translation API | On demand only |
| Interpretation and implications | Yes | Genuine analysis; cites fact IDs |
| Digest prose | Yes, with placeholders for figures | Readability; validated |
| Proposed relationships and exposures | Yes, proposals only | Must be reviewed before activation ([ADR-0004](decisions/0004-knowledge-provenance.md)) |
| Ranking all news | **No** | Unmeasurable and unstable; replaced by [06 Scoring](06-scoring.md) |

## Abstraction

```python
class LLMProvider(Protocol):
    name: str
    def generate(self, req: LLMRequest) -> LLMResponse: ...

@dataclass(frozen=True)
class LLMRequest:
    task: str                      # "claim_extraction", "interpretation", ...
    messages: list[Message]
    output_schema: type[BaseModel] | None
    max_output_tokens: int
    temperature: float = 0.0
    metadata: dict[str, str] = field(default_factory=dict)

@dataclass(frozen=True)
class LLMResponse:
    text: str
    parsed: BaseModel | None
    input_tokens: int
    output_tokens: int
    model: str
    provider: str
    latency_ms: int
    raw: dict
```

- **Adapters:** `anthropic`, `openai`, `gemini`, and `openai_compatible` (covers local servers such as vLLM and Ollama, and gateways). Each adapter maps structured output to the provider's native mechanism (tool or JSON schema mode). Where that is missing, it falls back to JSON-in-text with Pydantic validation and one repair retry.
- **Separation:**
  - Provider configuration (base URL, timeouts, rate limits): settings.
  - Credentials: environment or a secret manager only, referenced by name.
  - Model selection: a `task → provider/model` routing table in the database, editable and versioned.
  - Prompt templates: files in `backend/src/bsemc/prompts/<task>/<version>.yaml` with a Jinja body, `output_schema` reference, and a changelog line. The version is the file name plus a content hash, recorded on every call.
  - Output schemas: Pydantic models in code, referenced by name from templates.
  - Usage and cost: every call goes to `llm_call` with tokens and computed cost. The price table is configuration, dated, so historical cost stays correct after price changes.
- **Caching and reproducibility:** `input_hash = sha256(provider, model, prompt_version, rendered messages, schema)`. A cache hit returns the stored response, so reruns and backtests are reproducible and cheap. Bypassing the cache is explicit.
- **Budgets:** per-task daily token budgets. When exceeded, the task degrades: interpretations are skipped, and items render from templates with "analysis unavailable".
- **Fallback:** a routing entry may list a fallback provider. Fallback use is logged, and evaluation reports results per model, so a quality difference is visible.

## No agents (for now)
Each LLM task is a single call with a fixed schema, inside a deterministic pipeline. Multi-agent orchestration is not built. If a task later shows a measurable gain from tool use (for example letting the analysis step fetch a filing section on its own), it is evaluated against the single-call baseline on the gold set first ([ADR-0005](decisions/0005-deterministic-first-quote-anchored-llm.md)).

## Data handling
Document text sent to providers is public-source content. Watchlist composition, recipient data and position weights are never included in prompts beyond the specific entities needed for one analysis. Whether any provider is disallowed for data-residency reasons is [Q8](open-questions.md).
