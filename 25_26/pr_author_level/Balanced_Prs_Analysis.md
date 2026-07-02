## 1:1 Nearest Neighbour Logic

```text
For each AI-author PR, select the nearest human PR from the same repo
using standardized distance over:
    log_patch_size
    log_num_commits
    log_contributor_experience
    created_month_index
```

### **First priority**
split_ai_balanced_top4_repos/02_matched_1to1_by_repo_nearest/matched_pairs.csv

-> because this connects directly to your AI-author finding.

### **Second priority**
balanced_top4_repos/02_matched_1to1_by_repo_nearest/matched_pairs.csv

-> because this connects to the combined AI-assisted model.

### **For each repo**

5 closest matched pairs + 5 largest AI-delay pairs = 10 pairs

---
#### ***ideavim***

---------------------
#### Start with ideavim AI-author nearest-neighbour matched PRs

Start here, from the AI-author only model:  V6.2/25_26/pr_author_level/results/balanced_ai_author_2025_2026_with_enriched_controls/

**The most important result was:**

```text
ideavim only
nearest-neighbour matched
AI-author effect = +146.24%
p-value = 0.0096
```
#### **Choose**

Closest matched pairs 5 + AI-much-slower pairs 5 = 10

#### ***Group A — Closest matched pairs***

These are the fairest nearest-neighbour comparisons according to the matching distance.

| AI PR | Human PR | Distance | AI latency | Human latency | Difference | Reason |
|---|---:|---:|---:|---:|---:|---:|
| #1595 | #1624 | 0.107 | 1087.43h | 1.12h | +1086.31h | Both small maintenance/correctness fix |
| #1782 | #1657 | 0.208 | 0.33h | 0.21h | +0.12h | AI PR is changelog/documentation maintenance; human PR is test execution stability |
| #1743 | #1645 | 0.211 | 74.23h | 0.82h | +73.41h | Both touch production behavior/code, but the AI PR is mostly cleanup/refactoring, while the human PR fixes an actual Rider integration behavior bug |
| #1369 | #1299 | 0.251 | 535.23h | 42.96h | +492.27h | Both are small correctness fixes in production logic |
| #1701 | #1664 | 0.258 | 1.90h | 0.21h | +1.69h | AI PR is changelog maintenance; human PR is direct behavior/code fix. |

---

#### ***Group B — AI-Much-Slower Pairs***

These are the strongest cases where the AI-author PR took much longer than the matched human PR.

| AI PR | Human PR | Distance | AI latency | Human latency | Difference | Reason |
|---|---:|---:|---:|---:|---:|---:|
| #1363 | #1561 | 0.822 | 559.19h | 0.26h | +558.93h | Both small production changes; AI PR is internal logic correctness, Human PR is a user-facing shortcut/configuration behavior change. |
| #1371 | #1564 | 0.692 | 487.31h | 3.24h | +484.07h | Both small bug fix |
| #1620 | #1631 | 0.268 | 340.22h | 0.31h | +339.91h | AI - fixes production Ex-range behavior and adds tests; Human - appears to be test/plugin setup or environment maintenance. |
| #1360 | #1269 | 0.594 | 295.00h | 8.98h | +286.02h | AI -structural cleanup; Human - user-visible UI bug fix |
| #1387 | #1577 | 0.769 | 247.33h | 0.26h | +247.06h | AI - maintenance/test-quality work; Human - feature/plugin behavior expansion |

---
#### **Conclusion**
```text
Nearest-neighbour matching produced good matches according to numeric observables, but many matched pairs are not equivalent in task type. AI-author PRs in ideavim often appear to be used for maintenance, changelog, cleanup, or small correctness tasks, while matched human PRs often include direct product behavior changes or CI/test infrastructure work.
```
---


---------------------
#### Start with ideavim split-AI nearest-neighbour matched PRs

Start here, from the split-AI top-4 model:

```text
V6.2/25_26/combined_results/regression/results/split_ai_balanced_top4_repos/02_matched_1to1_by_repo_nearest/
```

#### **Choose**

Closest matched pairs 5 + AI-much-slower pairs 5 = 10

#### ***Group A — Closest matched pairs***

These are the fairest nearest-neighbour comparisons according to the matching distance.

| AI PR | Human PR | Distance | AI latency | Human latency | Difference | Reason |
|---|---:|---:|---:|---:|---:|---:|
| #1725 | #1727 | 0.007 | 0.50h | 0.22h | +0.28h | AI PR wraps split-mode tests with `xvfb-run`, while the human PR fixes a null check in the Vim plugin. Both are small maintenance/correctness changes, but the AI PR is CI/test-infrastructure oriented and the human PR is production/plugin-safety oriented. |
| #1722 | #1720 | 0.014 | 0.23h | 0.26h | -0.03h | AI PR re-enables split-mode tests in TeamCity, while the human PR fixes IdeaVim behavior in the commit window. Both are small operational/product fixes, but they affect different parts of the project. |
| #1659 | #1666 | 0.078 | 0.23h | 1.85h | -1.62h | AI PR is a changelog aggregation/update, while the human PR fixes output-panel focus behavior. This is a weak semantic match because one is documentation/release maintenance and the other is user-facing behavior. |
| #1694 | #1638 | 0.095 | 8.27h | 0.24h | +8.04h | AI PR updates the changelog for settings persistence in remote development mode, while the human PR fixes Rider module loading. Weak semantic match: changelog maintenance vs production/integration fix. |
| #1689 | #1674 | 0.098 | 0.20h | 119.96h | -119.77h | AI PR is a changelog update covering several pending entries, while the human PR adds a split-mode test for simple undo insert. Partly related because both are maintenance/test/release-adjacent, but not the same task type. |

---

#### ***Group B — AI-Much-Slower Pairs***

These are the strongest cases where the AI-associated PR took much longer than the matched human PR.

| AI PR | Human PR | Distance | AI latency | Human latency | Difference | Reason |
|---|---:|---:|---:|---:|---:|---:|
| #1595 | #1667 | 0.562 | 1087.43h | 3.04h | +1084.39h | AI PR fixes command-builder correctness and adds a regression test, while the human PR fixes output-panel focus behavior. Both are small correctness/behavior fixes, but the AI PR touches internal command-state logic and waited much longer. |
| #1369 | #1253 | 0.986 | 535.23h | 0.52h | +534.70h | AI PR fixes an edge case in `DeleteToCaretAction` and adds a test; human PR handles `:k{mark}` without separating whitespace. Both are production command/parsing correctness fixes, so this is one of the better semantic matches despite a higher matching distance. |
| #1371 | #1561 | 0.626 | 487.31h | 0.26h | +487.04h | AI PR fixes tab selection after `:tabclose`; human PR updates the shortcut for Toggle Hints. Both are small user-facing behavior/configuration changes, but the AI PR is a bug fix while the human PR is more of a shortcut/configuration update. |
| #1620 | #1647 | 0.356 | 340.22h | 0.22h | +340.00h | AI PR fixes an Ex-command range NPE and adds regression tests; human PR fixes Escape not exiting insert mode after Ctrl+Space completion in Rider. Both are production behavior fixes, but in different subsystems. |
| #1584 | #1746 | 0.874 | 508.79h | 231.83h | +276.97h | AI PR splits the plugin into frontend/backend modules for remote development, while the human PR adds mapping functions. Both are larger functional/architectural code changes, but the AI PR is more structural/infrastructure-oriented. |

---
#### **Conclusion**

```text
For ideavim in the split-AI top-4 matched sample, nearest-neighbour matching creates close numerical matches, but the semantic similarity is mixed. Several AI-associated PRs are changelog, CI/test-infrastructure, or maintenance tasks, while the matched human PRs often involve direct user-facing behavior fixes or production logic. The largest AI-delay cases include more substantive production or structural changes, suggesting that the delay may reflect task type, maintainer priority, and review context rather than patch size alone.
```

---

#### ***ktor***

---------------------
#### Start with ktor split-AI nearest-neighbour matched PRs

Start here, from the split-AI top-4 model:

```text
V6.2/25_26/combined_results/regression/results/split_ai_balanced_top4_repos/02_matched_1to1_by_repo_nearest/
```

#### **Choose**

Closest matched pairs 5 + AI-much-slower pairs 5 = 10

#### ***Group A — Closest matched pairs***

These are the fairest nearest-neighbour comparisons according to the matching distance.

| AI PR | Human PR | Distance | AI latency | Human latency | Difference | Reason |
|---|---:|---:|---:|---:|---:|---:|
| #5575 | #5585 | 0.012 | 26.68h | 115.61h | -88.92h | AI PR fixes streaming response cancellation in Ktor client/IO internals; human PR implements response-body backpressure for Curl. Strong semantic match: both affect client/network streaming behavior. |
| #5457 | #5452 | 0.015 | 194.39h | 3.31h | +191.07h | AI PR fixes `JsWebSocketSession._closeReason` being completed twice; human PR adds Curl WebSocket `maxFrameSize` support. Partly similar: both concern WebSocket behavior, but one is a bug fix and the other is feature support. |
| #5467 | #5422 | 0.177 | 4.37h | 1675.58h | -1671.22h | AI PR fixes flaky `HttpTimeoutTest` failures on native platforms; human PR updates `Agents.md` to run tests before assemble. Weak semantic match: test stability fix vs project-agent instruction/documentation change. |
| #4795 | #4873 | 0.198 | 2.10h | 147.56h | -145.45h | AI PR initializes JetBrains Junie in the repository; human PR fixes RAW encoding for stored client header cookies. Weak semantic match: AI-tooling setup vs HTTP client cookie behavior fix. |
| #5468 | #5441 | 0.213 | 4.24h | 24.49h | -20.26h | AI PR fixes flaky native tests by using dynamic port allocation; human PR makes `jsonIo` content replayable. Partly similar only at the testing/reliability level; substantively they affect different systems. |

---

#### ***Group B — AI-Much-Slower Pairs***

These are the strongest cases where the AI-associated PR took much longer than the matched human PR.

| AI PR | Human PR | Distance | AI latency | Human latency | Difference | Reason |
|---|---:|---:|---:|---:|---:|---:|
| #5212 | #5143 | 0.274 | 2411.70h | 124.88h | +2286.81h | AI PR respects a preconfigured OkHttp dispatcher; human PR ensures a provided dispatcher is used in tests and adds virtual-time testing. Strong semantic match: both concern dispatcher/coroutine behavior and testing, but the AI PR waited far longer. |
| #5407 | #5627 | 0.554 | 1205.04h | 4.50h | +1200.54h | AI PR makes `ConcurrentMap` iteration safe on Native; human PR supports nested jars in static resources. Weak match: native concurrency/safety fix vs static-resource feature support. |
| #5426 | #5437 | 0.939 | 1147.74h | 477.70h | +670.04h | AI PR inherits server coroutine context in WebSocket session; human PR cancels streaming on exception in client core. Partly similar: both involve coroutine/streaming/session lifecycle behavior, but in different Ktor areas. |
| #5381 | #5374 | 0.634 | 555.01h | 3.98h | +551.03h | AI PR performs Netty server micro-optimizations to reduce allocation overhead; human PR adds a workflow to close inactive issues. Weak semantic match: performance optimization vs GitHub workflow automation. |
| #5391 | #5193 | 0.699 | 531.77h | 13.55h | +518.22h | AI PR fixes `AmbiguousDependencyException` during DI shutdown; human PR allows configuring non-cancellable refresh in Bearer auth. Both are production behavior/configuration fixes, but in different subsystems. |

---
#### **Conclusion**

```text
For ktor, the closest matches are sometimes substantively strong, especially when both PRs concern networking, streaming, WebSockets, or coroutine behavior. However, several matched pairs still differ strongly in task type, especially where AI-associated PRs involve test flakiness, native concurrency, server/client internals, or infrastructure, while matched human PRs may involve documentation, GitHub workflows, static resources, or auth configuration. The largest AI-delay cases suggest that AI-associated PRs may be concentrated in technically deep infrastructure or platform-level changes, which can naturally take longer to review and merge.
```

---

#### ***koog***

---------------------
#### Start with koog split-AI nearest-neighbour matched PRs

Start here, from the split-AI top-4 model:

```text
V6.2/25_26/combined_results/regression/results/split_ai_balanced_top4_repos/02_matched_1to1_by_repo_nearest/
```

#### **Choose**

Closest matched pairs 5 + AI-much-slower pairs 5 = 10

#### ***Group A — Closest matched pairs***

These are the fairest nearest-neighbour comparisons according to the matching distance.

| AI PR | Human PR | Distance | AI latency | Human latency | Difference | Reason |
|---|---:|---:|---:|---:|---:|---:|
| #1319 | #1313 | 0.025 | 5.04h | 107.32h | -102.28h | AI PR bumps `org.jetbrains.lincheck:lincheck`; human PR bumps `actions/download-artifact`. Strong match: both are automated dependency/CI dependency updates. |
| #983 | #984 | 0.039 | 2.82h | 4.89h | -2.07h | AI PR adds support for Anthropic Claude Haiku 4.5 and updates tests; human PR adds Qwen 2.5 to OpenRouter models. Strong semantic match: both extend model/provider support. |
| #1179 | #1074 | 0.100 | 17.82h | 7.96h | +9.86h | AI PR migrates the Anthropic client to `KoogHttpClient`; human PR adds model-listing support in `LLMClient` and `PromptExecutor`. Partly strong match: both are LLM client/provider API work. |
| #1812 | #1925 | 0.112 | 310.71h | 129.11h | +181.59h | AI PR adds cache-control support for the Anthropic provider; human PR refactors agent clock migration. Partly similar: both are core framework/provider behavior changes, but in different architectural areas. |
| #1689 | #1586 | 0.121 | 1.69h | 189.22h | -187.53h | AI PR adds support for Claude Sonnet 4.6; human PR adds a test preventing duplicated messages in tool-call history. Partly similar because both concern LLM interaction correctness, but one is model support and the other is test coverage. |

---

#### ***Group B — AI-Much-Slower Pairs***

These are the strongest cases where the AI-associated PR took much longer than the matched human PR.

| AI PR | Human PR | Distance | AI latency | Human latency | Difference | Reason |
|---|---:|---:|---:|---:|---:|---:|
| #185 | #274 | 0.404 | 3017.35h | 103.05h | +2914.30h | AI PR adds `AGENT.md` project guidelines; human PR fixes QWQ model handling and error handling for Ollama responses. Weak semantic match: AI-agent documentation/process setup vs production LLM client bug/error handling. |
| #622 | #664 | 0.514 | 1658.30h | 292.69h | +1365.61h | AI PR adds a MistralAI LLM client; human PR decouples `FileSystemEntry` from `FileSystemProvider`. Weak to partly similar: both are framework architecture changes, but the AI PR is provider integration while the human PR is internal filesystem abstraction refactoring. |
| #943 | #1150 | 0.464 | 668.66h | 122.99h | +545.67h | AI PR adds support for `Message.Reasoning` interactions across clients; human PR migrates GoogleClient to `KoogHttpClient`. Fairly similar: both are LLM client/provider capability or infrastructure work. |
| #1702 | #1704 | 0.290 | 464.06h | 25.08h | +438.98h | AI PR fixes HTTP-status checking before deserializing an Ollama embedding response; human PR fixes rendering of Java code snippets in documentation. Weak semantic match: production embedding error handling vs documentation rendering fix. |
| #1208 | #1240 | 0.233 | 855.88h | 439.42h | +416.46h | AI PR bumps a JUnit-report GitHub Action; human PR bumps `sqlite-jdbc`. Strong match: both are dependency/CI/dependency maintenance updates, though they affect different dependency types. |

---
#### **Conclusion**

```text
For koog, the closest matches are often semantically stronger than in ideavim. Several matched pairs compare model-provider support with model-provider support, or dependency update with dependency update. However, the largest AI-delay cases are mixed: some are real framework/client changes, while others are documentation/process or dependency updates. This suggests that koog’s AI-associated PRs are not only small cleanup tasks; they include provider integrations, LLM-client behavior, and project-agent setup. The large delays may reflect architectural review burden or project-priority decisions rather than only AI involvement.
```

---

#### ***ring-ui***

---------------------
#### Start with ring-ui split-AI nearest-neighbour matched PRs

Start here, from the split-AI top-4 model:

```text
V6.2/25_26/combined_results/regression/results/split_ai_balanced_top4_repos/02_matched_1to1_by_repo_nearest/
```

#### **Choose**

Closest matched pairs 5 + AI-much-slower pairs 5 = 10

#### ***Group A — Closest matched pairs***

These are the fairest nearest-neighbour comparisons according to the matching distance.

| AI PR | Human PR | Distance | AI latency | Human latency | Difference | Reason |
|---|---:|---:|---:|---:|---:|---:|
| #9108 | #9164 | 0.265 | 75.96h | 74.62h | +1.34h | AI PR fixes a Safari-specific Tabs layout bug; human PR groups non-major dependency updates. Weak semantic match: UI component CSS bug fix vs dependency maintenance. |
| #9006 | #9064 | 0.290 | 333.58h | 2.90h | +330.67h | AI PR avoids using stateful hooks in `forwardRef` functions; human PR simplifies dropdown closing behavior. Fairly similar: both are React/component behavior or implementation improvements. |
| #9211 | #9212 | 0.391 | 0.73h | 43.74h | -43.01h | AI PR adds a story demonstrating lazy loading for Select; human PR fixes Select dropdown jumping while scrolling. Strong match: both concern the Select component and its lazy-loading/scroll behavior. |
| #9159 | #9207 | 0.420 | 16.92h | 333.91h | -316.99h | AI PR enables Prettier in ESLint config; human PR updates styles for ButtonGroup. Weak to partly similar: both are frontend maintenance/style-related, but one is tooling configuration and the other is component style implementation. |
| #8551 | #8541 | 0.710 | 0.82h | 2.27h | -1.45h | AI PR removes direct Sinon usage in favor of Vitest utilities; human PR migrates to Storybook v9. Partly similar: both are test/development tooling migrations. |

---

#### ***Group B — AI-Much-Slower Pairs***

These are the strongest cases where the AI-associated PR took much longer than the matched human PR.

| AI PR | Human PR | Distance | AI latency | Human latency | Difference | Reason |
|---|---:|---:|---:|---:|---:|---:|
| #9250 | #9035 | 1.031 | 1141.98h | 78.87h | +1063.11h | AI PR bumps `@vitejs/plugin-react`; human PR bumps a group of test-suite dependencies. Strong match: both are dependency-maintenance PRs, though the AI PR waited much longer. |
| #9260 | #9216 | 0.817 | 668.61h | 0.66h | +667.95h | AI PR fixes ButtonGroup disabled detection with nested children; human PR reverts an ESLint dependency bump. Weak match: component behavior bug fix vs dependency/tooling revert. |
| #9258 | #8863 | 3.847 | 717.40h | 120.99h | +596.41h | AI PR implements Date Picker mobile scrolling; human PR refactors Progress Bar. Partly similar because both are component-level UI changes, but they affect different components and the distance is very large. |
| #9135 | #9055 | 1.136 | 642.95h | 74.33h | +568.62h | AI PR implements logout request behavior; human PR fixes Tooltip portal-root spam. Weak to partly similar: both are frontend behavior fixes/features, but in different areas. |
| #8985 | #8983 | 0.747 | 261.78h | 44.34h | +217.44h | AI PR adds a Claude-code skill for automatic component refactoring; human PR changes popup closing behavior from `pointerdown` to `click`. Weak semantic match: AI/refactoring tooling vs UI interaction behavior fix. |

---
#### **Conclusion**

```text
For ring-ui, the matched pairs show substantial semantic variation. Some close matches are good, especially where both PRs concern the same component or frontend tooling. However, many AI-associated PRs are dependency updates, tooling/configuration changes, or component-level refactors, while matched human PRs may be UI behavior fixes, styling changes, or dependency maintenance. The largest AI-delay cases include both dependency-maintenance PRs and component-behavior changes, suggesting that merge latency may reflect review priority, dependency-update timing, UI validation needs, and tooling workflows rather than AI association alone.
```

---

## Overall Manual Inspection Conclusion

```text
Manual inspection shows that nearest-neighbour matching worked well in a narrow statistical sense, but only partially in a substantive sense. The matched PRs are comparable on observable numeric variables — patch size, number of commits, contributor experience, creation month, and repository — but many are not equivalent in task type. This means that the matching procedure reduces basic size/time/repo imbalance, but it does not fully control for the actual nature of the work being done.

The clearest pattern is that AI-associated PRs are often used for maintenance-oriented work: changelog updates, dependency updates, CI/test infrastructure, cleanup/refactoring, small correctness fixes, or AI/project-agent configuration. Human matched PRs, meanwhile, more often include direct product behavior fixes, user-facing feature changes, plugin/component behavior changes, or maintainer-driven quick fixes. This difference is especially visible in ideavim and ring-ui, where several numerically close matches are weak semantic matches.

The pattern is not uniform across repositories. In koog and parts of ktor, the matches are more substantively meaningful: several AI and human PRs concern similar LLM-provider, dependency, WebSocket, streaming, coroutine, or client-infrastructure work. This suggests that the validity of the matched comparison depends strongly on repository context. In some repositories, AI-associated PRs are integrated into normal technical development; in others, they appear concentrated in specific maintenance or tooling workflows.

The largest AI-delay cases are particularly informative. They often involve technically deeper or lower-priority changes — for example command-state correctness in ideavim, dispatcher/coroutine behavior in ktor, provider/client architecture in koog, or dependency/component changes in ring-ui. These are not necessarily “larger” according to patch size or commit count, but they may require more trust, review attention, architectural understanding, CI validation, or maintainer prioritization. For example, ideavim PR #1595 was a small PR numerically, but it affected internal command-builder correctness and waited much longer before merge; its GitHub discussion shows it fixed subtle `CommandBuilder` state logic and added a regression test. Ktor PR #5212 similarly concerned preconfigured OkHttp dispatcher behavior, a deeper client/coroutine concern rather than a superficial size issue. Koog PR #185 and ring-ui PR #9250 illustrate another pattern: some long-latency AI-associated PRs are process, dependency, or tooling-oriented rather than direct feature work. 
```

Overall, the manual comparison supports the supervisor’s concern. The regression should not be interpreted as clean causal evidence that AI-generated or AI-assisted code itself takes longer to merge. A more defensible interpretation is that AI-associated PRs, especially AI-author or AI-signalled PRs, are often used for particular categories of work that may naturally experience different review and merge dynamics. Therefore, the positive merge-latency effect likely reflects a combination of AI association, task selection, author/maintainer workflow, and review priority.

The strongest thesis conclusion is therefore cautious but meaningful: AI-associated PRs are not consistently slower simply because they are AI-associated; rather, their merge latency depends on how AI is used within each repository. In some cases, AI-associated PRs resemble ordinary human PRs and merge quickly. In other cases, they represent maintenance, infrastructure, tooling, dependency, or subtle correctness work that may be reviewed more slowly. Thus, manual inspection strengthens the interpretation of the quantitative results by showing that unobserved qualitative differences remain even after nearest-neighbour matching.