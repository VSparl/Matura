// -------------------------------------------------------------------
// Imports & Setup
// -------------------------------------------------------------------
#import "../style.typ": expression, template
#import "analytics.typ": *

// -------------------------------------------------------------------
// Build flags
// -------------------------------------------------------------------
#let plagiarism_check = false  // names redacted, figures hidden
#let paper_only = false  // figures hidden, no title page, no TOC, no bibliography, no appendix
#let redacted_text = "[REDACTED]"  // Text to display instead of the original string when redacting

// -------------------------------------------------------------------
// Template
// -------------------------------------------------------------------

#let redact = if plagiarism_check {
  (supervisor: redacted_text, language_expert: redacted_text, author: redacted_text)
} else {
  () // keep defaults
}
#let skip_preamble = if paper_only {
  (title_page: false, toc: false)
} else {
  ()
}

#show: template.with(
  label: "Matura Paper",
  first_header_page: (if paper_only { 2 } else { 5 }), // Don't show header/footer on abstract page
  ..redact,
  ..skip_preamble,
)

// Don't show figures for plagiarism checks or paper-only builds
#show figure: it => if plagiarism_check or paper_only { none } else { it }
// Hide everything from bibliography onwards
#let unless_full(body) = if paper_only { none } else { body }
// Redefine the reference show rule so it doesn't error when bibliography is not present
#show ref: it => context {
  if not paper_only or query(it.target).len() > 0 { it } else { none }
}

#set text(hyphenate: false) // TODO determine what looks better

// -------------------------------------------------------------------
// WiP Utilities
// -------------------------------------------------------------------
#let to_cite(body) = {
  highlight("Add citations: " + body)
}

#let todo(body) = {
  highlight(fill: yellow, [_TODO_: #body])
}

#let info-box(title, content) = {
  if not paper_only {
    block(
      stroke: red,
      inset: 1em,
      radius: 4pt,
      [
        #text(weight: "bold", title)

        #content
      ],
    )
  } else { none }
}


// -------------------------------------------------------------------
// Content
// -------------------------------------------------------------------

// ==========
//  Abstract
// ==========

#{
  set align(center)
  set text(hyphenate: false)
  set heading(numbering: none)
  // restore default left-aligned footnote
  set footnote.entry(separator: align(left)[#line(length: 30% + 0pt, stroke: 0.05em)])
  show footnote.entry: set align(left)

  block(width: 80%)[
    = Abstract

    #v(1cm)

    Large Language Models (LLMs) are increasingly deployed not only as chat assistants but
    in the form of autonomous agents that plan, use tools and act on their environment.
    This paper investigates to what extent a multi-agent system can autonomously simulate
    a business team operating across different types of tasks---a "synthetic
    consultancy"---in order to plan, design and develop a digital product. An
    orchestration platform, titled _Algonaut_, is designed and implemented on top of the
    Pydantic AI python framework and a LiteLLM proxy server. The system is comprised of a
    hierarchical company with a CEO node, department managers as well as specialised
    worker agents and routes all inference through a single OpenAI-compatible endpoint to
    keep inference providers interchangeable. The paper describes the system architecture
    as well as the implementation of the agent harness along with its guardrail mechanisms
    and reports on the process and interaction of AI agent teams with their environment
    when implementing various example products. The results indicate that while current
    models can already carry out structured, multi-step tasks, several bottlenecks---such
    as context limits, coordination difficulties and friction with the environment---can
    still constrain fully autonomous operation.

    The software is open source under the MIT
    license. #footnote[Codeberg repository: #link("https://codeberg.org/VSparl/Matura")] ]
}

#pagebreak()

// ==========================================================
= Introduction
// ==========================================================

== Motivation and Context

The use of Large Language Models (LLMs) has spread considerably in recent years, with
enterprises in the IT sector increasingly integrating AI (Artificial Intelligence) agents
into existing development workflows, but also developing new ways to utilise the potential
of these modern tools. @McKinsey_AI2026 @Gartner_Agentic One of the primary advantages
provided by AI agents lies in the significant speed increase when generating source code.
@Duan_Productivity While LLMs have largely exhausted the aspect of writing boilerplate
code #footnote[Sections of code that are repeated in multiple places with little or no
  alteration], their problem-solving abilities are still rapidly advancing with new releases
of the language models, as recorded by benchmarks such as SWE-bench @SWE-bench, depicted
in @swe-bench-graph.

#figure(
  image("attachments/SWE-bench.png"),
  caption: [SWE-bench success by release date for recently released LLMs @SWE-bench_Leaderboard],
)<swe-bench-graph>

This direction of development facilitates a shift from traditional generative chat
assistants towards dynamic agentic workflows targeting a specific goal. As such, what used
to be the generation of a single output stream in response to a single prompt is
increasingly becoming a sequence of steps: iterative reasoninig about a task, tool calls,
obervation of the results and the repetition of this workflow until the goal or a
conclusion has been reached.

Accordingly, this project aims to further explore the capabilities of AI agents in the
context of corporate settings and hierarchies in order to establish to what degree modern
AI agents operating in such environments can plan, coordinate and deliver a product the
way a human team would.


== Problem Statement<problem-statement>

Solo entrepreneurs frequently face severe bottlenecks in the early software prototyping
stage, as a single person must cover a wide range of tasks often spanning aspects like
product management, system design, engineering, quality assurance and marketing.
@Moyo_SoloDev This distribution of roles---or rather lack thereof---leads to an extremely
time-consuming development process that frequently results in projects being poorly
maintained or even abandoned altogether. At the same time, experiments in which AI agents
are tasked with managing a larger project autonomously and over longer periods of time
have shown promising capabilities, though the need for strict guidance and clear goals has
proven to be vital. @Anthropic_Vend

Continuing from agents taking on the tasks of a solo entrepreneur and moving towards a
larger scale, these developments raise the question of whether a multi-agent system
comprised of modern LLMs is able to effectively simulate a corporate environment spanning
multiple departments. If a group of agents, each with a designated toolset and clear
tasks, can cooperate on the development of a product, then a single human coordinator
could delegate the process to the autonomous "firm" and interact with it the way one would
with a hired consultancy.

As such, this project is guided by two research questions:

+ To what extent can an multi-agent AI system autonomously navigate corporate departmental
  workflows to plan, design and develop a digital product?

+ What architectural bottlenecks emerge during the execution, and how do they impact
  product quality?

#todo[Explain a bit more, also reference stuff that has been found out on this topic
  already.]

== Scope and Limitations<scope>

While this project is designed to be modular and adaptable to various team structures,
several factors influence the behaviour of the agent system. Firstly, it relies on
third-party LLM APIs and/or self-hosted models, so its behaviour is dependent on the
capabilities and performance of the configured underlying language models as well as the
infrastructure they run on. Secondly, an LLM's context window directly affects its agents'
ability to remember information across conversation threads or longer tool call results.
LLMs with longer context windows are therefore generally better suited for agentic tasks.
Thirdly, while code and command execution are intended to run inside rudimentary
sandbox-like structures, a fully secure agent sandboxing system is neither guaranteed, nor
does it fall within the scope of this project.

Furthermore, the interaction with and between the models is restricted to text-based
communication, in spite of the support for multimodality that some LLMs provide. As the
focus lays on the structure and processes inside the multi-agent system, there is no user
interaction beyond the first prompt. The user is expected to provide a comprehensive
specification document on which the simulated consultancy can base its plans. The
repository includes an agent skill#footnote[A file that explains to an LLM how it should
  approach a certain task. By convention, it is named `SKILL.md`.] included in the
repository to help the user prompt an chatbot of their choice and design the full product
specification.

Lastly, a defining property of the system is the synchronous nature of API requests. While
it may seem intuitive for AI agents to work on individual tasks at the same time, adding
concurrency not only entails architectural complexity and computational overhead, but also
requires inference providers to support concurrent requests. While many paid plans on
cloud infrastructure offer such features, it is unreliable for the program to assume that
concurrent requests are supported. Moreover, most consumer-grade local infrastructure is
unable to provide the computational resources needed to handle multiple LLM
instances concurrently.

== Local LLMs

#todo[I think this is mostly finished]

This project is designed to support a fully local, offline setup using a self-hosted
LiteLLM Proxy router as well as AI inference running on local infrastructure. While the
performance of the program may be enhanced by using different cloud providers with
potentially higher computational capacities as well as equipping certain agents with web
search capabilities to allow access to of up-to-date information, it is possible to fully
contain the multi-agent system on a single machine.

This architectural decision brings about a freedom of choice regarding the selected
language model, with no vendor lock-in. For more specific applications, even custom
fine-tuned models can be used, as the only component that needs specific support is the
inference backend. For that, the LiteLLM proxy server @LiteLLM offers over
100 compatible inference providers, configurable in a single file on the proxy server.

== Use of AI in this Project

#todo[I think this is mostly finished]

While this project aims to assign a a large degree of autonomy to AI agents, no LLMs were
used to write or refine any parts of this paper. The source code of the project does
include portions written by LLMs, though every occurence of AI-generated code is marked as
such and properly reviewed---and if necessary adapted or re-written---by a human. The
only files entirely written by AI are the unit tests, which have also been subjected to
review and corrections by a human, such that no unreviewed code is commited to the project
repository.

// ==========================================================
= Theoretical Foundations
// ==========================================================

== Large Language Models and AI Agents<agents>

A Large Language Model (LLM) refers to a neural network trained to predict the next token
in a sequence, which enables coherent text generation, answers to questions and
instruction following. While the AI agents employed in this project are LLMs at their
core, several additional mechanisms expand the capabilities of the model:

#todo[Maybe use #link("https://www.mdpi.com/2079-9292/13/24/5040#Introduction")[this
    paper] to explain what LLMs are more in-depth]

+ *Tool calling* lets the model execute a function #highlight[exposed through its
    environment] by responding with a special tool call syntax. As such, the model can
  influence and observe its environment.

+ *Structured outputs* constrain the model to produce output that conforms to a predefined
  schema, which allows the orchestrating system to read the answers and process them in a
  structured, deterministic manner.

+ The *ReAct (Reason-Act) strategy* @Yao_ReAct mixes reasoning steps with actions,
  allowing the model to reason, call tools and evaluate results in a loop rather than
  answering in a single step.

These properties and capabilities allow LLMs to interact with their environment, check the
validity of their output against deterministic tools and act on errors without requiring
multiple prompts from the caller. Thus, the LLM agent gains advanced decision-making
capabilities as well as the ability to adapt to its environment in real-time. Furthermore,
tools enable the LLM to carry out actions that would not be possible using text generation
alone. @Krishnan_AgentEvolution @Anthropic_Vend

In this project, multiple agents are equipped with various tools and capabilities,
depending on their individual role. This results in a team of specialised individuals that
breaks larger projects into smaller tasks autonomously, with a hierarchical structure
governing the delegation of tasks as well as the decision-making process.

== Multi-Agent Systems

A Multi-Agent System (MAS) is a group of independently operating AI agents collaborating
on achieving a shared goal. @Wooldridge_MASIntro In the context of this project, the most
important properties of a MAS are:

+ *Collaboration:* Agents exchange information and delegate subtasks to each other.

+ *Communication topology:* The structure of how agents reach each other to exchange
  information, which follows a hierarchical structure in this project.

+ *Role specialisation:* Each agent has a distinct role---defined by the system prompt
  and toolset---so that the MAS as a whole covers a range of skills that no single agent
  could manage.

These properties enable the spreading of a larger workload across multiple specialised
agents, allowing for significantly more advanced and #highlight[expertise-specific]
problem solving than a single agent could achieve. @Krishnan_AgentEvolution

== Context Windows

While the number of parametres that an LLM employs has long been an industry standard
measure for model size and performance, @IBM_ContextWindow the metric that most frequently
limits the real-world applications of agentic systems is the context window.
@Paulsen_ContextWindow It is the LLM's "working memory", with the context length limiting
the amount of tokens that the language model can process in a turn. Since AI agents
interact with their environment, they frequently perform actions which inject a large
amount of information into the LLM's context window. As such, the context length becomes a
central defining factor for how well the agent can handle long-horizon tasks without
requiring context compression measures such as the summarisation of previous interactions
or even the outright truncation of irrelevant messages.

The issue of context length limits becomes even more apparent when deploying LLMs locally
on consumer-grade hardware: the usual trade-off is between model size (parametres),
context length (tokens) and speed (tokens per second). In order to achieve a context
length that yields good results when the LLM is used as an agent, one must often fall back
to smaller models or incur a significant degradation of generation speed as the model no
longer fits into the graphics card's VRAM along with the space reserved for the context
window.

#todo[Continue here]
A possible mitigation is the use of the MoE architecture @Zhang_MoE

== Frameworks Overview

The backbone of this project is built upon two frameworks: Pydantic AI @PydanticAI is used
to define agents, supply them with tools and manage output validation. Its use of Python's
native type hinting system means that schemas and function signatures can be inferred
directly from the code itself, with the passed data being validated as soon as it reaches
the instantiation phase. This keeps any error messages close to their source, allowing for
safer code, clearer error handling and saved resources.

The second essential element of the project is a standalone LiteLLM Proxy Server @LiteLLM
that acts as a router between the client application and the inference provider(s). It
exposes a single API endpoint (compatible with the OpenAI API schema
@OpenAI_APIReference), making the location of the inference interchangeable. This means
that nothing changes in the client app if the LLMs run locally---e.g. via an Ollama
@Ollama server---or on a cloud provider plan. Moreover, the proxy server provides
powerful features for API key provisioning, various tracking mechanisms as well as
intelligent model routing. For development purposes, the tracking of full model and tool
call otuput can be enabled, though that is highly discouraged in production environments,
mainly due to privacy and storage concerns.

// ==========================================================
= System Design and Architecture
// ==========================================================

== Conceptual Model of the Simulated Firm

The "consultancy" is composed of three levels. The top level constitutes a single agent
that functions akin to the CEO of the company and is the only node with which the user
directly interacts. All other work is distributed internally by the CEO to second-level
team leads, which are in turn responsible for assigning the actual tasks to their
respective employees, the worker agents. An example structure is shown in @org-chart.

#figure(
  image("attachments/org chart.svg", width: 70%),
  caption: [Organisational chart showcasing a potential structure of the MAS.],
)<org-chart>

The role of each agent is defined by a system prompt as well as a set of tools and
capabilities tailored to the agent's purpose in the MAS. A possible breakdown across
departments (as described in @org-chart) may cover executive management (CEO),
engineering, quality assurance (QA) and market research. The exact agent roles and their
tools are described in detail in @teams.

== API Pipeline Design

All inference requests are routed through the LiteLLM Proxy Server, which acts as a router
between the API call made by the application and the API call made to the actual inference
provider. Because it sits at the point through which all requests pass, it can track token
usage, costs and API errors in a unified manner. Using a standalone proxy server also
works towards keeping the source code of the application more easily maintainable, as
requests to any model go to the same OpenAI-compatible endpoint.

For this project, the LiteLLM Proxy Server was deployed as a two docker containers---one
for the PostgreSQL database; one for the server itself---on a Raspberry Pi 5 8GB. The
observed combined resource usage of the containers remained relatively stable around 5.5%
CPU usage and 330 MB RAM consumption, indicating no harware-bound bottlenecks.

#todo[Screenshot of fancy Grafana UI showing the two containers in action?]

Users can provision API keys for the client application via the LitelLM web UI and link
the services they have access to, after which the application can query the available
models. The model configuration itself is file-based rather than done in the web UI to
improve the reproducibility of the setup. The default configuration file (included in the
project repository) also enables the `drop_params` flag, which causes parametres
unsupported by a given inference provider to be simply dropped rather than causing an HTTP
error. This increases the reliability of the model fallback mechanism employed by the
client application, as different models within the same escalation chain may be provided
by different services.

State management is handled by the `Algonaut` class of the client application. Each agent
holds a short-term working memory in the form of its context window. Each agent is
equipped with tools for managing the loading and unloading of specific conversation
threads from context, allowing for context management by the agent itself. Furthermore,
the task system dynamically builds the context required for executing a certain task,
avoiding a quick overfilling of the LLM's context window.

== Communication System

Each agent in the company has a unique ID, comprised of the role and the team the agent is
part of #footnote[Examples: `coder@dev`, `reviewer@dev` or `analyst@research`]. This ID is
used for communication as well as quickly identifying agents by their purpose. The logging
system also employs this method of identification, as it allows for easily keeping track
of which agent causes which log entries.

A vital set of tools each agent has access to is the communication and task handoff system
which allows the agents to coordinate with each other using a message format similar to
E-Mails, in which a recipient is specified and subsequent replies are appended to the same
thread. Each agent is provided with several tools essential to the communication system:

- `index_algonauts` displays an index of the company or team's member IDs along with a
  role description. It aids the agent in identifying possible recipients of a message as
  well as understanding the company or team structure.

- `send_mail` sends an E-Mail-like message to the company member defined by their ID.

- `check_inbox` displays a list of the threads that the agent is part of, with a truncated
  view of the last message of each thread providing context on the current state of the
  thread.

- `load_thread` returns a transcript of the full thread as a single tool call response,
  loading the exchanged messages into the LLM's context window.

- `unload_thread` modifies the conversation history to replace the tool call result of
  `load_thread` with a generic message informing the agent that the thread content has
  since been unloaded from context.

Most of the tools the agent can call simply append to the LLM's context window. This
ensures that any prompt caching employed by the inference provider is preserved,
increasing the cache hit rate and lowering costs. The only exception is the
`unload_thread` tool, which alters the conversation history and therefore invalidates the
cached prefix. This is a necessary trade-off required to keep the context window from
filling up too quickly, as agents can switch conversations in and out of context as
needed.

== Task Handoff Protocol

While the communication system allows for the agents to autonomously exchange, load and
unload information, the concrete tasks that each agent is assigned are controlled
deterministically. As such, the system does not rely on agents remembering their tasks,
but rather keeps track of task descriptions and the state of completion that the agent
sets for the task. Task delegation and completion are made possible by two tools that each
agent has access to:

- `delegate_task` assigns a task with the provided description to the designated agent,
  notifying them of the newly assigned task using a message.

- `complete_task` marks a task as completed, notifying the agent who delegated the task of
  the completion of their assignment.

Task delegation depth is limited such that no tasks get infinitely re-delegated. If the
requested task assignment would surpass the maximum depth, the agent is notified that they
should simply complete the task instead of trying to delegate it again.

As agents mark their tasks as complete and the assigning agents get notified of the
completion of their delegated task, the completion status "bubbles up" until the root task
assigned to the CEO is marked as completed. Only then does the CEO formulate a response to
the user's query, constituting one completed round.

== Retries and Limits<llm-errors>

The tool calling abilities of LLMs are not always completely accurate, resulting in
occasional malformed tool calls which the system cannot interpret. While Pydantic AI
provides a built-in system for prompting the model to retry, this project extends that
functionality to an escalation system in which consecutive failed tool calls lead to the
LLM being replaced with a more capable one, trading cost for accuracy.

Concretely, such an "escalation ladder" may use a small, low-cost model by default---such
as a locally served Gemma 4 26B MoE #footnote[MoE: Mixture-of-Experts; architecture which
  allows only a subset of parametres to be activated per token @Zhang_MoE]. @Google_Gemma4
In the event that the model emits a malformed tool call and cannot seem to recover on its
own, the LLM is switched out with a more capable---though often also more expensive or
slow---model, such as GLM-5. @GLM5 This escalation process can go through as many levels
as set up by the user, though having too many possible models can increase cost in the
case of a real system error that the LLMs cannot handle, as the program only surfaces the
error after all options for more capable models have been exhausted.

Furthermore, testing has revealed the necessity of monitoring and limiting the tool calls
made by an agent in order to prevent excessive requests or even infinite loops in which an
agent keeps calling the same tool, expecting a different result. Since consecutive cases
in which the tool returns a valid output are not intercepted by the escalation system
outlined above, a separate wrapper keeps track of the tools called by the agent as well as
their arguments. Once the agent has called the same tool with identical arguments too many
times, a retry prompt is returned, explaining that the agent should change the approach or
call the tool with different arguments. This system not only aids in limiting the cost of
multiple tool calls with the same result (both for the client application and for the
inference provider), but also aims to keep the context window concise and avoid clutter
which would prevent more important information from staying in context.

#todo[Insert a diagram of how many times an agent has gotten the message that they should
  tone down the tool calls; maybe also show the amount of tool calls executed with and
  without the guard.]

== Teams and Their Structure<teams>

The flow of a request could look like this:

+ External request to the team lead (e.g. from CEO)
+ Team lead breaks down/analyses the task
+ Assignment of the implementation to a developer
+ Developer writes code
+ Reviewer reports issues/bugs/edge cases
+ Developer fixes the issues
+ Reviewer runs tests and confirms quality
+ Team lead summarises the result and passes it back to whoever sent the initial request

== System Prompt Design

#info-box("Purpose of this section")[This section will describe the process of crafting
  the system prompts and instruction sets for the agents. It should probably touch on topics
  such as:

  - avoidance of redundant tool calls

  - managing concurrent requests #footnote[Example scenario: if the Lead says "review the
      code that the dev _will_ write", the reviewer shouldn't try to access that file
      directly but instead tell the dev to ping them once it's done.]
]

// ==========================================================
= Evaluation and Discussion
// ==========================================================

// Reference run to use for charts showing only one run
#let ref-run = runs.at(runs.len() - 1)

#let total-runs = runs.len()
#let successful-runs = successful-run-count()
#let task-total = int(sum-runs-metric(runs, "total_tasks"))
#let task-done = int(sum-runs-metric(runs, "tasks_done"))
#let task-pending = int(sum-runs-metric(runs, "tasks_pending"))
#let request-total = int(sum-runs-metric(runs, "total_requests"))
#let tool-total = int(sum-runs-metric(runs, "total_tool_calls"))
#let tool-failed = int(sum-runs-metric(runs, "tool_calls_failed"))
#let token-total = sum-runs-metric(runs, "total_tokens")
#let input-share = share(
  sum-runs-metric(runs, "input_tokens"),
  token-total,
)
#let max-event-runs = runs.filter(run => run-row(run, "stop_reason") == "max_events").len()
#let queue-shares = runs.map(run => queue-wait-share(run))
#let queue-share-min = if queue-shares.len() > 0 { queue-shares.fold(1.0, calc.min) } else { 0.0 }
#let queue-share-max = if queue-shares.len() > 0 { queue-shares.fold(0.0, calc.max) } else { 0.0 }
#let num-agents = read-csv(ref-run, "agent_summary.csv").len()
#let max-depth = int(run-metric(ref-run, "max_depth_reached"))
#let turns-shown = 6
#let context-stats = context-plot-stats(ref-run, max-series: turns-shown)
#let pending-stats = pending-task-stats(ref-run)
#let top-wait = top-queue-wait-agent(ref-run)
#let total-tool-calls = tool-call-count(ref-run)
#let failed-tool-calls = tool-failure-count(ref-run)
#let coder-tool-calls = tool-call-count(ref-run, role: "coder")
#let lead-load-calls = tool-call-count(ref-run, role: "lead", tool: "load_thread")
#let lead-delegate-calls = tool-call-count(ref-run, role: "lead", tool: "delegate_task")
#let lead-inbox-calls = tool-call-count(ref-run, role: "lead", tool: "check_inbox")
#let ceo-tool-calls = tool-call-count(ref-run, role: "ceo")
#let research-web-calls = (
  tool-call-count(ref-run, role: "researcher", tool: "duckduckgo_search")
    + tool-call-count(ref-run, role: "researcher", tool: "web_fetch")
)
#let most-failed = most-failed-tool(ref-run)
#let worst-tool = highest-failure-rate-tool(ref-run)

== Evaluation Metrics

Since the system is designed to function like a small firm, the main focus of the
evaluation lies on the efficiency and coordination of the agents. As such, the most
important aspects are whether the agents decompose work, route the tasks to the right
roles, efficiently solve them using the tools they have available, and eventually mark the
task as completed. To achieve a more in-depth understanding of the process and performance
of the MAS, the analysis separates six observable categories:

+ *Autonomy*: whether a run reaches a natural completion or is stopped by a limit imposed
  by the orchestration system
+ *Task completion*: how many delegated tasks are marked done and how many remain
  non-terminal at the end of a run
+ *Coordination*: the shape of the delegation tree, the origin of messages, and the
  division of labour between agents
+ *Throughput*: wall-clock time, request volume, queue wait and execution time
+ *Efficiency*: token consumption as well as the balance between inptu/output tokens
+ *Tool reliability*: tool call successes, retry behaviour and guardrail interventions

The dataset on which the evaluation metrics and graphs below are based contains a total of
#count-noun(total-runs, "run"). Rudimentary human review has deemed
#to-word(successful-runs) of the #count-noun(total-runs, "run") successful. Determining
whether a run was successful simply entails following the instructions the agents created
and testing every part of the program exposed directly to the user, so the "success" of a
run serves as a high-level indicator of whether a task was achieved and not as a concrete
quality assessment.

@run-overview provides an overview over the most important metrics of the selected runs.
Across #count-noun(total-runs, "run"), #to-word(task-done) of #to-word(task-total)
delegated tasks were marked as completed, while #to-word(task-pending) remained pending
when the orchestrator loop exited. This can be caused by the MAS reaching the `max_events`
stop marker, causing the orchestrator to finish the turn without waiting for the work to
be completed#footnote[The `queue_empty` marker would indicate that the loop has finished
  because all tasks have been completed.]. Another possibility is the `error` marker, which
indicates that the agents encountered an error they could not recover from. As such,
@run-overview shows that the system is able to generate a substantial amount of work and
delegate tasks, but the process is not guaranteed to reach closure due to possible request
limits imposed by the configuration.

Each run is labelled for easier recall and cross-referencing with the target goals, with
more detailed explanations of the goals and process fo each run explained in @run-desc.

#figure(
  run-overview-table(),
  caption: [Core metrics for the #count-noun(total-runs, "run") the analytics are based
    on.],
)<run-overview>

@token-composition shows the cost structure in the form of the token composition of the
processed text. Across all #count-noun(total-runs, "run"), #pct(input-share) of the
#short-num(token-total) tokens were passed to the models as input. This shows that content
generation is not the dominant load, and the token usage is strongly increased by the
accumulated context, tool results and conversation history. As such, the operational cost
of the synthetic firm is not determined by raw ourput volume, but rather by the
orchestration and organisational elements.

#figure(
  token-composition-chart(),
  caption: [Input/output token split for the #total-runs selected runs. The labels give
    the input share and the approximate input-to-output ratio.],
)<token-composition>

== Task Delegation and Workload Distribution

#block(breakable: false)[
  @task-tree shows how work was actually distributed during run
  #raw(ref-run.label)#footnote[See @run-overview for the labels.]. Each node is a single
  task, with tasks being numbered sequentially in the order they were delegated. Edges
  connect children to their parent tasks, with colours denoting the team which assigned the
  task. The theoretical company structure in @org-chart is reflected in this practical
  example, showing that the task delegation system works as intended and populates all the
  teams across all depth levels with tasks.

  #figure(
    task-tree-chart(ref-run),
    caption: [Task delegation tree for #raw(ref-run.label).],
  )<task-tree>
]

In #raw(ref-run.label), the development team accounts for
#to-word(task-team-count(ref-run, "dev")) of the #to-word(task-count(ref-run)) tasks,
exhibiting an unequal distribution of tasks across the teams. This can be traced back to
the laborious nature of writing code, with many tasks having to be dispatched for fixing
errors, ensuring compliance with specifications or simply iterating on features. In
contrast, the research team needed only #to-word(task-team-count(ref-run, "research"))
tasks to complete their goal. A possible explanation is that the aggregation, processing
and summarisation of research data usually gets executed in larger individual units of
work, not requiring as much interaction between agents as the tasks frequently found in
the development team.

#info-box(
  "revise if information is relevant",
)[
  #pct(run-metric(ref-run, "cross_team_ratio")) cross-team messages. Is that little? Because the text says it's
  little but it might not be!
]

The shape of the tree in @task-tree further clarifies how the agents interact. The
centralised delegation model means that the CEO emits the first layer of tasks, team leads
decompose them into subtasks, and workers operate on those subtasks. Communication across
teams is correspondingly limited: in #raw(ref-run.label), only #pct(run-metric(ref-run, "cross_team_ratio"))
of messages crossed team boundaries. While the result does indicate a well-enforced chain
of command, there is a risk that the agents operate locally and optimise without
exchanging with other teams, potentially leading to more work due to unclear requirements
or miscommunications.

== Queue Dynamics and Task Completion

@task-completion plots the number of pending tasks over wall-clock time for
#raw(ref-run.label). A rise constitutes an additionally created task, while a decrease
stems from a completed one. The chart shows the balance between agents creating work and
agents consuming it. A task queue that grows faster than it is consumed would indicate
over-delegation or insufficient capacity, while a queue that stays at or near zero would
hint towards idle workers and under-utilisation of the system's capacity.

#figure(
  pending-tasks-chart(ref-run),
  caption: [
    Pending tasks over time for #raw(ref-run.label). The queue peaks at
    #pending-stats.maximum tasks and ends at #pending-stats.final.
  ],
)<task-completion>

#info-box("claims")[Check that the claims in the following paragraph are true before
  submitting!]

#{
  if pending-stats.final > 0 [
    The final backlog of #count-noun(pending-stats.final, "task") indicates that an
    orchestration limit intervened before the delegated work was completed. This is
    consistent with the `max_events` stop reason and with the incompleted task nodes
    visible in @task-tree.
  ] else [
    The queue returned to zero pending tasks, so run #raw(ref-run.label) completed all
    delegated workloads before the orchestration limit was reached.
  ]
}
The chart also reveals the way backlogs are created in the MAS. Task delegation happens in
bursts when a lead receives a task, but the execution takes place sequentially due to the
synchronous nature of the orchestrating system. The result is a wave-like pattern that
directly reflects the workings of the coordination loop: most tasks are decomposed and
delegated multiple times before any work is done on them.

However, not only the amount of delegations per task plays a role for the system as a
whole, but also how efficient the system is in consuming that queue. @queue-exec records
the time a task spends in the queue versus the time an agent is actively working on it. In
#raw(ref-run.label), tasks spent an average of #pct(queue-wait-share(ref-run)) of their
lifetime waiting in a queue. This value varies from #pct(queue-share-min) to
#pct(queue-share-max) in all tested runs as defined in @run-overview.

#figure(
  [
    #queue-exec-chart(ref-run)
    #legend(
      (
        (label: "recorded queue wait", color: warn),
        (label: "recorded execution", color: accent),
      ),
      columns: 2,
    )
  ],
  caption: [
    Relative recorded queue wait versus execution time for completed tasks in
    #raw(ref-run.label), grouped by agent.
  ],
)<queue-exec>

#info-box("check claim")[is there a task with >50% wait here?]

Here, the greatest weakness of the sequential design becomes apparent: Any time a task
spends in the queue is technically not productive, and some tasks spend more than half
their existence inside of a queue. While some tasks cannot be handled sequentially---e.g.
a reviewer needs to wait for the coder to write the file to review first---most tasks
could theoretically be parallelised. However, the longer execution time that comes with a
sequential queue is a result of the scope limitations defined in @scope.

== Context Growth and Token Efficiency

#block(breakable: false)[
  @context-growth tracks the growth of an agent's context during its longest turns. The
  x-axis shows the individual request index at the point of the LLM call, while the y-axis
  displays the context size in thousands of characters#footnote[Character numbers are used
    because determining the exact token count would require a tokeniser.]. During each
  request made to the agent, the agent can use ReAct (as per @agents) to call tools and
  reason about their output until a final answer is formulated or the agent hits a limit
  imposed by the orchestration system.

  #figure(
    context-growth-chart(ref-run, max-series: turns-shown),
    caption: [
      Context growth for the #turns-shown turns with the most requests in
      #raw(ref-run.label).
    ],
  )<context-growth>
]

#info-box("check")[The next paragraph can be weird due to inserted information]

The plotted turns contain #context-stats.plotted-requests requests in total, with the
largest adding #short-num(context-stats.max-chars) characters to the
#context-stats.max-agent;'s context window. While the context usage does generally climb
with files, tool outputs and messages read, the agent does have the possibility to unload
conversation threads from memory using the `unload_thread` tool (called
#count-noun(tool-call-count(ref-run, tool: "unload_thread"), "time") during
#raw(ref-run.label)). Furthermore, the memory of agents with coding capabilities is
automatically compacted by removing outdated tool call results and deduplicating file
reads. Decreases in @context-growth show those tools in action, reducing the context usage
of the agent. Still, the need for such tools does not arise very often, as modern LLMs
have very long context windows #to_cite[something proving this] (see @llms-used), meaning
that the agents can forego invalidating the prompt prefix cache by altering their message
history too often.

This also reveals the mechanism behind the input-token dominance observed in
@token-composition. Long turns become progressively more expensive due to the larger
history replayed with each prompt, though prompt prefix caching could mitigate
this#footnote[The cloud inference provider used for the tests conducted in this paper does
  not expose cache hit statistics via their API, so no conclusions can be made regarding the
  prompt caching efficiency.]. Furthermore, @context-growth selects only the most
request-heavy turns, so the data represents the "worst-case scenarios" rather than the
average situation. Nevertheless, the pattern fueling the context growth and the imbalance
between input and output become especially apparent when considering these cases.

== Tool Use and Operational Reliability

#block(breakable: false)[
  @tool-use displays the collection of tools actually used by each agent. Here, the role
  descriptions can be cross-referenced with the behaviour exhibited in the real-world
  environment. Shown are the ten most ferquently used tools, with the per-agent call
  counts displayed inside the cells. The shading employs a logarithmic scale, with the
  highest tool counts coloured in a darker colour. The rows are sorted by decreasing
  number of tasks completed by the agent.

  #figure(
    role-tool-heatmap(ref-run),
    caption: [
      Agent #sym.times tool matrix for the ten most frequent tools in #raw(ref-run.label).
    ],
  )<tool-use>
]

The engineering team's activity is noticeably concentrated in environment-facing tools
such as `run_command` as well as various file manipulation tools. By contrast, team leads
made #lead-load-calls `load_thread` and #lead-delegate-calls `delegate_task` calls,
showing the coordination structure in the form of tools. The CEO made a total of
#ceo-tool-calls calls, showing that the executive agent remains involved in the
development process by reading, inspecting and managing rather than delegating a task once
and stepping back. Due to the unequal departmental effort, web search tools used by
research agents constitute only a small part (#count-noun(research-web-calls, "web-search/fetch call")) of the entire system. As such, @tool-use can be used to identfy
the high-volume traits of the system rather than being a complete index of all agent's
capabilities.

The efficiency of a MAS is not only defined by which agents call which tools, but also
their reliability. @tool-failures focuses on the tools that caused friction for the
agents, displaying tools with at least five attempts and at least one failure.

#figure(
  tool-failure-chart(ref-run),
  caption: [
    Tool failure rate in #raw(ref-run.label) for tools with at least five attempts and at
    least one failure. Labels show relative and absolute failures/attempts.
  ],
)<tool-failures>

#info-box("criteria")[I think it's too early to say what will go here, so I left it
  unchanged]

#{
  if failed-tool-calls > 0 {
    if most-failed != none and worst-tool != none [
      Overall, #failed-tool-calls of #total-tool-calls tool attempts failed
      (#pct(share(failed-tool-calls, total-tool-calls))) in #raw(ref-run.label).
      #monospace(most-failed.tool) accounts for #most-failed.failures of those failures,
      while #monospace(worst-tool.tool) has the highest recorded rate at
      #pct(worst-tool.rate) (#worst-tool.failures/#worst-tool.attempts). Most failures
      are retries rather than schema rejections:
      #pct(tool-error-share(ref-run, "ToolRetryError")) are recorded as
      `ToolRetryError`. The remaining failures are few:
      #count-noun(tool-error-count(ref-run, "ValidationError"), "validation error") and
      #count-noun(tool-error-count(ref-run, "UnexpectedModelBehavior"), "unexpected-model-behaviour error") were recorded.
    ] else [
      Overall, #failed-tool-calls of #total-tool-calls tool attempts failed
      (#pct(share(failed-tool-calls, total-tool-calls))), but none of the affected tools
      cleared the five-attempt display threshold.
    ]
  } else [
    No failed tool calls were recorded in this run.
  ]
}

The analysis of tool result reliability allows for the separation of model errors from
environmental friction. A malformed tool call and a failed shell command both consume a
request, but only the former is a problem directly caused by the LLM. The analytics
suggest that agents recovered on their own, yet the retries still affected request counts,
wall-clock time and context growth. Notably, most tool failures do not necessarily result
in task failures. Therefore, the real cost of tool friction is hidden in retries and model
escalations, as the guardrail system tries to get the LLM to recover from any tool errors
instead of surfacing the error, which would require human intervention in most cases.

== Findings and Analysis

=== Departmental Workflow Replication

The analytics data enables an informed answer to the first research question (see
@problem-statement). Structurally, the system does behave like a departmental hierarchy:
Multiple agents successfully delegate tasks, act according to their assigned
role---including tool calls---and task completion propagates through the entire delegation
graph. Across #count-noun(total-runs, "run"), #task-done of #task-total tasks were
completed. This constitutes meaningful evidence that a team of AI agents can decompose a
large task into work organised across departments and produce a coherent, functioning
result.

#info-box("check")[The paragraph below still stems from the limited tool stuff. Is it
  still valid?]

The qualification is that the workflow is not autonomous in the sense of reliably closing
its own work. The full runs stopped on a turn budget, leaving #task-pending tasks
non-terminal, and the latest run's root task was recorded as
#monospace(run-row(ref-run, "root_task_status")) while #incomplete-task-count(ref-run)
descendants remained open. The completion signal therefore reflects the orchestration
mechanics as much as the actual state of every branch. Departmental replication is present;
autonomous completion is only partial.

However, the MAS still heavily relies on guardrails and generous budgets to execute its
tasks. In that regard, the system could profit from further optimising the context
management system as well as providing the LLMs with more information about their
environment and how they can interact with it. This would work towards increasing the
reliability of tool calls as well as the execution time, as the agents spend less time
working around their environment instead of with it.

=== Architectural Bottlenecks

While the runs produced actionable output and showed that the MAS can collaborate on the
creation of a functioning product, several bottlenecks could be observed across all
#count-noun(total-runs, "run"):

+ *Serialised throughput*: Average queue wait accounts for #pct(queue-share-min) to
  #pct(queue-share-max) of recorded task lifetime. Because requests are handled
  sequentially, a backlog can result in a wall-clock latency.

+ *Context accumulation*: Input tokens constituted #pct(input-share) of total run tokens,
  with the largest turn reaching #short-num(context-stats.max-chars) characters. Loading
  threads is significantly more frequent than unloading them, leading to an accumulating
  cost caused by re-reading potentially irrelevant history.

  #info-box("check")[Is the information below still accurate? Check both bullet points]

/*
+ *Tool friction.* Tool failures are concentrated in shell and file operations, and
  #pct(tool-error-share(ref-run, "ToolRetryError")) of the latest run's failures are retry
  errors. The model can often recover, but every retry spends part of the turn budget and
  grows the context.
  */

+ *Tool friction*: Tool failures are concentrated in environment-facing operations
  (particularly shell and file commands). While the model can usually recover, every retry
  spends additional tokens and grows the context.

+ *Budget limits*: #max-event-runs out of #total-runs runs ended due to a budget limit
  imposed by the user-configured orchestration system. While turn and request limits can
  prevent runaway execution and high costs, they may also interrupt work.

These findings answer the second research question from @problem-statement, providing
valuable insight into the process-level bottlenecks of this MAS: In most cases, the
performance of the underlying LLMs was not a problem, but rather the language model's
ability to adapt to the architectural limits imposed by the orchestrator and the
environment. Notably, the synchronous scheduler, the context and communication system, as
well as potentially unexpected tool boundaries---all combined with a strict budget
policy---determined how much of the model's raw capabilities were reflected in its
performance and with that the final product.

== Implications

=== System Design

The clearest engineering implication is that improving the underlying model alone would
not remove the observed bottlenecks. Queue wait, context replay and tool retries are
properties of how the harness schedules and supplies information. Concurrency or an
asynchronous scheduler could reduce idle time, but only if task dependencies and shared
workspace access are made safe. Context compression, retrieval, forced unloading and
prompt caching could reduce the input-token multiplier, while structured sandbox errors and
logical retry identifiers would make tool failures diagnosable rather than merely counted.
A whole-run budget separate from per-turn request limits would also allow graceful
checkpointing and resumption instead of truncating a partially completed task tree.

=== Economic and Organisational Consequences

Because input tokens dominate consumption, the economics of this kind of system are driven
by context management rather than by generated text. A firm that deploys such an agent
team should therefore measure cost per accepted requirement, not only cost per request or
per token. The data also suggest a changed human role: the human coordinator moves from
performing departmental tasks to defining objectives, reviewing intermediate artifacts and
deciding when a run is good enough to accept. This makes quality gates and escalation paths
more important, not less.

=== Responsible Deployment

The same properties that make the system useful also create accountability requirements.
Agents that can write files and execute shell commands need least-privilege permissions,
sandboxing, audit logs and a human approval boundary for external or irreversible actions.
A human-reviewed success flag is not a substitute for a security or quality review. The
reliance on third-party inference providers also makes data handling, cost transparency and
model-version reproducibility part of the system's governance rather than external
implementation details.

== General Interpretation

Taken together, the graphs describe a system that is a capable task decomposer but not yet
a fully autonomous company. It can create a multi-level task tree, route work to
specialised agents, use role-specific tools and produce results that human review marks as
successful. Across the full runs, #pct(share(task-done, task-total)) of delegated
tasks were completed, but #task-pending remained open when the runs stopped. At the
same time, queue wait consumed between #pct(queue-share-min) and #pct(queue-share-max) of
recorded task time, input tokens made up #pct(input-share) of total token use, and
#pct(share(tool-failed, tool-total)) of tool attempts failed.

The most defensible interpretation is therefore not that the agents are unable to work,
but that the architecture determines how much of their work survives. The hierarchy
successfully reproduces the form of departmental collaboration, while the serial scheduler,
growing contexts, imperfect tool interface and fixed orchestration budgets reproduce the
frictions of a company whose departments are not yet integrated. Future iterations should
be judged by whether they reduce those frictions and by whether the final artifact meets a
measurable quality bar, not only by whether individual agents appear busy or whether a run
is labelled successful.

// ==========================================================
= Conclusion
// ==========================================================

#info-box("Purpose of this section")[This section will serve as a summary of the most
  important stuff in this paper as well as some things I might do if I continue this
  project.]

== Summary of Core Findings

Here will be a short summary that addresses the research questions posed in
@problem-statement.

== Future Outlook

Here will be some thoughts on ways to improve and extend the project. Some ideas that I
already know won't make it into the first version, but may be interesting to consider
nevertheless:

- implement support for A2A protocol agents so the system can communicate with existing
  agents
- system that lives directly in the production/staging server to facilitate direct access
  to infrastructure
- an agent specialised in "human interaction", which would delegate things like
  provisioning API keys or paying for external services (which cannot and should not be
  done by an autonomous agent) to a human

#unless_full[  // Hide everything in here when building the paper only
  #pagebreak()
  #bibliography("bibliography.bib", style: "ieee")

  #pagebreak()

  = Appendix

  #info-box("Purpose of this section")[I think it may be useful to include the initial
    specification for the software product designed by the MAS in the appendix, since the
    source code for that piece of software is not part of this project and the spec (and maybe
    the interactions with the human) would be the only thing coming close to a demo of the
    actual process and interaction with the MAS, not just the final product.]

  == Run Descriptions<run-desc>

  While the paper only addresses the runs used to supply the analytics data using their
  labels as defined in @run-overview, a more detailed description aids in better
  understanding what the MAS achieved or what limits were hit.

  #for run in runs {
    [
      === #raw(run.label)

      #run.desc
    ]
  }

  == LLMs Used in the MAS

  #block(breakable: false)[
    @llms-used provides an overview over which Large Language Models were used with this
    project. Ollama Cloud was used as the inference provider in each case.

    #figure(
      table(
        columns: (1fr, 0.6fr, 0.8fr, 1fr, 1fr),
        [*Model*], [*Creator*], [*Total Parametres*], [*Active Parametres* (MoE)], [*Context Window* (Tokens)],

        [Gemma 4 @Google_Gemma4], [Google LLC], [31B], [--], [256K],
        [Beam @Reflection_Beam], [Reflection AI], [501.3B], [23.4B], [1M],
        [Mistral Large 4 @Mistral_4], [Mistral AI], [1T], [52B], [1M],
        [GLM-5.3-Flash @Zai_GLM53Flash], [Z.ai Inc.], [320B], [18B], [1M],
        [DeepSeek-V4.1-Flash @DeepSeek_V41Flash], [DeepSeek], [552B], [16B token | 8B prefill], [1M],
        [MiMo-V2.6 Pro @Xiaomi_mimo], [Xiaomi], [1.02T], [42B], [1M],
      ),
      kind: table,
      caption: [LLMs used as agents during testing],
    )<llms-used>
  ]
]

