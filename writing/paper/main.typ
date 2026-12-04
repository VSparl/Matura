// -------------------------------------------------------------------
// Imports & Setup
// -------------------------------------------------------------------
#import "../style.typ": appendix, expression, template
#import "analytics.typ": *

// -------------------------------------------------------------------
// Build flags
// -------------------------------------------------------------------
#let plagiarism_check = false  // names redacted, figures hidden
#let paper_only = false  // figures hidden, no title page, no TOC, no bibliography, no appendix
#let redacted_text = "[Name redacted]"  // Text to display instead of the original string when redacting

// -------------------------------------------------------------------
// Template
// -------------------------------------------------------------------

#let redact = if plagiarism_check {
  (supervisor: redacted_text, co_examiner: redacted_text, language_expert: redacted_text, author: redacted_text)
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
  first_header_page: (if paper_only { 2 } else { 4 }), // Don't show header/footer on abstract page
  ..redact,
  ..skip_preamble,
)

// Don't show figures for plagiarism checks or paper-only builds
#show figure: it => if plagiarism_check or paper_only { [[Figure excluded]] } else { it }
// Hide everything from bibliography onwards
#let unless_full(body) = if paper_only { none } else { body }
// Redefine the reference show rule so it doesn't error when bibliography is not present
#show ref: it => context {
  if not paper_only or query(it.target).len() > 0 { it } else { none }
}

#set text(hyphenate: false)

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
  // Don't include in TOC and don't number it
  set heading(numbering: none, outlined: false)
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
    Pydantic AI Python framework and a LiteLLM proxy server. The system is comprised of a
    hierarchical company with a CEO node, department managers as well as specialised
    worker agents and routes all API requests through a single OpenAI-compatible endpoint
    to keep inference providers interchangeable. The paper describes the system
    architecture as well as the implementation of the agent harness along with its
    guardrail mechanisms and reports on the process and interaction of AI agent teams with
    their environment when implementing various example products. The results indicate
    that while current models can already carry out structured, multi-step tasks, several
    bottlenecks---such as context limits, coordination difficulties and friction with the
    environment---remain central constraints to fully autonomous operation.

    The software is open source under the MIT license. #footnote[Codeberg repository:
      #link("https://codeberg.org/VSparl/Matura")]
  ]
}

#pagebreak()

#if not paper_only {
  outline()
  pagebreak()
}

// ==========================================================
= Introduction
// ==========================================================

== Motivation and Context

The use of Large Language Models (LLMs) has spread considerably in recent years, with
enterprises in the IT sector increasingly integrating AI (Artificial Intelligence) agents
into existing development workflows, but also developing new ways to utilise the potential
of these modern tools @McKinsey_AI2026 @Gartner_Agentic. One of the primary advantages
provided by AI agents lies in the significant speed increase when generating source code @Duan_Productivity.
While LLMs have largely exhausted the aspect of writing boilerplate
code #footnote[Sections of code that are repeated in multiple places with little or no
  alteration.], their problem-solving abilities are still rapidly advancing with new releases
of the language models, as recorded by benchmarks such as SWE-bench @SWE-bench, depicted
in @swe-bench-graph.

#figure(
  image("attachments/SWE-bench.png"),
  caption: [SWE-bench success by release date for recently released LLMs @SWE-bench_Leaderboard.],
)<swe-bench-graph>

This direction of development facilitates a shift from traditional generative chat
assistants towards dynamic agentic workflows targeting a specific goal. As such, what used
to be the generation of a single output stream in response to a single prompt is
increasingly becoming a sequence of steps: iterative reasoning about a task, tool calls,
observation of the results and the repetition of this workflow until the goal or a
conclusion has been reached.

Accordingly, this project aims to further explore the capabilities of agentic AI systems
in the context of corporate settings and hierarchies in order to establish to what extent
modern agents operating in such environments can plan, coordinate and deliver a product
the way a human team would.


== Problem Statement<problem-statement>

Solo entrepreneurs frequently face severe bottlenecks in the early software prototyping
stage, as a single person must cover a wide range of tasks often spanning aspects like
product management, system design, engineering, quality assurance and marketing @Moyo_SoloDev.
This distribution of roles---or rather lack thereof---leads to an extremely
time-consuming development process that frequently results in projects being poorly
maintained or even abandoned altogether. At the same time, experiments in which AI agents
are tasked with managing a larger project autonomously and over longer periods of time
have shown promising capabilities, though the need for strict guidance and clear goals has
proven to be vital @Anthropic_Vend.

Continuing from agents taking on the tasks of a solo entrepreneur and moving towards a
larger scale, these developments raise the question of whether a multi-agent system
comprised of modern LLMs is able to effectively simulate a corporate environment spanning
multiple departments. If a group of agents---each with a designated toolset and clear
tasks---could cooperate on the development of a product, then a single human coordinator
could delegate the process to the autonomous "firm", thereby interacting with it like a
hired consultancy.

As such, this project is guided by two research questions:

+ To what extent can a multi-agent AI system autonomously navigate corporate departmental
  workflows to plan, design and develop a digital product?

+ What architectural bottlenecks emerge during the execution, and how do they impact
  product quality?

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
does it fall within the scope of this project#footnote[The project repository includes the
  necessary files and instructions to deploy the system in a Docker container for an added
  layer of security and isolation of dependencies.].

Furthermore, the interaction with and between the models is restricted to text-based
communication, in spite of the support for multimodality that some LLMs provide. As the
focus lies on the structure and processes inside the multi-agent system, there is no user
interaction beyond the first prompt. The user is expected to provide a comprehensive
specification document on which the simulated consultancy can base its plans. The
repository includes an agent skill#footnote[A file that explains to an LLM how it should
  approach a certain task. By convention, it is titled `SKILL.md`.] to help the user prompt
a chatbot of their choice and design the full product specification.

Lastly, a defining property of the system is the synchronous nature of API requests. While
it may seem intuitive for AI agents to work on individual tasks at the same time, adding
concurrency not only entails architectural complexity and computational overhead, but also
requires inference providers to support concurrent requests. Though many paid plans on
cloud infrastructure offer such features, it is unreliable for the program to assume that
concurrent requests are supported. Moreover, most consumer-grade local infrastructure is
unable to provide the computational resources needed to handle multiple LLM instances
concurrently.

== Support for Local LLMs

This project is designed to support a fully local, offline setup using a self-hosted
LiteLLM Proxy router as well as AI inference running on local infrastructure. While the
performance of the program may be enhanced by using different cloud providers with
potentially higher computational capacities as well as equipping certain agents with web
search capabilities to allow access to up-to-date information, it is possible to fully
contain the multi-agent system on a single machine.

This architectural decision brings about a freedom of choice regarding the selected
language model, avoiding vendor lock-in. For more domain-specific applications custom
fine-tuned models can be used, as the only component that needs specific support is the
inference backend. For that, the LiteLLM proxy server @LiteLLM offers over
100 compatible inference providers, configurable in a single file on the proxy server.

== Use of AI in this Project

While this project aims to assign a large degree of autonomy to AI agents, no parts of
this paper were written by any form of AI. The source code of the project does include
portions written by LLMs, though every occurrence of AI-generated code is marked as such
and properly reviewed---and if necessary adapted or rewritten---by the author of this
paper. The only files entirely written by AI are the project's unit tests, which have also
been subjected to review and corrections, such that no unchecked code is committed to the
project repository.

// ==========================================================
= Theoretical Foundations
// ==========================================================

== Large Language Models and AI Agents<agents>

In this paper, a _Large Language Model_ (LLM) is defined as a transformer-based deep
neural network @Vaswani_Attention trained to predict the next token in a sequence. This
fundamental mechanism enables coherent text generation, answers to questions and
instruction following @Han_LLMs. While the AI agents employed in this project are LLMs at
their core, several additional mechanisms expand their capabilities:

+ *Tool calling* enables the model to execute functions within its environment by
  responding with a specific structured syntax. Consequently, the model can actively
  manipulate and observe its environment.

+ *Structured output schemas* constrain the model to produce output that conforms to a
  predefined schema, which allows the orchestrating system to parse and process responses
  in a structured, deterministic manner.

+ The *ReAct (Reason-Act) strategy* @Yao_ReAct combines reasoning steps with actions,
  enabling the model to reason, call tools and evaluate results in a loop rather than
  answering in a single step.

Collectively, these capabilities allow LLMs to interact with their environment, check the
validity of their output against deterministic tools and act on errors without requiring
multiple prompts from the caller. Thus, the LLM agent gains advanced decision-making
capabilities as well as the ability to adapt to its environment in real-time. Furthermore,
tools enable the LLM to carry out actions that would not be possible using text generation
alone @Krishnan_AgentEvolution @Anthropic_Vend.

In this project, several agents are equipped with various tools and capabilities,
depending on their individual role. This results in a team of specialised individuals that
breaks down larger projects into smaller tasks autonomously, with a hierarchical structure
governing the delegation of tasks as well as the decision-making process.

== Multi-Agent Systems

A Multi-Agent System (MAS) is a group of independently operating AI agents collaborating
on achieving a shared goal @Wooldridge_MASIntro. In the context of this project, the most
important properties of a MAS are:

+ *Collaboration:* Agents exchange information and delegate subtasks to each other.

+ *Communication topology:* The structure of how agents reach each other to exchange
  information, which follows a hierarchical structure in this project.

+ *Role specialisation:* Each agent has a unique role defined by the system prompt and
  toolset.

These properties facilitate the distribution of a broader workload across multiple
specialised agents, enabling significantly more advanced and domain-specific problem
solving than a single agent could achieve @Krishnan_AgentEvolution.

== Context Windows

While the number of parameters that an LLM employs has long been an industry standard
measure for model size and performance @IBM_ContextWindow, the metric that most frequently
limits the real-world applications of agentic systems is the context window @Paulsen_ContextWindow.
It is the LLM's "working memory", with the context length limiting
the amount of tokens that the language model can process in a turn. Since AI agents
interact with their environment, they frequently perform actions which inject a large
amount of information into the LLM's context window. As such, the supported context length
becomes a central defining factor for how well the agent can handle long-horizon tasks
without requiring context compression measures such as the summarisation of previous
interactions or even the outright truncation of potentially relevant messages.

The issue posed by context length limits becomes even more apparent when deploying LLMs
locally on consumer-grade hardware: The usual trade-off is between model size
(parameters), context length (tokens) and generation speed (tokens per second). In order
to achieve a context length that yields good results when the LLM is used as an agent, one
must often fall back to smaller models or incur a significant degradation of generation
speed as the model no longer fits into the graphics card's VRAM along with the space
reserved for the context window.

A possible solution to the context and model weights both consuming VRAM is the use of the
Mixture-of-Experts (MoE) architecture @Zhang_MoE, which enables a large part of the model
weights to be unloaded while maintaining the total model size. For each token, only a
sub-group of parameters---experts---are activated, significantly reducing the memory
requirements of the hardware the inference runs on. This architecture has become
widespread among many open-weight models and also constitutes the majority of LLMs used in
this project, as described in @llms-used.

== Overview of Frameworks

The backbone of this project is built upon two frameworks: Pydantic AI @PydanticAI is used
to define agents, supply them with tools and manage output validation. Its use of Python's
native type hinting system means that schemas and function signatures can be inferred
directly from the code itself, with the passed data being validated as soon as it reaches
the instantiation phase. This keeps any error messages close to their source, allowing for
safer code, clearer error handling and saved resources. What is more, the automatic
generation of comprehensive documentation eliminates the need to keep large amounts of
explanatory documents up to date, as the tool definitions automatically change when the
tool itself is modified.

The second essential element of the project is a standalone LiteLLM proxy server @LiteLLM
that acts as a router between the client application and the inference provider(s). It
exposes a single API endpoint (compatible with the OpenAI API schema @OpenAI_APIReference),
making the location of the inference interchangeable. This means
that nothing changes in the program code or configuration if the LLMs run locally---e.g.
via an Ollama @Ollama server---or on a cloud provider plan. Moreover, the proxy server
provides powerful features for API key provisioning, various tracking mechanisms as well
as intelligent model routing. For development purposes, the tracking of full model and
tool call output can be enabled, though that is highly discouraged in production
environments, mainly due to privacy and storage capacity concerns.

// ==========================================================
= System Design and Architecture
// ==========================================================

== Conceptual Model of the Simulated Firm

The "consultancy" is composed of three levels. The top level constitutes a single agent
that functions akin to the CEO of the company and is the only node with which the user
interacts directly. All other work is distributed internally by the CEO to second-level
team leads, who are in turn responsible for assigning the actual tasks to their respective
employees, the worker agents. An example structure is shown in @org-chart.

#figure(
  show-org-chart(),
  caption: [Organisational chart showcasing a potential structure of the MAS.],
)<org-chart>

The role of each agent is defined by a system prompt as well as a set of tools and
capabilities tailored to the agent's purpose in the MAS. A possible breakdown across
departments may cover executive management (CEO), engineering, quality assurance (QA) and
market research.

While the system is designed in a modular way that allows for virtually any tree structure
below the CEO node, this project consistently used two teams throughout the testing
phases. Firstly, the *development* team, which consists of the team lead and three worker
agents---coder, reviewer and designer. The second team below the CEO node is the
*research* team, containing a team lead agent as well as a researcher and an analyst. This
structure allows for a separation of concerns between gathering information and
implementing the findings that resulted from it, with the respective team leads acting as
a coordinating instance between the artifacts produced within their teams.

In the teams themselves, the lead agent is responsible for managing and distributing work.
Nevertheless, the worker agents can communicate with each other directly in order to avoid
the unnecessary overhead of having to go through the team lead for each message exchange.
@dev-workflow models a conceptual workflow inside the development team, showing how a task
assigned to the lead node is handled inside the development team.

#figure(
  delegation-loop-flowchart(),
  caption: [Example workflow for a request inside  the development team.],
)<dev-workflow>

== API Pipeline Design

All inference requests are routed through the LiteLLM proxy server, which acts as a router
between the API calls made by the application and the requests made to the actual
inference provider. Because it sits at the point through which all requests pass, it can
track token usage, costs and API errors in a unified manner. Using a standalone proxy
server also works towards keeping the source code of the application more easily
maintainable, as requests to any model go to the same OpenAI-compatible endpoint,
requiring only one outgoing connection.

For this project, the LiteLLM proxy server was deployed as two Docker containers---one for
the PostgreSQL database, one for the server itself---on a Raspberry Pi 5 8GB. The observed
combined resource usage of the containers remained relatively low, peaking at
#sym.tilde;9% CPU usage and #sym.tilde;700 MB RAM consumption during active load,
indicating no hardware-bound bottlenecks.

Depending on the configuration, users can provision API keys for the client application
via the LiteLLM web UI and link the inference provider accounts they have credentials for,
after which the application can query the available models. However, this project uses a
file-based approach for the configuration rather than the web UI in order to improve the
reproducibility of the setup. The default configuration file (included in the project
repository) also enables the `drop_params` flag, which causes parameters unsupported by a
given inference provider to be simply dropped rather than causing an HTTP error. This
increases the reliability of the model fallback mechanism employed by the client
application, as different models within the same escalation chain (detailed in
@llm-errors) may be provided by different services.

Inside the client application, state management is handled by the `Algonaut` class (see
@name-origin for the etymology). Each agent holds a short-term working memory in the form
of its context window. Each agent is also equipped with tools for managing the loading and
unloading of specific conversation threads from context, allowing for context management
by the agent itself. Furthermore, the task system dynamically builds the context required
for executing a certain task, mitigating the risk of overfilling the LLM's context window
too quickly.

== Communication System<comm-sys>

Each agent in the company has a unique ID string, comprised of the agent's role and
team#footnote[Examples: `coder@dev`, `reviewer@dev`, `analyst@research`. The CEO is
  identified using `ceo@ceo`.]. This ID is used for communication as well as quickly
identifying agents by their purpose. The logging and analytics systems also employ this
method of identification, as it allows for uncomplicated parsing and sorting of gathered
data.

A vital set of tools each agent has access to is the communication and task handoff system
which allows the agents to coordinate with each other using a message format similar to
email, in which a recipient is specified and subsequent replies are appended to the same
thread. Each agent is provided with several tools making up the communication system:

- `index_algonauts` displays an index of the company or team's member IDs along with a
  role description. It aids the agent in identifying possible recipients of a message as
  well as understanding the company or team structure.

- `send_mail` sends an email-like message to the company member defined by their ID.

- `check_inbox` displays a list of the communication threads that the agent is part of,
  with a truncated view of the last message of each thread providing context on the
  current state of the thread.

- `load_thread` returns a transcript of a full conversation thread as a single tool call
  response, loading the exchanged messages into the LLM's context window.

- `unload_thread` modifies the conversation history to replace the result of a
  `load_thread` call with a generic message informing the agent that the thread content
  has since been unloaded from context.

Most of the tools available to the agent simply append to the LLM's context window. This
ensures that any prefix caching employed by the inference provider can be taken advantage
of, ideally increasing the cache hit rate and lowering costs. The only exception is the
`unload_thread` tool, which alters the conversation history and therefore invalidates the
cached prefix. This is a necessary trade-off required to keep the context window from
filling up too quickly. Several agents are additionally equipped with an automatic memory
compaction capability to prevent their context limit being exceeded. The tiered system of
compaction measures performs actions in the following order, stopping as soon as the
context usage drops below a predefined threshold#footnote[For this project, a context
  window usage of 70% was selected as the threshold for triggering the compaction
  mechanisms.]:

+ *File read deduplication* ensures that only the newest version of files read using tool
  calls is kept in the context window, removing any outdated reads of the same file.

+ *Tool results clearing* removes the responses of previously called tools, keeping only
  the most recently accessed results in memory.

+ *Compaction by summarisation* prompts the LLM to summarise all information that it
  needs, replacing the conversation history with a self-made summary thereof. This process
  does not alter the system prompt and the most recent messages---it only affects older
  messages that may have lost much of their relevance.

== Task Handoff Protocol

While the communication system allows agents to autonomously exchange, load and unload
information, the concrete tasks that each agent is assigned are controlled by a
deterministic state management system. As such, successful execution does not rely solely
on agents remembering their tasks, but rather keeps track of descriptions and the state of
completion that the agents set for their tasks. The system of delegation and completion is
made interactive by two tools that each agent has access to:

- `delegate_task` assigns a task with the provided description to the designated agent,
  notifying the assignee using a message.

- `complete_task` marks a task as completed, notifying the agent who delegated the task of
  their assignment's completion.

The orchestrating system limits the delegation depth such that no tasks get infinitely
re-delegated. If the requested task assignment would surpass the maximum depth, the agent
is notified that they should simply complete the task instead of trying to delegate it
again. In this project, the depth limit was configured to ensure that no tasks can be
delegated beyond the worker agents. Otherwise, worker agents may delegate tasks among
themselves, which would contribute to organisational overhead and expend a significant
amount of tokens on coordination before any actual work is started on an assignment.

As agents mark their tasks as complete and the assigning agents get notified of the
completion of their delegated task, the completion status can "bubble back up" until the
root task assigned to the CEO by the user is marked as completed. Only then does the CEO
formulate a response to the user's query, constituting a full completed run.

== Retries and Limits<llm-errors>

Large language models exhibit an inherent variance in the reliability of tool calling
performance, resulting in occasional malformed tool calls which the system cannot
interpret. While the Pydantic AI library provides a built-in utility for prompting the
model to retry, this project extends that functionality to an escalation system in which
consecutive failed tool calls lead to the LLM being replaced with a more capable one,
trading cost for accuracy.

Concretely, such an "escalation ladder" may use a small, low-cost model by default---such
as a locally served Gemma 4 26B MoE @Google_Gemma4#footnote[MoE: Mixture-of-Experts; architecture which
  allows only a subset of parameters to be activated per token @Zhang_MoE.].
In the event that the model emits multiple malformed tool calls in a turn and cannot seem
to recover on its own, the LLM is switched out with a more capable---though often more
expensive or slow---model, such as GLM-5 @GLM5. This escalation process can go
through as many levels as set up by the user, though having too many possible models can
increase cost in the case of a real system error that the LLMs cannot handle, as the
program only surfaces the error after all options for more capable models have been
exhausted#footnote[This project used escalation ladders with a length of two to three
  models.].

Furthermore, testing has revealed the necessity of monitoring and limiting the tool calls
made by an agent in order to prevent excessive requests or even infinite loops in which an
agent keeps calling the same tool, expecting a different result. Since consecutive cases
in which the tool returns a valid output are not intercepted by the escalation system
outlined above, a separate wrapper keeps track of the agents' tool calls along with their
arguments. Once the agent has called the same tool with identical arguments too many
times, a retry prompt is returned, explaining that the agent should change the approach or
call the tool with different arguments.

This system aids in limiting the cost of multiple tool calls with the same result (both
for the client application and for the inference provider). In addition to that, it aims
to keep the context window concise and avoid clutter which would needlessly trigger the
context compaction mechanisms, risking expensive cache misses.

== System Prompt Design

Each agent's role is primarily defined by its system prompt, which defines the role,
identity and boundaries in which it operates. The prompts are stored as separate markdown
files and loaded into the agent's context at initialisation, filling in any template
variables such as the working directory of the agent system. Every system prompt in the
project follows a similar structure: Starting with a simple role declaration, it explains
general operating guidelines such as structured work, concise communication and targeted
tool use. Sections specific to the agent's role describe the desired workflow it should
follow. This includes the task delegation system, the team members with which to
coordinate as well as how to use certain tools provided by the environment. Finally, each
prompt explains the synchronous execution model of the MAS, ensuring that the models do
not look for tools commonly found in systems with parallel execution. This common file
structure keeps behaviour consistent across the firm, while still allowing the agent to
adapt to its tasks without being over-constrained by the system prompt.

The simple structure of the system prompts results in short files, which is a deliberate
design choice as modern language models are able to infer most desired behaviour on their
own. Large amounts of training data give them enough world knowledge to handle tasks and
understand the tools at their disposal, so the system prompt can focus on the elements
that an AI cannot simply infer: The departmental hierarchy, semantics specific to some
environment tools, or the synchronous nature of the system. Exhaustive instructions would
add little value to the agent's performance while being cumbersome to keep up-to-date as
changes are made to the MAS.

The prompt design for this project consisted of an iterative process, with each prompt
beginning as a short "job description" for each agent. As the project progressed and
gained in complexity, additional instructions were introduced when runs exposed concrete
points of failure due to a lack of information supplied by the system prompt. Such
occurrences included agents searching for nonexistent tools, repeating tool calls
expecting a different result, or misinterpreting the structure of their environment. The
result of this procedural design is a lightweight set of system prompts that give agents
enough context to autonomously carry out actions in the MAS without constraints resulting
in decreased working efficiency.

// ==========================================================
= Evaluation and Discussion
// ==========================================================

// Reference run to use for charts showing only one run
#let ref-run = runs.at(4)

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
#let stop-reason = read-csv(ref-run, "run_summary.csv").first().stop_reason

== Evaluation Metrics

Since the system is designed to function like a virtual firm, the main focus of the
evaluation lies on the efficiency and coordination of the agents. As such, the most
important aspects are whether the agents decompose work, route the tasks to the right
roles, efficiently solve them using the tools they have available, and eventually mark the
tasks as completed. To achieve a more in-depth understanding of the process and
performance of the MAS, the analysis separates six observable categories:

+ *Autonomy*: whether a run reaches completion naturally or is stopped by an externally
  imposed limit
+ *Task completion*: how many delegated tasks are marked done and how many remain
  non-terminal at the end of a run
+ *Coordination*: the shape of the delegation tree, the origin of messages, and the
  division of labour between agents
+ *Throughput*: wall-clock time, request volume, queue wait and execution time
+ *Efficiency*: token consumption as well as the balance between input/output tokens
+ *Tool reliability*: malformed tool calls, retry behaviour and guardrail interventions

The dataset on which the evaluation metrics and graphs below are based contains a total of
#count-noun(total-runs, "run"), #to-word(successful-runs) of which were deemed successful
by rudimentary human review. Determining whether a run was successful simply entails
following the instructions the agents created#footnote[Usually found in the `README.md`
  file of the repository] and testing every part of the program exposed directly to the
user, so the "success" of a run serves as a high-level indicator of whether a task was
achieved and not as a concrete quality assessment.

@run-overview provides an overview of the most important metrics of the aforementioned
#count-noun(total-runs, "run"). In total, #to-word(task-done) of #to-word(task-total)
delegated tasks were marked as completed, while #to-word(task-pending) remained pending
when the orchestrator loops exited. This can be caused by the MAS reaching the
`max_events` stop marker, causing the orchestrator to finish the turn without waiting for
the work to be completed#footnote[The `queue_empty` marker would indicate that the loop
  has finished because all tasks have been completed.]. Another possibility is the `error`
marker, which indicates that the agents encountered an error they could not autonomously
recover from. However, the clean termination of a run does not strictly require all tasks
to be completed. In several runs, agents deliberately left tasks incomplete because the
requirements were updated, new information surfaced, or the team lead introduced a
different approach to solving the problem.

In sum, @run-overview shows that the system is able to generate a substantial amount of
work and delegate tasks, but the process is not guaranteed to reach closure due to various
limits imposed by the environment or the orchestration configuration. Each run in
@run-overview is labelled for easier recall and cross-referencing with the target goals,
with more detailed explanations of the goals and process for each run provided in
@run-desc. For all further graphs containing details about a specific run,
#raw(ref-run.label) was used as a reference run.

#figure(
  run-overview-table(),
  caption: [Core metrics for the #count-noun(total-runs, "run") the analytics are based
    on.],
)<run-overview>

@token-composition shows the cost structure using the token composition of the processed
text. Across all #count-noun(total-runs, "run"), #pct(input-share) of the
#short-num(token-total) tokens were passed to the models as input. This shows that content
generation constitutes only a very small part of the processed tokens. It can be deduced
that the token usage is strongly increased by the accumulated context, tool results and
conversation history. As such, the operational cost of the synthetic firm is not
determined by raw output volume, but rather by the orchestration and organisational
elements as well as the agents' interaction with their environment.

#figure(
  token-composition-chart(),
  caption: [Input/output token split for the #total-runs selected runs. The labels give
    the input share and the approximate input-to-output ratio.],
)<token-composition>

== Task Delegation and Workload Distribution

@task-tree shows how work was actually distributed during run
#raw(ref-run.label)#footnote[See @run-overview for the labels and @marroni-v1 for a
  description of the run.]. Each node is a single task, with tasks being numbered
sequentially in the order they were delegated. Edges connect children to their parent
tasks, with colours denoting the team which assigned the task. The theoretical company
structure in @org-chart is reflected in this practical example, showing that the task
delegation system works as intended and populates agents across all depth levels with
tasks.

#figure(
  task-tree-chart(ref-run),
  caption: [Task delegation tree for #raw(ref-run.label).],
)<task-tree>

In #raw(ref-run.label), the development team accounts for
#to-word(task-team-count(ref-run, "dev")) of the #to-word(task-count(ref-run)) tasks,
exhibiting an unequal distribution of tasks across the teams. This can be traced back to
the laborious nature of writing code, with many tasks having to be dispatched for fixing
errors, ensuring compliance with specifications or simply iterating on features. In
contrast, the research team only needed #count-noun(task-team-count(ref-run, "research"), "task")
to complete their goal. A possible explanation is that the aggregation, processing
and summarisation of research data usually gets executed in larger units of work, not
requiring as much interaction between agents as the tasks frequently found in the
development team.

The shape of the tree in @task-tree further clarifies how the agents interact. The
centralised delegation model means that the CEO emits the first layer of tasks, team leads
decompose them into subtasks, and workers operate on those subtasks. While task
assignments to agents in other teams are limited, #pct(run-metric(ref-run, "cross_team_ratio")) of messages crossed team boundaries in #raw(ref-run.label). This
indicates a well-enforced chain of command when delegating tasks, but still shows that
agents do exchange information with other teams, preventing them from over-optimising
locally, which could otherwise lead to more work due to unclear requirements or
miscommunications.

== Queue Dynamics and Task Completion

@task-completion plots the number of pending tasks over wall-clock time for
#raw(ref-run.label). A rise indicates an additionally created task, while a decrease stems
from a completed one. The chart thus shows the balance between agents creating work and
consuming it. A task queue that grows faster than it is consumed would indicate
over-delegation or insufficient capacity, while a queue that stays at or near zero would
hint at idle workers and under-utilisation of the company's resources.

#figure(
  pending-tasks-chart(ref-run),
  caption: [
    Pending tasks over time for #raw(ref-run.label). The queue peaks at
    #pending-stats.maximum tasks and ends at #pending-stats.final.
  ],
)<task-completion>

#{
  if pending-stats.final > 0 [

    The final backlog in #raw(ref-run.label) indicates that
    #count-noun(pending-stats.final, "task was", plural: "tasks were") left pending when
    the orchestration loop exited. This is consistent with the information in @task-tree,
    but does not necessarily indicate that the work was cut off by the system. Some tasks
    may be deliberately left incomplete as requirements change or new approaches devised
    by the managing agent supersede work previously assigned to the working agent.

  ] else [
    The queue returned to zero pending tasks, so run #raw(ref-run.label) completed all
    delegated workloads before the orchestration limit was reached.
  ]
}
The chart also reveals the way backlogs are created in the MAS: Task delegation happens in
bursts when a lead receives a task, but the execution takes place sequentially due to the
synchronous nature of the orchestrating system. The result is a wave-like pattern that
directly reflects the workings of the coordination loop: Most tasks are decomposed and
delegated multiple times before any work is done on them.

However, not only the number of delegations per task plays a role for the system as a
whole, but also how efficient the system is in consuming that queue. @queue-exec records
the time a task spends in the queue versus the time an agent is actively working on it. In
#raw(ref-run.label), tasks spent an average of #pct(queue-wait-share(ref-run)) of their
lifetime waiting in a queue. This per-run average varies from #pct(queue-share-min) to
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

Here, the greatest weakness of the sequential design becomes apparent: Any time a task
spends in the queue is technically not productive, and some tasks spend almost their
entire existence inside of a queue. While some tasks cannot be handled sequentially---e.g.
a reviewer needs to wait for the coder to write the file to review first---most tasks
could theoretically be parallelised. However, the longer wall-clock execution time that
comes with a sequential queue is a result of the scope limitations defined in @scope.

#pagebreak()
== Context Growth and Token Efficiency

#block(breakable: false)[
  @context-growth tracks the growth of the agents' context during the longest turns in
  #raw(ref-run.label). The x-axis shows the individual request index at the point of the LLM
  call, while the y-axis displays the context size in thousands of
  characters#footnote[Character numbers are used because determining the exact token count
    would require a tokeniser.]. During each request made to the agent, the agent can use
  ReAct (as per @agents) to call tools and reason about their output until a final answer is
  formulated or the agent hits a limit imposed by the orchestration system.

  #figure(
    context-growth-chart(ref-run, max-series: turns-shown),
    caption: [
      Context growth for the #turns-shown turns with the most requests in
      #raw(ref-run.label).
    ],
  )<context-growth>
]

The plotted turns contain #context-stats.plotted-requests requests in total, with the
largest adding #short-num(context-stats.max-chars) characters to the
#context-stats.max-agent;'s context window. While the context usage does generally climb
with files, tool outputs and messages read, the agent is equipped with the ability to
unload conversation threads from context using the `unload_thread` tool. Furthermore, the
memory of agents with coding capabilities is automatically compacted by removing outdated
tool call results and deduplicating file reads, even summarising the context if necessary
(see @comm-sys). Decreases in the context length shown in @context-growth show those tools
in action. Still, the need for such tools does not arise very often, as modern LLMs have
increasingly long context windows#footnote[The LLMs used for this project are listed in
  @llms-used, along with their respective context lengths.], meaning that the agents can
forego invalidating the prompt prefix cache by altering their message history too often.

This also reveals the mechanism behind the input-token dominance observed in
@token-composition. Long turns become progressively more expensive due to the larger
history replayed with each prompt, though prompt prefix caching could mitigate
this#footnote[The cloud inference provider used for the tests conducted in this paper does
  not expose cache hit statistics via their API, so no conclusions could be made regarding
  the prompt caching efficiency.]. Furthermore, @context-growth selects only the most
request-heavy turns, so the data represents the "worst-case scenarios" rather than the
average situation. Nevertheless, the pattern fuelling the context growth and the imbalance
between input and output becomes especially apparent when considering these cases.

== Tool Use and Operational Reliability

#block(breakable: false)[
  @tool-use displays the collection of tools actually used by each agent. Here, the role
  descriptions can be cross-referenced with the behaviour exhibited in the real-world
  environment. Shown are the ten most frequently used tools, with the per-agent call
  counts displayed inside the cells. The shading employs a logarithmic scale, with the
  highest tool counts coloured in a darker shade. The rows are sorted by decreasing number
  of tasks completed by the agent.

  #figure(
    role-tool-heatmap(ref-run),
    caption: [
      Agent--tool heatmap for the ten tools most frequently called in
      #raw(ref-run.label).
    ],
  )<tool-use>
]

The engineering team's activity is noticeably concentrated in environment-facing tools
such as `run_command` as well as various file manipulation tools. By contrast, team leads
made #lead-load-calls `load_thread` and #lead-delegate-calls `delegate_task` calls,
showing the coordination structure in the form of tools. The CEO made a total of
#ceo-tool-calls calls, demonstrating that the executive agent remains involved in the
development process by reading, inspecting and managing rather than delegating a task once
and stepping back. Due to the unequal departmental effort, web search tools used by
research agents constitute only a small part of the entire system
(#count-noun(research-web-calls, "web-search/fetch call")), leaving them out of the graph.
As such, @tool-use can be used to identify the high-volume traits of the company rather
than being a complete index of all agents' capabilities.

The efficiency of a MAS is not only defined by which agents call which tools, but also
their reliability. @tool-failures focuses on the tools that caused friction for the
agents, displaying tools with at least five attempts and at least one failure. In
conjunction with the measures described in @llm-errors, it aims to provide insight into
the guardrails designed to guide the MAS and mitigate errors.

#figure(
  tool-failure-chart(ref-run),
  caption: [
    Tool failure rate in #raw(ref-run.label) for relevant tools. Labels show relative and
    absolute failures/attempts.
  ],
)<tool-failures>

#{
  if failed-tool-calls > 0 {
    if most-failed != none and worst-tool != none [
      Overall, #failed-tool-calls of #total-tool-calls tool attempts failed
      (#pct(share(failed-tool-calls, total-tool-calls))) in #raw(ref-run.label). The
      #raw(most-failed.tool) function accounts for #most-failed.failures of those
      failures, while #raw(worst-tool.tool) has the highest recorded rate at
      #pct(worst-tool.rate) (#worst-tool.failures/#worst-tool.attempts). Most failures are
      retries rather than schema rejections: #pct(tool-error-share(ref-run, "ToolRetryError")) are recorded as `ToolRetryError`.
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
suggest that agents were generally able to recover on their own, yet the retries still
affected request counts, wall-clock time and context growth. Notably, tool failures do not
necessarily result in task failures. Therefore, the real cost of tool friction is hidden
in retries and model escalations, as the guardrail system tries to get the LLM to recover
from any tool errors instead of directly surfacing the error, which would require human
intervention in most cases.

== Findings and Analysis

=== Departmental Workflow Replication

The analytics data enable an informed answer to the first research question (see
@problem-statement). Structurally, the system does exhibit a departmental hierarchy:
Multiple agents successfully delegate tasks, act according to their assigned
role---including tool calls---and task completion propagates through the entire delegation
graph. Across #count-noun(total-runs, "run"), #task-done of #task-total tasks were
completed. This constitutes meaningful evidence that a team of AI agents is able to
decompose a large task into work organised across departments and produce a coherent and
conceptually sound minimum viable product.

However, the MAS still heavily relies on guardrails and generous budgets to execute its
tasks. In that regard, the system could profit from further optimising the context
management system as well as providing the LLMs with more information about their
environment and how they can interact with it. This would work towards increasing the
reliability of tool calls as well as decreasing the execution time, as the agents must
spend less time adapting to their environment.

=== Architectural Bottlenecks

While the runs produced actionable output and showed that the MAS can collaborate on the
creation of a functioning product, several bottlenecks could be observed across all
#count-noun(total-runs, "run"):

+ *Serialised throughput*: Average queue wait accounts for #pct(queue-share-min) to
  #pct(queue-share-max) of recorded task lifetime. Because requests are handled
  sequentially, a backlog can result in a noticeable wall-clock latency.

+ *Context accumulation*: Input tokens constituted #pct(input-share) of total run tokens,
  with the largest turn reaching #short-num(context-stats.max-chars) added characters.
  Since loading threads is significantly more frequent than unloading them, the
  accumulating cost caused by re-reading potentially irrelevant history becomes a
  substantial factor in determining the overall expenditure caused by a run.

+ *Tool friction*: Tool failures are concentrated in environment-facing operations. While
  the models can usually recover, every retry spends additional tokens and grows the
  context.

+ *Budget limits*: While the test runs for this project were run with such low-cost models
  that it allowed for removing any hard generation limits on the orchestrator, this would
  certainly not be the case when using expensive frontier models. As the cost of inference
  rises, conservative token usage becomes a vital aspect of the MAS.

These findings answer the second research question from @problem-statement, providing
valuable insight into the process-level bottlenecks of this MAS: In most cases, the
performance of the underlying LLMs was not a problem, but rather the language model's
ability to adapt to the architectural limits imposed by the orchestrator and the
environment. Notably, the synchronous scheduler, the context and communication system, as
well as potentially unexpected tool boundaries---all combined with a strict budget
policy---determined how much of the model's raw capabilities were reflected in its
performance.

Supplementary to this analysis, the question of cost when managing larger multi-agent
systems merits further consideration: If the #short-num(token-total) tokens processed
throughout the #count-noun(total-runs, "testing run") had been run on Anthropic's Fable
5.2 model, the approximate cost would have amounted to \$#calc.round(sum-runs-metric(runs, "input_tokens") / 1000000 * 8 + sum-runs-metric(runs, "output_tokens") / 1000000 * 40, digits: 2) in a worst-case scenario#footnote[This approximation uses the official prices
  by input and output tokens as of 03.12.2026 and does not account for discounts due to
  prompt caching or more efficient subscription plans.]. Using open-weight models on
Ollama Cloud (more details in @llms-used), the cost of the same work was kept well
within the limits of a \$20 monthly cloud plan. While commercial frontier models could
arguably achieve similar results with fewer tokens, such a large discrepancy illustrates
the importance of choosing appropriate models for the task, avoiding large expenditures
on LLMs whose capabilities would not be efficiently utilised in the context of the
assigned work.

== Implications

=== System Design

A central implication for the way the MAS works is that simply improving the underlying
model alone would not remove the observed bottlenecks. Queue wait, context re-reads and
tool retries are results of the way in which the harness manages and supplies information.
Concurrency or an asynchronous scheduler could reduce idle time, though this would require
fundamental changes to the source code in order to ensure the safety of workspace access
and task delegation, while also going against the project limitations set up in @scope.
Context management could be expanded to more aggressively mitigate the overwhelming share
of input tokens and thus reduce the total cost at the expense of prompt prefix cache
misses. Moreover, a more detailed tracking of failed tool calls could better inform the
agents on the reasons for unsuccessful tool calls, helping them recover autonomously and
with lower token usage.

=== Economic and Organisational Consequences

Because input tokens dominate the share of processed information, the economics of the MAS
are defined by the efficiency of context management rather than by generated text. A
real-world deployment of an agent team should therefore track the cost per accepted
requirement, not only per request or token. The data also suggest a change in the human's
role participating in the software development process: The human coordinator moves from
performing concrete management tasks to defining broad objectives, reviewing artifacts and
deciding when a product is good enough to accept. In a real-world scenario, this makes
unambiguous quality requirements even more vital.

=== Responsible Deployment

The system is made useful by several capabilities of AI agents---such as file system
access, web search or command execution. However, these properties also bring about strict
requirements regarding the way in which the MAS is deployed. As such, least-privilege
permissions, sandboxing, audit logs and a human approval system for external or
irreversible actions become important to ensure reliable operation in real-world
environments. Furthermore, any automated agentic processes inside the simulated firm do
not replace a human security or quality review, though agents may aid in matters such as
cybersecurity and autonomously resolve vulnerabilities before they surface in production
setups. What is more, the system's support for third-party inference providers makes data
handling and cost transparency part of the considerations when setting up the MAS.

// ==========================================================
= Conclusion
// ==========================================================

The evaluation supports an answer to the first research question from @problem-statement:
The multi-agent system can indeed operate inside a departmental structure. It turns a
broad objective into a hierarchy of tasks, assigns those tasks according to role and tool
access, lets agents act on their environment, and propagates completed work back through
the chain of command. The resulting artifacts were sufficiently coherent to be reviewed as
products. In that sense, the system is able to consistently reproduce the procedural form
of a software consultancy.

What the system does not yet demonstrate is fully reliable autonomy. Its performance is
bounded less by the agents' ability to perform individual tasks than by the reliability of
the components connecting the steps. The agents must still depend on guardrails,
escalation policies and orchestration budgets to keep execution within usable bounds, and
a prematurely terminated run can cut off work before it is finished. Therefore, the agents
do exhibit procedural autonomy within a departmental hierarchy, while the organisation as
a whole remains dependent on human-defined goals, oversight and judgement.

The second research question points to a comparable conclusion from a different
perspective. The identified bottlenecks do not appear as independent shortcomings but as
consequences of several combined architectural properties: Sequential task handling
creates queues, leading to longer execution time. Accumulating conversational history
progressively increases the cost of long-running work and can marginalise the information
relevant for the task at hand. Tool friction converts uncertainty about the environment
into retries, model escalations and increased context usage. Finally, request budgets and
turn limits largely determine how much of the work done by the agents reaches a terminal
state. These phenomena form a chain: A retried request consumes time and context, a larger
context increases cost, and a stricter budget reduces the opportunity to recover---finally
leading to unfinished work, which in turn decreases the quality of the final artifact. As
such, the described bottlenecks can influence quality indirectly but cumulatively.

The findings support a broader claim, relating to the entire MAS: Autonomy is a property
which depends on the entire system, not simply on the agents' underlying language models.
This project demonstrates that a firm is not defined by a collection of specialised
workers, but rather by a network of coordination mechanisms spanning scheduling,
communication, memory and accountability. The data indicate that the MAS more accurately
reproduced the structural hierarchy of a firm than the systems ensuring the effectiveness
of that hierarchy. While the agents are able to fulfil their tasks and assume the assigned
roles, the points of interaction between the agents and their environment remain the
critical point of failure. Consequently, improving the underlying LLM would be unlikely to
yield significant improvements in addressing systemic bottlenecks, though it may render
each individual agent more capable.

The synthetic consultancy developed in this project demonstrates to what extent current AI
agents can sustain the departmental structure and hierarchy of a modern small tech firm.
The core finding of the project is that a multi-agent system exhibits organisational
behaviour when work can be transferred without losing initial intent, when failures can be
observed and recovered from, and when the mechanisms governing the agents' interactions
are fully aligned with the model's capabilities and expectations. The present system
establishes a foundation for professional collaboration, with the next step being to
ensure that the coordination between the agents is as reliable as the individual
capabilities they contribute.

== Future Work

With regard to the future development of this project, the most promising direction is not
the further addition of roles, but rather the improvement of the agents' integration with
their environment. Most importantly, the interfaces for retrieving, summarising and
discarding history according to the task at hand would profit from more concrete
definitions and rules. This would aid in treating context more like a managed resource
rather than a growing transcript. Documenting tools in a more detailed manner and
returning structured and actionable errors when they fail would further help the system
quickly recover from or deliberately escalate arising issues.

Evaluation should follow the same shift in principle: Metrics regarding a run's execution
can be useful to estimate efficiency, but they are not sufficient when measuring the
overarching quality of the product and of the consultancy itself. Future iterations of the
project could judge the final artifact produced by the firm against explicit acceptance
criteria to ensure a closer adherence to the initially defined specification. Such an
evaluation would clarify the human coordinator's role as well: The client defines goals,
reviews final artifacts and retains authority over sensitive actions. A human must never
have to compensate for opaque failures inside the MAS.

In addition to goals affecting the internal structure of the existing system, several
technical extensions could increase the versatility of the project. Firstly,
interoperability with external agents using the A2A protocol @Google_A2A could allow the
simulated firm to collaborate with specialised agents outside its own runtime and
environment @Duan_A2A. Secondly, letting the MAS run directly inside the staging
environment of an existing product would allow for a reduction of both friction and time
spent between planning, execution and real-world testing. Lastly, an agent dedicated to
human interaction---separate from the CEO node as set up in this project---could delegate
actions that should not be performed by autonomous agents to humans. Such actions could
constitute provisioning credentials for external services, managing payments, or any other
steps that require careful consideration and interaction with a sensitive system.

#unless_full[  // Hide everything in here when building the paper only
  #pagebreak()
  #set heading(outlined: false)
  #bibliography("bibliography.bib", style: "ieee")

  #pagebreak()

  #show: appendix  // Format everything as appendix from here on
  = Run Descriptions<run-desc>

  As the paper only addresses the runs supplying the analytics data using their labels as
  defined in @run-overview, a more detailed description helps to understand what the MAS
  achieved and what limits were encountered. Furthermore, explanations of the goals and
  processes for all runs are provided here, along with visual representations of the
  resulting products for selected artifacts.

  #for run in runs {
    [
      #heading(level: 2, raw(run.label))#label(run.key)

      #run.desc
    ]
  }

  #pagebreak()
  = Etymology of the Name _Algonaut_<name-origin>

  The designation _Algonaut_ was selected as the name of this project's core component to
  create a conceptual bridge between the ancient Greek tale of Jason and modern computer
  science. The name is a portmanteau of _Argonaut_---derived from the heroes accompanying
  the protagonist on his quest in search of the Golden Fleece---and _Algorithm_, the
  fundamental paradigm defining most contemporary computing. The name serves as a metaphor
  for the project's structure: As Jason relied on the diverse skills and collective
  efforts of the Argonauts to achieve a goal whose completion would otherwise have been
  unattainable, the simulated firm in this project relies on a multi-agent system and the
  specialised skill sets that each agent contributes. Because the complexity of the
  assigned tasks frequently exceeds the capabilities of any single agentic LLM, the system
  is designed so that no individual agent needs to fulfil the project requirements in
  isolation.

  = LLMs Used in the MAS

  @llms-used provides an overview of which Large Language Models were used to power the
  agents in this project. Ollama Cloud was used as the inference provider in each case.

  #figure(
    table(
      columns: (1fr, 0.6fr, 0.8fr, 1fr, 1fr),
      [*Model*], [*Creator*], [*Total Parameters*], [*Active Parameters* (MoE)], [*Context Window* (Tokens)],

      [Gemma 4 @Google_Gemma4], [Google LLC], [31B], [--], [256K],
      [Beam @Reflection_Beam], [Reflection AI], [501.3B], [23.4B], [1M],
      [Mistral Large 4 @Mistral_4], [Mistral AI], [1T], [52B], [1M],
      [GLM-5.3-Flash @Zai_GLM53Flash], [Z.ai Inc.], [320B], [18B], [1M],
      [DeepSeek-V4.1-Flash @DeepSeek_V41Flash],
      [DeepSeek],
      [552B],
      [16B per token / 8B
        for prefill],
      [1M],

      [MiMo-V2.6 Pro @Xiaomi_mimo#footnote[This model was later removed from the tests as it
          exhibited low tool calling reliability, leading to the termination of several
          runs.]],
      [Xiaomi],
      [1.02T],
      [42B],
      [1M],
    ),
    kind: table,
    caption: [LLMs used as agents during testing.],
  )<llms-used>
]

