// -------------------------------------------------------------------
// Document Metadata
// -------------------------------------------------------------------
#set document(
  title: [Process Journal -- Victor Sparleanu],
  author: "Victor Spârleanu",
  date: datetime.today(),
)

// -------------------------------------------------------------------
// Text Settings
// -------------------------------------------------------------------
#set text(
  lang: "EN",
  region: "GB",
  font: "Times New Roman",
  size: 12pt,
)
// Set figure supplements to be abbreviations (IEEE standard)
#show figure.where(kind: image): set figure(supplement: [Fig.])
#show figure.where(kind: table): set figure(supplement: [Tab.])


// -------------------------------------------------------------------
// Formatting Settings
// -------------------------------------------------------------------
// Enable heading numbering
#set heading(numbering: "1.1")

#let sans_font = "Arial"
// Make all figures use sans serif font
#show figure: set text(font: sans_font, size: 9pt)
// Make all code use JetBrains Mono NF
#show raw: set text(font: "JetBrainsMono NF")

// Abide by IEEE standards for list numbering
#set enum(numbering: "1)a)i)")
#set enum(indent: 10pt, body-indent: 9pt)
#set list(indent: 10pt, body-indent: 9pt)

// Justify align
#set text(hyphenate: true)
#set par(justify: true)

// Make links visible
// #show link: underline
#show link: set text(fill: rgb("1a56db"))

// Small subtitle showing when something was done
#let time_context(body) = {
  set text(font: sans_font, size: 10pt, fill: rgb("444444"))
  body
}

// -------------------------------------------------------------------
// Page Settings
// -------------------------------------------------------------------
#let first_page = 3  // The first page to show headers and footers
#set page(
  paper: "a4",
  margin: 2.5cm, // For PDF
  // margin: (left: 3cm, right: 2.5cm, top: 2.5cm, bottom: 2.5cm),  // For print & staple
  header: context {
    if counter(page).get().first() >= first_page {
      text(
        size: 9pt,
        fill: color.rgb(120, 120, 120),
        grid(
          align(left, context document.author.first()),
          align(center)[Kantonsschule Zug],
          align(right, context document.date.display("[day].[month].[year]")),

          columns: (1fr, 1fr, 1fr),
        ),
      )
    }
  },
  footer: context {
    if counter(page).get().first() >= first_page {
      align(
        center,
        text(
          size: 9pt,
          context counter(page).display("1"),
          fill: color.rgb(120, 120, 120),
        ),
      )
    }
  },
)

// -------------------------------------------------------------------
// Title Page
// -------------------------------------------------------------------
// Position title in top third of the page
#v(5cm)

// --- Title Section ---
#align(center)[
  #text(size: 16pt, fill: rgb("555555"))[Process Journal]

  #v(1em)

  // Main Title
  #text(size: 24pt, weight: "bold", [When Bots Build the Product -- Process and Performance of Agentic AI Teams])

  #v(1.5em)

  // Subject & Date
  #text(size: 14pt)[
    Kantonsschule Zug, Informatics

    #context document.date.display("[day].[month].[year]")
  ]
]

// Push the metadata section further down
#v(8cm)

// --- Metadata Section ---
#grid(
  columns: (1fr, 1fr),
  align: (right, left),
  column-gutter: 2em,
  row-gutter: 1.2em,

  // TODO Should I write "Author" or "Student"?
  [*Author*], context document.author.first(),
  // TODO Do I need to add anything to Mr. Jenni's Name?
  [*Supervisor*], [Thomas Jenni],
  [*Language Expert*], [Dr. Phil. Urban Zihlmann, MPhil],
)

#pagebreak()

// -------------------------------------------------------------------
// Table of Contents
// -------------------------------------------------------------------
#outline()
#pagebreak()

// -------------------------------------------------------------------
// Content
// -------------------------------------------------------------------

= Spec and Tech Stack

#time_context[14.05.2026 -- 17.05.2026]

== Functional Specification

Firstly, a more explicit definition of what it is that the project should actually achieve
would greatly aid in finding a suitable tech stack for the orchestration platform. As
such, I have made a high-level set of criteria that should roughly be matched by the final
product in order to ensure a more suited choice of tools:

The "company" will use three levels of management, with the highest one constituting a
single agent, acting like the "CEO" of the company. This is the only agent that the user
will directly interact with. Other tasks will be distributed internally by the CEO to
2#super[nd]-Level managers, which in turn assign the actual coding / testing / design
tasks to the worker agents. A possible org chart can be seen in @org-chart.

#figure(
  kind: image,
  image("attachments/1 - org chart.svg", width: 70%),
  caption: [Org chart showcasing a potential structure of the "company".],
)<org-chart>

== Technical Specification Considerations

While it is too early to be able to design a full tech spec, there are some aspects of the
project that can be defined with a high degree of certainty already:

+ The *location of the inference* should be interchangeable without requiring fundamental
  changes to the source code. This means that inference should be able to run locally
  (e.g. Ollama server) or in the cloud (e.g. Anthropic, OpenAI or through OpenRouter).
  LiteLLM makes this easier by providing a unified OpenAI-compatible API for each of those
  back ends, making them much more easily interchangeable.
+ *Tool calls* that access or modify the system should be properly vetted before
  execution, potentially also requiring human intervention before executing something like
  a shell script. This would need to be integrated into the notification / communication
  system, along with deterministic guidelines that determine the severity of a command.
+ Since the user interacts with the highest-level node (the "CEO"), a *chat function*
  should suffice. This could be implemented as a Telegram bot for ease of use and
  integration with notifications and an app that is likely already present on the users'
  phone.

= Setup & Tool Familiarity

#time_context[14.05.2026 -- 17.05.2026]

I've set up a repository on Codeberg with a mirror on GitHub for visibility. I've also set
up a project directory with the necessary dependencies, virtual environment etc. (using
#link("https://docs.astral.sh/uv/")[`uv`] to simplify recreating the development
environment on other machines) #link("https://docs.astral.sh/ruff/")[Ruff] acts as a
linter / formatter to ensure consistent, readable formatting and reduce diff size,
#link("https://docs.basedpyright.com/latest/")[Basedpyright] provides the LSP
functionality.

With the development environment and repositories ready, I can get to know the tools
(specifically LiteLLM and Pydantic) better. I haven't worked with either of them before,
but I had previously heard of them and they seemed suited to my needs upon checking the
respective documentation pages. To familiarise myself with the libraries, I'm using my
preexisting dockerised Ollama server on my desktop as a local testing ground to avoid
using tokens on a paid plan with a cloud provider.

I will get to know LiteLLM and Pydantic through little testing programs which I will not
commit to the repository as they are not part of the final product in any way. They will
mostly constitute small programs testing specific functionality of the components allowing
me to get to know the different functions in isolation first, saving time on documentation
and debugging later.

= Python Implementation

#time_context[14.05.2026 -- 17.05.2026]

Agents should function as interchangeable and scalable nodes (as denoted in the org chart
above) so that their actions/interactions can easily be isolated, documented and traced.
As such, an agent will be implemented using a Python `class` to hold attributes such as
context, system prompt or capabilities as well as handle tool calls, communication with
other agents etc.

Interactions with other agents or the environment (e.g. via tool calls) should be properly
validated to ensure that no malformed input reaches places it shouldn't. This can be
achieved using #link("https://github.com/pydantic/pydantic")[Pydantic] for data validation
that doesn't need any extra steps, just pure python. Pydantic models can also be passed to
the structured output parameter of LiteLLM to ensure the output follows a specific schema.

= System Design and User Workflow

#time_context[27.06.2026]

I should anticipate the needs of the user when interacting with the AI system and build
the orchestration system around intuitive interactions from the ground up. This ensures
that the user has the right level of involvement in the development process of the
product, shortening the time and effort spent between idea and finished product. Axel
Ritterhaus's course on Udemy @Rittershaus_DesignCourse has helped me refine the ideas and
steps, even if I don't use AI for it, as it still provides a good reference for the
process of getting to a viable product.

== User expectations

The user should experience as little friction as possible. The agents should work on their
own for the most part, batching questions so that the user is not constantly pinged for
attention. Development, planning and other phases should continue autonomously for as long
as possible until user interaction is necessary. When that is the case, a form-like
questionnaire should be presented to the user so that the agents get the answers to the
exact questions they need and the user doesn't have to spend much time. For every
question, the user should also be presented with 2-3 sensible suggestions of varying
scope, allowing the user to select pre-made answers or at least provide pointers for the
possible direction of the custom answer.

= Research & Experiments

#time_context[Summer holidays -- Weeks 1 & 2]

I've spent quite some time experimenting with LiteLLM, Pydantic AI and the tool calling
abilities and structured output quality of various models. I've familiarised myself with
the frameworks I'm using to a degree where I can start to work on something actually
useful. Furthermore, I'm narrowing down the scope in terms of the capabilities of the AI
agents as well as the level of interaction the end user must see. An unexpected snippet of
information I stumbled upon was GDPR Article 7 @GDPR7, which defines how / to what extent
the user must be informed of the usage of personal data. As autonomous AI systems such as
the one I'm aiming to develop do need quite a lot of access to their environment, the user
must be informed of the potential that these agents have to access files within their
operating limits. While this could be mitigated using methods such as sandboxing, that
would be beyond the scope of this project. Additionally, the usefulness of these agent
systems tends to quickly decrease with sandboxing efforts (at least in my experience).

= Implementation Planning

#time_context[Summer holidays -- Week 3]

== Inter-Agent Communication Protocol Selection

A vital component of any multi-agent-system (MAS) is the communication layer between the
AI agents. For this, there are several established protocols that enable efficient and
secure communication. After seeing what other people have said on the structure @Duan_A2A
and security @Louck_Security compared across different communication protocols, I have
decided to use Google's Agent2Agent (A2A) protocol @Google_A2A for this project, as it is
well-defined, provides support for structured management of agents (e.g. using Agent Cards
@AgentCard) and it seems suited to the suite of libraries I'm currently using from a
compatibility perspective. It also plays well with heterogeneous pools of AI agents
(agents are hosted in different places with different tool sets, capabilities etc.), as
will most likely be the case in this project.

== Revision of Inter-Agent Communication System

After some more research, it has become apparent that I didn't necessarily need the A2A
protocol afterall. The specific purpose of the A2A protocol is to bridge gaps made by e.g.
language barriers (if one agent is in golang, the other in python) or infrastructure
(agents are hosted on different servers). Because I make all agents myself, they can use
Pydantic AI's shared context pool and directly call each other in code. This avoids the
overhead of HTTP for communication, serialising context for transfer via JSON as well as
the FastAPI server that would have served the required elements for the A2A protocol, such
as the AgentCards.

As such, I will keep in mind the possibility of using A2A to facilitate the use of
off-site agents, but will continue using local, direct communication in the initial system
architecture.

== Tool Implementation

Since I'm not using the A2A protocol at this stage, all agent logic will be managed
using the Pydantic AI library. A LiteLLM proxy server will handle the actual request
routing, as defined in the following sub-chapters.

=== Inference Management

A LiteLLM Proxy Server will be used to manage the location of inference, fallback models
as well as basic model settings. It acts as a router between the API call from the app and
the API call to the actual inference provider. By sitting at this important point where
all the information passes through, it can track token usage, costs and API errors in a
unified way. Using a standalone proxy server also improves the clarity of the python code,
with all requests going to the same place via an OpenAI API endpoint. This removes the
need for the `LiteLLM` library in python code, allowing Pydantic AI to talk to a single
OpenAI API endpoint serving all the models available.

This system also simplifies project dependencies in the sense that I don't need the
#link("https://github.com/mochow13/pydantic-ai-litellm/")[#box[`pydantic-ai-litellm`]]
package that I previously used to bridge the gap between the LiteLLM SDK and the Pydantic
AI library anymore.

Using this setup, the full process from the initialisation to an agent response would look
as following:

+ Initialisation of an `OpenAIModel` using Pydantic AI with the LiteLLM Proxy server as
  the provider.

+ Initialisation of a Pydantic AI `Agent` using the `OpenAIModel` created above and any
  system prompts, tool capabilities or other settings required by the agent.
  #footnote[Note that model-specific settings such as Temperature or Top-K will be defined
    by Pydantic as well, so that different agents can use the same LLM with different
    settings.]

+ Request to the agent is sent (e.g. by the user).

+ Pydantic AI routes the request to the LiteLLM proxy server, using the `model_name` set
  in `OpenAIModel`.

+ LiteLLM proxy server logs the token usage, costs etc. and routes the request to the
  configured inference provider.

+ Should the need arise, the LiteLLM proxy server handles model fallback or retries.

+ The LiteLLM proxy server returns the result to Pydantic AI.

+ The model output can now be returned to the user, parsed by the program etc.

=== Agent Definitions

Pydantic AI will be used to create the agent, supply them with tools and manage structured
output, validation etc. Pydantic has the added benefit of very strong and efficient type
checking and validation, while requiring virtually no extra effort. As such, elements like
tool call schemas, structured output classes and API calls / responses can be directly
validated as soon as they are created / populated, avoiding errors further down the line,
when tokens have potentiallly already been generated, resulting in extra costs for the end
user as well as unneccesary time and resources spent on the server side.

=== Inter-Agent Communication

Agents will be able to call each other like any other tool, passing context via Pydantic
AI's `RunContext` class. This removes the need to serialise conversation history and
allows even for passing things like database connections between tool calls. The
abstraction of agent prompts behind tool calls allows for easy switching out of tool
logic. As such, a simple `get_weather()` tool employing a single API call could be
exchanged with five agents aggregating different information sources; as long as the
output schema remains unchanged, the tool caller will not see any difference.

== LiteLLM Proxy Server Setup

To set up the LiteLLM Proxy Server, I have deployed their
#link("https://docs.litellm.ai/docs/proxy/docker_quick_start")[Docker container] on a
preexisting Raspberry Pi 5 that houses various other personal projects and services. I
have pointed the reverse proxy to the corresponding port via the URL
#box[`https://litellm.sparleanu.net`], which is accessible in our home network as well as
for devices connected to the family Tailscale network via custom TechnitiumDNS routing
logic. The networking side of things will not be included in the repository (or the paper
for that matter) as it varies from implementation to implementation and is not something
the project directly depends on. If need be, the proxy server could also be hosted
directly on the client device, though that would come with additional overhead.

This setup lets the user provision an API key via the LiteLLM user interface and link any
services that they have subscriptions / API keys / accounts for so that the app can query
the available LLMs to use as models for the agents. Calls to the LLMs are then made via
the OpenAI API endpoint provided by LiteLLM.


= Implementation of Agents

#time_context[Summer holidays -- Week 4]

After much planning, I have finally implemented the first steps towards my project goal. I
have finished setting up the LiteLLM proxy server and have a functioning testing program
in which an agent gets initialised using the OpenAI API endpoint LiteLLM provides. The
agent is equipped with a tool that calls a sub-agent, which in turn is equipped with an
information gathering tool that produces a deterministic output.

== First Agent Loop

More concretely, the example situation I have set up is the following:

- A storyteller agent is tasked with writing a story containing precise meteorological
  measurements and is given access to a function with the signature
  `ask_weather_agent(question: str) -> str`.
- A weather agent is tasked with providing accurate (fictional) measurements for the
  location requested by the caller. It doesn't know that it's another agent that supplies
  the request. The weather agent has access to the `get_weather(location: str) -> str`
  tool.

The element of the "precise meteorological measurements" was chosen so that the
storyteller agent must include specific, verifiable information in its output and doesn't
skip asking the weather agent due to it hallucinating weather conditions. Furthermore, the
precise tool otuput is printed to the console so that the meteorological conditions in the
story can be cross-checked for compliance with what the tool outputted.

== Proxy Server Diagnostics

As all requests are routed via the LiteLLM proxy server, requests can be closely followed
to trace tool calls, agents deferring tasks, costs etc. Using the logging functionality
built into the LiteLLM proxy server, I can see a per-request table of LLM calls, their
content as well as the LLM or tool response. This grants great insight into where prompts
may be optimised, which information actually gets passed on and which tasks take the most
time. Naturally, it's not ideal to save all interactions on the server (neither from a
privacy perspective, nor considering the compute / space overhead). Nevertheless, it
serves as a very helpful diagnostics tool when analysing request traces.

== Reliability Considerations

So far, these experiments have been done with Google's Gemma 4 model (dense; 31b
parametres; hosted on Ollama Cloud) due to its speed, tool calling capabilities and cheap
nature on cloud providers. Next steps would be to check the reliability across multiple
tool calling tasks and different models so that any further harness elements can be
refined before their first implementation, resulting in more efficient token usage. I have
read an interesting blog post @ByteByteGo_HarnessOptimisation that details how OpenAI
improves the efficiency of agentic AI tasks for OpenAI Codex. Some of these methods can't
be influenced by the client application due to required access to the inference
infrastructure directly, but other ideas could be implemented -- at least partially -- in
this project as well.

= Project Name

#time_context[Summer holidays -- Week 5]

I haven't done much this week, but I had a thought on the name of the system. I think
"_Algonaut_" would be a good fit. The name is a play on the
#link("https://en.wikipedia.org/wiki/Argonauts")[Argonauts] of Greek mythology, which were
a group of specialists recruited by Jason to achieve a goal that would be impossible for a
single person. This mirrors the intended architecture of this project: A "vessel" (the
company) led by a "main hero" (the manager node) coordinating multiple specialised
characters (the worker nodes) that each exhibit a specific skill- and toolset.

Beyond the thematic fit, a clear name is useful for keeping the codebase clean. As the
project grows and custom classes, functions, helpers and other wrapper-like
implementations enter the namespace, a consistent naming convention/prefix will help keep
self-implemented logic clearly distinguishable from third-party library components.

= File-based Proxy Server Configuration

Until now, the proxy server was configured using the web UI to e.g. add models. While this
is more user-friendly (and the option for that still exists in the `docker-compose.yml`
file), defining settings, models etc. in a file improves the structure of the setup. I
have revised the compose file and I have moved the model definitons to the
`data/config.yaml` file, which also contains instructions on how to set it up. This also
lets me set flags such as `drop_params`, which means that parametres unsupported by the
inference provider will be ignored (see below). I have also updated the documentation in
the proxy server directory to reflect these changes.

= First Agent Workflow

#time_context[Summar holidays -- Week 6]

I've implemented the first agent loop that actually does something more useful than
demonstrate function calling abilities. It's an orchestrator class that manages a debate
between two agents on any topic. The implementation that stands now is a framework that I
will keep using, as I've now implemented my own `Algonaut` class that wraps a Pydantic AI
`Agent` and adds things such as automatic history management, retry handling fallback to
"smarter" models, model reference caching and a cached class-level provider to mimise the
amount of cocnnections that have to get created on each run. I've spent quite a bit of
time on learning the intricacies of python type checking, since Pydantic heavily relies on
type hints to infer structured output schemas, tool descriptions, function signatures etc.
This means that I had to implement the generic types (which was a completely new topic to
me) that Pydantic expects so that the `Algonaut` class behaves the way a correctly formed
`pydantic_ai.Agent` would, just with the added custom features.

== Retry Loop

The largest addition to the existing features of Pydantic AI's `Agent` class is the
expansion of the retry loop to include the escalation to more capable models should the
currently selected LLM surpass the configured threshold of failed outputs. This means that
a cheap instance of `gemma4:31b` (a small, self-hosted open weights model) could
consecutively fail to call a tool with correctly formed arguments three times, so the
`Algonaut` class automatically upgrades the request to `deepseek-v4-pro:preview` (large
reasoning model hosted in the cloud). The models can be configured on a per-Algonaut basis
by simply using their name as registered in the LiteLLM proxy server. This fallback
"ladder" extends to an arbitrary number of LLMs and it doesn't matter if their inference
provider differs, since all requests are router through the LiteLLM proxy server first.
The proxy server is also configured to drop any additional model settings unsupported by
the inference provider, as the alternative would simply be throwing an HTTP error. This
approach was chosen because the model settings with varying support across providers
usually aren't vital to the content of the request itself.

= Project Structure Revision

As the project has grown a bit convoluted, I've decided to adopt the "src layout"
@UserGuide_srcLayout so `uv` recognises the project as a package and imports work in a
much smoother way. I've updated the `pyproject.toml` to use uv's native build backend
@uv_BuildBackend. Now, `matura` is installed as a package so imports become e.g.
`matura.core.setup` and running a specific workflow can be done in a neatly standardised
way from the project root directory (same directory as the README) using a simple command
following the project structure:

```bash
uv run python -m matura.workflows.debate
```

#pagebreak()
#bibliography("bibliography.bib", style: "ieee")
